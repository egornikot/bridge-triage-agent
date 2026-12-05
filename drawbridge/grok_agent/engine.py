"""Drawbridge engine: findings -> checks -> six-factor score -> tiers -> draft work orders.

Grok reads (reader.py). Plain Python makes the safety calls here, so every flag is reproducible
and cites its source rows. Simulated inputs stay labelled SIMULATED all the way to the UI.
"""
import json, math, re, sqlite3
from datetime import date, datetime, timedelta
from . import config, data, reader
from .public_reports import parse_public

TODAY = date(2026, 12, 5)
RULES_VERSION = "drawbridge-rules 1.1 (2026-12-05)"
REAL_LABELS = {"PUBLIC", "DERIVED", "REAL"}

def prov(*labels) -> str:
    """Combine source labels: REAL only if every input is real; otherwise say SIMULATED is involved."""
    ls = {("SIMULATED" if l == "SIMULATED" else "REAL") for l in labels if l}
    return "REAL" if ls == {"REAL"} else ("SIMULATED" if ls == {"SIMULATED"} else "REAL + SIMULATED")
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
            rep = reader.read_report(p, "SIMULATED") if use_grok is True else reader.rules_parse(p, "SIMULATED")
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
    for p in sorted((docs / "PUBLIC_inspection_reports").glob("*.pdf")):
        rep = parse_public(p)
        d = rep.model_dump(); d["cycle"] = "current"; d["path"] = str(p.relative_to(config.BRIDGES_DIR)); d["scan_copy"] = None
        out.append(d)
    for d in out:
        b = d.get("bin") or (d.get("structure_number") or "")[6:9]
        sn = data.resolve(f"{d['bridge']} {b}", strict=bool(b)) if d.get("bridge") else None
        d["sn"] = sn
        d["join"] = ("BR.DEPT + BIN" if b else "BR.DEPT only") if sn else "not in the 200-bridge set"
    cache.write_text(json.dumps(out))
    return out

# ---------------- 2-3. Remember + Check ----------------
def _wos_after(sn, start, days):
    end = (start + timedelta(days=days)).isoformat() if start else "9999"
    return [w for w in data.work_orders(sn, start.isoformat() if start else "") if w["DATE_OPENED"] <= end]

def _flag(check, severity, text, source, label, element="", component="", quote=""):
    return {"check": check, "severity": severity, "text": text, "quote": quote, "source": source,
            "label": label, "element": element, "component": component}

STRUCTURAL_ELEMENT = lambda no: (_int(no) or 999) < 300   # decks, girders, piers, abutments, culverts; not joints, bearings, rails, coatings

def checks_for(sn: str, reports: list[dict]) -> list[dict]:
    flags = []
    prof = data.bridge_profile(sn)
    mine = [r for r in reports if r.get("sn") == sn]
    cur = sorted([r for r in mine if r["cycle"] == "current"], key=lambda r: r.get("inspection_date") or "")
    prior = [r for r in mine if r["cycle"] == "prior"]
    wos_all = data.work_orders(sn)
    # Silent drop: urgent finding, no matching follow-up work order within 90 days (needs SIMULATED work orders)
    for r in cur:
        d0 = _d(r.get("inspection_date") or "")
        for f in r["findings"]:
            if f["urgency"] in URGENT or f["severity"] == "Critical":
                wos = _wos_after(sn, d0, 90)
                match = [w for w in wos if w["CATEGORY"] == "Emergency" or (w["CATEGORY"] == "Repair" and FOLLOWUP.search(w["WORK_TYPE"]))]
                if not match:
                    later = data.work_orders(sn, d0.isoformat() if d0 else "")
                    flags.append(_flag("Silent drop", f["severity"],
                        f"{f['element']}: {f['severity']} / {f['urgency']} finding ({r.get('inspection_date')}). No emergency, shoring, posting or structural work order within 90 days; "
                        f"{len(later)} work orders since, none of them emergency, shoring, posting or structural: {', '.join(sorted({w['WORK_TYPE'] for w in later})[:3]) or 'none'}.",
                        f"{r['file']} p.{f['page']} + SIMULATED_work_orders.csv", prov(r["label"], "SIMULATED"),
                        f["element"], f["component"], f["quote"]))
    # Data freshness: the inspector's report vs the federal file (both real for the town reports)
    for r in cur:
        for item, col, comp in (("58", "DECK_COND_058", "DECK"), ("59", "SUPERSTRUCTURE_COND_059", "SUPER"), ("60", "SUBSTRUCTURE_COND_060", "SUB")):
            rv, fv = _int(r["ratings"].get(item)), _int(prof.get(col))
            if rv is not None and fv is not None and rv < fv:
                flags.append(_flag("Data freshness", "Severe" if rv <= 4 else "Moderate",
                    f"The {r.get('inspection_date','')[:4]} report rates item {item} at {rv}; the federal file (NBI 2025) still says {fv}.",
                    f"{r['file']} vs DERIVED_bridges.csv", prov(r["label"], "DERIVED"), col, comp))
        if r.get("rerating_requested"):
            q = next((f["quote"] for f in r["findings"] if "Rerating" in f["quote"]), "")
            flags.append(_flag("Data freshness", "Severe" if "HIGH" in q else "Moderate",
                "Inspector asks for a load re-rating; the federal file does not reflect it.", r["file"], prov(r["label"]),
                "Load rating", "SUPER", q))
    # Memory: repeated or worse vs the prior-cycle report
    for r in cur:
        for p in prior:
            seen = set()
            for f in r["findings"]:
                for g in p["findings"]:
                    if f["element"] == g["element"] and f["element"] not in seen and SEV.get(f["severity"], 0) >= SEV.get(g["severity"], 0) and f["severity"] in ("Severe", "Critical", "Moderate"):
                        seen.add(f["element"])
                        flags.append(_flag("Repeated" if f["severity"] == g["severity"] else "Worse", f["severity"],
                            f"{f['element']}: {g['severity']} in {p.get('inspection_date')}, {f['severity']} in {r.get('inspection_date')}.",
                            f"{r['file']} p.{f['page']} vs {p['file']}", prov(r["label"]), f["element"], f["component"], f["quote"]))
                        break
    # A / B / real drop, from rating history (real) against work orders (SIMULATED)
    hist = data.rating_history(sn)
    for col, comp, kw in (("SUPERSTRUCTURE_COND_059", "superstructure", r"steel|paint|bearing|structural|shoring"),
                          ("SUBSTRUCTURE_COND_060", "substructure", r"abutment|pier|scour|wingwall|structural|shoring"),
                          ("DECK_COND_058", "deck", r"deck|joint|pothole|crack")):
        for a, b in zip(hist, hist[1:]):
            va, vb = _int(a[col]), _int(b[col])
            if va is None or vb is None or vb >= va or int(b["NBI_YEAR"]) < 2021:
                continue
            if vb <= 3 or va - vb >= 2:
                flags.append(_flag("Rating collapse", "Critical" if vb <= 2 else "Severe",
                    f"{comp.capitalize()} rating fell {va} to {vb} in {b['NBI_YEAR']} (federal file).",
                    "DERIVED_rating_history.csv (NBI)", "REAL", comp, comp[:5].upper()))
            after = [w for w in wos_all if w["DATE_OPENED"][:4] >= b["NBI_YEAR"] and re.search(kw, w["WORK_TYPE"], re.I) and w["CATEGORY"] in ("Repair", "Emergency")]
            before = [w for w in wos_all if w["STATUS"] == "Closed" and w["CATEGORY"] in ("Repair", "Emergency")
                      and a["NBI_YEAR"] <= (w["DATE_CLOSED"] or "")[:4] < b["NBI_YEAR"] and re.search(kw, w["WORK_TYPE"], re.I)]
            if before:
                flags.append(_flag("B: repair closed, rating still fell", "Severe" if vb <= 4 else "Moderate",
                    f"{before[-1]['WORK_TYPE']} closed {before[-1]['DATE_CLOSED']}; {comp} rating still fell {va} to {vb} in {b['NBI_YEAR']}.",
                    f"{before[-1]['WORK_ORDER_ID']} + rating history", prov("SIMULATED", "DERIVED"), comp, comp[:5].upper()))
            elif not after:
                flags.append(_flag("A: drop, no repair", "Severe" if vb <= 4 else "Moderate",
                    f"{comp.capitalize()} rating fell {va} to {vb} in {b['NBI_YEAR']}; no {comp} repair work order since.",
                    "DERIVED_rating_history.csv + SIMULATED_work_orders.csv", prov("SIMULATED", "DERIVED"), comp, comp[:5].upper()))
    # Hidden deterioration: rated Fair, but a structural element has >=25% of its quantity in poor or severe (all real)
    if (prof.get("BRIDGE_CONDITION") or "") == "F":
        for e in data.elements(sn, worst=30):
            if STRUCTURAL_ELEMENT(e["ELEMENT_NO"]) and e["pct_poor_or_severe"] >= 25:
                flags.append(_flag("Hidden deterioration", "Severe" if e["pct_poor_or_severe"] >= 50 else "Moderate",
                    f"Rated Fair overall, but {e['pct_poor_or_severe']}% of {e['ELEMENT_NAME'].lower()} is in poor or severe condition.",
                    "DERIVED_elements.csv (2025 element data)", "REAL", e["ELEMENT_NAME"], "SUPER" if 100 <= (_int(e["ELEMENT_NO"]) or 0) < 200 else "SUB"))
                break
    # C: flood, then no scour follow-up
    scour = _int(prof.get("SCOUR_CRITICAL_113")); chan = _int(prof.get("CHANNEL_COND_061"))
    county = COUNTY.get(str(data._rows("select COUNTY_CODE_003 c from derived_bridges where STRUCTURE_NUMBER_008=?", (sn,))[0]["c"]).zfill(3), "")
    if (scour is not None and scour <= 4) or (chan is not None and chan <= 4):
        floods = data._rows("""select BEGIN_YEARMONTH ym, BEGIN_DAY d from public_storm_events
                               where EVENT_TYPE like '%Flood%' and upper(CZ_NAME)=? order by ym desc""", (county,)) if county else []
        if floods:
            last = floods[0]; ld = f"{last['ym'][:4]}-{last['ym'][4:]}-{int(last['d']):02d}"
            follow = [w for w in wos_all if w["DATE_OPENED"] >= ld and re.search(r"scour|riprap|pier|abutment|debris", w["WORK_TYPE"], re.I) and w["STATUS"] != "Deferred - winter"]
            if not any(w["CATEGORY"] in ("Repair", "Emergency") for w in follow):
                flags.append(_flag("C: flood, no scour follow-up", "Severe",
                    f"{len(floods)} NOAA flood events in {county.title()} County since 2015 (latest {ld}); scour code {prof.get('SCOUR_CRITICAL_113')}, channel {prof.get('CHANNEL_COND_061')}. No scour repair work order since.",
                    "PUBLIC_storm_events.csv + SIMULATED_work_orders.csv", prov("PUBLIC", "SIMULATED"), "Scour", "SUB"))
    return flags

def primary(flags):
    """Most severe flag; on a tie prefer one fully backed by real data, then one with an inspector quote."""
    return sorted(flags, key=lambda x: (-SEV.get(x["severity"], 0), x["label"] != "REAL", not x["quote"]))[0]

# ---------------- funding (real MassDOT project data) ----------------
_SEED = None
def projects_for(sn: str) -> list[dict]:
    global _SEED
    bd = data.bdept(sn)
    out = [dict(p, source="DERIVED_projects.csv") for p in data._rows("select project_id, description, project_status from derived_projects where description like ?", (f"%{bd}%",))]
    if _SEED is None:
        _SEED = {}
        for cand in (config.ROOT.parent / "data" / "seeds" / "massdot_projects.json", config.ROOT / "data" / "seeds" / "massdot_projects.json"):
            if cand.exists():
                _SEED = json.loads(cand.read_text()).get("projects", {}); break
    for p in (_SEED.get(bd) or {}).get("projects", []):
        out.append({"project_id": p.get("Project"), "description": p.get("Descriptn"), "project_status": p.get("Status"), "source": "MassDOT project table (live, Dec 5 2026)"})
    return out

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
    # crew and season: how long until someone can actually do the work (longer wait = act sooner)
    plan = _schedule(sn, primary(flags) if flags else None, immediate=False)
    crew = round(min(1, plan["wait_days"] / 120), 2)
    # cost and funding: no MassDOT project yet = nobody has budgeted it
    projs = projects_for(sn)
    active = [x for x in projs if re.search(r"construct|advertis|design|award", str(x.get("project_status")), re.I)]
    fund = 0.2 if active else (0.6 if projs else 1.0)
    return {"severity": round(sev, 2), "deterioration": round(det, 2), "storms_scour": round(st, 2),
            "traffic_detour": round(traffic, 2), "crew_season": crew, "cost_funding": fund}

def score(f: dict, w: dict = None) -> float:
    w = w or WEIGHTS
    tot = sum(w.values()) or 1
    return round(100 * sum(f[k] * w[k] for k in w) / tot, 1)

def tier(flags, f) -> str:
    if any(x["severity"] == "Critical" for x in flags) or any(x["check"] == "Silent drop" for x in flags):
        return "Immediate"
    if f["severity"] >= 0.75 or any(x["severity"] == "Severe" for x in flags):
        return "Spring window"
    return "Next budget cycle"

_CACHE = {}
def action_list(weights: dict = None, limit: int = 50, refresh: bool = False) -> list[dict]:
    """All 200 bridges are checked (reports where we have them, real ratings and elements for all). Critical first."""
    if "rows" not in _CACHE or refresh:
        reports = load_reports()
        sns = [r["STRUCTURE_NUMBER_008"] for r in data._rows("select STRUCTURE_NUMBER_008 from derived_bridges")]
        rows = []
        for sn in sns:
            fl = checks_for(sn, reports)
            if not fl: continue
            p = data.bridge_profile(sn); fa = factors(sn, fl, reports); top = primary(fl)
            rows.append({"sn": sn, "bridge": p.get("BDEPT"), "town": p.get("TOWN"),
                         "name": f"{' '.join(p.get('FACILITY_CARRIED_007','').split())} over {' '.join(p.get('FEATURES_DESC_006A','').split())}",
                         "adt": _int(p.get("ADT_029")), "lowest_rating": p.get("LOWEST_RATING"),
                         "has_report": any(r.get("sn") == sn for r in reports),
                         "factors": fa, "flags": fl, "tier": tier(fl, fa), "primary": top,
                         "reason": f"{top['check']}: {top['text']}", "quote": top["quote"] or next((x["quote"] for x in fl if x["quote"]), ""),
                         "label": prov(*[l for x in fl for l in x["label"].split(" + ")])})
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
            "reports": [{k: r.get(k) for k in ("file", "cycle", "inspection_date", "ratings", "findings", "label", "read_by", "scan_copy", "scan_read", "path", "join")} for r in reports if r.get("sn") == sn],
            "projects": projects_for(sn)}

# ---------------- 5. Act ----------------
COST_ITEMS = [  # (pattern on finding, bid item keyword, planning qty, unit)
    (r"beam|girder|flange|stringer|steel|section loss|diaphragm", "STRUCTURAL STEEL REPAIRS", 1500, "LB"),
    (r"shor|load path|perforat", "TEMPORARY SHORING", 2, "EA"),
    (r"scour|erosion|undermin|channel|bank", "BRIDGE RIPRAP", 60, "TON"),
    (r"bearings", "ANCHOR BOLT CORRECTIVE ACTION", 8, "EA"),
    (r"deck|pothole|spall|wearing", "HMA FOR PATCHING", 10, "TON"),
    (r"joint", "SAWING AND SEALING JOINTS", 120, "FT"),
]
NEEDS_CONTRACT = re.compile(r"beam|girder|flange|steel|section loss|bearing|scour|erosion|undermin|shor|load|diaphragm|culvert|pier|abutment|collapse|superstructure|substructure", re.I)
WINTER_BLOCKED = re.compile(r"deck|joint|concrete|patch|wearing|spall", re.I)

def _district(p):
    return "District 6" if p.get("TOWN") in ("Boston", "Cambridge", "Somerville") else "District 1"

def _schedule(sn, flag, immediate):
    p = data.bridge_profile(sn)
    what = ((flag or {}).get("element", "") + " " + (flag or {}).get("quote", "") + " " + (flag or {}).get("check", ""))
    crews = data.crews(_district(p))
    contract = bool(NEEDS_CONTRACT.search(what))
    crew = next((c for c in crews if ("CONTRACTOR" in c["CREW"]) == contract), crews[0] if crews else None)
    winter = bool(WINTER_BLOCKED.search(what)) and not contract and not immediate
    booked = _d((crew or {}).get("BOOKED_THROUGH") or "") or TODAY
    if immediate:
        start = TODAY + timedelta(days=2)          # emergency: contractor is pulled off booked work
    elif winter:
        start = max(date(2027, 4, 1), booked)
    else:
        start = max(TODAY + timedelta(days=30), booked + timedelta(days=1))
    return {"crew": crew, "contract": contract, "winter": winter, "start": start, "wait_days": (start - TODAY).days, "what": what}

def draft_work_order(bridge: str, finding_hint: str = "", requested_by: str = "agent") -> dict:
    """Draft a work order for the bridge's top flag. Writes a PENDING row only; an engineer approves in the app."""
    if not re.fullmatch(r"\s*[A-Za-z]-?\d\d-?\d{3}(\s*[A-Za-z0-9]{3})?\s*", bridge or ""):
        return {"error": "Bridge must be a BR. DEPT. NO. like B-16-061."}
    det = bridge_detail(bridge)
    if "error" in det: return det
    rank = det["rank"]; p = det["profile"]
    flags = rank["flags"] if rank else []
    if not flags:
        return {"error": f"{p['BDEPT']} has no open flags; nothing to draft."}
    flag = next((f for f in flags if finding_hint and finding_hint.lower() in (f["text"] + f["element"] + f["quote"]).lower()), None) or primary(flags)
    immediate = rank["tier"] == "Immediate"
    sch = _schedule(p["STRUCTURE_NUMBER_008"], flag, immediate)
    crew = sch["crew"]; what = sch["what"]
    window = f"{sch['start'].isoformat()} to {(sch['start'] + timedelta(days=14 if immediate else 45)).isoformat()}"
    lines = []
    rerating = re.search(r"rerating|re-rating|load rating", what, re.I)
    for pat, kw, qty, unit in ([] if rerating else COST_ITEMS):
        if re.search(pat, what, re.I):
            c = data.unit_costs(kw, 1)
            if c:
                u = float(c[0]["low_bid_unit"] or c[0]["office_estimate_unit"] or 0)
                lines.append({"item": c[0]["item_description"], "bid_item": c[0]["item_no"], "qty": qty, "unit": unit,
                              "unit_price": u, "total": round(u * qty), "source": f"2026 MassDOT bid tab, project {c[0]['project_id']} (DERIVED)"})
    if rerating:  # a load rating is engineering work, not a construction crew
        crew = {"CREW": "Load rating engineer (consultant)", "CAN_DO": "load rating and posting analysis", "BOOKED_THROUGH": "—"}
        start = TODAY + timedelta(days=7 if immediate else 30)
        window = f"{start.isoformat()} to {(start + timedelta(days=21)).isoformat()}"
        sch = dict(sch, winter=False)
    wo = {"draft_id": f"DRAFT-{p['BDEPT']}-{datetime.now().strftime('%H%M%S%f')[:9]}", "bridge": p["BDEPT"], "sn": p["STRUCTURE_NUMBER_008"],
          "town": p.get("TOWN"), "title": _title(flag), "tier": rank["tier"],
          "crew": crew["CREW"] if crew else "TBD", "crew_note": (crew or {}).get("CAN_DO", ""),
          "crew_booked_through": (crew or {}).get("BOOKED_THROUGH"), "window": window,
          "winter_note": "Deck and joint work is blocked Dec 1 to Mar 31, so this starts April 1." if sch["winter"] else "",
          "cost_lines": lines, "cost_total": sum(l["total"] for l in lines),
          "cost_note": "Engineering load rating by consultant: no 2026 bid item, so no cost estimate." if rerating else "Quantities are planning assumptions; unit prices are real 2026 MassDOT low bids.",
          "because": flag["text"], "quote": flag["quote"], "cite": flag["source"], "flag_label": flag["label"],
          "label": "DRAFT · uses SIMULATED crews" + (" and work orders" if "SIMULATED" in flag["label"] else ""),
          "status": "PENDING", "requested_by": requested_by, "created": datetime.now().isoformat(timespec="seconds")}
    dup = next((x for x in drafts("PENDING") if x["bridge"] == wo["bridge"] and x["title"] == wo["title"]), None)
    if dup:  # one pending draft per bridge and repair; repeated asks return it
        return dict(dup, note="Already drafted and waiting for an engineer; returned the existing draft.")
    save_draft(wo)
    return wo

def _title(flag):
    if not flag: return "Inspect and assess"
    t = (flag["element"] + " " + flag["quote"] + " " + flag["check"]).lower()
    if "load path" in t or "100% section loss" in t: return "Emergency shoring and structural steel repair; evaluate load posting"
    if "re-rating" in t or "rerating" in t or "load rating" in t: return "Load re-rating; interim posting review"
    if "scour" in t or "erosion" in t or "undermin" in t: return "Scour countermeasure (riprap) and post-flood underwater check"
    if "collapse" in t: return f"Special inspection of the {flag['element']}; closure or posting decision"
    if "hidden" in t: return f"In-depth inspection of {flag['element'].lower()}"
    if "beam" in t or "girder" in t or "diaphragm" in t: return "Structural steel repair at beams/girders"
    if "posting" in t: return "Install weight-limit posting signs"
    return f"Repair: {flag['element']}"

# ---------------- approvals + audit ----------------
def _db():
    con = sqlite3.connect(config.CACHE_DB)
    con.execute("""create table if not exists work_order_drafts(draft_id text primary key, bridge text, status text,
                   json text, created text, decided text, engineer text, note text)""")
    con.execute("""create table if not exists audit_log(ts text, actor text, action text, bridge text, draft_id text, detail text)""")
    cols = {r[1] for r in con.execute("pragma table_info(audit_log)")}
    for c in ("model", "rules_version", "provenance"):
        if c not in cols:
            con.execute(f"alter table audit_log add column {c} text")
    return con

def _model():
    from . import client
    if config.OFFLINE or not client.has_key():
        return "offline rules engine"
    try:
        return client.text_model()
    except Exception:
        return "grok (unreachable)"

def _audit(con, actor, action, bridge, draft_id, detail, provenance="", model=None):
    con.execute("insert into audit_log(ts, actor, action, bridge, draft_id, detail, model, rules_version, provenance) values(?,?,?,?,?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"), actor, action, bridge, draft_id, detail, model or _model(), RULES_VERSION, provenance))

def save_draft(wo):
    con = _db()
    con.execute("insert or replace into work_order_drafts values(?,?,?,?,?,?,?,?)",
                (wo["draft_id"], wo["bridge"], "PENDING", json.dumps(wo), wo["created"], None, None, None))
    _audit(con, wo["requested_by"], "DRAFTED", wo["bridge"], wo["draft_id"], f"{wo['title']} · cites {wo['cite']}", wo["flag_label"])
    con.commit(); con.close()

def drafts(status: str = None) -> list[dict]:
    con = _db()
    q = "select json, status, decided, engineer, note from work_order_drafts" + (" where status=?" if status else "") + " order by created desc"
    rows = con.execute(q, (status,) if status else ()).fetchall(); con.close()
    return [dict(json.loads(j), status=s, decided=d, engineer=e, note=n) for j, s, d, e, n in rows]

def recent_drafts(minutes: int = 60) -> int:
    con = _db(); since = (datetime.now() - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    n = con.execute("select count(*) from work_order_drafts where created>=?", (since,)).fetchone()[0]; con.close(); return n

def decide(draft_id: str, decision: str, engineer: str, note: str = "", edits: dict = None):
    """Only a named engineer can decide. engineer must look like 'Name Surname, P.E.'"""
    assert decision in ("APPROVED", "REJECTED", "EDITED")
    if not engineer or len(engineer.strip()) < 5:
        raise ValueError("A named engineer must sign.")
    con = _db(); now = datetime.now().isoformat(timespec="seconds")
    row = con.execute("select json, bridge from work_order_drafts where draft_id=?", (draft_id,)).fetchone()
    wo = json.loads(row[0]); wo.update(edits or {})
    con.execute("update work_order_drafts set status=?, json=?, decided=?, engineer=?, note=? where draft_id=?",
                ("APPROVED" if decision == "EDITED" else decision, json.dumps(wo), now, engineer, note, draft_id))
    _audit(con, engineer, decision, row[1], draft_id, note or json.dumps(edits or {}), wo.get("flag_label", ""), model="human decision")
    con.commit(); con.close()

def audit_log(limit=300):
    con = _db()
    rows = con.execute("select ts, actor, action, bridge, draft_id, detail, model, rules_version, provenance from audit_log order by ts desc limit ?", (limit,)).fetchall(); con.close()
    return [dict(zip(("time", "who", "action", "bridge", "draft", "detail", "model", "rules", "provenance"), r)) for r in rows]

def log(actor, action, bridge="", detail="", model=None):
    con = _db(); _audit(con, actor, action, bridge, "", detail, model=model); con.commit(); con.close()

def export_rows(status="APPROVED") -> list[dict]:
    """Flat rows for a maintenance system import (VUEWorks-style)."""
    out = []
    for w in drafts(status):
        out.append({"draft_id": w["draft_id"], "status": w["status"], "bdept": w["bridge"], "structure_number_008": w["sn"], "town": w.get("town"),
                    "title": w["title"], "tier": w["tier"], "crew": w["crew"], "window": w["window"],
                    "bid_items": "; ".join(f"{l['bid_item']} {l['item']} x{l['qty']} {l['unit']}" for l in w["cost_lines"]),
                    "cost_usd": w["cost_total"], "reason": w["because"], "inspector_quote": w["quote"], "citation": w["cite"],
                    "provenance": w.get("flag_label"), "approved_by": w.get("engineer"), "decided": w.get("decided"),
                    "engineer_note": w.get("note"), "rules_version": RULES_VERSION})
    return out

# ---------------- engineer decisions (the briefing inbox) ----------------
ACTIONS = {
    "repair":   ("Approve repair", "Shows the work order draft (crew, window, 2026 bid prices) for review; you sign it."),
    "inspect":  ("Send inspector", "Field visit to confirm the finding before money is committed."),
    "rating":   ("Request load rating", "Asks the load rating unit to check if a posting is needed."),
    "defer":    ("Defer to spring", "Moves it to the April 1 construction window and re-checks then."),
    "dismiss":  ("Not needed", "Closes the flag with a written reason. Stays in the audit trail."),
}

def _dec_db():
    con = _db()
    con.execute("""create table if not exists decisions(bridge text, action text, engineer text, ts text, due text,
                   note text, draft_id text, provenance text)""")
    return con

def act(bridge: str, action: str, engineer: str, note: str = "") -> dict:
    """One click from the engineer. Every action is logged with who, when, model, rules version and data labels."""
    if action not in ACTIONS: raise ValueError(action)
    if not engineer or len(engineer.strip()) < 5: raise ValueError("A named engineer must decide.")
    det = bridge_detail(bridge)
    if "error" in det: return det
    rank = det["rank"] or {}; label = rank.get("label", "")
    immediate = rank.get("tier") == "Immediate"
    due = {"inspect": TODAY + timedelta(days=2 if immediate else 14), "rating": TODAY + timedelta(days=7 if immediate else 30),
           "defer": date(2027, 4, 1)}.get(action)
    draft_id = ""
    if action == "repair":
        wo = draft_work_order(bridge, requested_by=f"briefing · {engineer}")
        if "error" in wo: return wo
        draft_id = wo["draft_id"]; decide(draft_id, "APPROVED", engineer, note or "approved from briefing")
        due = _d(wo.get("window", "")[:10]) or None
    con = _dec_db(); now = datetime.now().isoformat(timespec="seconds")
    con.execute("insert into decisions values(?,?,?,?,?,?,?,?)", (det["profile"]["BDEPT"], action, engineer, now, str(due or ""), note, draft_id, label))
    _audit(con, engineer, "DECISION: " + ACTIONS[action][0].upper(), det["profile"]["BDEPT"], draft_id,
           (note or ACTIONS[action][1]) + (f" · due {due}" if due else ""), label, model="human decision")
    con.commit(); con.close()
    return {"bridge": det["profile"]["BDEPT"], "action": ACTIONS[action][0], "due": str(due or ""), "draft_id": draft_id}

def decisions() -> list[dict]:
    con = _dec_db(); con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("select * from decisions order by ts desc")]; con.close()
    return rows


# ---------------- recommended action (shared by the app, the Ask Grok prompt and prepare) ----------------
REC = {"Silent drop": "repair", "Repeated": "repair", "Worse": "repair", "A: drop, no repair": "repair",
       "Rating collapse": "rating", "Hidden deterioration": "inspect", "C: flood, no scour follow-up": "inspect",
       "B: repair closed, rating still fell": "inspect", "Data freshness": "inspect"}

def recommend(r) -> str:
    """Load rating wins when an inspector asked for a re-rating or a finding is about load capacity."""
    text = " ".join(f["text"] + " " + f.get("element", "") for f in r["flags"]).lower()
    if "re-rating" in text or "rerating" in text or "load rating" in text or any(
            x.get("sn") == r["sn"] and x.get("rerating_requested") for x in load_reports()):
        return "rating"
    a = REC.get(r["primary"]["check"], "inspect")
    return "defer" if r["tier"] == "Next budget cycle" and a != "rating" else a
