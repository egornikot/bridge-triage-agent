"""Bridge photos for the engineer: an aerial image of every bridge (Esri World Imagery, no key) and, where one exists,
the nearest public photo on Wikimedia Commons. Run on a machine with internet:  python -m grok_agent.photos [N]
Saves to assets/photos/<BDEPT>_aerial.jpg and <BDEPT>_photo.jpg plus photos.json with credits. Label: public data."""
import json, sys, urllib.parse, urllib.request
from pathlib import Path
from . import data, engine, live

OUT = Path(__file__).resolve().parent.parent / "assets" / "photos"
UA = {"User-Agent": "drawbridge-bridge-triage/0.1 (hackathon prototype)"}

def _get(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()

def aerial(lat, lon, path):
    d = 0.0016  # about 180 m across
    bbox = f"{lon - d * 1.4},{lat - d},{lon + d * 1.4},{lat + d}"
    url = ("https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/MapServer/export?"
           + urllib.parse.urlencode({"bbox": bbox, "bboxSR": 4326, "imageSR": 3857, "size": "900,640", "format": "jpg", "f": "image"}))
    path.write_bytes(_get(url))

def commons(lat, lon, path):
    q = urllib.parse.urlencode({"action": "query", "generator": "geosearch", "ggscoord": f"{lat}|{lon}", "ggsradius": 400,
                                "ggsnamespace": 6, "ggslimit": 10, "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 900, "format": "json"})
    pages = json.loads(_get("https://commons.wikimedia.org/w/api.php?" + q)).get("query", {}).get("pages", {})
    for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
        ii = (p.get("imageinfo") or [{}])[0]
        if not ii.get("thumburl") or not ii["thumburl"].lower().endswith((".jpg", ".jpeg", ".png")): continue
        md = ii.get("extmetadata", {})
        path.write_bytes(_get(ii["thumburl"]))
        return {"title": p.get("title", ""), "page": ii.get("descriptionurl", ""), "artist": (md.get("Artist", {}).get("value") or "")[:120],
                "license": md.get("LicenseShortName", {}).get("value", "")}
    return None

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    OUT.mkdir(parents=True, exist_ok=True)
    meta_p = OUT / "photos.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
    rows = engine.action_list(limit=999)
    order = [r for t in ("Immediate", "Spring window", "Next budget cycle") for r in rows if r["tier"] == t][:n]
    for r in order:
        raw = data.raw(r["sn"]); lat = live.dms(raw.get("LAT_016", "")); lon = live.dms(raw.get("LONG_017", ""), neg=True)
        if lat is None: continue
        m = meta.setdefault(r["bridge"], {"lat": lat, "lon": lon})
        try:
            aerial(lat, lon, OUT / f"{r['bridge']}_aerial.jpg"); m["aerial"] = "Esri World Imagery"
        except Exception as e: print(r["bridge"], "aerial failed", e)
        try:
            c = commons(lat, lon, OUT / f"{r['bridge']}_photo.jpg")
            if c: m["photo"] = c
        except Exception as e: print(r["bridge"], "commons failed", e)
        print(r["bridge"], "aerial" if m.get("aerial") else "-", "photo" if m.get("photo") else "-")
    meta_p.write_text(json.dumps(meta, indent=1))
    print("done:", sum(1 for v in meta.values() if v.get("aerial")), "aerial,", sum(1 for v in meta.values() if v.get("photo")), "street photos")
