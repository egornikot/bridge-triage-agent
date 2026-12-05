"""Drawbridge Grok agent module.

Drop-in Grok layer for the Bridge Triage Agent (Streamlit app):
  reader.py      PDF (digital or scanned) -> findings JSON with page + verbatim quote
  agent.py       chat with tool calling, bridge explanations, draft work orders
  ui.py          render_grok_panel() for Streamlit
  mcp_server.py  same tools over MCP for Grok Bot

Hackathon exercise. Reports, work orders and crews are SIMULATED.
"""
