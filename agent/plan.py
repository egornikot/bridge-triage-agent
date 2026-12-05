"""Route each finding to a crew and a date, and price it from real 2026 MassDOT bid results.

Routing follows the crew calendar (SIMULATED): in-house crews do joints, deck patching, drains,
railing, bearing cleaning and signs; structural steel, bearing replacement, scour and substructure
concrete go to the on-call contractor. No deck concrete or joint work Dec 1 - Mar 31.
Prices come from DERIVED_unit_costs.csv (553 bid items, low bid unit price).
"""
from __future__ import annotations

from functools import lru_cache

import pandas as pd

from . import data

# (bid item search text, fallback $/unit, unit, conversion from report qty -> bid qty, note)
PRICE_RULES = {
    "steel":    ("STRUCTURAL STEEL REPAIRS", 55.0, "LB", {"EA": 400, "LF": 40}, "~400 lb of steel per member, ~40 lb/ft"),
    "shoring":  ("JACKING AND SHORING", 10000.0, "EA", {"*": 1}, "one shoring setup"),
    "bearing":  ("ANCHOR BOLT CORRECTIVE ACTION AT BEARINGS", 2500.0, "EA", {"EA": 1}, "per bearing"),
    "concrete": ("RAPID HARDENING CEMENTITIOUS", 5000.0, "CY", {"SF": 0.25 / 27, "LF": 1.0 / 27, "SY": 2.25 / 27}, "3 in. deep repair"),
    "riprap":   ("BRIDGE RIPRAP", 85.0, "TON", {"LF": 1.5, "EA": 30, "*": 60}, "~1.5 ton per foot of bank"),
    "joint":    ("SAWING AND SEALING JOINTS", 45.0, "FT", {"LF": 1}, ""),
    "patch":    ("HMA FOR PATCHING", 270.0, "TON", {"SF": 0.25 * 145 / 2000 / 1}, "3 in. HMA patch"),
    "sign":     ("SIGN SUP (NOT GUIDE)", 400.0, "EA", {"EA": 1, "*": 2}, ""),
    "railing":  ("GUARDRAIL", 40.0, "FT", {"LF": 1, "EA": 12}, ""),
}


@lru_cache(maxsize=None)
def unit_price(key: str) -> tuple[float, str, int]:
    text, fallback, unit, _, _ = PRICE_RULES[key]
    u = data.unit_costs()
    m = u[u["item_description"].str.upper().str.contains(text.upper(), regex=False) & (u["unit"] == unit)]
    m = m[m["low_bid_unit"] > 0]
    if len(m):
        return float(m["low_bid_unit"].median()), m.iloc[0]["item_description"], len(m)
    return fallback, f"{text} (fallback estimate)", 0


def work_kind(f: dict) -> str:
    el, d = f.get("element", ""), f.get("description", "").lower()
    if "posting" in d or el in ("Signs", "Load rating"):
        return "sign"
    if "scour" in el.lower() or "channel" in el.lower() or "undermin" in d or "erosion" in d:
        return "riprap"
    if el == "Railing":
        return "railing"
    if el == "Joints":
        return "joint"
    if el == "Bearings":
        return "bearing"
    if el in ("Beams/girders", "Diaphragms"):
        if "paint" in d and "section loss" not in d:
            return "paint"
        return "steel"
    if el == "Wearing surface" or "pothole" in d:
        return "patch"
    if el in ("Deck", "Piers", "Abutments", "Wingwalls", "Culvert barrel"):
        return "concrete"
    return "concrete"


CONTRACT_KINDS = {"steel", "bearing", "riprap", "paint"}


def cost(f: dict) -> dict:
    kind = work_kind(f)
    if kind == "paint":
        return {"kind": kind, "low": None, "high": None, "basis": "No matching 2026 bid item for spot painting; estimate needed."}
    price, item, n = unit_price(kind)
    _, _, unit, conv, note = PRICE_RULES[kind]
    q, u = f.get("qty"), f.get("unit")
    factor = conv.get(u, conv.get("*")) if q else conv.get("*")
    qty = (q or 1) * factor if factor is not None else None
    if qty is None:
        return {"kind": kind, "low": None, "high": None, "basis": f"Quantity not given; {item} at ${price:,.0f}/{unit}."}
    est = qty * price
    if kind == "steel" and f.get("severity") in ("Critical", "Severe"):
        sp, sitem, _ = unit_price("shoring")
        est += sp
        note = (note + "; " if note else "") + f"+ {sitem.title()} ${sp:,.0f}"
    if kind == "concrete" and f.get("component") == "DECK":
        pass
    return {
        "kind": kind, "low": round(est * 0.8, -2), "high": round(est * 1.3, -2),
        "basis": f"{qty:,.1f} {unit} × ${price:,.2f}/{unit} ({item.title()}, median low bid of {n} 2026 MassDOT bid{'s' if n != 1 else ''})"
                 + (f"; {note}" if note else ""),
    }


def _district(sn: str) -> str:
    d = str(data.bridge(sn).get("HIGHWAY_DISTRICT_002", ""))
    return {"06": "D6", "01": "D1"}.get(d, "")


def route(sn: str, f: dict) -> dict:
    """Pick crew and earliest start date for one finding."""
    kind = work_kind(f)
    dist = _district(sn)
    today = data.TODAY
    contract = kind in CONTRACT_KINDS or (kind == "concrete" and f.get("component") in ("SUB", "CULVERT")) \
        or (f.get("severity") == "Critical" and kind != "sign")
    winter = kind in ("joint", "patch") or (kind == "concrete" and f.get("component") == "DECK")
    crews = data.crews()
    crew_rows = crews[crews["CREW"].str.startswith(dist + "-")] if dist else crews.iloc[0:0]
    why = []
    emergency = f.get("severity") == "Critical" or f.get("urgency") == "Immediate"
    if contract:
        cr = crew_rows[crew_rows["CREW"].str.contains("CONTRACTOR")]
        crew = cr.iloc[0]["CREW"] if len(cr) else "District on-call contractor"
        booked = cr.iloc[0]["BOOKED_THROUGH"] if len(cr) else None
        why.append("in-house crews cannot do " + {"steel": "structural steel repair", "bearing": "bearing replacement",
                                                   "riprap": "scour countermeasures", "paint": "steel painting"}.get(kind, "structural concrete"))
    else:
        cr = crew_rows[~crew_rows["CREW"].str.contains("CONTRACTOR")]
        if len(cr):
            cr = cr.sort_values("BOOKED_THROUGH")
            crew, booked = cr.iloc[0]["CREW"], cr.iloc[0]["BOOKED_THROUGH"]
        else:
            crew, booked = "District maintenance crew (no calendar in data)", None
    start = today
    if booked is not None and pd.notna(booked) and booked >= today:
        start = booked + pd.Timedelta(days=1)
        why.append(f"{crew} booked through {booked:%b %d}")
    if emergency and kind != "sign":
        start = today
        why = [w for w in why if "booked through" not in w]
        why.append("Critical/Immediate: emergency call-out, ahead of booked work")
        if kind in ("steel", "concrete"):
            why.append("shore or restrict now, permanent repair after")
    if winter and not emergency:
        if start.month in (12, 1, 2, 3):
            start = pd.Timestamp(year=start.year + (1 if start.month == 12 else 0), month=4, day=1)
            why.append("winter rule: no deck concrete or joint work Dec 1 – Mar 31")
    if kind == "sign":
        why.append("posting signs can go up in winter")
    return {"crew": crew, "start": start, "contract": contract, "winter_blocked": winter and start.month == 4,
            "why": why, "kind": kind}
