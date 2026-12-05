# Bridge Triage Agent

**Grok Bot Hackathon: Massachusetts Infrastructure, Bridges track (Dec 5, 2026)**

MassDOT's problem: *inspection reports pile up faster than engineers can act on them.*

This agent reads every bridge inspection report (including scanned ones), remembers each bridge's history,
catches findings nobody acted on, ranks what to fix first on six factors, and drafts work orders that an
engineer approves. Grok reads; plain Python rules make the safety decisions.

## How it works
1. **Read**: digital PDFs as text, scanned PDFs with Grok vision. Each finding keeps its page and quote.
2. **Remember**: compare with the prior-cycle report and 1992–2025 rating history.
3. **Check** (`agent/checks.py`):
   - **Silent drop**: ASAP/Immediate or Severe/Critical finding with no work order since the report that could fix it.
   - **A**: a component rating dropped in the last 10 years, no repair work order on that component since.
   - **B** (phantom closure): a repair work order was closed and the next rating on that component still fell.
   - **C**: county flood in the last two years, bridge over water with scour/channel risk, no debris or shoring work order since.
   - **Words vs rating**: inspector calls a component Critical/Severe while it is rated Fair or better.
   - **Data freshness**: report contradicts the federal file, file lags the report, rerating requested, inspection overdue,
     or the report requires a weight-limit posting the federal file does not show (this one forces the Immediate tier).
4. **Rank**: severity, deterioration, storms/scour (incl. live USGS gauges), traffic/detour, crew and season, cost and funding.
5. **Act**: draft work order with crew or contractor, timing window and cost; engineer approves; audit log.

## Run
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export XAI_API_KEY=...                               # Windows: setx XAI_API_KEY "..."
git clone --depth 1 https://github.com/Enlaye/Grokathon.git ../Grokathon
streamlit run app/main.py
```

## Data
Uses the organizers' dataset ([Enlaye/Grokathon](https://github.com/Enlaye/Grokathon), `data/bridges/`) plus public
MassDOT bridge and project layers and the USGS Water Data API.
Every result is labelled in the app: PUBLIC (real records: MassDOT layers, NOAA, USGS, Ashfield reports),
DERIVED (organizers' processed real data: bridge file, rating history, elements, 2026 bid prices) or SIMULATED
(synthetic reports, work orders, crews). The `drawbridge/` folder is a teammate's parallel build with a Grok
tool-calling chat and its own MCP server.

> **Disclaimer:** Hackathon exercise using public and simulated data. Not an official MassDOT inspection or work order.
> Simulated findings are not real conditions of real bridges.

## Demo screenshots

| Action list | Bridge detail | Draft work order |
|---|---|---|
| ![](docs/screenshots/1_action_list.png) | ![](docs/screenshots/2_bridge_detail.png) | ![](docs/screenshots/3_work_order.png) |

Run without a Grok key: the digital reports are parsed directly, scans use their digital twin, and the real Ashfield report uses a hand-verified cached extraction (`data/seeds/`). Set `XAI_API_KEY` and run `python -m agent.extract --refresh` to re-read scans and town reports with Grok.
