"""Deterministic reader for the real MassDOT town reports (Ashfield format): ratings and rerating request."""
import re
from pathlib import Path
from .reader import Report, Finding

def parse_public(path: Path) -> Report:
    import pymupdf
    doc = pymupdf.open(path)
    rep = Report(file=path.name, label="PUBLIC", read_by="rules parser (offline, not Grok)")
    for pno, page in enumerate(doc, start=1):
        t = page.get_text("text", sort=True)
        lines = t.splitlines()
        if rep.bridge is None:
            m = re.search(r"\b([A-Z]-\d\d-\d{3})\b", t)
            if m: rep.bridge = m.group(1)
            m = re.search(r"\b([A-Z]\d{5}-\w{3}-(?:MUN|DOT)-NBI)\b", t)
            if m: rep.structure_number = m.group(1).replace("-", "")
            m = re.search(r"\b(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\w* (\d{1,2}), (\d{4})", t)
            if m: rep.inspection_date = f"{m.group(3)}-{['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'].index(m.group(1)[:3])+1:02d}-{int(m.group(2)):02d}"
        for i, ln in enumerate(lines):
            if not rep.ratings and re.search(r"ITEM 58.*ITEM 59.*ITEM 60", ln):
                for nxt in lines[i + 1:i + 4]:
                    nums = re.findall(r"\b(\d)\b", nxt)
                    if len(nums) >= 3:
                        rep.ratings = {"58": int(nums[0]), "59": int(nums[1]), "60": int(nums[2])}
                        rep.findings += [] ; break
            if "Recommend for Rating or Rerating" in ln:
                m = re.search(r"Rerating \(Y/N\):\s*([YN])", ln)
                if m:
                    rep.rerating_requested = m.group(1) == "Y"
                    prio = re.search(r"(HIGH|MEDIUM|LOW) \(\s*X\s*\)", ln)
                    reason = ""
                    for nxt in lines[i + 1:i + 4]:
                        mm = re.search(r"\d\d/\d\d/\d{4}\s{3,}(.+)$", nxt)
                        if mm: reason = mm.group(1).strip(); break
                    if rep.rerating_requested:
                        sev = "Severe" if prio and prio.group(1) == "HIGH" else "Moderate"
                        rep.findings.append(Finding(component="SUPER", element="Load rating", severity=sev,
                            urgency="ASAP" if sev == "Severe" else "Prioritize", page=pno,
                            description=f"Inspector requests re-rating, priority {prio.group(1) if prio else '?'}: {reason}",
                            quote=f"Recommend for Rating or Rerating (Y/N): Y  {prio.group(0) if prio else ''}  {reason}".strip()))
        if rep.ratings and rep.rerating_requested is not None:
            break
    return rep
