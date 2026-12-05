"""MCP server: Drawbridge tools for Grok Bot (or any MCP client).

Run:    python -m grok_agent.mcp_server            (HTTP on :8000, endpoint /mcp)
Public: cloudflared tunnel --url http://localhost:8000  ->  add https://<tunnel>/mcp in Grok Bot as a custom server.

Safety:
- Source data is opened read-only. Every tool except draft_work_order is read-only.
- draft_work_order is OFF unless MCP_ALLOW_DRAFTS=1. It only writes a PENDING row; approval needs a named engineer in the app.
- Drafts are rate-limited (MCP_MAX_DRAFTS_PER_HOUR, default 10) and bridge ids are validated.
- Every call is written to the audit log with model and rules version.
"""
import os, re
from fastmcp import FastMCP
from . import agent, engine

ALLOW_DRAFTS = os.environ.get("MCP_ALLOW_DRAFTS", "0") == "1"
MAX_PER_HOUR = int(os.environ.get("MCP_MAX_DRAFTS_PER_HOUR", "10"))
BRIDGE_RX = re.compile(r"^[A-Z]-\d\d-\d{3}$")

mcp = FastMCP("Drawbridge", instructions=agent.SYSTEM + """
Workflow: action_list -> bridge_detail -> (only if the engineer asks) draft_work_order -> tell the engineer to approve it in the Drawbridge app.""")

def _bridge(b: str) -> str:
    b = (b or "").strip().upper()
    if not BRIDGE_RX.match(b):
        raise ValueError("bridge must look like B-16-061 (BR. DEPT. NO.). Call action_list to get valid ids.")
    return b

@mcp.tool(annotations={"readOnlyHint": True})
def action_list(limit: int = 10, tier: str = "", town: str = "") -> list:
    """Read-only. Bridges that need action, ranked. tier: '' | 'Immediate' | 'Spring window' | 'Next budget cycle'. town: optional, e.g. 'Boston'.
    Each row: bridge id, tier, score 0-100, reason, inspector quote, REAL/SIMULATED label."""
    engine.log("Grok Bot (MCP)", "TOOL action_list", "", f"limit={limit} tier={tier} town={town}")
    return agent.run_tool("action_list", {"limit": max(1, min(int(limit), 25)), "tier": tier, "town": town})

@mcp.tool(annotations={"readOnlyHint": True})
def bridge_detail(bridge: str) -> dict:
    """Read-only. One bridge in depth (bridge = BR. DEPT. NO. like 'B-16-061'): flags with source file and page,
    inspector quotes, federal rating history, recent SIMULATED work orders, worst elements."""
    b = _bridge(bridge); engine.log("Grok Bot (MCP)", "TOOL bridge_detail", b, "")
    return agent.run_tool("bridge_detail", {"bridge": b})

@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False})
def draft_work_order(bridge: str, finding_hint: str = "") -> dict:
    """Only when the engineer explicitly asks. Drafts a work order (crew, window with winter limits, cost from real
    2026 bid prices, citation) as PENDING. It cannot approve or send anything; a named engineer approves in the app."""
    if not ALLOW_DRAFTS:
        return {"error": "Drafting is disabled on this server (read-only mode). Ask the engineer to draft it in the Drawbridge app."}
    b = _bridge(bridge)
    if engine.recent_drafts(60) >= MAX_PER_HOUR:
        return {"error": f"Draft limit reached ({MAX_PER_HOUR} per hour). Ask the engineer to review the pending queue first."}
    wo = engine.draft_work_order(b, (finding_hint or "")[:40], requested_by="Grok Bot (MCP)")
    if "error" not in wo:
        wo["next_step"] = "PENDING. A named engineer must approve, edit or reject it in the Drawbridge app (Approvals)."
    return wo

@mcp.tool(annotations={"readOnlyHint": True})
def pending_approvals() -> list:
    """Read-only. Work orders waiting for an engineer."""
    return [{k: w[k] for k in ("draft_id", "bridge", "title", "tier", "crew", "window", "cost_total", "status")} for w in engine.drafts("PENDING")]

@mcp.tool(annotations={"readOnlyHint": True})
def summary_stats() -> dict:
    """Read-only. Portfolio numbers: bridges checked, reports read, urgent findings with no follow-up, flags by check."""
    return agent.summary_stats()

if __name__ == "__main__":
    engine.load_reports(); engine.action_list()
    print(f"Drawbridge MCP on :{os.environ.get('MCP_PORT', 8000)}/mcp · drafts {'ON' if ALLOW_DRAFTS else 'OFF (read-only)'}")
    mcp.run(transport="http", host="127.0.0.1", port=int(os.environ.get("MCP_PORT", 8000)))
