"""Live public data with an offline snapshot: USGS river gauges and the MassDOT project table.

Every call falls back to data/seeds/external.json, so the demo never depends on the venue Wi-Fi.
"""
from __future__ import annotations

import json
from functools import lru_cache

import requests

from . import data

PROJECTS_URL = "https://gis.massdot.state.ma.us/arcgis/rest/services/Projects/ProjectTable/FeatureServer/1/query"
USGS_URL = "https://api.waterdata.usgs.gov/ogcapi/v0/collections/latest-continuous/items"


@lru_cache(maxsize=1)
def seeds() -> dict:
    p = data.SEEDS / "external.json"
    return json.loads(p.read_text()) if p.exists() else {}


_DISK = data.SEEDS / "massdot_projects.json"  # real query results, refreshed when missing


def _disk() -> dict:
    return json.loads(_DISK.read_text()) if _DISK.exists() else {}


@lru_cache(maxsize=None)
def projects_for(bdept: str, live: bool = True) -> dict:
    """MassDOT projects whose description names this bridge (cached on disk after the first live call)."""
    cached = _disk().get("projects", {}).get(bdept)
    if cached is not None:
        return cached
    res = _projects_live(bdept) if live else None
    if res is not None:
        d = _disk()
        d.setdefault("projects", {})[bdept] = res
        data.CACHE.mkdir(parents=True, exist_ok=True)
        _DISK.write_text(json.dumps(d, indent=1))
        return res
    s = seeds().get("projects", {})
    if bdept in s:
        return {"source": "snapshot of MassDOT project table (Dec 5, 2026)", "projects": s[bdept]}
    return {"source": "not checked (offline)", "projects": None}


def _projects_live(bdept: str) -> dict | None:
    if True:
        try:
            r = requests.get(PROJECTS_URL, params={
                "where": f"UPPER(Descriptn) LIKE '%{bdept}%'", "outFields": "Project,Location,Descriptn,Proj_Type,"
                "Status,EstimatedTotalContractCost,ScheduledAdDate,DesignStatus,Program", "f": "json"}, timeout=6)
            feats = r.json().get("features")
            if feats is not None:
                return {"source": "MassDOT project table (live query, Dec 5, 2026)",
                        "projects": [f["attributes"] for f in feats]}
        except Exception:
            pass
    return None


@lru_cache(maxsize=None)
def gauge_for(bdept: str, live: bool = True) -> dict | None:
    site = seeds().get("gauge_for_bdept", {}).get(bdept)
    if not site:
        return None
    g = dict(seeds().get("usgs", {}).get(site, {}), site=site, source="snapshot (Dec 5, 2026)")
    if live:
        try:
            r = requests.get(USGS_URL, params={"monitoring_location_id": f"USGS-{site}", "parameter_code": "00060",
                                               "f": "json"}, timeout=6)
            feats = r.json().get("features") or []
            if feats:
                g["latest_cfs"] = float(feats[0]["properties"]["value"])
                g["source"] = "live USGS (latest); peak/median from snapshot"
        except Exception:
            pass
    if g.get("peak_cfs") and g.get("median_cfs"):
        g["peak_ratio"] = round(g["peak_cfs"] / g["median_cfs"], 1)
    return g
