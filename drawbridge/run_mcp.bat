@echo off
REM Drawbridge MCP server for Grok Bot on http://localhost:8000/mcp
REM Drafting is ON for the demo (PENDING only, max 10/hour). Set MCP_ALLOW_DRAFTS=0 for read-only.
REM In another window: cloudflared tunnel --url http://localhost:8000  -> add https://<name>.trycloudflare.com/mcp in Grok Bot
cd /d %~dp0
call .venv\Scripts\activate
set MCP_ALLOW_DRAFTS=1
python -m grok_agent.mcp_server
