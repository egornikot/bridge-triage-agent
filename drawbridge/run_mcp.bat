@echo off
REM MCP server for Grok Bot on http://localhost:8000/mcp . Then in another window:
REM   cloudflared tunnel --url http://localhost:8000
REM and add https://<tunnel>.trycloudflare.com/mcp in Grok Bot as a custom server.
cd /d %~dp0
call .venv\Scripts\activate
python -m grok_agent.mcp_server
