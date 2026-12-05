"""Check what the inspector wrote against the record: work orders, ratings, storms, the bridge file.

Silent drop   An ASAP/Immediate or Severe/Critical finding with no work order since the report that could fix it.
Check A       A rating dropped in the last 10 years and no repair work order on that component since the drop.
Check B       Phantom closure: a repair work order on a component was closed, and the next rating still fell.
Check C       Flood with no scour follow-up: county flood since the last two years, bridge over water with a
              scour-critical code, poor channel or a scour finding, and no debris/scour/shoring work order after it.
Words vs rating  The inspector calls a component Critical/Severe while it is still rated 5 (Fair) or better.
Data freshness   Newest report contradicts the federal file, the file lags the report, an inspector asks for a
              rerating, or the next inspection is overdue.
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
# Work-order types that count as a repair on each NBI component (sweeping, drains, graffiti do not).
REPAIR_BY_COMP = {
    "deck": ["Patch potholes", "Seal deck cracks", "Reseal deck joint", "Emergency shoring"],
    "super": ["Spot-paint", "bearings", "Emergency shoring"],
    "sub": ["Emergency shoring"],
    "channel": ["Remove debris at piers", "Emergency shoring"],
    "culvert": ["Emergency shoring"],
}
SCOUR_FOLLOWUP = ["Remove debris at piers", "Emergency shoring"]
HIST_COL = {"deck": "DECK_COND_058", "super": "SUPERSTRUCTURE_COND_059", "sub": "SUBSTRUCTURE_COND_060",
            "channel": "CHANNEL_COND_061", "culvert": "CULVERT_COND_062"}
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


def _repairs(wo: pd.DataFrame, comp: str) -> pd.DataFrame:
    keys = REPAIR_BY_COMP[comp]
    return wo[wo["WORK_TYPE"].apply(lambda t: any(k.lower() in t.lower() for k in keys))]


def _insp_time(mmyy, nbi_year) -> float:
    """Fractional year of the inspection behind an NBI record (item 90, MMYY), start of that month.
    Falls back to the NBI year when item 90 is missing. NBI_YEAR is the file year, not the inspection date."""
    v = str(mmyy or "").strip().zfill(4)
    if not (v.isdigit() and 1 <= int(v[:2]) <= 12):
        return float(nbi_year)
    year = 2000 + int(v[2:])
    if year > int(nbi_year):  # 1990s inspections (e.g. "998" in NBI 1999)
        year -= 100
    return year + (int(v[:2]) - 1) / 12


def _series(sn: str, comp: str, current: dict | None) -> list[tuple[float, int]]:
    """(inspection time, rating) for one component: NBI history (one point per inspection) plus the newest report."""
    h = data.history_for(sn)
    by_t: dict[float, int] = {}
    for y, d, v in zip(h["NBI_YEAR"], h["DATE_OF_INSPECT_090"], h[HIST_COL[comp]]):
        if str(v).isdigit():
            by_t[_insp_time(d, y)] = int(v)
    pts = sorted(by_t.items())
    r = (current or {}).get("ratings", {}).get(comp, "")
    if str(r).isdigit():
        rd = pd.Timestamp(current["date"])
        y = rd.year + (rd.dayofyear - 1) / 366
        if not pts or y > pts[-1][0]:
            pts.append((y, int(r)))
    return pts


def run(sn: str, current: dict | None, prior: dict | None) -> list[dict]:
    """Return the list of flags for one bridge."""
    flags: list[dict] = []
    b = data.bridge(sn)
    if not b or not current:
        return flags
    rdate = pd.Timestamp(current["date"])
    wo_all = data.work_orders_for(sn)

    # Silent drop: urgent finding, no work order that could fix it
    for f in current["findings"]:
        if f["severity"] == "Minor" or not (f["severity"] in URGENT or f["urgency"] in ("Immediate", "ASAP")):
            continue
        m = matching_orders(sn, f, rdate)
        since = wo_all[wo_all["DATE_OPENED"] >= rdate]
        if m.empty:
            flags.append({
                "check": "Silent drop", "title": "Urgent finding with no work order that could fix it",
                "detail": f"#{f['n']} {f['element']}: {f['severity']} / {f['urgency']} since {rdate:%b %Y}. "
                          f"{len(since)} work orders on this bridge since then, none of them "
                          f"{' or '.join(fixes_for(f)) or 'a structural or scour repair'}.",
                "finding": f["n"],
            })
        else:
            open_m = m[m["STATUS"] != "Closed"]
            if len(open_m):
                flags.append({
                    "check": "Silent drop", "title": "Fix is planned but not done",
                    "detail": f"#{f['n']} {f['element']}: {len(open_m)} matching work order(s), status "
                              f"{', '.join(sorted(set(open_m['STATUS'])))}.", "finding": f["n"], "soft": True,
                })

    for comp in ("deck", "super", "sub", "channel", "culvert"):
        pts = _series(sn, comp, current)
        if len(pts) < 2:
            continue
        # A: rating drop in the last 10 years, no repair on that component since
        last_y, last_v = pts[-1]
        window = [(y, v) for y, v in pts if y >= last_y - 10]
        peak = max(v for _, v in window)
        if last_v < peak:
            drop_y = next(y for (y, v), (_, pv) in zip(pts[1:], pts[:-1]) if y >= last_y - 10 and v < pv) \
                if any(v < pv for (y, v), (_, pv) in zip(pts[1:], pts[:-1]) if y >= last_y - 10) else last_y
            fixes = _repairs(wo_all[wo_all["DATE_OPENED"] >= pd.Timestamp(year=int(drop_y) - 1, month=1, day=1)], comp)
            wo_start = data.work_orders()["DATE_OPENED"].min()
            if fixes.empty and drop_y < wo_start.year + (wo_start.month - 1) / 12:
                flags.append({"check": "A", "title": f"{NAME[comp]} rating dropped before work-order records start",
                              "detail": f"{NAME[comp]} {peak} \u2192 {last_v} (inspected {int(drop_y)}). Work orders in "
                                        f"the data start {wo_start:%b %Y}, so repairs before then are unknown.",
                              "finding": None, "soft": True})
            elif fixes.empty:
                flags.append({"check": "A", "title": f"{NAME[comp]} rating dropped, no repair on it",
                              "detail": f"{NAME[comp]} {peak} \u2192 {last_v} (inspected {int(drop_y)}). No "
                                        f"{', '.join(REPAIR_BY_COMP[comp]).lower()} work order on this bridge since.",
                              "finding": None})
        # B: phantom closure: repair closed, next rating still fell
        rep = _repairs(wo_all[(wo_all["STATUS"] == "Closed") & wo_all["DATE_CLOSED"].notna()], comp)
        for _, w in rep.sort_values("DATE_CLOSED", ascending=False).iterrows():
            cy = w["DATE_CLOSED"].year + w["DATE_CLOSED"].dayofyear / 366
            before = [v for y, v in pts if y <= cy]
            after = [(y, v) for y, v in pts if y > cy]
            if before and after and after[0][1] < before[-1]:
                flags.append({"check": "B", "title": f"Phantom closure on the {NAME[comp].lower()}",
                              "detail": f"{w['WORK_ORDER_ID']} \u201c{w['WORK_TYPE']}\u201d closed {w['DATE_CLOSED']:%b %Y}; "
                                        f"{NAME[comp].lower()} rating then fell {before[-1]} \u2192 {after[0][1]} "
                                        f"(inspection {int(after[0][0])}).", "finding": None})
                break

    # C: flood with no scour follow-up
    if str(b.get("SERVICE_UND_042B")) in ("5", "6", "7", "8", "9"):
        scour, chan = str(b.get("SCOUR_CRITICAL_113", "")), str(b.get("CHANNEL_COND_061", ""))
        scour_find = any("scour" in f["element"].lower() or "undermin" in f["description"].lower()
                         or "erosion" in f["description"].lower() for f in current["findings"])
        risky = (scour.isdigit() and int(scour) <= 5) or (chan.isdigit() and int(chan) <= 5) or scour_find
        fl = data.floods_for_county(b.get("COUNTY", ""))
        fl = fl[fl["BEGIN"] >= rdate - pd.DateOffset(years=2)] if len(fl) else fl
        if risky and len(fl):
            last_flood = fl["BEGIN"].max()
            follow = wo_all[(wo_all["DATE_OPENED"] >= last_flood) &
                            wo_all["WORK_TYPE"].apply(lambda t: any(k.lower() in t.lower() for k in SCOUR_FOLLOWUP))]
            if follow.empty:
                why = ", ".join(x for x in [f"scour code {scour}" if scour.isdigit() and int(scour) <= 5 else "",
                                            f"channel {chan}" if chan.isdigit() and int(chan) <= 5 else "",
                                            "scour finding in the report" if scour_find else ""] if x)
                flags.append({"check": "C", "title": "Flood with no scour follow-up",
                              "detail": f"{len(fl)} flood events in {b.get('COUNTY', '').title()} County since "
                                        f"{(rdate - pd.DateOffset(years=2)):%b %Y}, latest {last_flood:%b %d, %Y} (NOAA). "
                                        f"Bridge over water with {why}. No debris removal or shoring work order since.",
                              "finding": None})

    # Words vs rating
    for f in current["findings"]:
        k = COMP_KEY.get(f["component"])
        r = current["ratings"].get(k, "")
        if f["severity"] in URGENT and r.isdigit() and int(r) >= 5:
            flags.append({
                "check": "Words vs rating", "title": "The words say worse than the rating",
                "detail": f"#{f['n']} is {f['severity']} ({f['description'][:90]}), but {NAME[k]} is rated {r} "
                          f"({'Fair' if r == '5' else 'Satisfactory' if r == '6' else 'Good'}).",
                "finding": f["n"],
            })

    # Data freshness
    rr = current.get("rerating")
    if rr and rr.get("recommended") in (True, "true", "Y", "y", "yes"):
        flags.append({"check": "Data freshness",
                      "title": f"Inspector asks for a rerating ({rr.get('priority') or 'priority not given'})",
                      "detail": f"\u201c{rr.get('reason')}\u201d (p. {rr.get('page')})", "finding": None})
    diffs = []
    for k, col in NBI_COL.items():
        rep, fil = current["ratings"].get(k, ""), str(b.get(col, ""))
        if rep.isdigit() and fil.isdigit() and rep != fil:
            diffs.append(f"{NAME[k]}: report {rep}, file {fil}")
    posting = [f for f in current["findings"] if re.search(r"posting (is )?(required|recommended)", f["description"], re.I)]
    if posting and str(b.get("OPEN_CLOSED_POSTED_041", "")).upper() == "A":
        f = posting[0]
        flags.append({"check": "Data freshness", "title": "Report says posting required; file says open, no restriction",
                      "detail": f"#{f['n']} (p. {f.get('page', '?')}): \u201c{f['description'][:110]}\u201d. Federal file item 41 = A "
                                f"(open, no restriction).", "finding": f["n"]})
    if diffs:
        flags.append({"check": "Data freshness", "title": "Federal file does not match the newest report",
                      "detail": "; ".join(diffs) + ".", "finding": None})
    fdate = _nbi_date(str(b.get("DATE_OF_INSPECT_090", "")))
    if fdate is not None and fdate < rdate.replace(day=1) - pd.DateOffset(months=2):
        flags.append({"check": "Data freshness", "title": "Federal file is older than the newest report",
                      "detail": f"File inspection date {fdate:%b %Y}; newest report {rdate:%b %Y}.", "finding": None,
                      "soft": True})
    freq = int(b.get("INSPECT_FREQ_MONTHS_091") or 24)
    due = rdate + pd.DateOffset(months=freq)
    if due < data.TODAY:
        flags.append({"check": "Data freshness", "title": "Next inspection is overdue",
                      "detail": f"Last report {rdate:%b %Y}, every {freq} months: due {due:%b %Y}.", "finding": None,
                      "soft": True})
    return flags
