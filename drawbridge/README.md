# Drawbridge · Bridge Triage Agent with Grok

**Who it's for:** MassDOT district and town bridge engineers. **Bottleneck:** inspection reports pile up faster than engineers can read them, so urgent findings sit in PDFs with no work order.
**What it does:** reads every report (scans too, via Grok vision), remembers each bridge's history, catches findings nobody acted on, ranks what to fix first on six visible factors, and drafts work orders (crew, window, cost from real 2026 bids, citation) that an engineer approves. Every question, draft and decision goes to an audit log.

> Hackathon exercise with public and SIMULATED data. Not an official MassDOT inspection or work order.

## Run (Windows)
1. Double-click `run.bat` (needs Python 3.10+ and git). It installs packages, clones the hackathon data repo into `Grokathon/`, and opens the app.
2. Grok: put your key from console.x.ai into `.env` → `XAI_API_KEY=...`. Then `python -m grok_agent.prepare` reads the 10 scans with Grok vision and caches the demo answers (`--all` sends every report through Grok).
   Without a key everything runs offline: deterministic parser + rules, labelled "Offline mode" in every agent answer.

## Grok Bot (agentic)
1. `run_mcp.bat` → MCP server on `http://localhost:8000/mcp`. Read-only tools `action_list`, `bridge_detail`, `pending_approvals`, `summary_stats`; `draft_work_order` only with `MCP_ALLOW_DRAFTS=1` (set in run_mcp.bat), PENDING only, max 10 per hour, ids validated, every call audited.
2. `cloudflared tunnel --url http://localhost:8000` → add `https://<name>.trycloudflare.com/mcp` in Grok Bot as a custom server (chat: "add a custom server", or Settings → Plugins).
3. Ask Grok Bot: "Which bridges need action first, and why?" → "Draft a work order for B-16-061". The draft appears in the app's **Approvals** tab as PENDING. Only the engineer approves.
Read-only on source data. Shut the tunnel after judging.

## How it decides (Grok reads, Python makes the safety calls)
| Step | What | Source |
|---|---|---|
| Read | findings with page + verbatim quote; quotes are checked against the page text | reports (SIMULATED + 6 real Ashfield) |
| Remember | prior-cycle report diff, NBI rating history 1992-2025 | DERIVED |
| Check | **Silent drop** (ASAP/Immediate, no emergency/shoring/posting/structural WO in 90 days) · **A** rating drop, no repair · **B** repair closed, rating still fell · **C** flood, no scour follow-up · **Data freshness** report vs federal file, re-rating requested | work orders SIMULATED, NOAA PUBLIC |
| Rank | severity, deterioration, storms/scour, traffic/detour, crew/season, cost/funding; weights adjustable; Critical always first | |
| Act | crew by skill + winter limits (Dec 1-Mar 31) + booked-through, cost from 2026 MassDOT bid tabs | crews SIMULATED, prices DERIVED |

Current run (offline rules; reports and work orders are SIMULATED hackathon data): all 200 bridges checked; 99 reports (97 joined on BR. DEPT. NO. + B.I.N.), 310 current findings; 25 bridges have ASAP/Immediate findings, on 24 of them no matching work order followed within 90 days (SIMULATED work orders). Extra checks on real data for all 200: rating collapse (e.g. G-11-008 superstructure 5→2) and hidden deterioration (Fair with a structural element ≥25% poor/severe). Every flag is labelled REAL, SIMULATED or REAL + SIMULATED; the audit log stores model, rules version and provenance; approval needs a named P.E.

## Files
`app.py` Streamlit UI · `grok_agent/engine.py` checks, ranking, drafts, approvals, audit · `grok_agent/reader.py` Grok report reader (text + vision, JSON, cache) · `grok_agent/agent.py` tool-calling agent · `grok_agent/mcp_server.py` Grok Bot connector · `screenshots/`.
