import os
from pathlib import Path

def _load_dotenv():
    # Minimal .env loader so the key never has to be typed into a shell or chat.
    for p in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
_load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
# Path to the hackathon repo folder data/bridges (has bridges.sqlite and docs/)
def _find_data():
    for var in ("BRIDGES_DIR", "GROKATHON_DATA"):
        if os.environ.get(var):
            return Path(os.environ[var])
    for c in (ROOT / "Grokathon" / "data" / "bridges", ROOT / "data" / "bridges", ROOT.parent / "Grokathon" / "data" / "bridges",
              ROOT.parent.parent / "Grokathon" / "data" / "bridges"):
        if (c / "bridges.sqlite").exists():
            return c
    target = ROOT / "Grokathon" / "data" / "bridges"
    _download_data(target)
    return target

def _download_data(target):
    # Hosted demo (e.g. Streamlit Cloud): fetch Enlaye/Grokathon data/bridges once if it is not on disk.
    if (target / "bridges.sqlite").exists() or os.environ.get("NO_DATA_DOWNLOAD") == "1":
        return
    import io, tarfile, urllib.request
    url = "https://codeload.github.com/Enlaye/Grokathon/tar.gz/refs/heads/main"
    try:
        with urllib.request.urlopen(url, timeout=300) as r:
            data = r.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
            for m in tf.getmembers():
                parts = m.name.split("/", 1)
                if len(parts) == 2 and parts[1].startswith("data/bridges/") and (m.isfile() or m.isdir()):
                    m.name = parts[1]
                    tf.extract(m, target.parent.parent, filter="data") if hasattr(tarfile, "data_filter") else tf.extract(m, target.parent.parent)
    except Exception as e:
        print("Could not download hackathon data:", e)
BRIDGES_DIR = _find_data()
SQLITE = Path(os.environ.get("BRIDGES_SQLITE", BRIDGES_DIR / "bridges.sqlite"))
# Our own cache/audit DB, kept separate so we never write into the organizers' file
CACHE_DB = Path(os.environ.get("GROK_CACHE_DB", ROOT / "grok_cache.sqlite"))
XAI_BASE_URL = os.environ.get("XAI_BASE_URL", "https://api.x.ai/v1")
# Leave empty to auto-pick from client.models.list()
TEXT_MODEL = os.environ.get("GROK_MODEL", "")
VISION_MODEL = os.environ.get("GROK_VISION_MODEL", "")
OFFLINE = os.environ.get("GROK_OFFLINE", "") == "1"   # cache only, never call the API
