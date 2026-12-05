<p align="center"><img src="docs/logo.svg" width="72" alt="Drawbridge logo"></p>
<h1 align="center">Drawbridge</h1>
<p align="center"><b>Raise it before it breaks.</b><br>An agent built on Grok that turns the pile of bridge inspection reports into the few decisions a MassDOT engineer has to make today, with the evidence attached.</p>
<p align="center">Grok Bot Hackathon: Massachusetts Infrastructure · Bridges track · Dec 5, 2026<br>Hosted by <a href="https://www.enlaye.com">Enlaye</a> and La French Tech Boston, sponsored by Grok Bot · Team <b>Proxima</b></p>

<p align="center"><b><a href="https://egornikot-bridge-triage-agent-drawbridgeapp-hk9qjx.streamlit.app/">▶ Live app</a></b> · <a href="https://egornikot.github.io/bridge-triage-agent/">Landing page: demo video and deck</a></p>

<p align="center"><img src="drawbridge/screenshots/1-briefing.png" width="900" alt="Drawbridge briefing"></p>

> Hackathon exercise with public data and organizer-provided mock data. Not an official MassDOT inspection, rating or work order.

## The problem

MassDOT District 6 alone has 772 bridges and about 436 inspection reports a year. Statewide, 465 bridges rated "Fair" have at least 25% of a main element in poor or severe condition, and they carry 18 million trips a day. Each bridge is inspected at least every two years, and each inspection is a PDF, some of them scans.
**Reports pile up faster than engineers can act on them.** An urgent finding can sit on page 3 of a PDF while the bridge carries 66,000 vehicles a day,
and a bridge rated "Fair" can hide a beam with severe section loss. Missing one costs more than money: closures, detours and delayed projects.

In the hackathon data alone:

| | |
|---|---|
| **200** real Massachusetts bridges, ratings since 1992 | public data (NBI) |
| **99** inspection reports read, **310** findings with page and quote | mock data + 9 real town reports |
| **24 of 25** bridges with urgent findings got no matching work order within 90 days | mock work orders |
| **11** bridges whose federal rating collapsed, **25** "Fair" bridges hiding decay | public data |

## Who it is for and what it does

The user is the **District Bridge Engineer**. Every morning Drawbridge gives them an inbox, most urgent first:

1. **Every report is read.** Grok vision reads the scanned reports; digital reports are parsed by rules from the page text, and Grok can re-read all of them (`prepare --all`). Each finding keeps its page and the inspector's words, with a link to the page.
2. **Drawbridge checks every bridge** against 33 years of federal ratings, element condition, storms, live weather alerts and stream gauges, and the work orders that followed.
3. **For each bridge the engineer gets** Grok's brief, a recommended action and the evidence: the quote with a highlighted crop of the PDF page, photos, the rating history, the bridge profile (traffic, trucks, age, material, detour, last inspection, federal cost estimate) and the six ranking factors by name.
4. **The engineer decides in one click**: Approve repair, Send inspector, Request load rating, Defer to spring, or Not needed. Or **Ask Grok** about that bridge first.
5. **Everything is signed and logged**: who, when, which model, which rules version and which data. Approved repairs export as work orders (crew, window with winter limits, cost from real 2026 MassDOT bid prices).

Grok reads and explains; plain Python rules make the safety calls; a named engineer decides.

## Grok and Grok Bot

| | |
|---|---|
| **Grok API** (`grok_agent/client.py`) | vision model reads the scanned reports, text model can re-read every report, and a tool-calling agent explains any bridge and answers questions. Every call is cached so the demo never waits on the network. |
| **Grok Bot via MCP** (`grok_agent/mcp_server.py`) | the same tools exposed to Grok Bot: `action_list`, `bridge_detail`, `pending_approvals`, `summary_stats` (read-only) and `draft_work_order` (off by default, PENDING only, 10 per hour). Every call is audited. |

## The data, and how we handle it

| Source | Label in the app | Used for |
|---|---|---|
| National Bridge Inventory 2025 + rating history 1992–2025, element condition (organizers' `DERIVED_*`) | public data | profile, rating collapse, hidden decay, traffic, detour |
| MassDOT 2026 bid prices, MassDOT projects | public data | repair cost, funded projects |
| NOAA storm events, NWS live alerts (api.weather.gov), USGS stream gauges | public data | storm and scour exposure |
| Real town inspection reports (Ashfield, Pittsfield, Plymouth) and their photos | public data | findings, re-rating requests, photos |
| Inspection reports, scanned reports, work orders, crew calendars (organizers' `SIMULATED_*`) | mock data | findings, follow-up checks, scheduling |

What makes it trustworthy:

- **Every claim points to a page.** Quotes come from the page text (Grok's quotes are checked against it), and the app links to the exact page with the quote highlighted.
- **The right bridge.** One bridge number can cover several structures, so reports are joined on BR. DEPT. NO. + B.I.N., and rating history on the structure number used each year.
- **Public and mock data never mix silently.** Every flag, card and audit row carries its label.
- **All 200 bridges, not only those with a PDF.** Rating collapse and hidden decay come from public federal data.
- **Grok Bot gets tools, not the keys.** Read-only by default; drafts are PENDING until a named engineer signs.

## Run it

```bat
cd drawbridge
run.bat
```

`run.bat` creates a virtual environment, installs `requirements.txt`, clones the hackathon data ([Enlaye/Grokathon](https://github.com/Enlaye/Grokathon)) and opens the app at http://localhost:8501.
On macOS or Linux: `pip install -r requirements.txt`, clone Grokathon into `drawbridge/Grokathon`, then `streamlit run app.py`.

- **Grok:** put your key in `drawbridge/.env` as `XAI_API_KEY=...`, then `python -m grok_agent.prepare` (reads the scans with Grok vision and pre-warms the answers). Without a key the app runs on cached reads and the rules engine, and says so.
- **Photos:** `python -m grok_agent.photos 30` downloads aerial images and public photos for the top 30 bridges.
- **Grok Bot:** `run_mcp.bat` starts the MCP server on `http://localhost:8000/mcp`; expose it with `cloudflared tunnel --url http://localhost:8000` and add the `/mcp` URL in Grok Bot as a custom server.
- **Clean demo:** `python -m grok_agent.reset_demo` clears decisions (backs up first).

## Repository

| Path | What |
|---|---|
| `index.html` | start here: demo video, deck and a link to the live app |
| `drawbridge/` | the product: Streamlit app, Grok agent, MCP server |
| `deck/` | the pitch deck; `deck/media/demo.mp4` is the 60-second demo video |
| `docs/logo.svg` | logo |

## Team Proxima

Vladimir Putkov · Egor Nikotin · Elena Riazanova
