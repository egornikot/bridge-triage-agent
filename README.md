# Bridge Triage Agent

**Grok Bot Hackathon: Massachusetts Infrastructure, Bridges track (Dec 5, 2026)**

MassDOT's problem: *inspection reports pile up faster than engineers can act on them.*

This agent reads every bridge inspection report (including scanned ones), remembers each bridge's history,
catches findings nobody acted on, ranks what to fix first on six factors, and drafts work orders that an
engineer approves. Grok reads; plain Python rules make the safety decisions.

## How it works
1. **Read**: digital PDFs as text, scanned PDFs with Grok vision. Each finding keeps its page and quote.
2. **Remember**: compare with the prior-cycle report and 1992–2025 rating history.
3. **Check**: rating drop with no work (A), closed work but no improvement (B), flood without scour follow-up (C),
   urgent finding with no work order, report vs. federal file mismatch.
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
Every result is labelled PUBLIC, DERIVED or SIMULATED.

> **Disclaimer:** Hackathon exercise using public and simulated data. Not an official MassDOT inspection or work order.
> Simulated findings are not real conditions of real bridges.

## Demo screenshots

| Action list | Bridge detail | Draft work order |
|---|---|---|
| ![](docs/screenshots/1_action_list.png) | ![](docs/screenshots/2_bridge_detail.png) | ![](docs/screenshots/3_work_order.png) |

Run without a Grok key: the digital reports are parsed directly, scans use their digital twin, and the real Ashfield report uses a hand-verified cached extraction (`data/seeds/`). Set `XAI_API_KEY` and run `python -m agent.extract --refresh` to re-read scans and town reports with Grok.
