"""The agent loop: read -> remember -> check -> rank -> plan. One result per bridge.

Score (0-100) is the sum of six visible factors:
  1 Severity      worst finding + more urgent findings + record gaps (checks A/B/C, silent drops)
  2 Deterioration rating drop over 10 years, lowest rating
  3 Storms/scour  over water: scour-critical or poor channel, floods in county, river gauge peak
  4 Traffic       daily traffic (log), detour length, trucks, rail below
  5 Crew/season   lead time: contract work must be ordered now; winter-blocked work must be booked for spring
  6 Cost/funding  no MassDOT project covers it
Tier: Immediate / Spring window / Next budget cycle.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache

import pandas as pd

from . import checks, data, external, extract, plan

SEV_PTS = {("Critical", "Immediate"): 40, ("Critical", "ASAP"): 35, ("Critical", "Prioritize"): 32,
           ("Severe", "Immediate"): 32, ("Severe", "ASAP"): 28, ("Severe", "Prioritize"): 18,
           ("Moderate",): 10, ("Minor",): 3}
WEIGHTS = {"Severity": 1.0, "Deterioration": 1.0, "Storms and scour": 1.0, "Traffic and detour": 1.0,
           "Crew and season": 1.0, "Cost and funding": 1.0}


def sev_pts(f: dict) -> int:
    return SEV_PTS.get((f["severity"], f["urgency"]), SEV_PTS.get((f["severity"],), 3))


def pick_reports(reports: list[dict]) -> dict[str, dict]:
    """Newest current report per bridge (scan preferred as the source document when it is the same inspection),
    and the newest prior report."""
    by: dict[str, dict] = {}
    for r in reports:
        sn = r.get("structure_number")
        if not sn:
            continue
        slot = by.setdefault(sn, {"current": None, "prior": None, "all": []})
        slot["all"].append(r)
        key = "prior" if r["cycle"] == "prior" else "current"
        old = slot[key]
        if old is None or r["date"] > old["date"] or (r["date"] == old["date"] and r.get("scanned")):
            slot[key] = r
    return by


def _hist_points(sn: str, current: dict | None) -> tuple[float, str, list]:
    h = data.history_for(sn)
    rows = []
    for _, r in h.iterrows():
        vals = [int(v) for v in (r["DECK_COND_058"], r["SUPERSTRUCTURE_COND_059"], r["SUBSTRUCTURE_COND_060"],
                                 r["CULVERT_COND_062"]) if str(v).isdigit()]
        if vals:
            rows.append((int(r["NBI_YEAR"]), min(vals)))
    if current:
        vals = [int(current["ratings"][k]) for k in ("deck", "super", "sub", "culvert")
                if str(current["ratings"].get(k, "")).isdigit()]
        if vals:
            rows.append((int(current["date"][:4]) + 0.5, min(vals)))
    if not rows:
        return 0, "no rating history", rows
    last_year = rows[-1][0]
    window = [v for y, v in rows if y >= last_year - 10]
    drop = max(window) - rows[-1][1] if window else 0
    low = rows[-1][1]
    pts = min(12, 4 * max(0, drop)) + (6 if low <= 4 else 0)
    note = f"lowest rating now {low}; dropped {drop} point{'s' if drop != 1 else ''} in 10 years"
    return pts, note, rows


def _storm_points(b: dict, current: dict | None, sn: str) -> tuple[float, str, dict]:
    over_water = str(b.get("SERVICE_UND_042B")) in ("5", "6", "7", "8", "9")
    info = {"over_water": over_water, "floods": 0, "gauge": None}
    if not over_water:
        return 0, "not over water", info
    pts, notes = 0, []
    scour, chan = str(b.get("SCOUR_CRITICAL_113", "")), str(b.get("CHANNEL_COND_061", ""))
    if (scour.isdigit() and int(scour) <= 5) or (chan.isdigit() and int(chan) <= 5):
        pts += 4
        notes.append(f"scour code {scour}, channel {chan}")
    since = data.TODAY - pd.DateOffset(years=5)
    fl = data.floods_for_county(b.get("COUNTY", ""))
    n = int((fl["BEGIN"] >= since).sum()) if len(fl) else 0
    info["floods"] = n
    if n:
        pts += min(4, math.ceil(n / 3))
        notes.append(f"{n} flood events in {b.get('COUNTY', '').title()} County since {since.year}")
    g = external.gauge_for(b["BDEPT"])
    if g:
        info["gauge"] = g
        if g.get("peak_ratio", 0) >= 10:
            pts += 2
            notes.append(f"river gauge peaked at {g['peak_ratio']:.0f}× normal ({g['peak_date']})")
    if current and any("scour" in f["element"].lower() or "undermin" in f["description"].lower()
                       or "erosion" in f["description"].lower() for f in current["findings"]):
        notes.append("report has a scour or erosion finding")
    return min(10, pts), "; ".join(notes) or "over water, no scour flags", info


def _traffic_points(b: dict) -> tuple[float, str]:
    adt = b.get("ADT_029_N") or 0
    pts = min(10, math.log10(max(adt, 1)) * 2.5)
    notes = [f"{int(adt):,} vehicles/day"]
    det = b.get("DETOUR_KILOS_019_N") or 0
    if det > 5:
        pts += 2
        notes.append(f"{det:.0f} km detour")
    tr = b.get("PERCENT_ADT_TRUCK_109_N") or 0
    if tr >= 10:
        pts += 1
        notes.append(f"{tr:.0f}% trucks")
    if str(b.get("SERVICE_UND_042B")) in ("2", "4"):
        pts += 2
        notes.append("rail line below")
    return min(15, pts), ", ".join(notes)


def triage_bridge(sn: str, slot: dict) -> dict:
    b = data.bridge(sn)
    cur, pri = slot["current"], slot["prior"]
    flags = checks.run(sn, cur, pri)
    findings = []
    for f in (cur["findings"] if cur else []):
        rt = plan.route(sn, f)
        cs = plan.cost(f)
        fl = [x["check"] for x in flags if x.get("finding") == f["n"] and not x.get("soft")]
        findings.append({**f, "points": sev_pts(f), "route": rt, "cost": cs, "flags": fl})
    comp_w = {"SUPER": 0, "SUB": 1, "CHANNEL": 1, "CULVERT": 1, "DECK": 2}
    findings.sort(key=lambda f: (-f["points"], -len(f["flags"]), comp_w.get(f["component"], 3)))

    # 1 Severity
    top = findings[0]["points"] if findings else 0
    extra = min(6, 2 * sum(1 for f in findings[1:] if f["severity"] in ("Severe", "Critical")))
    hard = {x["check"] for x in flags if not x.get("soft")}
    gap = min(15, 5 * len(hard))  # each distinct check that fires: silent drop, A, B, C, words vs rating, freshness
    rr = (cur or {}).get("rerating") or {}
    rr_high = rr.get("recommended") in (True, "true", "Y") and str(rr.get("priority", "")).upper() == "HIGH"
    if rr_high:
        top = max(top, 32)
    sev = top + extra + gap
    sev_note = (f"worst: {findings[0]['severity']} / {findings[0]['urgency']}" if findings else "no findings") + \
        (f"; record gaps: {', '.join(sorted(hard))}" if hard else "")

    # 2-4
    det, det_note, hist = _hist_points(sn, cur)
    storm, storm_note, storm_info = _storm_points(b, cur, sn)
    traf, traf_note = _traffic_points(b)

    # 5 Crew and season (lead time)
    urgent = [f for f in findings if f["severity"] in ("Severe", "Critical")]
    crew_pts, crew_note = 0, "routine work, in-house crew"
    if any(f["route"]["contract"] for f in urgent):
        crew_pts, crew_note = 5, "needs the on-call contractor: order now (earliest start " \
            + ", ".join(sorted({f"{f['route']['start']:%b %d}" for f in urgent if f['route']['contract']})) + ")"
    elif any(f["route"]["winter_blocked"] for f in urgent):
        crew_pts, crew_note = 2, "blocked by the winter rule: book a crew for Apr 1"

    # 6 Cost and funding
    proj = external.projects_for(b["BDEPT"])
    lo = sum(f["cost"]["low"] or 0 for f in urgent)
    hi = sum(f["cost"]["high"] or 0 for f in urgent)
    if proj["projects"]:
        cost_pts, cost_note = 0, f"MassDOT project {proj['projects'][0].get('Project')} exists"
    elif proj["projects"] is None:
        cost_pts, cost_note = 2 if urgent else 0, "project table not checked"
    else:
        cost_pts = (4 if hi > 50000 else 2) if urgent else 0
        cost_note = "no MassDOT project names this bridge" + (f"; urgent work ${lo:,.0f}–${hi:,.0f}" if hi else "")

    factors = [
        {"factor": "Severity", "points": sev, "max": 55, "why": sev_note},
        {"factor": "Deterioration", "points": det, "max": 18, "why": det_note},
        {"factor": "Storms and scour", "points": storm, "max": 10, "why": storm_note},
        {"factor": "Traffic and detour", "points": round(traf, 1), "max": 15, "why": traf_note},
        {"factor": "Crew and season", "points": crew_pts, "max": 5, "why": crew_note},
        {"factor": "Cost and funding", "points": cost_pts, "max": 4, "why": cost_note},
    ]
    score = min(100, round(sum(f["points"] * WEIGHTS[f["factor"]] for f in factors), 1))

    crit = any(f["severity"] == "Critical" or f["urgency"] == "Immediate" for f in findings if f["severity"] != "Minor")
    # A weight limit the inspector requires but the federal file does not show is a public-safety gap.
    posting_gap = any(x["title"].startswith("Report says posting required") for x in flags)
    if crit or rr_high or posting_gap:
        tier = "Immediate"
    elif urgent or any(f["urgency"] == "ASAP" for f in findings):
        tier = "Spring window"
    else:
        tier = "Next budget cycle"

    headline = findings[0] if findings else None
    return {
        "structure_number": sn, "bdept": b["BDEPT"], "bin": b["BIN"], "town": b["TOWN"].title(),
        "carries": b["FACILITY_CARRIED_007"].strip("'\" "), "crosses": b["FEATURES_DESC_006A"].strip("'\" "),
        "district": b["HIGHWAY_DISTRICT_002"], "county": b["COUNTY"].title(), "year_built": b["YEAR_BUILT_027"],
        "adt": int(b.get("ADT_029_N") or 0), "lat": b["LAT"], "lon": b["LON"],
        "file_ratings": {k: b[c] for k, c in checks.NBI_COL.items()},
        "posted": b.get("OPEN_CLOSED_POSTED_041"),
        "score": score, "tier": tier, "factors": factors, "flags": flags, "findings": findings,
        "headline": headline, "report": cur, "prior": pri, "history": hist, "storm": storm_info,
        "projects": proj, "reports": sorted((r for r in slot["all"]), key=lambda r: r["date"]),
        "urgent_cost": (lo, hi),
    }


TIER_ORDER = {"Immediate": 0, "Spring window": 1, "Next budget cycle": 2}


@lru_cache(maxsize=1)
def run_all() -> list[dict]:
    reports = extract.build_corpus()
    out = [triage_bridge(sn, slot) for sn, slot in pick_reports(reports).items() if slot["current"]]
    out.sort(key=lambda r: (TIER_ORDER[r["tier"]], -r["score"]))
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out


def summary(results: list[dict]) -> dict:
    return {
        "bridges_with_reports": len(results),
        "reports_read": sum(len(r["reports"]) for r in results),
        "findings": sum(len(r["findings"]) for r in results),
        "immediate": sum(r["tier"] == "Immediate" for r in results),
        "spring": sum(r["tier"] == "Spring window" for r in results),
        "unaddressed_urgent": sum(any(x["check"] == "Silent drop" and not x.get("soft") for x in r["flags"]) for r in results),
        "flags_by_check": dict(__import__("collections").Counter(x["check"] for r in results for x in r["flags"] if not x.get("soft"))),
        "urgent_bridges": sum(any(f["severity"] in ("Severe", "Critical") or f["urgency"] in ("Immediate", "ASAP")
                                  for f in r["findings"] if f["severity"] != "Minor") for r in results),
    }


if __name__ == "__main__":
    res = run_all()
    print(json.dumps(summary(res), indent=1))
    for r in res[:15]:
        h = r["headline"]
        print(f"{r['rank']:>2} {r['tier']:<17} {r['score']:>5} {r['bdept']} {r['town']:<12} "
              f"{','.join(sorted({x['check'] for x in r['flags'] if not x.get('soft')})):<22} "
              f"{h['severity'] + ' ' + h['element'] if h else ''}")
