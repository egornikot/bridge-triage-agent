"""Check what the inspector wrote against the record: work orders, the bridge file, prior reports.

Check A  Unaddressed: an urgent finding with no work order since the report that could fix it.
Check B  Words vs number: the inspector calls a component Critical/Severe (or asks for a rerating)
         while its rating still reads Fair or better.
Check C  File mismatch: ratings in the newest report differ from the bridge file (NBI).
Silent drop  A Severe/Critical finding in the prior report is gone from the current report,
         and no work order in between explains the repair.
Freshness  The next inspection is overdue, or the file is older than the newest report.
"""
from __future__ import annotations

import re

import pandas as pd

from . import data

# Which work-order types could actually fix a finding on this element.
FIXES = {
    "Railing": ["guardrail"],
    "Joints": ["Reseal deck joint"],
    "Deck": ["Patch potholes", "Seal deck cracks", "Emergency shoring"],
    "Wearing surface": ["Patch potholes", "Seal deck cracks"],
    "Signs": ["signs"],
    "Bearings": ["Emergency shoring"],          # cleaning does not fix frozen/tipped bearings
    "Beams/girders": ["Emergency shoring"],     # painting does not restore section loss
    "Diaphragms": ["Emergency shoring"],
    "Load rating": ["signs"],
    "Piers": ["Emergency shoring"],
    "Abutments": ["Emergency shoring"],
    "Wingwalls": ["Emergency shoring"],
    "Scour": [],                                # no in-house work type addresses scour
    "Channel": ["Remove debris at piers"],
    "Culvert barrel": ["Emergency shoring"],
}
PAINT_FIX = ["Spot-paint"]
URGENT = {"Critical", "Severe"}
NAME = {"deck": "Deck", "super": "Superstructure", "sub": "Substructure", "channel": "Channel", "culvert": "Culvert"}
NBI_COL = {"deck": "DECK_COND_058", "super": "SUPERSTRUCTURE_COND_059", "sub": "SUBSTRUCTURE_COND_060",
           "channel": "CHANNEL_COND_061", "culvert": "CULVERT_COND_062"}
COMP_KEY = {"DECK": "deck", "SUPER": "super", "SUB": "sub", "CHANNEL": "channel", "CULVERT": "culvert"}


def fixes_for(finding: dict) -> list[str]:
    el = finding.get("element", "")
    if "paint" in finding.get("description", "").lower() or "corrosion" in finding.get("description", "").lower():
        if "section loss" not in finding.get("description", "").lower():
            return PAINT_FIX + FIXES.get(el, [])
    if "scour" in el.lower() or "undermin" in finding.get("description", "").lower():
        return []
    if "posting" in finding.get("description", "").lower():
        return ["signs"]
    return FIXES.get(el, ["Emergency shoring"])


def matching_orders(sn: str, finding: dict, since: pd.Timestamp) -> pd.DataFrame:
    wo = data.work_orders_for(sn)
    wo = wo[wo["DATE_OPENED"] >= since]
    keys = fixes_for(finding)
    if not keys:
        return wo.iloc[0:0]
    m = wo["WORK_TYPE"].apply(lambda t: any(k.lower() in t.lower() for k in keys))
    return wo[m]


def _key(f: dict) -> str:
    return f"{f['component']}|{f['element']}|{re.sub(r'[^a-z]', '', f['description'].lower())[:40]}"


def _nbi_date(v: str) -> pd.Timestamp | None:
    # NBI item 90 is MMYY
    try:
        v = v.zfill(4)
        return pd.Timestamp(year=2000 + int(v[2:]), month=int(v[:2]), day=1)
    except Exception:
        return None


def run(sn: str, current: dict | None, prior: dict | None) -> list[dict]:
    """Return the list of flags for one bridge."""
    flags: list[dict] = []
    b = data.bridge(sn)
    if not b or not current:
        return flags
    rdate = pd.Timestamp(current["date"])

    # A: unaddressed urgent findings
    for f in current["findings"]:
        if f["severity"] in URGENT or f["urgency"] in ("Immediate", "ASAP"):
            if f["severity"] == "Minor":
                continue
            m = matching_orders(sn, f, rdate)
            all_since = data.work_orders_for(sn)
            all_since = all_since[all_since["DATE_OPENED"] >= rdate]
            if m.empty:
                flags.append({
                    "check": "A", "title": "Urgent finding with no work order that could fix it",
                    "detail": f"#{f['n']} {f['element']}: {f['severity']} / {f['urgency']} since {rdate:%b %Y}. "
                              f"{len(all_since)} work orders on this bridge since then, none of them "
                              f"{' or '.join(fixes_for(f)) or 'structural or scour repair'}.",
                    "finding": f["n"],
                })
            else:
                open_m = m[m["STATUS"] != "Closed"]
                if len(open_m):
                    st = ", ".join(sorted(set(open_m["STATUS"])))
                    flags.append({
                        "check": "A", "title": "Fix is planned but not done",
                        "detail": f"#{f['n']} {f['element']}: {len(open_m)} matching work order(s), status {st}.",
                        "finding": f["n"], "soft": True,
                    })

    # B: words vs number
    for f in current["findings"]:
        k = COMP_KEY.get(f["component"])
        r = current["ratings"].get(k, "")
        if f["severity"] in URGENT and r.isdigit() and int(r) >= 5:
            flags.append({
                "check": "B", "title": "The words say worse than the rating",
                "detail": f"#{f['n']} is {f['severity']} ({f['description'][:90]}), but {NAME[k]} is rated {r} "
                          f"({'Fair' if r == '5' else 'Satisfactory' if r == '6' else 'Good'}).",
                "finding": f["n"],
            })
    rr = current.get("rerating")
    if rr and rr.get("recommended") in (True, "true", "Y", "y", "yes"):
        flags.append({
            "check": "B", "title": f"Inspector recommends rerating ({rr.get('priority') or 'priority not given'})",
            "detail": f"“{rr.get('reason')}” (p. {rr.get('page')})", "finding": None,
        })

    # C: report vs bridge file
    diffs = []
    for k, col in NBI_COL.items():
        rep, fil = current["ratings"].get(k, ""), str(b.get(col, ""))
        if rep.isdigit() and fil.isdigit() and rep != fil:
            diffs.append(f"{NAME[k]}: report {rep}, file {fil}")
    if diffs:
        flags.append({"check": "C", "title": "Bridge file does not match the newest report",
                      "detail": "; ".join(diffs) + ".", "finding": None})

    # Silent drop
    if prior:
        cur_keys = {_key(f) for f in current["findings"]}
        cur_els = {(f["component"], f["element"]) for f in current["findings"]}
        pdate = pd.Timestamp(prior["date"])
        for f in prior["findings"]:
            if f["severity"] not in URGENT or _key(f) in cur_keys:
                continue
            fixed = matching_orders(sn, f, pdate)
            fixed = fixed[(fixed["STATUS"] == "Closed") & (fixed["DATE_CLOSED"] <= rdate)]
            if fixed.empty:
                still = (f["component"], f["element"]) in cur_els
                flags.append({
                    "check": "Silent drop",
                    "title": "Finding disappeared without a repair",
                    "detail": f"{pdate:%b %Y} report: {f['element']} “{f['description'][:100]}” "
                              f"({f['severity']}). Not in the {rdate:%b %Y} report; no matching work order closed in between"
                              + ("." if not still else "; the element is still listed with a different description."),
                    "finding": None, "prior_finding": f,
                })

    # Freshness
    freq = int(b.get("INSPECT_FREQ_MONTHS_091") or 24)
    due = rdate + pd.DateOffset(months=freq)
    if due < data.TODAY:
        flags.append({"check": "Freshness", "title": "Next inspection is overdue",
                      "detail": f"Last report {rdate:%b %Y}, every {freq} months: due {due:%b %Y}.", "finding": None,
                      "soft": True})
    fdate = _nbi_date(str(b.get("DATE_OF_INSPECT_090", "")))
    if fdate is not None and fdate < rdate.replace(day=1) - pd.DateOffset(months=2):
        flags.append({"check": "Freshness", "title": "Bridge file is older than the newest report",
                      "detail": f"File inspection date {fdate:%b %Y}; newest report {rdate:%b %Y}.", "finding": None,
                      "soft": True})
    return flags
