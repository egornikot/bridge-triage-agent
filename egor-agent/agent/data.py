"""Load the organizers' bridge dataset (Enlaye/Grokathon, data/bridges) once and expose lookups.

Every table keeps its provenance label from the file name: PUBLIC, DERIVED or SIMULATED.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("GROKATHON_DATA", REPO_ROOT.parent / "Grokathon" / "data" / "bridges")).resolve()
CACHE = REPO_ROOT / "data" / "cache"
SEEDS = REPO_ROOT / "data" / "seeds"
TODAY = pd.Timestamp(os.environ.get("TRIAGE_TODAY", "2026-12-05"))

# Massachusetts county FIPS -> name (NBI item 3), used to match NOAA storm zones.
MA_COUNTIES = {
    "001": "BARNSTABLE", "003": "BERKSHIRE", "005": "BRISTOL", "007": "DUKES", "009": "ESSEX",
    "011": "FRANKLIN", "013": "HAMPDEN", "015": "HAMPSHIRE", "017": "MIDDLESEX", "019": "NANTUCKET",
    "021": "NORFOLK", "023": "PLYMOUTH", "025": "SUFFOLK", "027": "WORCESTER",
}


def _read(name: str, **kw) -> pd.DataFrame:
    path = DATA / name
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Clone https://github.com/Enlaye/Grokathon next to this repo "
            "or set GROKATHON_DATA to its data/bridges folder."
        )
    return pd.read_csv(path, dtype=str, keep_default_na=False, **kw)


def bdept_of(structure_number: str) -> str:
    s = structure_number
    return f"{s[0]}-{s[1:3]}-{s[3:6]}"


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def bridges() -> pd.DataFrame:
    df = _read("DERIVED_bridges.csv")
    df["BDEPT"] = df["STRUCTURE_NUMBER_008"].map(bdept_of)
    df["BIN"] = df["STRUCTURE_NUMBER_008"].str[6:9]
    df["COUNTY"] = df["COUNTY_CODE_003"].map(MA_COUNTIES).fillna("")
    for c in ["ADT_029", "DETOUR_KILOS_019", "PERCENT_ADT_TRUCK_109", "TOTAL_IMP_COST_096", "YEAR_BUILT_027"]:
        df[c + "_N"] = df[c].map(_num)

    def lat(v):
        v = v.zfill(8)
        return int(v[:2]) + int(v[2:4]) / 60 + int(v[4:]) / 100 / 3600

    def lon(v):
        v = v.zfill(9)
        return -(int(v[:3]) + int(v[3:5]) / 60 + int(v[5:]) / 100 / 3600)

    df["LAT"] = df["LAT_016"].map(lat)
    df["LON"] = df["LONG_017"].map(lon)
    return df


def bridge(structure_number: str) -> dict:
    df = bridges()
    row = df[df["STRUCTURE_NUMBER_008"] == structure_number]
    return row.iloc[0].to_dict() if len(row) else {}


def find_structure(bdept: str, bin_: str | None = None) -> str | None:
    df = bridges()
    m = df[df["BDEPT"] == bdept]
    if bin_:
        m2 = m[m["BIN"] == bin_]
        if len(m2):
            m = m2
    return m.iloc[0]["STRUCTURE_NUMBER_008"] if len(m) else None


@lru_cache(maxsize=1)
def work_orders() -> pd.DataFrame:
    df = _read("SIMULATED_work_orders.csv")
    df["DATE_OPENED"] = pd.to_datetime(df["DATE_OPENED"], errors="coerce")
    df["DATE_CLOSED"] = pd.to_datetime(df["DATE_CLOSED"], errors="coerce")
    return df


def work_orders_for(structure_number: str) -> pd.DataFrame:
    w = work_orders()
    return w[w["STRUCTURE_NUMBER_008"] == structure_number].sort_values("DATE_OPENED")


@lru_cache(maxsize=1)
def rating_history() -> pd.DataFrame:
    df = _read("DERIVED_rating_history.csv")
    keep = ["NBI_YEAR", "CURRENT_STRUCTURE_NUMBER_008", "DECK_COND_058", "SUPERSTRUCTURE_COND_059",
            "SUBSTRUCTURE_COND_060", "CHANNEL_COND_061", "CULVERT_COND_062", "DATE_OF_INSPECT_090"]
    df = df[keep].copy()
    df["NBI_YEAR"] = df["NBI_YEAR"].astype(int)
    return df


def history_for(structure_number: str) -> pd.DataFrame:
    h = rating_history()
    return h[h["CURRENT_STRUCTURE_NUMBER_008"] == structure_number].sort_values("NBI_YEAR")


@lru_cache(maxsize=1)
def elements() -> pd.DataFrame:
    return _read("DERIVED_elements.csv")


def elements_for(structure_number: str) -> pd.DataFrame:
    e = elements()
    e = e[e["STRUCTURE_NUMBER_008"] == structure_number].copy()
    for c in ["TOTAL_QTY", "CS1_GOOD", "CS2_FAIR", "CS3_POOR", "CS4_SEVERE"]:
        e[c] = pd.to_numeric(e[c], errors="coerce").fillna(0)
    return e


@lru_cache(maxsize=1)
def storms() -> pd.DataFrame:
    df = _read("PUBLIC_storm_events.csv")
    df["BEGIN"] = pd.to_datetime(df["BEGIN_DATE_TIME"], format="%d-%b-%y %H:%M:%S", errors="coerce")
    return df


def floods_for_county(county: str) -> pd.DataFrame:
    s = storms()
    if not county:
        return s.iloc[0:0]
    m = s["EVENT_TYPE"].str.contains("Flood", case=False) & s["CZ_NAME"].str.upper().str.contains(county)
    return s[m].sort_values("BEGIN")


@lru_cache(maxsize=1)
def crews() -> pd.DataFrame:
    df = _read("SIMULATED_crews_calendar.csv")
    df["BOOKED_THROUGH"] = pd.to_datetime(df["BOOKED_THROUGH"], errors="coerce")
    return df


@lru_cache(maxsize=1)
def unit_costs() -> pd.DataFrame:
    df = _read("DERIVED_unit_costs.csv")
    for c in ["office_estimate_unit", "low_bid_unit", "avg_other_bids_unit"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def report_dirs() -> dict[str, Path]:
    d = DATA / "docs"
    return {
        "current": d / "SIMULATED_inspection_reports",
        "prior": d / "SIMULATED_inspection_reports_prior",
        "scanned": d / "SIMULATED_scanned",
        "public": d / "PUBLIC_inspection_reports",
    }
