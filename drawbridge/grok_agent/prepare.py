"""Build the cache before the demo so nothing calls the API cold on stage.
  python -m grok_agent.prepare            digital reports by the deterministic parser, 10 scans by Grok vision,
                                          plus the three demo questions (recommended, ~$1)
  python -m grok_agent.prepare --all      every report through Grok (~$2-4)
  python -m grok_agent.prepare --rules    offline only, no API calls"""
import sys, time
from . import client, engine, agent
from .agent import ASK_BRIDGE
if __name__ == "__main__":
    online = client.has_key() and "--rules" not in sys.argv
    mode = True if (online and "--all" in sys.argv) else ("scans" if online else False)
    if online:
        print("text:", client.text_model(), "vision:", client.vision_model())
    t = time.time(); reps = engine.load_reports(use_grok=mode, refresh=True)
    print(f"{len(reps)} reports in {time.time()-t:.0f}s; scans read by Grok: {sum(1 for r in reps if (r.get('scan_read') or {}).get('findings'))}")
    engine.action_list(refresh=True)
    if online:
        top = [(r["bridge"], engine.ACTIONS[engine.recommend(r)][0]) for r in engine.action_list(limit=8)]
        top += [(r["bridge"], engine.ACTIONS[engine.recommend(r)][0]) for r in engine.action_list(limit=999) if r["bridge"] in ("A-13-020", "B-16-061")]
        for q in ["Which bridges need action first, and why?", "What does the inspector say about A-13-020?"] + [ASK_BRIDGE.format(b=b, rec=rec) for b, rec in dict(top).items()]:
            a, tr = agent.ask(q); print("Q:", q, "| tools:", [x["tool"] for x in tr], "|", a[:160].replace("\n", " "))
    print(agent.summary_stats())
