# Drawbridge app

See the [main README](../README.md) for the problem, the data and how it works.

```bat
run.bat            :: app on http://localhost:8501
run_mcp.bat        :: MCP server for Grok Bot on http://localhost:8000/mcp
```

| Module | What |
|---|---|
| `app.py` | Streamlit UI: inbox, Grok's brief, evidence, photos, profile, live conditions, history, ranking factors, decisions, audit |
| `grok_agent/reader.py` | Grok reads reports (vision for scans); quotes checked against the page |
| `grok_agent/engine.py` | checks, six-factor ranking, recommendation, work order drafts, decisions, audit log |
| `grok_agent/agent.py` | tool-calling Grok agent (same tools as the MCP server) |
| `grok_agent/mcp_server.py` | MCP server for Grok Bot, read-only by default |
| `grok_agent/live.py` | NWS alerts and nearest USGS gauge, cached |
| `grok_agent/prepare.py` | pre-warm Grok reads and answers before a demo |
