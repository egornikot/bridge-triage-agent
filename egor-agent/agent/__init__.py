"""Bridge Triage Agent: read inspection reports, check them against the record, rank, draft work orders."""
import os as _os
from pathlib import Path as _Path

_env = _Path(__file__).resolve().parent.parent / ".env"
if _env.exists():
    for _line in _env.read_text().splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.split("=", 1)
            _os.environ.setdefault(_k.strip(), _v.strip())
