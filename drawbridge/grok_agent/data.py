"""Read-only access to the hackathon bridges.sqlite. Every row carries its label (PUBLIC/DERIVED/SIMULATED)."""
import re, sqlite3
from . import config

def _con():
    con = sqlite3.connect(f"file:{config.SQLITE}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con

def _rows(sql, args=()):
    con = _con()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()

def resolve(bridge: str, strict: bool = False):
    """Accept 'B-16-061', 'B-16-061 4RM' or a structure number. Returns STRUCTURE_NUMBER_008 or None."""
    b = bridge.strip().upper()
    if re.fullmatch(r"[A-Z0-9]{15}", b):
        return b
    m = re.match(r"([A-Z])-?(\d\d)-?(\d{3})(?:[ _-]*([A-Z0-9]{3}))?", b)
    if not m:
        return None
    prefix = f"{m.group(1)}{m.group(2)}{m.group(3)}"
    rows = _rows("select STRUCTURE_NUMBER_008 s from derived_bridges where s like ?", (prefix + "%",))
    if m.group(4):
        exact = [r for r in rows if r["s"][6:9] == m.group(4)]
        if strict:
            return exact[0]["s"] if exact else None   # never fall back to a sibling structure
        rows = exact or rows
    return rows[0]["s"] if rows else None

def bdept(sn: str) -> str:
    return f"{sn[0]}-{sn[1:3]}-{sn[3:6]}"

COND = ["DECK_COND_058", "SUPERSTRUCTURE_COND_059", "SUBSTRUCTURE_COND_060", "CHANNEL_COND_061", "CULVERT_COND_062"]

def bridge_profile(sn: str) -> dict:
    r = _rows(f"""select STRUCTURE_NUMBER_008, TOWN, FACILITY_CARRIED_007, FEATURES_DESC_006A, YEAR_BUILT_027,
                 ADT_029, PERCENT_ADT_TRUCK_109, DETOUR_KILOS_019, SCOUR_CRITICAL_113, BRIDGE_CONDITION,
                 LOWEST_RATING, {', '.join(COND)}, LAT_016, LONG_017
                 from derived_bridges where STRUCTURE_NUMBER_008=?""", (sn,))
    if not r:
        return {}
    d = r[0]; d["BDEPT"] = bdept(sn); d["label"] = "DERIVED (real NBI 2025)"
    return d

def rating_history(sn: str) -> list:
    rows = _rows(f"""select NBI_YEAR, {', '.join(COND[:4])} from derived_rating_history
                    where CURRENT_STRUCTURE_NUMBER_008=? order by NBI_YEAR""", (sn,))
    # keep only years where something changed, plus first and last
    out, prev = [], None
    for i, r in enumerate(rows):
        key = tuple(r[c] for c in COND[:4])
        if key != prev or i == len(rows) - 1:
            out.append(r)
        prev = key
    return out

def work_orders(sn: str, since: str = "") -> list:
    return _rows("""select WORK_ORDER_ID, DATE_OPENED, WORK_TYPE, CATEGORY, CREW, STATUS, DATE_CLOSED, SOURCE
                    from simulated_work_orders where STRUCTURE_NUMBER_008=? and DATE_OPENED>=?
                    order by DATE_OPENED""", (sn, since))

def elements(sn: str, worst: int = 8) -> list:
    rows = _rows("""select ELEMENT_NO, ELEMENT_NAME, TOTAL_QTY, CS1_GOOD, CS2_FAIR, CS3_POOR, CS4_SEVERE
                    from derived_elements where STRUCTURE_NUMBER_008=?""", (sn,))
    def bad(r):
        try:
            t = float(r["TOTAL_QTY"] or 0); return (float(r["CS3_POOR"] or 0) + float(r["CS4_SEVERE"] or 0)) / t if t else 0
        except ValueError:
            return 0
    for r in rows:
        r["pct_poor_or_severe"] = round(100 * bad(r))
    return sorted(rows, key=lambda r: -r["pct_poor_or_severe"])[:worst]

def crews(district: str = "") -> list:
    return _rows("select * from simulated_crews_calendar where DISTRICT like ?", (f"%{district}%",))

def projects_like(town: str) -> list:
    return _rows("""select project_id, description, project_status, contract_bid_or_estimate_usd
                    from derived_projects where location like ? or description like ?""", (f"%{town}%", f"%{town}%"))

def unit_costs(keyword: str, limit: int = 5) -> list:
    return _rows("""select project_id, item_no, item_description, unit, office_estimate_unit, low_bid_unit
                    from derived_unit_costs where item_description like ? limit ?""", (f"%{keyword}%", limit))

def storms(town: str, since_year: int = 2018) -> list:
    return _rows("""select BEGIN_YEARMONTH, BEGIN_DAY, EVENT_TYPE, CZ_NAME
                    from public_storm_events where EVENT_TYPE like '%Flood%' and YEAR>=? and
                    (upper(CZ_NAME) like upper(?) or upper(BEGIN_LOCATION) like upper(?))
                    order by BEGIN_YEARMONTH desc limit 10""", (str(since_year), f"%{town}%", f"%{town}%"))

def search_bridges(town: str = "", max_rating: int = 9, limit: int = 20) -> list:
    return _rows("""select STRUCTURE_NUMBER_008, TOWN, FACILITY_CARRIED_007, FEATURES_DESC_006A, ADT_029,
                    LOWEST_RATING, BRIDGE_CONDITION from derived_bridges
                    where TOWN like ? and cast(LOWEST_RATING as int)<=? order by cast(LOWEST_RATING as int), cast(ADT_029 as int) desc
                    limit ?""", (f"%{town}%", max_rating, limit))

KIND = {"1": "Concrete", "2": "Concrete, continuous", "3": "Steel", "4": "Steel, continuous", "5": "Prestressed concrete",
        "6": "Prestressed concrete, continuous", "7": "Timber", "8": "Masonry", "9": "Aluminum / iron"}
TYPE = {"01": "slab", "02": "multi-beam / stringer", "03": "girder and floorbeam", "04": "tee beam", "05": "box beams", "06": "box beam",
        "07": "frame", "09": "deck truss", "10": "through truss", "11": "deck arch", "12": "through arch", "19": "culvert", "22": "channel beam"}
POSTED = {"A": "Open, no restriction", "B": "Open, posting recommended", "D": "Open, temporary shoring", "E": "Open, temporary structure",
          "P": "Posted for load", "R": "Posted, other restriction", "K": "Closed"}

def passport(sn: str) -> dict:
    """Plain-language bridge profile for the engineer, from the public 2025 NBI record."""
    r = _rows("""select * from derived_bridges where STRUCTURE_NUMBER_008=?""", (sn,))
    if not r: return {}
    p = r[0]; g = lambda k: str(p.get(k) or "").strip()
    insp = g("DATE_OF_INSPECT_090").zfill(4)
    yr = g("YEAR_RECONSTRUCTED_106")
    cost = g("TOTAL_IMP_COST_096")
    return {
        "traffic": f"{int(g('ADT_029') or 0):,} vehicles/day", "traffic_note": f"{g('PERCENT_ADT_TRUCK_109') or '?'}% trucks · {int(g('FUTURE_ADT_114') or 0):,} forecast {g('YEAR_OF_FUTURE_ADT_115')}",
        "built": g("YEAR_BUILT_027"), "rebuilt": yr if yr not in ("", "0", "0000") else "never",
        "material": KIND.get(g("STRUCTURE_KIND_043A"), "?"), "type": TYPE.get(g("STRUCTURE_TYPE_043B").zfill(2), "other"),
        "size": f"{g('MAIN_UNIT_SPANS_045')} span(s) · {g('STRUCTURE_LEN_MT_049')} m long · {g('TRAFFIC_LANES_ON_028A')} lanes",
        "detour": f"{g('DETOUR_KILOS_019')} km", "status": POSTED.get(g("OPEN_CLOSED_POSTED_041"), g("OPEN_CLOSED_POSTED_041")),
        "load": (f"{g('OPERATING_RATING_064')} t operating rating" if g('OPERATING_RATING_064') not in ("", "0", "0.0") else "no load capacity on file"), "inspected": f"{insp[:2]}/20{insp[2:]}" if insp.isdigit() else "?",
        "every": f"every {g('INSPECT_FREQ_MONTHS_091')} months", "carries": " ".join(g("FACILITY_CARRIED_007").split()),
        "imp_cost": f"${int(cost) / 1000:,.1f}M" if cost.isdigit() and int(cost) > 0 else "—", "imp_year": g("YEAR_OF_IMP_097"),
    }

def raw(sn: str) -> dict:
    r = _rows("select * from derived_bridges where STRUCTURE_NUMBER_008=?", (sn,))
    return r[0] if r else {}
