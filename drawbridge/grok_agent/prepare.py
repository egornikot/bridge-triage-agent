"""Re-read every report (with Grok if XAI_API_KEY is set) and rebuild the cache.
Usage: python -m grok_agent.prepare [--rules]   (--rules = offline parser only)"""
import sys, time
from . import client, engine, agent
if __name__ == "__main__":
    use = "--rules" not in sys.argv and client.has_key()
    if use:
        print("models:", client.list_models()); print("text:", client.text_model(), "vision:", client.vision_model())
    t = time.time(); reps = engine.load_reports(use_grok=use, refresh=True)
    print(f"{len(reps)} reports in {time.time()-t:.0f}s; scans read by Grok: {sum(1 for r in reps if (r.get('scan_read') or {}).get('findings'))}")
    print(agent.summary_stats())
