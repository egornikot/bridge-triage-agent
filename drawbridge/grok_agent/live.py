"""Live public conditions for a bridge: NWS weather alerts (api.weather.gov) and the nearest USGS stream gauge.
No keys. Cached on disk for 15 minutes; every call fails silently so the demo never breaks. Label: public data."""
import json, math, time, urllib.request
from pathlib import Path
from . import config

CACHE = Path(config.CACHE_DB).with_name("live_cache.json")
UA = {"User-Agent": "drawbridge-bridge-triage (hackathon prototype)", "Accept": "application/geo+json, application/json"}
COUNTY = {"001": "Barnstable", "003": "Berkshire", "005": "Bristol", "007": "Dukes", "009": "Essex", "011": "Franklin", "013": "Hampden",
          "015": "Hampshire", "017": "Middlesex", "019": "Nantucket", "021": "Norfolk", "023": "Plymouth", "025": "Suffolk", "027": "Worcester"}

def _get(url, ttl=900):
    try: c = json.loads(CACHE.read_text())
    except Exception: c = {}
    hit = c.get(url)
    if hit and time.time() - hit["t"] < ttl: return hit["d"]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=8) as r:
            d = json.loads(r.read().decode())
        c[url] = {"t": time.time(), "d": d}
        try: CACHE.write_text(json.dumps(c))
        except Exception: pass
        return d
    except Exception:
        return hit["d"] if hit else None

def dms(v: str, neg=False):
    """NBI lat/long like '42212817' (DDMMSSss) or '071092850' (DDDMMSSss) -> decimal degrees."""
    v = (v or "").strip()
    if not v.isdigit(): return None
    deg_len = len(v) - 6
    d, m, s = int(v[:deg_len]), int(v[deg_len:deg_len + 2]), int(v[deg_len + 2:]) / 100
    x = d + m / 60 + s / 3600
    return -x if neg else x

def alerts(county_code: str) -> list:
    d = _get("https://api.weather.gov/alerts/active?area=MA")
    if not d: return []
    name = COUNTY.get((county_code or "").zfill(3), "")
    out = []
    for f in d.get("features", []):
        p = f.get("properties", {})
        if name and name.lower() in (p.get("areaDesc") or "").lower():
            out.append({"event": p.get("event"), "headline": p.get("headline"), "severity": p.get("severity"), "expires": p.get("expires")})
    return out

def gauge(lat: float, lon: float) -> dict:
    """Nearest active USGS gauge within ~15 km: latest gage height (ft) and discharge (cfs)."""
    if lat is None or lon is None: return {}
    b = f"{lon - 0.15:.3f},{lat - 0.12:.3f},{lon + 0.15:.3f},{lat + 0.12:.3f}"
    d = _get(f"https://waterservices.usgs.gov/nwis/iv/?format=json&bBox={b}&parameterCd=00060,00065&siteStatus=active")
    if not d: return {}
    sites = {}
    for ts in d.get("value", {}).get("timeSeries", []):
        si = ts["sourceInfo"]; code = si["siteCode"][0]["value"]
        g = si["geoLocation"]["geogLocation"]; vals = ts["values"][0]["value"]
        if not vals: continue
        s = sites.setdefault(code, {"site": si["siteName"].title(), "id": code,
                                    "km": round(math.dist((lat, lon * math.cos(math.radians(lat))), (g["latitude"], g["longitude"] * math.cos(math.radians(lat)))) * 111, 1)})
        var = ts["variable"]["variableCode"][0]["value"]
        s["flow_cfs" if var == "00060" else "stage_ft"] = vals[-1]["value"]; s["at"] = vals[-1]["dateTime"][:16].replace("T", " ")
    return min(sites.values(), key=lambda s: s["km"]) if sites else {}

def conditions(profile: dict) -> dict:
    lat = dms(profile.get("LAT_016", "")); lon = dms(profile.get("LONG_017", ""), neg=True)
    return {"lat": lat, "lon": lon, "alerts": alerts(profile.get("COUNTY_CODE_003", "")), "gauge": gauge(lat, lon)}
