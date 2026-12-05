"""Report reader: inspection PDF -> validated findings with page and verbatim quote.

Digital pages go to Grok as text; pages with almost no text layer (scans) go to Grok vision
as PNG. One call per page group, JSON output, cached so the demo never waits on the network.
"""
import base64, json, re
from pathlib import Path
from typing import Literal, Optional
from pydantic import BaseModel, Field, ValidationError
from . import client, config

Severity = Literal["Minor", "Moderate", "Severe", "Critical", "Unknown"]
Urgency = Literal["Immediate", "ASAP", "Prioritize", "Schedule", "Unknown"]

class Finding(BaseModel):
    component: str = Field(description="DECK, SUPER, SUB, CHANNEL, CULVERT, APPROACH or OTHER")
    element: str
    description: str
    severity: Severity = "Unknown"
    urgency: Urgency = "Unknown"
    quantity: Optional[str] = None
    page: int
    quote: str = Field(description="verbatim text copied from the report")

class Report(BaseModel):
    file: str
    bridge: Optional[str] = None          # BR. DEPT. NO., e.g. B-16-061
    bin: Optional[str] = None             # B.I.N., 3 chars; needed because one BR. DEPT. NO. can cover several structures
    structure_number: Optional[str] = None
    inspection_date: Optional[str] = None
    inspection_type: Optional[str] = None
    ratings: dict = {}                    # {"58": 6, "59": 5, ...}
    findings: list[Finding] = []
    recommendations: list[str] = []
    rerating_requested: Optional[bool] = None
    label: str = "SIMULATED"
    read_by: str = ""                     # model id or "rules parser (offline)"
    scanned_pages: list[int] = []

SYSTEM = """You extract findings from bridge inspection reports for a MassDOT engineer.
Return only JSON. Copy quotes verbatim from the page; never invent text. If a field is not on the
page use null or "Unknown". Severity: Minor|Moderate|Severe|Critical. Urgency: Immediate|ASAP|Prioritize|Schedule.
Ratings are NBI items 58 deck, 59 superstructure, 60 substructure, 61 channel, 62 culvert (0-9 or "N")."""

SCHEMA_HINT = """JSON shape:
{"bridge": "<BR. DEPT. NO. as printed on the report, like X-00-000>", "structure_number": "...", "inspection_date": "YYYY-MM-DD", "inspection_type": "routine",
 "ratings": {"58": 6, "59": 5}, "rerating_requested": false,
 "findings": [{"component": "SUPER", "element": "Beams/girders", "description": "...", "severity": "Critical",
   "urgency": "ASAP", "quantity": "3 FT", "page": 2, "quote": "exact words from the report"}],
 "recommendations": ["..."]}"""

def _pages(path: Path):
    import fitz  # pymupdf
    doc = fitz.open(path)
    out = []
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        img = None
        if len(text.strip()) < 200:   # scan or image-only page
            pix = page.get_pixmap(dpi=110)
            img = base64.b64encode(pix.tobytes("png")).decode()
        out.append((i, text, img))
    return out

def read_report(path, label: str = None, max_pages: int = 12) -> Report:
    path = Path(path)
    label = label or ("PUBLIC" if "PUBLIC" in str(path) else "SIMULATED")
    pages = _pages(path)[:max_pages]
    content = [{"type": "text", "text": f"File: {path.name}\n{SCHEMA_HINT}"}]
    scanned = []
    for i, text, img in pages:
        if img:
            scanned.append(i)
            content.append({"type": "text", "text": f"--- PAGE {i} (scanned image) ---"})
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img}", "detail": "high"}})
        else:
            content.append({"type": "text", "text": f"--- PAGE {i} ---\n{text}"})
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]
    try:
        model = None
        if client.has_key() and not config.OFFLINE:
            model = client.vision_model() if scanned else client.text_model()
        msg = client.chat(messages, json_mode=True, model=model)
        data = json.loads(_strip_fences(msg["content"]))
        rep = Report(file=path.name, label=label, read_by=model or "Grok (cached)", scanned_pages=scanned, **_clean(data))
        fm = re.match(r"([A-Z]-\d\d-\d{3})_(\w{3})_", path.name)
        if fm:
            rep.bridge, rep.bin = fm.group(1), fm.group(2)
        else:  # trust the page text over the model: find the BR. DEPT. NO. printed on page 1-2
            txt = " ".join(t for _, t, _ in pages[:2])
            pm = re.search(r"\b([A-Z])-(\d\d)-(\d{3})\b", txt)
            rep.bridge = f"{pm.group(1)}-{pm.group(2)}-{pm.group(3)}" if pm else normalize_bridge(rep.bridge)
    except client.Offline:
        rep = rules_parse(path, label)
        rep.scanned_pages = scanned
    rep.findings = [f for f in rep.findings if _quote_ok(f, pages)] + [f for f in rep.findings if not _quote_ok(f, pages) and scanned]
    return rep

def normalize_bridge(b):
    """'P13011-9KM-MUN-BRI' or 'P13011' -> 'P-13-011'."""
    m = re.match(r"\s*([A-Z])-?(\d\d)-?(\d{3})", (b or "").upper())
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else b

def _strip_fences(s):
    return re.sub(r"^```(?:json)?|```$", "", s.strip(), flags=re.M).strip()

def _clean(d):
    d = {k: v for k, v in d.items() if k in Report.model_fields and k not in ("file", "label", "read_by", "scanned_pages", "bin")}
    fs = []
    for f in d.get("findings") or []:
        try:
            fs.append(Finding(**{**f, "page": int(f.get("page") or 0)}))
        except (ValidationError, TypeError, ValueError):
            sev = f.get("severity") if f.get("severity") in Severity.__args__ else "Unknown"
            urg = f.get("urgency") if f.get("urgency") in Urgency.__args__ else "Unknown"
            fs.append(Finding(**{**f, "severity": sev, "urgency": urg, "page": int(f.get("page") or 0),
                                 "component": f.get("component") or "OTHER", "element": f.get("element") or "",
                                 "description": f.get("description") or "", "quote": f.get("quote") or ""}))
    d["findings"] = fs
    d["ratings"] = {str(k): v for k, v in (d.get("ratings") or {}).items()}
    d["recommendations"] = [str(x) for x in d.get("recommendations") or []]
    return d

def _norm(s):
    return re.sub(r"\W+", " ", s or "").lower().strip()

def _quote_ok(f: Finding, pages) -> bool:
    """Guardrail: a quote from a digital page must actually appear in that page's text."""
    q = _norm(f.quote)[:60]
    return bool(q) and any(q in _norm(t) for _, t, img in pages if not img)

# ---------- offline fallback: deterministic parser for the simulated report format ----------
ELEMENTS = sorted(["Deck", "Wearing surface", "Joints", "Railing", "Drainage", "Bearings", "Beams/girders", "Stringers", "Floor beams", "Diaphragms", "Truss", "Arch", "Abutments", "Piers", "Pier caps", "Columns", "Footings", "Wingwalls", "Scour", "Channel", "Culvert barrel", "Culvert", "Approach slab", "Approach", "Paint", "Slab", "Barrier", "Utilities", "Signs", "Sidewalk", "Curbs", "Parapets", "Embankment", "Headwalls"], key=len, reverse=True)
SEVS = ("Minor", "Moderate", "Severe", "Critical"); URGS = ("Immediate", "ASAP", "Prioritize", "Schedule")

def rules_parse(path: Path, label: str) -> Report:
    import fitz
    doc = fitz.open(path)
    rep = Report(file=path.name, label=label, read_by="rules parser (offline, not Grok)")
    m = re.match(r"([A-Z]-\d\d-\d{3})_(\w{3})_(.+?)_(\w+)_(\d{4}-\d\d-\d\d)", path.name)
    if m:
        rep.bridge, rep.bin, rep.inspection_type, rep.inspection_date = m.group(1), m.group(2), m.group(4), m.group(5)
    comps = "DECK|SUPER|SUB|CHANNEL|CULVERT|APPROACH|OTHER"
    rx = re.compile(r"(?<![\d.])(\d{1,2}) (" + comps + r") ?/ ?(.+?) ([\d,\.]+ ?(?:SF|LF|EA|CY|LS|SY|%|FT)) (" + "|".join(SEVS) + r") (" + "|".join(URGS) + r")")
    for i, page in enumerate(doc, start=1):
        raw = page.get_text("text")             # reading order keeps wrapped descriptions together
        if "DEFICIENCY SUMMARY" not in raw:
            continue
        # drop the diagonal watermark: lines that are a single letter or "SYNTHETIC"/"NOT A REAL INSPECTION" fragments
        lines = [l for l in raw.splitlines() if not re.fullmatch(r"\s*([A-Z]|-|SYNTHETIC|- NOT|NOT|A REAL INSPECTION)?\s*", l)]
        t = " ".join(" ".join(lines).split())
        t = t.split("DEFICIENCY SUMMARY", 1)[-1].split("Severity: Minor", 1)[0]
        for mm in rx.finditer(t):
            body = " ".join(mm.group(3).split())
            el = next((e for e in ELEMENTS if body.lower().startswith(e.lower())), body.split(" ")[0])
            desc = body[len(el):].strip()
            rep.findings.append(Finding(component=mm.group(2), element=el, description=desc, quantity=mm.group(4),
                                        severity=mm.group(5), urgency=mm.group(6), page=i,
                                        quote=f"{el}: {desc}"))
    return rep

def find_reports(bridge: str) -> list[Path]:
    """All report PDFs for a BR. DEPT. NO. across the repo docs folders (newest first)."""
    b = bridge.strip().upper()
    docs = config.BRIDGES_DIR / "docs"
    hits = [p for p in docs.rglob("*.pdf") if b in p.name.upper() and "bid_tab" not in str(p).lower()]
    return sorted(hits, key=lambda p: re.findall(r"\d{4}-\d\d-\d\d|\d{4}", p.name)[-1:] or [""], reverse=True)
