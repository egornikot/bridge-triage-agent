"""Drawbridge engine: findings -> checks -> six-factor score -> tiers -> draft work orders.

Grok reads (reader.py). Plain Python makes the safety calls here, so every flag is reproducible
and cites its source rows. Simulated inputs stay labelled SIMULATED all the way to the UI.
"""
import json, math, re, sqlite3, time
from datetime import date, datetime, timedelta
from pathlib import Path
from . import config, data, reader
from .public_reports import parse_public

TODAY = date(2026, 12, 5)
SEV = {"Critical": 1.0, "Severe": 0.75, "Moderate": 0.4, "Minor": 0.1, "Unknown": 0.2}
URGENT = {"Immediate", "ASAP"}
FOLLOWUP = re.compile(r"shoring|emergency|posting|sign|structural|steel|scour|bearing", re.I)
COUNTY = {"003": "BERKSHIRE", "011": "FRANKLIN", "015": "HAMPSHIRE", "013": "HAMPDEN", "025": "SUFFOLK",
          "017": "MIDDLESEX", "021": "NORFOLK", "027": "WORCESTER", "023": "PLYMOUTH", "009": "ESSEX"}
WEIGHTS = {"severity": 0.30, "deterioration": 0.15, "storms_scour": 0.15, "traffic_detour": 0.20,
           "crew_season": 0.05, "cost_funding": 0.15}

def _d(s):
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except Exception:
        return None

def _int(x):
    try:
        return int(str(x).strip())
    except Exception:
        return None

# ---------------- 1. Read ----------------
def load_reports(use_grok: bool = None, refresh: bool = False) -> list[dict]:
    """Digital reports: Grok when connected, else the deterministic parser. Scans: Grok vision only."""
    if use_grok is None:
        from . import client
        use_grok = client.has_key() and not config.OFFLINE
    cache = config.CACHE_DB.with_suffix(".reports.json")
    if cache.exists() and not refresh:
        return json.loads(cache.read_text())
    docs = config.BRIDGES_DIR / "docs"
    out = []
    scans = {p.name.replace("_SCANNED", ""): p for p in (docs / "SIMULATED_scanned").glob("*.pdf")}
    for folder, cycle in (("SIMULATED_inspection_reports", "current"), ("SIMULATED_inspection_reports_prior", "prior")):
        for p in sorted((docs / folder).glob("*.pdf")):
            rep = reader.read_report(p, "SIMULATED") if use_grok else reader.rules_parse(p, "SIMULATED")
            d = rep.model_dump(); d["cycle"] = cycle; d["path"] = str(p.relative_to(config.BRIDGES_DIR))
            d["scan_copy"] = str(scans[p.name].relative_to(config.BRIDGES_DIR)) if p.name in scans and cycle == "current" else None
            d["scan_read"] = None
            if d["scan_copy"] and use_grok:
                # The scanned copy has no text layer: only Grok vision can read it.
                try:
                    sr = reader.read_report(scans[p.name], "SIMULATED")
                    d["scan_read"] = sr.model_dump() if sr.findings else None
                except Exception as e:
                    d["scan_read"] = {"error": str(e)[:200]}
            out.append(d)
    for p in sorted((docs / "PUBLIC_inspection_reports").glob("ashfield*.pdf")):
        rep = parse_public(p)
        d = rep.model_dump(); d["cycle"] = "current"; d["path"] = str(p.relative_to(config.BRIDGES_DIR)); d["scan_copy"] = None
        out.append(d)
    for d in out:
        sn = data.resolve(f"{d['bridge']} {(d.get('structure_number') or '')[6:9]}") if d.get("bridge") else None
        d["sn"] = sn
    cache.write_text(json.dumps(out))
    return out

# ---------------- 2-3. Remember + Check ----------------
def _wos_after(sn, start, days):
    end = (start + timedelta(days=days)).isoformat() if start else "9999"
    return [w for w in data.work_orders(sn, start.isoformat() if start else "") if w["DATE_OPENED"] <= end]

def _insp(row) -> str:
    """Inspection month behind an NBI record, from item 90 (MMYY) as "YYYY-MM"; falls back to the NBI year."""
    v = str(row.get("DATE_OF_INSPECT_090") or "").strip().zfill(4)
    if v.isdigit() and 1 <= int(v[:2]) <= 12:
        year = 2000 + int(v[2:])
        if year > int(row["NBI_YEAR"]):  # 1990s inspections
            year -= 100
        return f"{year}-{v[:2]}"
    return f"{row['NBI_YEAR']}-01"

def checks_for(sn: str, reports: list[dict]) -> list[dict]:
    flags = []
    prof = data.bridge_profile(sn)
    mine = [r for r in reports if r.get("sn") == sn]
    cur = sorted([r for r in mine if r["cycle"] == "current"], key=lambda r: r.get("inspection_date") or "")
    prior = [r for r in mine if r["cycle"] == "prior"]
    # Silent drop: urgent finding with no matching follow-up work order in 90 days
    for r in cur:
        d0 = _d(r.get("inspection_date") or "")
        for f in r["findings"]:
            if (f["urgency"] in URGENT or f["severity"] == "Critical") and f["severity"] != "Minor":
                wos = _wos_after(sn, d0, 90)
                match = [w for w in wos if w["CATEGORY"] == "Emergency" or (w["CATEGORY"] == "Repair" and FOLLOWUP.search(w["WORK_TYPE"]))]
                if not match:
                    later = data.work_orders(sn, d0.isoformat() if d0 else "")
                    flags.append({"check": "Silent drop", "severity": f["severity"],
                        "text": f"{f['element']}: {f['severity']} / {f['urgency']} finding ({r.get('inspection_date')}), no emergency, shoring, posting or structural work order within 90 days. "
                                f"{len(later)} work orders since, types: {', '.join(sorted({w['WORK_TYPE'] for w in later})[:4]) or 'none'}.",
                        "quote": f["quote"], "source": f"{r['file']} p.{f['page']}", "label": r["label"],
                        "element": f["element"], "component": f["component"]})
    # Data freshness: inspector's report vs the federal file
    for r in cur:
        for item, col in (("58", "DECK_COND_058"), ("59", "SUPERSTRUCTURE_COND_059"), ("60", "SUBSTRUCTURE_COND_060")):
            rv, fv = _int(r["ratings"].get(item)), _int(prof.get(col))
            if rv is not None and fv is not None and rv < fv:
                flags.append({"check": "Data freshness", "severity": "Severe" if rv <= 4 else "Moderate",
                    "text": f"Report rates item {item} at {rv}; the federal file (NBI 2025) still says {fv}.",
                    "quote": "", "source": f"{r['file']} vs DERIVED_bridges.csv", "label": r["label"],
                    "element": col, "component": "SUPER" if item == "59" else ("DECK" if item == "58" else "SUB")})
        if r.get("rerating_requested"):
            q = next((f["quote"] for f in r["findings"] if "Rerating" in f["quote"]), "")
            flags.append({"check": "Data freshness", "severity": "Severe" if "HIGH" in q else "Moderate",
                "text": "Inspector requests a load re-rating; no re-rating is reflected in the federal file.",
                "quote": q, "source": r["file"], "label": r["label"], "element": "Load rating", "component": "SUPER"})
        if str(prof.get("OPEN_CLOSED_POSTED_041", "")).upper() == "A":
            for f in r["findings"]:
                if re.search(r"posting (is )?(required|recommended)", f.get("description", "") + " " + f.get("quote", ""), re.I):
                    flags.append({"check": "Data freshness", "severity": "Severe",
                        "text": "Report says load posting is required; the federal file (NBI 2025) item 41 = A: open, no restriction.",
                        "quote": f["quote"], "source": f"{r['file']} p.{f['page']} vs DERIVED_bridges.csv", "label": r["label"],
                        "element": "Load rating", "component": "SUPER"})
                    break
    # Memory: repeated or worse vs the prior-cycle report
    for r in cur:
        for p in prior:
            for f in r["findings"]:
                for g in p["findings"]:
                    if f["element"] == g["element"] and SEV.get(f["severity"], 0) >= SEV.get(g["severity"], 0) and f["severity"] in ("Severe", "Critical", "Moderate"):
                        flags.append({"check": "Repeated" if f["severity"] == g["severity"] else "Worse",
                            "severity": f["severity"], "text": f"{f['element']}: {g['severity']} in {p.get('inspection_date')}, {f['severity']} in {r.get('inspection_date')}.",
                            "quote": f["quote"], "source": f"{r['file']} p.{f['page']} vs {p['file']}", "label": r["label"],
                            "element": f["element"], "component": f["component"]})
                        break
    # A + B from rating history
    hist = data.rating_history(sn)
    wos_all = data.work_orders(sn)
    for col, comp, kw in (("SUPERSTRUCTURE_COND_059", "superstructure", r"steel|paint|bearing|structural|shoring"),
                          ("SUBSTRUCTURE_COND_060", "substructure", r"abutment|pier|scour|wingwall|structural|shoring"),
                          ("DECK_COND_058", "deck", r"deck|joint|pothole|crack")):
        for a, b in zip(hist, hist[1:]):
            va, vb = _int(a[col]), _int(b[col])
            ia, ib = _insp(a), _insp(b)  # inspection month behind each NBI record, "YYYY-MM"
            # work orders in the data start 2021-12: earlier drops cannot be checked against them
            if va is not None and vb is not None and vb < va and ib >= "2021-12":
                after = [w for w in wos_all if w["DATE_OPENED"][:7] >= ib and re.search(kw, w["WORK_TYPE"], re.I) and w["CATEGORY"] in ("Repair", "Emergency")]
                before = [w for w in wos_all if w["STATUS"] == "Closed" and w["CATEGORY"] in ("Repair", "Emergency")
                          and ia <= (w["DATE_CLOSED"] or "")[:7] < ib and re.search(kw, w["WORK_TYPE"], re.I)]
                if before:
                    flags.append({"check": "B: phantom closure", "severity": "Severe" if vb <= 4 else "Moderate",
                        "text": f"{before[-1]['WORK_TYPE']} closed {before[-1]['DATE_CLOSED']}; {comp} rating still fell {va} to {vb} at the {ib} inspection.",
                        "quote": "", "source": f"{before[-1]['WORK_ORDER_ID']} (SIMULATED) + rating history", "label": "SIMULATED",
                        "element": comp, "component": comp[:5].upper()})
                elif not after:
                    flags.append({"check": "A: drop, no work", "severity": "Severe" if vb <= 4 else "Moderate",
                        "text": f"{comp.capitalize()} rating fell {va} to {vb} at the {ib} inspection; no {comp} repair work order since.",
                        "quote": "", "source": "DERIVED_rating_history.csv + SIMULATED_work_orders.csv", "label": "DERIVED",
                        "element": comp, "component": comp[:5].upper()})
    # C: flood, then no scour follow-up
    scour = _int(prof.get("SCOUR_CRITICAL_113"))
    chan = _int(prof.get("CHANNEL_COND_061"))
    county = COUNTY.get(str(data._rows("select COUNTY_CODE_003 c from derived_bridges where STRUCTURE_NUMBER_008=?", (sn,))[0]["c"]).zfill(3), "")
    if (scour is not None and scour <= 4) or (chan is not None and chan <= 4):
        floods = data._rows("""select BEGIN_YEARMONTH ym, BEGIN_DAY d, EVENT_TYPE from public_storm_events
                               where EVENT_TYPE like '%Flood%' and upper(CZ_NAME)=? order by ym desc""", (county,)) if county else []
        if floods:
            last = floods[0]; ld = f"{last['ym'][:4]}-{last['ym'][4:]}-{int(last['d']):02d}"
            follow = [w for w in wos_all if w["DATE_OPENED"] >= ld and re.search(r"scour|riprap|pier|abutment|debris", w["WORK_TYPE"], re.I) and w["STATUS"] != "Deferred - winter"]
            if not any(w["CATEGORY"] in ("Repair", "Emergency") for w in follow):
                flags.append({"check": "C: flood, no scour follow-up", "severity": "Severe",
                    "text": f"{len(floods)} flood events in {county.title()} County since 2015 (latest {ld}); scour code {prof.get('SCOUR_CRITICAL_113')}, channel {prof.get('CHANNEL_COND_061')}. No scour repair work order since.",
                    "quote": "", "source": "PUBLIC_storm_events.csv (NOAA) + SIMULATED_work_orders.csv", "label": "PUBLIC",
                    "element": "Scour", "component": "SUB"})
    return flags

# ---------------- 4. Rank ----------------
def factors(sn: str, flags: list[dict], reports: list[dict]) -> dict:
    p = data.bridge_profile(sn)
    sev = max([SEV.get(f["severity"], 0) for f in flags] + [0])
    low = _int(p.get("LOWEST_RATING"))
    if low is not None and low <= 4: sev = max(sev, 0.85 if low <= 3 else 0.6)
    hist = data.rating_history(sn)
    drop = 0
    if hist:
        first = [r for r in hist if int(r["NBI_YEAR"]) <= 2015][-1:] or hist[:1]
        for c in ("DECK_COND_058", "SUPERSTRUCTURE_COND_059", "SUBSTRUCTURE_COND_060"):
            a, b = _int(first[0][c]), _int(hist[-1][c])
            if a is not None and b is not None: drop += max(0, a - b)
    det = min(1, drop / 4)
    scour = _int(p.get("SCOUR_CRITICAL_113"))
    st = 1.0 if any(f["check"].startswith("C") for f in flags) else (0.6 if scour is not None and scour <= 3 else 0.0)
    adt = _int(p.get("ADT_029")) or 0; trk = _int(p.get("PERCENT_ADT_TRUCK_109")) or 0; det_km = _int(p.get("DETOUR_KILOS_019")) or 0
    traffic = min(1, math.log10(adt + 1) / 5) * 0.7 + min(1, det_km / 30) * 0.2 + min(1, trk / 20) * 0.1
    has_project = bool([x for x in data.projects_like(p.get("TOWN", "")) if x.get("location") and p.get("FACILITY_CARRIED_007", "~").split()[-1].lower() in (x.get("description") or "").lower()])
    return {"severity": round(sev, 2), "deterioration": round(det, 2), "storms_scour": round(st, 2),
            "traffic_detour": round(traffic, 2), "crew_season": 0.5, "cost_funding": 0.3 if has_project else 1.0}

def score(f: dict, w: dict = None) -> float:
    w = w or WEIGHTS
    return round(100 * sum(f[k] * w[k] for k in w) / sum(w.values()), 1)

def tier(flags, f) -> str:
    if any(x["severity"] == "Critical" for x in flags) or any(x["check"] == "Silent drop" for x in flags):
        return "Immediate"
    if f["severity"] >= 0.75 or any(x["check"].startswith(("C", "Data")) and x["severity"] == "Severe" for x in flags):
        return "Spring window"
    return "Next budget cycle"

_CACHE = {}
def action_list(weights: dict = None, limit: int = 50, refresh: bool = False) -> list[dict]:
    """Every bridge with at least one flag, ranked. Critical / silent-drop always tier Immediate."""
    if "rows" not in _CACHE or refresh:
        reports = load_reports()
        sns = sorted({r["sn"] for r in reports if r.get("sn")})
        rows = []
        for sn in sns:
            fl = checks_for(sn, reports)
            if not fl: continue
            p = data.bridge_profile(sn); fa = factors(sn, fl, reports)
            top = sorted(fl, key=lambda x: -SEV.get(x["severity"], 0))[0]
            rows.append({"sn": sn, "bridge": p.get("BDEPT"), "town": p.get("TOWN"),
                         "name": f"{p.get('FACILITY_CARRIED_007','').strip()} over {p.get('FEATURES_DESC_006A','').strip()}",
                         "adt": _int(p.get("ADT_029")), "lowest_rating": p.get("LOWEST_RATING"),
                         "factors": fa, "flags": fl, "tier": tier(fl, fa), "reason": f"{top['check']}: {top['text']}",
                         "quote": next((x["quote"] for x in sorted(fl, key=lambda x: -SEV.get(x['severity'], 0)) if x["quote"]), ""),
                         "label": "SIMULATED" if all(x["label"] == "SIMULATED" for x in fl) else "REAL + SIMULATED" if any(x["label"] == "SIMULATED" for x in fl) else "REAL"})
        _CACHE["rows"] = rows
    order = {"Immediate": 0, "Spring window": 1, "Next budget cycle": 2}
    rows = [dict(r, score=score(r["factors"], weights)) for r in _CACHE["rows"]]
    crit = lambda r: 0 if any(f["severity"] == "Critical" for f in r["flags"]) else 1
    return sorted(rows, key=lambda r: (order[r["tier"]], crit(r), -r["score"]))[:limit]

def bridge_detail(bridge: str) -> dict:
    sn = data.resolve(bridge)
    if not sn: return {"error": f"Unknown bridge {bridge}"}
    reports = load_reports()
    row = next((r for r in action_list(limit=999) if r["sn"] == sn), None)
    p = data.bridge_profile(sn)
    return {"profile": p, "rank": row, "rating_history": data.rating_history(sn),
            "work_orders": data.work_orders(sn)[-15:], "worst_elements": data.elements(sn),
            "reports": [{k: r[k] for k in ("file", "cycle", "inspection_date", "ratings", "findings", "label", "read_by", "scan_copy", "path")} for r in reports if r.get("sn") == sn],
            "projects": data.projects_like(p.get("TOWN", ""))[:5]}

# ---------------- 5. Act ----------------
COST_ITEMS = [  # (pattern on element/finding, bid item keyword, default qty, unit)
    (r"beam|girder|flange|stringer|steel|section loss", "STRUCTURAL STEEL REPAIRS", 1500, "LB"),
    (r"shor|load path|critical", "TEMPORARY SHORING", 2, "EA"),
    (r"scour|erosion|channel|abutment", "BRIDGE RIPRAP", 60, "TON"),
    (r"bearing", "ANCHOR BOLT CORRECTIVE ACTION", 8, "EA"),
    (r"deck|pothole|spall|patch", "HMA FOR PATCHING", 10, "TON"),
    (r"joint", "SAWING AND SEALING JOINTS", 120, "FT"),
]
NEEDS_CONTRACT = re.compile(r"beam|girder|flange|steel|section loss|bearing replace|scour|erosion|shor|load", re.I)
WINTER_BLOCKED = re.compile(r"deck|joint|concrete|patch", re.I)

def draft_work_order(bridge: str, finding_hint: str = "", requested_by: str = "agent") -> dict:
    """Draft a work order for the bridge's top flag. Writes a PENDING row only; an engineer approves in the app."""
    det = bridge_detail(bridge)
    if "error" in det: return det
    rank = det["rank"]; p = det["profile"]
    flags = rank["flags"] if rank else []
    STRUCT = re.compile(r"beam|girder|flange|load|scour|channel|abutment|pier|culvert|diaphragm|bearing|wingwall", re.I)
    flag = next((f for f in flags if finding_hint and finding_hint.lower() in (f["text"] + f["element"] + f["quote"]).lower()), None) \
           or (sorted(flags, key=lambda x: (-SEV.get(x["severity"], 0), 0 if STRUCT.search(x["element"]) else 1, 0 if x["quote"] else 1))[0] if flags else None)
    what = (flag or {}).get("element", "") + " " + (flag or {}).get("quote", "")
    district = "District 6" if p["BDEPT"][0] in "BCS" and p.get("TOWN") in ("Boston", "Cambridge", "Somerville") else "District 1"
    crews = data.crews(district)
    contract = bool(NEEDS_CONTRACT.search(what))
    crew = next((c for c in crews if ("CONTRACTOR" in c["CREW"]) == contract), crews[0] if crews else None)
    immediate = rank and rank["tier"] == "Immediate"
    winter = bool(WINTER_BLOCKED.search(what)) and not contract
    start = TODAY + timedelta(days=2) if immediate else (date(2027, 4, 1) if winter else TODAY + timedelta(days=30))
    window = f"{start.isoformat()} to {(start + timedelta(days=14 if immediate else 45)).isoformat()}"
    lines = []
    rerating = re.search(r"rerating|re-rating|load rating", what, re.I)
    for pat, kw, qty, unit in ([] if rerating else COST_ITEMS):
        if re.search(pat, what, re.I):
            c = data.unit_costs(kw, 1)
            if c:
                u = float(c[0]["low_bid_unit"] or c[0]["office_estimate_unit"] or 0)
                lines.append({"item": c[0]["item_description"], "bid_item": c[0]["item_no"], "qty": qty, "unit": unit,
                              "unit_price": u, "total": round(u * qty), "source": f"2026 MassDOT bid tab, project {c[0]['project_id']} (DERIVED)"})
    wo = {"draft_id": f"DRAFT-{p['BDEPT']}-{int(time.time())%100000}", "bridge": p["BDEPT"], "sn": p["STRUCTURE_NUMBER_008"],
          "title": _title(flag), "tier": rank["tier"] if rank else "Next budget cycle",
          "crew": crew["CREW"] if crew else "TBD", "crew_note": (crew or {}).get("CAN_DO", ""),
          "crew_booked_through": (crew or {}).get("BOOKED_THROUGH"), "window": window,
          "winter_note": "Deck/joint work blocked Dec 1 to Mar 31; scheduled from April 1." if winter else "",
          "cost_note": "Engineering load rating by consultant: no 2026 bid item; cost not estimated." if rerating else "Quantities are planning assumptions; unit prices are real 2026 low bids.",
          "cost_lines": lines, "cost_total": sum(l["total"] for l in lines),
          "because": (flag or {}).get("text", ""), "quote": (flag or {}).get("quote", ""), "cite": (flag or {}).get("source", ""),
          "label": "DRAFT (SIMULATED inputs)" if (flag or {}).get("label") == "SIMULATED" else "DRAFT",
          "status": "PENDING", "requested_by": requested_by, "created": datetime.now().isoformat(timespec="seconds")}
    save_draft(wo)
    return wo

def _title(flag):
    if not flag: return "Inspect and assess"
    t = (flag["element"] + " " + flag["quote"]).lower()
    if "load path" in t or "100% section loss" in t: return "Emergency shoring and structural steel repair; evaluate load posting"
    if "re-rating" in t or "rerating" in t: return "Load re-rating; interim posting review"
    if "scour" in t or "erosion" in t: return "Scour countermeasure (riprap) at abutment; post-flood underwater check"
    if "beam" in t or "girder" in t: return "Structural steel repair at beams/girders"
    if "posting" in t: return "Install weight-limit posting signs"
    return f"Repair: {flag['element']}"

# ---------------- approvals + audit ----------------
def _db():
    con = sqlite3.connect(config.CACHE_DB)
    con.execute("""create table if not exists work_order_drafts(draft_id text primary key, bridge text, status text,
                   json text, created text, decided text, engineer text, note text)""")
    con.execute("""create table if not exists audit_log(ts text, actor text, action text, bridge text, draft_id text, detail text)""")
    return con

def save_draft(wo):
    con = _db()
    con.execute("insert or replace into work_order_drafts values(?,?,?,?,?,?,?,?)",
                (wo["draft_id"], wo["bridge"], "PENDING", json.dumps(wo), wo["created"], None, None, None))
    con.execute("insert into audit_log values(?,?,?,?,?,?)", (wo["created"], wo["requested_by"], "DRAFTED", wo["bridge"], wo["draft_id"], wo["title"]))
    con.commit(); con.close()

def drafts(status: str = None) -> list[dict]:
    con = _db()
    q = "select json, status, decided, engineer, note from work_order_drafts" + (" where status=?" if status else "") + " order by created desc"
    rows = con.execute(q, (status,) if status else ()).fetchall(); con.close()
    return [dict(json.loads(j), status=s, decided=d, engineer=e, note=n) for j, s, d, e, n in rows]

def decide(draft_id: str, decision: str, engineer: str, note: str = "", edits: dict = None):
    assert decision in ("APPROVED", "REJECTED", "EDITED")
    con = _db(); now = datetime.now().isoformat(timespec="seconds")
    row = con.execute("select json, bridge from work_order_drafts where draft_id=?", (draft_id,)).fetchone()
    wo = json.loads(row[0]); wo.update(edits or {})
    con.execute("update work_order_drafts set status=?, json=?, decided=?, engineer=?, note=? where draft_id=?",
                ("APPROVED" if decision == "EDITED" else decision, json.dumps(wo), now, engineer, note, draft_id))
    con.execute("insert into audit_log values(?,?,?,?,?,?)", (now, engineer, decision, row[1], draft_id, note or json.dumps(edits or {})))
    con.commit(); con.close()

def audit_log(limit=200):
    con = _db(); rows = con.execute("select * from audit_log order by ts desc limit ?", (limit,)).fetchall(); con.close()
    return [dict(zip(("ts", "actor", "action", "bridge", "draft_id", "detail"), r)) for r in rows]

def log(actor, action, bridge="", detail=""):
    con = _db(); con.execute("insert into audit_log values(?,?,?,?,?,?)", (datetime.now().isoformat(timespec="seconds"), actor, action, bridge, "", detail)); con.commit(); con.close()
