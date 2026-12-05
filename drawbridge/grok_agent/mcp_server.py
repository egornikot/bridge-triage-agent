"""MCP server: Drawbridge tools for Grok Bot (or any MCP client).

Run:   python -m grok_agent.mcp_server            (HTTP on :8000, endpoint /mcp)
Public: cloudflared tunnel --url http://localhost:8000   then add https://<tunnel>/mcp in Grok Bot as a custom server.
Read-only on the source data. draft_work_order writes a PENDING row only; approval happens in the Drawbridge app.
"""
import os
from fastmcp import FastMCP
from . import agent, engine

mcp = FastMCP("Drawbridge", instructions=agent.SYSTEM)

@mcp.tool
def action_list(limit: int = 10, tier: str = "", town: str = "") -> list:
    """Ranked bridges that need action: tier (Immediate / Spring window / Next budget cycle), six-factor score, reason, inspector quote, REAL/SIMULATED label."""
    return agent.run_tool("action_list", {"limit": limit, "tier": tier, "town": town})

@mcp.tool
def bridge_detail(bridge: str) -> dict:
    """Everything about one bridge (BR. DEPT. NO. like B-16-061): flags with citations, findings with page and verbatim quote, rating history, recent work orders, worst elements."""
    return agent.run_tool("bridge_detail", {"bridge": bridge})

@mcp.tool
def draft_work_order(bridge: str, finding_hint: str = "") -> dict:
    """Draft a work order: crew or contractor, window (winter limits applied), cost from real 2026 bid prices, citation. Saved as PENDING; an engineer must approve it in the Drawbridge app."""
    wo = engine.draft_work_order(bridge, finding_hint, requested_by="Grok Bot (MCP)")
    return wo

@mcp.tool
def pending_approvals() -> list:
    """Work orders waiting for engineer approval (read-only)."""
    return [{k: w[k] for k in ("draft_id", "bridge", "title", "tier", "crew", "window", "cost_total", "status")} for w in engine.drafts("PENDING")]

@mcp.tool
def summary_stats() -> dict:
    """Portfolio numbers: reports read, findings, urgent findings with no follow-up, flags by check."""
    return agent.summary_stats()

if __name__ == "__main__":
    engine.load_reports()
    mcp.run(transport="http", host="0.0.0.0", port=int(os.environ.get("MCP_PORT", 8000)))
