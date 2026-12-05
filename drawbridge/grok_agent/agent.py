"""Grok agent: tool calling over the Drawbridge engine.

Same tool set is exposed to Grok Bot through mcp_server.py. Without a key the agent runs
an offline planner over the same tools, and says so in every answer.
"""
import json, re
from . import client, engine, data

SYSTEM = """You are Drawbridge, an assistant for MassDOT and town bridge engineers.
Your job: turn the pile of inspection reports into a short, ranked, cited action list the engineer can approve.
Rules:
- Use the tools. Never invent bridges, ratings, quotes, prices or work orders.
- Cite every claim: report file and page, or the data file. Quote the inspector verbatim when you have a quote.
- Every flag has a label. In answers say "public data" for REAL (NBI ratings, element data, bid prices, NOAA, real town
  reports) and "mock data" for SIMULATED (hackathon reports, work orders, crews). Never call mock data real.
- Bridge ids are BR. DEPT. NO. like B-16-061. If unsure which bridge, call action_list or ask; never guess an id.
- You only draft work orders (status PENDING). Only an engineer can approve them, in the Drawbridge app.
- Safety, closure, posting or "is it safe" questions: never answer yes or no. Show the evidence (quotes, ratings,
  labels) and say that the responsible licensed engineer decides.
- If a page number is unknown, cite the file only; never write "p. unknown".
- Be brief: plain sentences, no hype. Lead with the answer."""

ASK_BRIDGE = ("I am the district bridge engineer deciding on {b} today. Drawbridge recommends: {rec}. Call bridge_detail for {b}. In under 150 words: "
              "what is wrong, whether you agree that {rec} is the best option (if not, say which and why), "
              "then the evidence as bullets: each inspector quote with file and page, rating changes with years, maintenance history. "
              "Say which facts are mock data. The engineer decides.")

TOOLS = [
    {"type": "function", "function": {"name": "action_list",
        "description": "Read-only. Bridges that need action, ranked: tier (Immediate / Spring window / Next budget cycle), six-factor score 0-100, main reason, inspector quote, REAL/SIMULATED label. Start here for 'what first' questions.",
        "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "default": 10},
                       "tier": {"type": "string", "enum": ["Immediate", "Spring window", "Next budget cycle", ""]},
                       "town": {"type": "string", "description": "optional town filter"}}}}},
    {"type": "function", "function": {"name": "bridge_detail",
        "description": "Read-only. One bridge in depth: every flag with source file and page, inspector quotes, federal rating history, recent (SIMULATED) work orders, worst elements, MassDOT projects.",
        "parameters": {"type": "object", "properties": {"bridge": {"type": "string", "description": "BR. DEPT. NO. like B-16-061"}}, "required": ["bridge"]}}},
    {"type": "function", "function": {"name": "draft_work_order",
        "description": "Only when the engineer asks for a work order. Drafts one for a flagged bridge (crew or contractor, window with winter limits, cost from real 2026 MassDOT bid prices, citation) and saves it as PENDING. It never approves anything: only a named engineer can, in the Drawbridge app.",
        "parameters": {"type": "object", "properties": {"bridge": {"type": "string"},
                       "finding_hint": {"type": "string", "description": "optional: which finding, e.g. 'scour' or 'beam'"}}, "required": ["bridge"]}}},
    {"type": "function", "function": {"name": "summary_stats",
        "description": "Read-only. Portfolio numbers: bridges checked, reports read, findings, urgent findings with no follow-up, flags by check.",
        "parameters": {"type": "object", "properties": {}}}},
]

def _slim_rank(r):
    return {k: r[k] for k in ("bridge", "town", "name", "tier", "score", "adt", "lowest_rating", "reason", "quote", "label")} | {
        "factors": r["factors"], "checks": sorted({f["check"] for f in r["flags"]})}

def run_tool(name, args):
    args = args or {}
    if name == "action_list":
        rows = engine.action_list(limit=999)
        if args.get("tier"): rows = [r for r in rows if r["tier"] == args["tier"]]
        if args.get("town"): rows = [r for r in rows if args["town"].lower() in (r["town"] or "").lower()]
        return [_slim_rank(r) for r in rows[: int(args.get("limit") or 10)]]
    if name == "bridge_detail":
        d = engine.bridge_detail(args["bridge"])
        if "error" in d: return d
        return {"profile": d["profile"], "tier": d["rank"] and d["rank"]["tier"], "score": d["rank"] and d["rank"]["score"],
                "flags": d["rank"]["flags"] if d["rank"] else [], "rating_history": d["rating_history"][-8:],
                "recent_work_orders_SIMULATED": d["work_orders"][-10:],
                "findings": [dict(f, report=r["file"], label=r["label"]) for r in d["reports"] if r["cycle"] == "current" for f in r["findings"]][:20],
                "worst_elements_DERIVED": d["worst_elements"][:5]}
    if name == "draft_work_order":
        return engine.draft_work_order(args["bridge"], args.get("finding_hint", ""), requested_by="Grok agent")
    if name == "summary_stats":
        return summary_stats()
    return {"error": f"unknown tool {name}"}

def summary_stats():
    reps = engine.load_reports(); rows = engine.action_list(limit=999)
    cur = [r for r in reps if r["cycle"] == "current"]
    urgent_bridges = {r["sn"] for r in cur if r["label"] == "SIMULATED" and any(f["urgency"] in ("ASAP", "Immediate") for f in r["findings"])}
    silent = {r["sn"] for r in rows if any(f["check"] == "Silent drop" and f["label"] == "SIMULATED" for f in r["flags"])}
    from collections import Counter
    return {"bridges_checked": 200, "reports_read": len(reps), "reports_joined": sum(1 for r in reps if r.get("sn")), "current_reports": len(cur), "findings": sum(len(r["findings"]) for r in cur),
            "bridges_with_urgent_findings": len(urgent_bridges), "of_which_no_followup_in_90_days": len(urgent_bridges & silent),
            "bridges_flagged": len(rows), "tiers": dict(Counter(r["tier"] for r in rows)),
            "flags_by_check": dict(Counter(f["check"] for r in rows for f in r["flags"])),
            "note": "Reports and work orders are SIMULATED (hackathon data); bridges and ratings are real NBI."}

def ask(question: str, history: list = None, max_steps: int = 6):
    """Returns (answer_text, trace). trace = list of tool calls for the UI and the audit log."""
    engine.log("engineer", "ASKED", "", question[:200])
    trace = []
    msgs = [{"role": "system", "content": SYSTEM}] + (history or []) + [{"role": "user", "content": question}]
    try:
        for _ in range(max_steps):
            m = client.chat(msgs, tools=TOOLS)
            msgs.append(m)
            if not m.get("tool_calls"):
                engine.log("Grok agent", "ANSWERED", "", (m["content"] or "")[:300] + f" · tools: {[t['tool'] for t in trace]}")
                return m["content"], trace
            for tc in m["tool_calls"]:
                name = tc["function"]["name"]; args = json.loads(tc["function"]["arguments"] or "{}")
                res = run_tool(name, args); trace.append({"tool": name, "args": args})
                msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(res, default=str)[:12000]})
        return "Stopped after too many tool steps.", trace
    except Exception as e:  # Offline, timeout, HTTP error: never crash the demo
        ans = offline_answer(question, trace)
        if not isinstance(e, client.Offline):
            ans = f"_Grok call failed ({type(e).__name__}); answering from the rules engine._\n\n" + ans
        engine.log("rules engine", "ANSWERED", "", ans[:300], model="offline rules engine")
        return ans, trace

# ---------------- offline planner (no Grok) ----------------
def offline_answer(q: str, trace: list) -> str:
    head = "_Offline mode: Grok is not connected, so this answer comes from the rules engine, not from Grok._\n\n"
    b = re.search(r"\b([A-Z])-?(\d\d)-?(\d{3})\b", q.upper())
    if b and re.search(r"draft|work order|наряд|fix|почин", q, re.I):
        bridge = f"{b.group(1)}-{b.group(2)}-{b.group(3)}"
        wo = run_tool("draft_work_order", {"bridge": bridge}); trace.append({"tool": "draft_work_order", "args": {"bridge": bridge}})
        if "error" in wo: return head + wo["error"]
        cost = f"${wo['cost_total']:,}" if wo["cost_total"] else "not estimated"
        return head + (f"Drafted **{wo['title']}** for {wo['bridge']} ({wo['tier']}).\n\n"
                       f"- Crew: {wo['crew']} (SIMULATED calendar), window {wo['window']}. {wo['winter_note']}\n"
                       f"- Cost: {cost}. {wo['cost_note']}\n- Because: {wo['because']}\n"
                       + (f"- Inspector: “{wo['quote']}” ({wo['cite']})\n" if wo['quote'] else f"- Source: {wo['cite']}\n")
                       + "\nStatus PENDING. Approve, edit or reject it in the Approvals tab.")
    if b:
        bridge = f"{b.group(1)}-{b.group(2)}-{b.group(3)}"
        d = run_tool("bridge_detail", {"bridge": bridge}); trace.append({"tool": "bridge_detail", "args": {"bridge": bridge}})
        if "error" in d: return head + d["error"]
        p = d["profile"]
        lines = [f"**{bridge}**, {p['FACILITY_CARRIED_007'].strip()} over {p['FEATURES_DESC_006A'].strip()}, {p['TOWN']}. "
                 f"{d['tier'] or 'No action flagged'}{(', score ' + str(d['score'])) if d['score'] else ''}. ADT {p['ADT_029']}. Ratings in the federal file: deck {p['DECK_COND_058']}, super {p['SUPERSTRUCTURE_COND_059']}, sub {p['SUBSTRUCTURE_COND_060']}."]
        from .engine import SEV
        for f in sorted(d["flags"], key=lambda x: (-SEV.get(x["severity"], 0), x["label"] != "REAL"))[:6]:
            lines.append(f"- **{f['check']}** ({f['label']}): {f['text']}" + (f" “{f['quote']}”" if f["quote"] else "") + f" [{f['source']}]")
        return head + "\n".join(lines)
    if re.search(r"how many|stat|сколько|numbers|summary", q, re.I):
        s = run_tool("summary_stats", {}); trace.append({"tool": "summary_stats", "args": {}})
        return head + (f"{s['reports_read']} reports read, {s['findings']} findings in the current cycle. "
                       f"{s['bridges_with_urgent_findings']} bridges have ASAP or Immediate findings; on {s['of_which_no_followup_in_90_days']} of them no emergency, shoring, posting or structural work order followed within 90 days (SIMULATED work orders). "
                       f"{s['bridges_flagged']} bridges flagged: {s['tiers']}.")
    town = next((t for t in ("Boston", "Cambridge", "Somerville", "Ashfield", "Cheshire", "Pittsfield") if t.lower() in q.lower()), "")
    rows = run_tool("action_list", {"limit": 5, "town": town}); trace.append({"tool": "action_list", "args": {"limit": 5, "town": town}})
    out = [f"Top {len(rows)} bridges to act on first{' in ' + town if town else ''}:"]
    for i, r in enumerate(rows, 1):
        out.append(f"{i}. **{r['bridge']}** {r['town']}, {r['name']} ({r['tier']}, score {r['score']}, {r['label']}). {r['reason']}"
                   + (f" Inspector: “{r['quote']}”" if r["quote"] else ""))
    out.append("\nAsk me to draft a work order for any of them; an engineer approves it in the app.")
    return head + "\n".join(out)
