"""Read inspection reports into structured findings, each with its page and verbatim quote.

* Digital simulated reports have a fixed layout: a deterministic parser reads them (fast, free, exact).
* Scanned reports and real town reports are images or messy forms: Grok reads them
  (vision for scans, text for forms) into the same schema.
* Results are cached in data/cache/reports.json so the app never waits on the network.
"""
from __future__ import annotations

import base64
import json
import os
import re
from datetime import datetime
from pathlib import Path

import pymupdf

from . import data

SEVERITIES = ["Minor", "Moderate", "Severe", "Critical"]
URGENCIES = ["Schedule", "Prioritize", "ASAP", "Immediate"]
QTY_RE = re.compile(r"^([\d,]+(?:\.\d+)?)\s+(LF|SF|EA|SY|CY|FT|%)$")
DATE_RE = re.compile(r"^[A-Z]{3} \d{2}, \d{4}$")
RATING_ITEMS = {"58": "deck", "59": "super", "60": "sub", "61": "channel", "62": "culvert"}


def _parse_file_name(path: Path) -> dict:
    # e.g. B-16-061_4RM_Boston_routine_2024-03-20.pdf (scans end with _SCANNED)
    stem = path.stem.replace("_SCANNED", "")
    parts = stem.split("_")
    return {"bdept": parts[0], "bin": parts[1], "date": parts[-1], "type": parts[-2]}


def parse_simulated(path: Path, cycle: str = "current") -> dict:
    """Deterministic parser for the digital simulated MassDOT field reports."""
    meta = _parse_file_name(path)
    doc = pymupdf.open(path)
    pages = [p.get_text("text") for p in doc]
    lines1 = [l.strip() for l in pages[0].splitlines()]

    rep = {
        "file": path.name, "path": str(path), "cycle": cycle, "provenance": "SIMULATED",
        "extracted_by": "parser", "bdept": meta["bdept"], "bin": meta["bin"],
        "date": meta["date"], "type": meta["type"], "ratings": {}, "findings": [],
        "recommendations": [], "rerating": None,
    }
    for l in lines1:
        if l.endswith("INSPECTION") and l.isupper():
            rep["type_label"] = l.title()
            break

    # Condition ratings: item number line, component line, rating line.
    try:
        i = lines1.index("CONDITION RATINGS (NBI 0-9)")
        j = lines1.index("DEFICIENCY SUMMARY")
        block = lines1[i:j]
        for k, l in enumerate(block):
            if l in RATING_ITEMS and k + 2 < len(block):
                rep["ratings"][RATING_ITEMS[l]] = block[k + 2]
    except ValueError:
        pass

    # Deficiency rows: "#", component, description lines..., qty, severity, urgency.
    try:
        j = lines1.index("URGENCY") + 1
    except ValueError:
        j = len(lines1)
    rows = lines1[j:]
    k = 0
    while k < len(rows):
        if rows[k].isdigit() and k + 1 < len(rows) and "/" in rows[k + 1]:
            n, comp = int(rows[k]), rows[k + 1]
            desc, m = [], k + 2
            while m < len(rows) and not QTY_RE.match(rows[m]):
                desc.append(rows[m])
                m += 1
            if m + 2 < len(rows) + 1 and m + 2 <= len(rows) - 1 + 1:
                qm = QTY_RE.match(rows[m]) if m < len(rows) else None
                sev = rows[m + 1] if m + 1 < len(rows) else ""
                urg = rows[m + 2] if m + 2 < len(rows) else ""
                if qm and sev in SEVERITIES and urg in URGENCIES:
                    part, _, element = comp.partition("/")
                    description = " ".join(desc)
                    rep["findings"].append({
                        "n": n, "component": part.strip(), "element": element.strip(),
                        "description": description, "qty": float(qm.group(1).replace(",", "")),
                        "unit": qm.group(2), "severity": sev, "urgency": urg, "page": 1,
                        "quote": description,
                    })
                    k = m + 3
                    continue
        k += 1

    # Recommendations (page 2 usually).
    for pno, text in enumerate(pages, start=1):
        if "RECOMMENDATIONS" in text:
            tail = text.split("RECOMMENDATIONS", 1)[1]
            for item in re.split(r"\n•\s*", "\n" + tail):
                item = " ".join(item.split())
                if item:
                    rep["recommendations"].append({"text": item, "page": pno})
    return rep


# ---------------------------------------------------------------- Grok extraction

GROK_SCHEMA_HINT = {
    "inspection_date": "YYYY-MM-DD",
    "ratings": {"deck": "0-9 or N", "super": "0-9 or N", "sub": "0-9 or N", "channel": "0-9 or N", "culvert": "0-9 or N"},
    "findings": [{
        "component": "DECK | SUPER | SUB | CHANNEL | CULVERT | OTHER",
        "element": "e.g. Beams/girders",
        "description": "short description",
        "qty": "number or null", "unit": "LF | SF | EA | null",
        "severity": "Minor | Moderate | Severe | Critical",
        "urgency": "Schedule | Prioritize | ASAP | Immediate",
        "page": "page number where it appears",
        "quote": "verbatim text from the report, max 200 characters",
    }],
    "rerating": {"recommended": "true/false", "priority": "HIGH | MEDIUM | LOW | null", "reason": "verbatim", "page": "number"},
}

SYSTEM_PROMPT = (
    "You extract bridge inspection findings for a state DOT engineer. Return ONLY JSON matching the schema. "
    "Copy quotes verbatim from the document; never invent a finding, rating or number. If a field is not in the "
    "document, use null. Severity and urgency: use the report's own words when present; otherwise infer "
    "conservatively from the condition description and say so in the description."
)


def _client():
    from openai import OpenAI
    key = os.environ.get("XAI_API_KEY")
    if not key:
        raise RuntimeError("XAI_API_KEY is not set")
    return OpenAI(api_key=key, base_url="https://api.x.ai/v1", timeout=180)


def grok_models() -> list[str]:
    return [m.id for m in _client().models.list()]


def _pick_model(kind: str) -> str:
    env = os.environ.get("GROK_VISION_MODEL" if kind == "vision" else "GROK_TEXT_MODEL")
    if env:
        return env
    models = grok_models()
    pref = [m for m in models if m.startswith("grok") and ("vision" in m) == (kind == "vision")]
    pref = pref or [m for m in models if m.startswith("grok")]
    return sorted(pref)[-1]


def _call_grok(content: list, kind: str) -> tuple[dict, str]:
    client = _client()
    model = _pick_model(kind)
    resp = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT + " Schema: " + json.dumps(GROK_SCHEMA_HINT)},
            {"role": "user", "content": content},
        ],
    )
    return json.loads(resp.choices[0].message.content), model


def grok_extract(path: Path, provenance: str, cycle: str = "current", max_pages: int = 8) -> dict:
    """Extract one report with Grok: page images for scans, page text for digital forms."""
    doc = pymupdf.open(path)
    text_len = sum(len(p.get_text("text").strip()) for p in doc)
    scanned = text_len < 200 * doc.page_count
    content: list = [{"type": "text", "text": f"Bridge inspection report '{path.name}'. Extract all deficiencies."}]
    if scanned:
        for pno, page in enumerate(doc, start=1):
            if pno > max_pages:
                break
            png = page.get_pixmap(dpi=150).tobytes("png")
            content.append({"type": "text", "text": f"Page {pno}:"})
            content.append({"type": "image_url", "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(png).decode(), "detail": "high"}})
    else:
        for pno, page in enumerate(doc, start=1):
            if pno > max_pages:
                break
            content.append({"type": "text", "text": f"--- Page {pno} ---\n{page.get_text('text')}"})
    out, model = _call_grok(content, "vision" if scanned else "text")

    meta = {}
    try:
        meta = _parse_file_name(path)
    except Exception:
        pass
    findings = []
    for n, f in enumerate(out.get("findings") or [], start=1):
        f = {**f, "n": n}
        if f.get("severity") not in SEVERITIES:
            f["severity"] = "Moderate"
        if f.get("urgency") not in URGENCIES:
            f["urgency"] = "Prioritize"
        findings.append(f)
    return {
        "file": path.name, "path": str(path), "cycle": cycle, "provenance": provenance,
        "extracted_by": f"grok ({model}, {'vision' if scanned else 'text'})",
        "bdept": meta.get("bdept"), "bin": meta.get("bin"),
        "date": out.get("inspection_date") or meta.get("date"), "type": meta.get("type", "routine"),
        "ratings": {k: str(v) for k, v in (out.get("ratings") or {}).items() if v is not None},
        "findings": findings, "recommendations": [], "rerating": out.get("rerating"),
        "extracted_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
    }


# ---------------------------------------------------------------- build the corpus

def build_corpus(use_grok: bool | None = None, refresh: bool = False) -> list[dict]:
    """Read every report once and cache the result.

    Digital simulated reports: parser. Scans and real town reports: Grok when a key is set, otherwise the
    hand-verified seed in data/seeds/ (clearly labelled) or the digital twin for scans.
    """
    cache = data.CACHE / "reports.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text())
    use_grok = bool(os.environ.get("XAI_API_KEY")) if use_grok is None else use_grok
    dirs = data.report_dirs()
    reports: list[dict] = []
    for cycle in ("current", "prior"):
        for p in sorted(dirs[cycle].glob("*.pdf")):
            reports.append(parse_simulated(p, cycle))

    digital = {r["file"]: r for r in reports if r["cycle"] == "current"}
    for p in sorted(dirs["scanned"].glob("*.pdf")):
        rep = None
        if use_grok:
            try:
                rep = grok_extract(p, "SIMULATED")
            except Exception as e:  # keep going; fall back below
                print(f"Grok failed on {p.name}: {e}")
        if rep is None:
            twin = digital.get(p.name.replace("_SCANNED", ""))
            if twin:
                rep = {**twin, "file": p.name, "path": str(p),
                       "extracted_by": "digital twin (run with XAI_API_KEY for Grok vision)"}
        if rep:
            rep["scanned"] = True
            reports.append(rep)

    seeds = data.SEEDS / "public_reports.json"
    seed_map = {s["file"]: s for s in json.loads(seeds.read_text())} if seeds.exists() else {}
    for p in sorted(dirs["public"].glob("*.pdf")):
        rep = None
        if use_grok:
            try:
                rep = grok_extract(p, "PUBLIC")
            except Exception as e:
                print(f"Grok failed on {p.name}: {e}")
        if rep is None and p.name in seed_map:
            rep = {**seed_map[p.name], "path": str(p)}
        if rep:
            rep["structure_number"] = rep.get("structure_number") or data.find_structure(rep["bdept"], rep.get("bin"))
            reports.append(rep)

    for r in reports:
        r.setdefault("structure_number", data.find_structure(r["bdept"], r.get("bin")))
        r["id"] = f"{r['cycle']}:{r['file']}"
    data.CACHE.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(reports, indent=1))
    return reports


if __name__ == "__main__":
    import sys
    reps = build_corpus(refresh="--refresh" in sys.argv)
    n = sum(len(r["findings"]) for r in reps)
    print(f"{len(reps)} reports, {n} findings")
