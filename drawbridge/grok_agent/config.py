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
    return ROOT / "Grokathon" / "data" / "bridges"
BRIDGES_DIR = _find_data()
SQLITE = Path(os.environ.get("BRIDGES_SQLITE", BRIDGES_DIR / "bridges.sqlite"))
# Our own cache/audit DB, kept separate so we never write into the organizers' file
CACHE_DB = Path(os.environ.get("GROK_CACHE_DB", ROOT / "grok_cache.sqlite"))
XAI_BASE_URL = os.environ.get("XAI_BASE_URL", "https://api.x.ai/v1")
# Leave empty to auto-pick from client.models.list()
TEXT_MODEL = os.environ.get("GROK_MODEL", "")
VISION_MODEL = os.environ.get("GROK_VISION_MODEL", "")
OFFLINE = os.environ.get("GROK_OFFLINE", "") == "1"   # cache only, never call the API
