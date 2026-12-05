"""Clear engineer decisions and drafts before recording a demo. Keeps the Grok cache and the audit trail.
Backs up the database first:  python -m grok_agent.reset_demo"""
import shutil, sqlite3, time
from . import config
src = config.CACHE_DB
bak = f"{src}.bak-{time.strftime('%H%M%S')}"
shutil.copy(src, bak)
con = sqlite3.connect(src)
for t in ("decisions", "work_order_drafts"):
    try: con.execute(f"delete from {t}")
    except sqlite3.OperationalError: pass
con.commit(); con.close()
print("cleared decisions and drafts; backup at", bak)
