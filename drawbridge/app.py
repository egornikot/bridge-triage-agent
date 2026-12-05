"""Drawbridge · team Proxima. Morning briefing for a MassDOT District Bridge Engineer:
Grok reads every inspection report, checks 200 bridges, and puts the few decisions that matter today in front of one person.

Run:  streamlit run app.py
Hackathon exercise with public and SIMULATED data. Not an official MassDOT inspection or work order.
"""
import base64, html, json
from pathlib import Path
import pandas as pd
import streamlit as st
from grok_agent import agent, client, config, data, engine, inventory

st.set_page_config(page_title="Drawbridge", page_icon="🌉", layout="wide", initial_sidebar_state="collapsed")
ASSETS = Path(__file__).parent / "assets"
REPO_DOCS = "https://github.com/Enlaye/Grokathon/blob/main/data/bridges/"

def _font(name, fam):
    p = ASSETS / name
    if not p.exists(): return ""
    return f"@font-face{{font-family:'{fam}';src:url(data:font/woff2;base64,{base64.b64encode(p.read_bytes()).decode()}) format('woff2');font-weight:100 900;}}"

st.markdown("<style>" + _font("Geist-Variable.woff2", "Geist") + _font("GeistMono-Variable.woff2", "Geist Mono") + """
:root{--bg:#060a12;--panel:#0d1626;--panel2:#111d31;--line:rgba(255,255,255,.08);--ink:#e7edf5;--mute:#8b98ab;--blue:#4cb8f0;--deep:#1d6fa8;--real:#58d39b;--sim:#e9c46a;--hot:#ff6b6b}
html,body,[class*="css"],.stMarkdown,p,li,label,input,textarea,button{font-family:'Geist',-apple-system,'Segoe UI',sans-serif!important}
.stMarkdown p,li{font-size:16px}
h1,h2,h3,h4{font-family:'Geist'!important;color:#fff;letter-spacing:-.02em;font-weight:600}
header[data-testid="stHeader"]{display:none} footer{display:none}
.stApp{background:radial-gradient(1200px 600px at 85% -10%,rgba(29,111,168,.28),transparent 60%),radial-gradient(900px 500px at -10% 110%,rgba(76,184,240,.10),transparent 60%),var(--bg)}
.block-container{padding:1.4rem 2.6rem 4rem;max-width:1500px}
@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(88,211,155,.6)}70%{box-shadow:0 0 0 9px rgba(88,211,155,0)}100%{box-shadow:0 0 0 0 rgba(88,211,155,0)}}
@keyframes sweep{from{background-position:200% 0}to{background-position:-200% 0}}
@keyframes grow{from{width:0}}
.rise{animation:rise .7s cubic-bezier(.2,.7,.2,1) both}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;margin-bottom:6px}
.logo{font-weight:650;font-size:32px;color:#fff;letter-spacing:-.03em}
.logo b{color:var(--blue);font-weight:650}
.who{font-family:'Geist Mono';font-size:12.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--mute)}
.lede{font-size:20px;color:#c9d4e2;max-width:68ch;margin:6px 0 2px;line-height:1.4}
.status{font-family:'Geist Mono';font-size:12.5px;color:var(--mute);display:flex;gap:10px;align-items:center;margin-top:6px}
.dot{width:9px;height:9px;border-radius:50%;background:var(--real);display:inline-block;animation:pulse 2s infinite}
.dot.off{background:var(--mute);animation:none}
.eyebrow{font-family:'Geist Mono';font-size:12.5px;letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin:4px 0 10px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:18px 0 10px}
.kpi{background:linear-gradient(180deg,rgba(255,255,255,.04),rgba(255,255,255,.01));border:1px solid var(--line);border-radius:18px;padding:18px 20px}
.kpi .n{font-weight:650;font-size:42px;line-height:1;color:#fff;letter-spacing:-.03em}
.kpi .n.hot{color:var(--blue)}
.kpi .l{font-size:14.5px;color:var(--mute);margin-top:8px;line-height:1.35}
.msg{display:flex;gap:14px;background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:18px 20px 14px;margin:0 0 4px}
.msg.imm{border-color:rgba(76,184,240,.35);box-shadow:0 0 0 1px rgba(76,184,240,.08),0 18px 40px -24px rgba(76,184,240,.45)}
.av{flex:0 0 40px;height:40px;border-radius:12px;background:linear-gradient(135deg,#fff,#7fd0ff);color:#060a12;font-weight:750;display:flex;align-items:center;justify-content:center;font-size:18px}
.mh{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.mh .nm{font-weight:650;color:#fff}.mh .tm{font-family:'Geist Mono';font-size:12px;color:var(--mute)}
.title{font-size:21px;font-weight:600;color:#fff;margin:6px 0 2px;letter-spacing:-.015em}
.sub{font-family:'Geist Mono';font-size:12.5px;color:var(--mute)}
.body{font-size:16px;color:#d3dce8;margin-top:8px;line-height:1.5}
.quote{font-size:18px;line-height:1.4;color:#fff;border-left:2px solid var(--blue);padding:2px 0 2px 14px;margin:12px 0 8px}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}
.chip{font-family:'Geist Mono';font-size:11.5px;letter-spacing:.04em;padding:4px 10px;border-radius:99px;border:1px solid var(--line);color:#c9d4e2;background:rgba(255,255,255,.03)}
.pill{display:inline-block;font-family:'Geist Mono';font-size:11px;letter-spacing:.1em;text-transform:uppercase;padding:3px 9px;border-radius:99px;margin-right:6px;vertical-align:middle;border:1px solid}
.p-REAL{color:var(--real);border-color:rgba(88,211,155,.4)}.p-SIM{color:var(--sim);border-color:rgba(233,196,106,.4);border-style:dashed}.p-MIX{color:#c7b8ff;border-color:rgba(199,184,255,.4)}
.t-Immediate{background:#fff;color:#060a12;border-color:#fff}.t-Spring{color:var(--blue);border-color:rgba(76,184,240,.5)}.t-Next{color:var(--mute);border-color:var(--line)}
.rec{margin-top:12px;font-size:14.5px;color:var(--mute)}.rec b{color:#fff}
.src{font-family:'Geist Mono';font-size:12px;color:var(--mute)}.src a{color:var(--blue);text-decoration:none}
.side{background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:18px 20px;margin-bottom:14px}
.step{display:flex;gap:12px;align-items:flex-start;padding:9px 0;border-bottom:1px solid var(--line);font-size:14.5px;color:#c9d4e2}
.step:last-child{border-bottom:none}
.ck{flex:0 0 20px;height:20px;border-radius:6px;background:rgba(88,211,155,.15);color:var(--real);display:flex;align-items:center;justify-content:center;font-size:12px}
.step b{color:#fff}
.done{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid var(--line);font-size:14.5px}
.done .a{color:#fff;font-weight:600}.done .d{font-family:'Geist Mono';font-size:12px;color:var(--mute)}
.strip{display:flex;gap:28px;flex-wrap:wrap;font-size:15px;color:var(--mute);margin:4px 0 16px}.strip b{color:#fff;font-size:18px}
.best{margin-top:14px;background:linear-gradient(135deg,rgba(76,184,240,.14),rgba(76,184,240,.03));border:1px solid rgba(76,184,240,.3);border-radius:14px;padding:12px 16px}
.best .k{font-family:'Geist Mono';font-size:11.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--blue)}
.best .v{font-size:22px;font-weight:650;color:#fff;margin-top:2px}.best .w{font-size:14.5px;color:#c9d4e2;margin-top:2px}
.rs{font-size:15px;color:#c9d4e2;padding:5px 0;border-bottom:1px solid var(--line)}.rs b{color:#fff}.rs span{color:var(--mute);font-size:12.5px}
.rs .rn{display:inline-block;width:118px;color:var(--mute);font-size:13px}.rs em{font-style:normal;color:var(--hot);margin-left:10px;font-weight:600}
.tiles{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.tile{background:rgba(255,255,255,.03);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.tile .k{font-family:'Geist Mono';font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--mute)}
.tile .v{font-size:19px;font-weight:600;color:#fff;margin-top:4px;letter-spacing:-.01em}.tile .n{font-size:13px;color:var(--mute);margin-top:2px}
.ev{display:flex;gap:12px;padding:9px 0;border-bottom:1px solid var(--line)}.evk{flex:0 0 96px;font-family:'Geist Mono';font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--blue);padding-top:3px}
.evt{color:#fff;font-size:14.5px}
.fx{display:grid;grid-template-columns:200px 1fr 44px 52px;gap:10px;align-items:center;padding:7px 0;font-size:14.5px;color:#c9d4e2}
.fb{height:8px;border-radius:8px;background:rgba(255,255,255,.06);overflow:hidden}.fb i{display:block;height:100%;border-radius:8px;background:linear-gradient(90deg,#1d6fa8,#4cb8f0);animation:grow 1s cubic-bezier(.2,.7,.2,1) both}
.fx b{color:#fff;text-align:right}.fx em{font-style:normal;color:var(--mute);font-family:'Geist Mono';font-size:12px}
.bar{height:6px;border-radius:6px;background:linear-gradient(90deg,var(--deep),var(--blue));animation:grow 1.2s cubic-bezier(.2,.7,.2,1) both}
.arg{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:18px 20px;height:100%}
.arg h4{margin:4px 0 8px;font-size:19px}.arg p{color:#c9d4e2;font-size:15px;line-height:1.5;margin:0}
.arg .ev{font-family:'Geist Mono';font-size:12px;color:var(--blue);margin-top:10px}
div[data-baseweb="tab-list"]{gap:6px;border-bottom:none;background:rgba(255,255,255,.035);border:1px solid var(--line);border-radius:14px;padding:5px;width:fit-content}
div[data-baseweb="tab-highlight"],div[data-baseweb="tab-border"]{display:none}
button[data-baseweb="tab"]{border-radius:10px!important;padding:6px 14px!important;height:auto!important}
button[data-baseweb="tab"][aria-selected="true"]{background:rgba(76,184,240,.16)!important}
button[data-baseweb="tab"] p{font-size:15px!important;font-weight:500}
.msg{backdrop-filter:blur(8px);background:linear-gradient(180deg,rgba(17,29,49,.92),rgba(13,22,38,.92))!important}
.av{border-radius:50%!important;flex:0 0 34px!important;height:34px!important;font-size:15px!important}
.stButton>button{border-radius:12px;border:1px solid var(--line);background:rgba(255,255,255,.03);color:#e7edf5;font-weight:500;transition:all .18s ease}
.stButton>button:hover{border-color:var(--blue);color:#fff;transform:translateY(-1px);background:rgba(76,184,240,.08)}
.stButton>button[kind="primary"]{background:linear-gradient(135deg,#ffffff,#bfe6ff);color:#060a12;border:none;font-weight:650}
.stButton>button[kind="primary"]:hover{color:#060a12;box-shadow:0 10px 24px -10px rgba(76,184,240,.7)}
[data-testid="stMetricValue"]{color:#fff}

/* ---- modern pass ---- */
.block-container{padding:1.1rem 2.4rem 4rem;max-width:1380px}
div[role="tablist"]{gap:4px!important;background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:999px;padding:4px;width:fit-content;margin-bottom:10px}
[role="tablist"] [role="tab"]{border-radius:999px!important;padding:7px 16px!important;margin:0!important;border:none!important;background:transparent;transition:background .2s}
[role="tablist"] [role="tab"][aria-selected="true"]{background:#fff!important}
[role="tablist"] [role="tab"][aria-selected="true"] p{color:#060a12!important;font-weight:600}
[role="tablist"] [role="tab"] p{margin:0!important}
.react-aria-SelectionIndicator{display:none!important}
div[data-baseweb="tab-highlight"],div[data-baseweb="tab-border"]{display:none!important}
div[role="radiogroup"]{gap:6px!important}
div[role="radiogroup"] label{background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:999px;padding:6px 14px!important;margin:0!important}
div[role="radiogroup"] label:has(input:checked){background:rgba(76,184,240,.16);border-color:rgba(76,184,240,.5)}
div[role="radiogroup"] label > div:first-child{display:none}
.stButton>button{border-radius:999px!important;min-height:40px;font-size:14.5px!important}
.stTextInput input{border-radius:12px!important}
.msg{padding:22px 24px 18px!important;border-radius:22px!important}
.msg .av{display:none!important}
.mh .nm{font-family:'Geist Mono';font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--blue)!important;background:rgba(76,184,240,.12);padding:3px 8px;border-radius:6px}
.title{font-size:24px!important;margin-top:10px!important}
.strip{gap:10px!important}
.strip span{background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:999px;padding:7px 14px}
.strip b{font-size:15px!important;margin-right:4px}
.logo{font-size:28px!important}
.lede{font-size:17px!important;color:var(--mute)!important}
.who{font-size:11px!important}

/* ---- shell ---- */
.block-container{max-width:1720px!important;padding:0 2rem 4rem!important}
.topbar{display:flex;justify-content:space-between;align-items:center;padding:14px 4px 14px;margin:0 0 18px;border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:10px;font-weight:650;font-size:20px;color:#fff;letter-spacing:-.02em}
.disc{font-family:"Geist Mono";font-size:11px;color:var(--mute);text-align:center;line-height:1.6}
.acct{display:flex;align-items:center;gap:12px}.who2{text-align:right}.nm2{color:#fff;font-weight:600;font-size:14.5px}.rl2{color:var(--mute);font-size:12.5px}
.ava{width:36px;height:36px;border-radius:50%;background:linear-gradient(135deg,#1d6fa8,#4cb8f0);color:#fff;font-weight:650;display:flex;align-items:center;justify-content:center;font-size:13.5px}
.navh{font-family:'Geist Mono';font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--mute);margin:14px 4px 8px}
[class*="st-key-nav_"] button{justify-content:flex-start!important;border:none!important;background:transparent!important;border-radius:10px!important;min-height:38px;padding-left:12px!important}
[class*="st-key-nav_"] button p{font-size:15px!important;color:#c9d4e2}
[class*="st-key-nav_"] button[kind="primary"]{background:rgba(76,184,240,.14)!important;box-shadow:none!important}
[class*="st-key-nav_"] button[kind="primary"] p{color:#fff!important;font-weight:600}
[class*="st-key-nav_"] button:hover{background:rgba(255,255,255,.05)!important;transform:none!important}
.navnote{margin:22px 4px 14px;font-size:13.5px;color:var(--mute);line-height:1.9;border-top:1px solid var(--line);padding-top:14px}.navnote b{color:#fff}
[class*="st-key-row_"] button{justify-content:flex-start!important;text-align:left!important;border-radius:14px!important;min-height:64px;padding:10px 14px!important;background:rgba(255,255,255,.025)!important;border:1px solid var(--line)!important}
[class*="st-key-row_"] button p{font-size:14px!important;color:var(--mute);text-align:left;line-height:1.45}
[class*="st-key-row_"] button p strong{color:#fff;font-size:15px}
[class*="st-key-row_"] button[kind="primary"]{background:linear-gradient(135deg,rgba(76,184,240,.20),rgba(76,184,240,.06))!important;border-color:rgba(76,184,240,.55)!important;box-shadow:none!important}
[class*="st-key-row_"] button[kind="primary"] p{color:#c9e9fb!important}
[class*="st-key-row_"] button:hover{transform:none!important;border-color:rgba(76,184,240,.4)!important}
[class*="st-key-hide_"]{display:none!important}
[class*="st-key-row_"] button div,[class*="st-key-nav_"] button div{justify-content:flex-start!important;text-align:left!important;width:100%}
[class*="st-key-row_"] button [data-testid="stMarkdownContainer"],[class*="st-key-nav_"] button [data-testid="stMarkdownContainer"]{width:100%}
.dhead{margin:2px 0 14px}.meta2{font-family:'Geist Mono';font-size:12.5px;color:var(--mute);letter-spacing:.04em}
.dtitle{font-size:34px!important;margin:6px 0 10px!important;padding:0!important;line-height:1.15!important}
.brief{background:linear-gradient(180deg,rgba(17,29,49,.95),rgba(13,22,38,.95));border:1px solid var(--line);border-radius:22px;padding:22px 24px;margin-bottom:16px}
.bh{display:flex;align-items:center;gap:10px;font-family:'Geist Mono';font-size:11.5px;letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin-bottom:6px}
</style>""", unsafe_allow_html=True)

import re as _re
def plain(x):
    """Judges see 'public data' and 'mock data', never the internal REAL/SIMULATED labels (file names untouched)."""
    t = str(x if x is not None else "").replace("SIMULATED_work_orders", "mock_work_orders").replace("SIMULATED_crews", "mock_crews")
    t = _re.sub(r"\bREAL \+ SIMULATED\b", "public + mock data", t)
    t = _re.sub(r"\bSIMULATED\b(?!_)", "mock data", t)
    t = _re.sub(r"\bsimulated\b(?!_)", "mock", t)
    t = _re.sub(r"\bPUBLIC\b(?!_)", "public data", t)
    return _re.sub(r"\bREAL\b(?!_)", "public data", t)
def esc(x): return html.escape(plain(x))
def pill(label):
    cls = "p-REAL" if label == "REAL" else ("p-SIM" if label == "SIMULATED" else "p-MIX")
    return f'<span class="pill {cls}">{esc(label)}</span>'
def tpill(t): return f'<span class="pill t-{t.split()[0]}">{esc(t)}</span>'

@st.cache_data(show_spinner="Grok is reading the reports and checking 200 bridges…")
def boot():
    engine.load_reports(); engine.action_list()
    return agent.summary_stats(), inventory.sources(), inventory.reports(), inventory.cleaning()
STATS, SOURCES, REPORT_ROWS, CLEANING = boot()
REPORTS = engine.load_reports()

def src_link(source):
    s = esc(source).replace(" p.unknown", "").replace(" p. unknown", "")
    for r in REPORTS:
        if r["file"] in source:
            page = next((t[2:] for t in source.split() if t.startswith("p.") and t[2:].isdigit()), "1")
            s = s.replace(esc(r["file"]), f'<a href="{REPO_DOCS}{r["path"].replace(chr(92), "/")}#page={page}" target="_blank">{esc(r["file"])}</a>', 1)
    return f'<div class="src">↗ {s}</div>'

WHY = {"repair": "the inspector asked for it and nothing was done", "rating": "the inspector or the federal file puts load capacity in question",
       "inspect": "the data disagrees with the last report, so eyes on site first", "defer": "no structural urgency, the spring window is cheaper"}
recommend = engine.recommend

ROWS = engine.action_list(weights=engine.WEIGHTS, limit=999)
live = client.has_key() and not config.OFFLINE
model = ""
if live:
    try: model = client.text_model()
    except Exception: live = False

# ---------------- app shell: top bar, left nav, inbox list, detail pane ----------------
LOGO = """<svg width="30" height="30" viewBox="0 0 32 32" fill="none"><defs><linearGradient id="lg" x1="0" y1="0" x2="32" y2="32"><stop stop-color="#ffffff"/><stop offset="1" stop-color="#4cb8f0"/></linearGradient></defs>
<rect width="32" height="32" rx="9" fill="url(#lg)"/><path d="M6 24h20" stroke="#060a12" stroke-width="2.2" stroke-linecap="round"/>
<path d="M9 24V12M23 24V12" stroke="#060a12" stroke-width="2.2" stroke-linecap="round"/><path d="M9 15l6.2-5.5M23 15l-6.2-5.5" stroke="#060a12" stroke-width="2.2" stroke-linecap="round"/></svg>"""
ENG = st.session_state.setdefault("eng", "Demo Engineer, P.E.")
initials = "".join(w[0] for w in ENG.replace(",", " ").split()[:2]).upper()
st.markdown(f"""<div class="topbar"><div class="brand">{LOGO}<span>Drawbridge</span></div>
<div class="disc">Hackathon exercise · public data + organizer mock data · not an official MassDOT inspection or work order<br>AI: {('Grok ' + esc(model)) if live else 'Grok cached reads + rules engine (offline)'} · {esc(engine.RULES_VERSION)}</div><div class="acct"><div class="who2"><div class="nm2">{esc(ENG)}</div><div class="rl2">District Bridge Engineer · MassDOT District 6</div></div><div class="ava">{esc(initials)}</div></div></div>""", unsafe_allow_html=True)

decided = {d["bridge"]: d for d in engine.decisions()}
queue = [r for r in ROWS if r["bridge"] not in decided]
imm = [r for r in queue if r["tier"] == "Immediate"]
TIERQ = {"now": "Immediate", "spring": "Spring window", "budget": "Next budget cycle"}
VIEW = st.session_state.setdefault("view", "now")
nav, main = st.columns([1, 5.4], gap="large")
with nav:
    st.markdown('<div class="navh">Review</div>', unsafe_allow_html=True)
    for key, label, n in [("now", "Act now", len(imm)), ("spring", "Spring window", sum(r["tier"] == "Spring window" for r in queue)),
                          ("budget", "Budget cycle", sum(r["tier"] == "Next budget cycle" for r in queue)), ("decided", "Decided", len(decided))]:
        if st.button(f"{label}  ·  {n}", key=f"nav_{key}", type="primary" if VIEW == key else "secondary", width="stretch"):
            st.session_state["view"] = key; st.rerun()
    st.markdown('<div class="navh">Workspace</div>', unsafe_allow_html=True)
    for key, label in [("ask", "Ask Grok"), ("data", "Data sources"), ("audit", "Audit trail")]:
        if st.button(label, key=f"nav_{key}", type="primary" if VIEW == key else "secondary", width="stretch"):
            st.session_state["view"] = key; st.rerun()
    st.markdown(f"""<div class="navnote"><b>{STATS['reports_read']}</b> reports read overnight<br><b>200</b> bridges checked<br><b>{STATS['of_which_no_followup_in_90_days']}</b> urgent findings never acted on <i>(mock data)</i></div>""", unsafe_allow_html=True)
    with st.popover("Account", width="stretch"):
        new = st.text_input("Sign decisions as", value=ENG, help="Every decision is signed with this name in the audit trail.")
        if new != ENG and len(new.strip()) >= 5: st.session_state["eng"] = new.strip(); st.rerun()

def box(v):
    """Render into the main pane when v is the current view, else into a hidden container."""
    return main.container() if VIEW == v else st.container(key=f"hide_{v}")
T = [None, box("data"), box("bridge"), box("ask"), box("audit")]

# ---------------- 0. briefing ----------------
@st.cache_data(show_spinner=False)
def page_crop(path: str, page: int, quote: str):
    """The cited page, cropped around the quote and highlighted. Scans (no text layer) show the top of the page."""
    import fitz
    try:
        doc = fitz.open(Path(config.BRIDGES_DIR) / path); pg = doc[max(0, min(int(page), len(doc)) - 1)]
        frag = quote.split(": ", 1)[-1][:38].strip()
        hits = pg.search_for(frag) if frag else []
        R = pg.rect
        if hits:
            for h in hits: pg.add_highlight_annot(h)
            clip = fitz.Rect(R.x0 + 18, max(R.y0, hits[0].y0 - 110), R.x1 - 18, min(R.y1, hits[0].y1 + 150))
        else:
            clip = fitz.Rect(R.x0, R.y0, R.x1, R.y0 + R.height * 0.42)
        return pg.get_pixmap(dpi=120, clip=clip).tobytes("png")
    except Exception:
        return None

def evidence(r):
    """Quote flag -> (report row, page, quote)."""
    qf = next((f for f in r["flags"] if f["quote"]), None)
    if not qf: return None
    rep = next((x for x in REPORTS if x["file"] in qf["source"]), None)
    page = next((t[2:] for t in qf["source"].split() if t.startswith("p.") and t[2:].isdigit()), "1")
    return (rep, int(page), qf) if rep else None

def rating_story(sn):
    """'Superstructure 7 (1997) → 5 (2019) → 2 (2025)' for each part that changed. Public NBI data."""
    rows = data.rating_history(sn); out = []
    for col, name in [("DECK_COND_058", "Deck"), ("SUPERSTRUCTURE_COND_059", "Superstructure"), ("SUBSTRUCTURE_COND_060", "Substructure")]:
        seq = []
        for h in rows:
            v = str(h.get(col) or "").strip()
            if v.isdigit() and (not seq or seq[-1][0] != v): seq.append((v, h["NBI_YEAR"]))
        if len(seq) > 1:
            steps = " → ".join(f"<b>{v}</b> <span>({y})</span>" for v, y in seq[-4:])
            drop = int(seq[0][0]) - int(seq[-1][0])
            out.append(f'<div class="rs"><span class="rn">{name}</span>{steps}{"<em>−" + str(drop) + "</em>" if drop > 0 else ""}</div>')
    if not out: return ""
    return '<div class="src" style="margin:10px 0 4px">Federal condition ratings, 9 = excellent · public data</div>' + "".join(out)

def passport_html(sn):
    P = data.passport(sn)
    if not P: return ""
    tiles = [("Traffic", P["traffic"], P["traffic_note"]), ("Built", P["built"], "rebuilt " + P["rebuilt"]),
             ("Structure", P["material"], P["type"]), ("Size", P["size"].split(" · ")[1], P["size"].split(" · ")[0] + " · " + P["size"].split(" · ")[2]),
             ("Detour if closed", P["detour"], P["status"]), ("Last inspected", P["inspected"], P["every"] + " · " + P["load"]),
             ("Federal improvement estimate", P["imp_cost"], "target year " + P["imp_year"]), ("Carries", P["carries"], "public NBI 2025 record")]
    return '<div class="tiles">' + "".join(f'<div class="tile"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div><div class="n">{esc(n)}</div></div>' for k, v, n in tiles) + "</div>"

def history_html(r):
    out = []
    for rep in sorted((x for x in REPORTS if x.get("sn") == r["sn"]), key=lambda x: x.get("inspection_date") or "", reverse=True)[:4]:
        n = len(rep.get("findings") or [])
        out.append(("Inspection", f'{esc(rep.get("inspection_date") or "")} · {esc((rep.get("inspection_type") or "").lower())} report', f'{n} findings · {esc(plain(rep["label"]))}'))
    for w in data.work_orders(r["sn"])[-5:][::-1]:
        out.append(("Work order", f'{esc(w["DATE_OPENED"])} · {esc(w["WORK_TYPE"])}', f'{esc(w["CATEGORY"])} · {esc(w["STATUS"])} · mock data'))
    d = decided.get(r["bridge"])
    if d: out.insert(0, ("Decision", f'{esc(engine.ACTIONS[d["action"]][0])}', esc(d["engineer"])))
    if not out: return '<div class="src">No reports or work orders on file.</div>'
    return "".join(f'<div class="ev"><span class="evk">{k}</span><div><div class="evt">{t}</div><div class="src">{n}</div></div></div>' for k, t, n in out) + rating_story(r["sn"])

FACTOR_NAMES = {"severity": "Severity of the findings", "deterioration": "Condition getting worse", "storms_scour": "Storms and scour exposure",
                "traffic_detour": "Traffic and detour length", "crew_season": "Crew wait and winter season", "cost_funding": "No funded project yet"}
def factors_html(r):
    rows = "".join(f'<div class="fx"><span>{FACTOR_NAMES.get(k, k)}</span><div class="fb"><i style="width:{max(3, int(v * 100))}%"></i></div><b>{v:.2f}</b><em>× {engine.WEIGHTS.get(k, 0):.2f}</em></div>'
                   for k, v in r["factors"].items())
    return f'<div class="src" style="margin-bottom:8px">Six visible factors, 0–1, times their weight = score {r["score"]}/100. Critical findings always go first.</div>{rows}'

BTN = {"repair": "✓ Approve repair", "inspect": "⌖ Send inspector", "rating": "⚖ Load rating", "defer": "◷ Defer to spring", "dismiss": "✕ Not needed"}
def live_html(sn):
    try:
        from grok_agent import live as LV
        c = LV.conditions(data.raw(sn))
    except Exception:
        return '<div class="src">Live feeds unavailable right now.</div>'
    out = []
    if c["alerts"]:
        out += [f'<div class="ev"><span class="evk">NWS alert</span><div><div class="evt">{esc(a["event"])}</div><div class="src">{esc(a["headline"] or "")}</div></div></div>' for a in c["alerts"][:3]]
    else:
        out.append('<div class="ev"><span class="evk">NWS alerts</span><div><div class="evt">No active weather alerts for this county</div><div class="src">api.weather.gov · live</div></div></div>')
    g = c["gauge"]
    if g:
        out.append(f'<div class="ev"><span class="evk">USGS gauge</span><div><div class="evt">{esc(g["site"])} · {g["km"]} km away</div>'
                   f'<div class="src">stage {esc(g.get("stage_ft", "—"))} ft · flow {esc(g.get("flow_cfs", "—"))} cfs · {esc(g.get("at", ""))} · waterservices.usgs.gov</div></div></div>')
    else:
        out.append('<div class="ev"><span class="evk">USGS gauge</span><div><div class="evt">No active stream gauge within 15 km</div><div class="src">waterservices.usgs.gov</div></div></div>')
    return '<div class="src" style="margin-bottom:6px">Live public data, refreshed every 15 minutes</div>' + "".join(out)

PHOTOS = ASSETS / "photos"
def photos_for(bridge):
    """Any image in assets/photos named <BDEPT>_*.jpg/png, with credits from photos.json if present."""
    try: meta = json.loads((PHOTOS / "photos.json").read_text())
    except Exception: meta = {}
    m = meta.get(bridge, {}) if isinstance(meta, dict) else {}
    files = sorted(p for p in PHOTOS.glob(f"{bridge}_*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    def cap(p):
        if "aerial" in p.name: return "Aerial view · Esri World Imagery · public data"
        for f in (m.get("files") or []):
            if isinstance(f, dict) and f.get("file") == p.name:
                return " · ".join(x for x in (f.get("caption") or f.get("title"), f.get("source"), f.get("credit") or f.get("license")) if x)
        ph = m.get("photo") or {}
        if "photo" in p.name and ph: return f"{ph.get('title', '').replace('File:', '')} · Wikimedia Commons · {ph.get('license', '')}"
        return "Photo · " + p.stem.split("_", 1)[-1].replace("_", " ")
    return [(p, cap(p)) for p in files]

def detail(r):
    top = r["primary"]; rec = recommend(r); ev = evidence(r); dec = decided.get(r["bridge"])
    _raw = data.raw(r["sn"]); closed = (_raw.get("OPEN_CLOSED_POSTED_041") or "").strip() == "K"
    closed_note = '<div class="body" style="color:#ff9b9b;margin-bottom:6px"><b>Closed to traffic</b> in the 2025 federal file. A load rating sets the repair and reopening plan.</div>' if closed else ""
    st.markdown(f"""<div class="dhead rise"><div class="meta2">{esc(r['bridge'])} · {esc(r['town'])} · {r['adt'] or '?':,} vehicles a day</div>
<h1 class="dtitle">{esc(r['name'].title())}</h1><div>{tpill(r['tier'])}{pill(top['label'])}{'<span class="pill" style="color:#ff6b6b;border-color:rgba(255,107,107,.5)">Closed · NBI 2025</span>' if closed else ''}</div></div>
<div class="brief rise" style="animation-delay:.08s"><div class="bh">{LOGO.replace('width="30" height="30"', 'width="22" height="22"')}<span>Finding · Drawbridge rules on public + mock data</span></div>{closed_note}
<div class="body"><b style="color:#fff">{esc(top['check'])}.</b> {esc(top['text'])}</div>{src_link(top['source'])}
<div class="best"><div class="k">Recommended</div><div class="v">{esc(engine.ACTIONS[rec][0])}</div><div class="w">Because {WHY[rec]}. Priority {r['score']}/100.</div></div></div>""", unsafe_allow_html=True)
    if dec:
        st.markdown(f'<div class="best" style="margin:12px 0">Decided: <b>{esc(engine.ACTIONS[dec["action"]][0])}</b> by {esc(dec["engineer"])} at {esc(dec["ts"][11:16])}{" · due " + esc(dec["due"]) if dec["due"] else ""}</div>', unsafe_allow_html=True)
    else:
        cols = st.columns([1.25, 1.2, 1.1, 1.25, 1.05, 1.1])
        for c, key in zip(cols, ["repair", "inspect", "rating", "defer", "dismiss"]):
            if c.button(BTN[key], key=f"{key}-{r['sn']}", type="primary" if key == rec else "secondary", width="stretch", help=engine.ACTIONS[key][1]):
                if key == "repair":
                    st.session_state["confirm"] = r["sn"]; st.rerun()
                try:
                    res = engine.act(f"{r['bridge']} {r['sn'][6:9]}", key, ENG)
                    st.session_state["toast"] = f"{res.get('action', key)} · {r['bridge']}" + (f" · due {res['due']}" if res.get("due") else "") + " · signed and logged"
                except ValueError as e:
                    st.session_state["toast"] = str(e)
                st.session_state.pop("sel", None); st.rerun()
        if cols[5].button("✦ Ask Grok", key=f"ask-{r['sn']}", width="stretch", help="Talk it through with Grok before you decide"):
            st.session_state["ask_open"] = r["sn"]
    if st.session_state.get("confirm") == r["sn"] and not dec:
        wo = engine.draft_work_order(f"{r['bridge']} {r['sn'][6:9]}", requested_by=f"briefing · {ENG}")
        with st.container(border=True):
            if "error" in wo:
                st.warning(wo["error"])
            else:
                lines = "".join(f"<tr><td>{esc(l['item'].title())}</td><td>{l['qty']:,} {esc(l['unit'])}</td><td>${l['unit_price']:,.0f}</td><td><b>${l['total']:,}</b></td></tr>" for l in wo["cost_lines"])
                cost = "$" + format(wo["cost_total"], ",") if wo["cost_total"] else "no bid-price estimate"
                st.markdown(f"""<div class="eyebrow">Review before you sign · work order draft</div><div class="title" style="margin-top:0">{esc(wo['title'])}</div>
<div class="tiles" style="margin-top:10px"><div class="tile"><div class="k">Crew</div><div class="v">{esc(wo['crew'])}</div><div class="n">{('pulled off booked work for the emergency (booked through ' + esc(wo['crew_booked_through']) + ')') if (wo['tier'] == 'Immediate' and str(wo['crew_booked_through'] or '') > wo['window'][:10]) else ('booked through ' + esc(wo['crew_booked_through']))} · mock data</div></div>
<div class="tile"><div class="k">Window</div><div class="v">{esc(wo['window'])}</div><div class="n">{esc(wo['winter_note'] or 'no winter restriction')}</div></div>
<div class="tile"><div class="k">Cost</div><div class="v">{cost}</div><div class="n">{esc(wo['cost_note'])}</div></div>
<div class="tile"><div class="k">Cites</div><div class="v" style="font-size:15px">{esc(wo['cite'])}</div><div class="n">{esc(wo['flag_label'])}</div></div></div>
<table style="width:100%;margin-top:10px;font-size:14px;color:#c9d4e2">{lines}</table>""", unsafe_allow_html=True)
                k1, k2, _ = st.columns([1.3, 1, 3])
                if k1.button(f"Sign as {ENG}", key=f"sign-{r['sn']}", type="primary", width="stretch"):
                    res = engine.act(f"{r['bridge']} {r['sn'][6:9]}", "repair", ENG)
                    st.session_state["toast"] = f"Work order signed · {r['bridge']}" + (f" · starts {res['due']}" if res.get("due") else "")
                    st.session_state.pop("confirm", None); st.session_state.pop("sel", None); st.rerun()
                if k2.button("Cancel", key=f"cancel-{r['sn']}", width="stretch"):
                    st.session_state.pop("confirm", None); st.rerun()
    if st.session_state.get("ask_open") == r["sn"]:
        with st.container(border=True):
            cache = st.session_state.setdefault("ask_cache", {})
            if r["bridge"] not in cache:
                with st.spinner(f"Grok is reviewing {r['bridge']}…"):
                    try: cache[r["bridge"]] = agent.ask(agent.ASK_BRIDGE.format(b=r["bridge"], rec=engine.ACTIONS[recommend(r)][0]))
                    except Exception: cache[r["bridge"]] = (agent.offline_answer(r["bridge"], []), [])
            a, tr = cache[r["bridge"]]
            st.markdown(plain(a))
            fq = st.text_input("Follow-up", key=f"fq-{r['sn']}", placeholder=f"Ask Grok anything about {r['bridge']}…", label_visibility="collapsed")
            if fq:
                k2 = r["bridge"] + "|" + fq
                if k2 not in cache:
                    with st.spinner("Grok is checking…"):
                        try: cache[k2] = agent.ask(f"About bridge {r['bridge']}: {fq}")
                        except Exception: cache[k2] = (agent.offline_answer(fq, []), [])
                st.markdown(plain(cache[k2][0]))
    pics = photos_for(r["bridge"])
    t_ev, t_ph, t_pf, t_lv, t_hi, t_wh = st.tabs(["Evidence", f"Photos · {len(pics)}", "Bridge profile", "Live conditions", "History", "Why it ranks here"])
    with t_ph:
        if pics:
            pc = st.columns(2, gap="medium")
            for i, (pth, cp) in enumerate(pics[:6]):
                with pc[i % 2]:
                    st.image(str(pth), width="stretch")
                    st.markdown(f'<div class="src" style="margin:-4px 0 14px">{esc(cp)}</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="src">No photos on file for this bridge yet.</div>', unsafe_allow_html=True)
    with t_ev:
        e1, e2 = st.columns([1.2, 1], gap="large")
        with e1:
            if ev:
                rep, page, qf = ev
                st.markdown(f'<div class="quote" style="margin-top:0">“{esc(qf["quote"])}”</div>', unsafe_allow_html=True)
                img = page_crop(rep["path"], page, qf["quote"])
                if img: st.image(img, width="stretch")
                st.markdown(f'<div class="src">Inspector report, page {page}: <a href="{REPO_DOCS}{rep["path"].replace(chr(92), "/")}#page={page}" target="_blank">{esc(rep["file"])}</a> · {esc(plain(rep["label"]))}</div>', unsafe_allow_html=True)
            else:
                st.markdown('<div class="src">No inspector quote for this bridge: the flag comes from the federal rating record.</div>', unsafe_allow_html=True)
        with e2:
            st.markdown(rating_story(r["sn"]), unsafe_allow_html=True)
            for rep in [x for x in REPORTS if x.get("sn") == r["sn"] and (x.get("scan_read") or {}).get("findings")][:1]:
                sr = rep["scan_read"]
                rows_ = "".join(f'<div class="ev"><span class="evk">p.{esc(f.get("page"))}</span><div><div class="evt">{esc(f.get("element"))} · {esc(f.get("severity"))}</div><div class="src">“{esc(f.get("quote"))}”</div></div></div>' for f in sr["findings"][:5])
                st.markdown(f'<div class="src" style="margin:14px 0 6px">Scanned copy read by Grok vision ({esc(sr.get("read_by"))}) · {len(sr["findings"])} findings · mock data</div>{rows_}', unsafe_allow_html=True)
    with t_pf: st.markdown(passport_html(r["sn"]), unsafe_allow_html=True)
    with t_lv: st.markdown(live_html(r["sn"]), unsafe_allow_html=True)
    with t_hi: st.markdown(history_html(r), unsafe_allow_html=True)
    with t_wh: st.markdown(factors_html(r), unsafe_allow_html=True)

if VIEW in TIERQ or VIEW == "decided":
    with main:
        lst, det = st.columns([1.35, 3.3], gap="large")
        with lst:
            q = st.text_input("Search", placeholder="Search town, bridge, element…", label_visibility="collapsed")
            items = [r for r in ROWS if r["bridge"] in decided] if VIEW == "decided" else [r for r in queue if r["tier"] == TIERQ[VIEW]]
            items = [r for r in items if not q or q.lower() in json.dumps(r).lower()]
            st.markdown(f'<div class="navh" style="margin-top:4px">{len(items)} bridges · most urgent first</div>', unsafe_allow_html=True)
            sel = st.session_state.get("sel")
            if items and sel not in [r["sn"] for r in items]: sel = items[0]["sn"]
            for r in items[:14]:
                lab = f"**{r['bridge']}** · {r['town']}  \n{r['primary']['check']}"
                if st.button(lab, key=f"row_{r['sn']}", type="primary" if r["sn"] == sel else "secondary", width="stretch"):
                    st.session_state["sel"] = r["sn"]; st.session_state.pop("ask_open", None); st.session_state.pop("confirm", None); st.rerun()
        with det:
            pick = next((r for r in items if r["sn"] == sel), None)
            if pick: detail(pick)
            else: st.markdown('<div class="brief">Nothing left here. Every decision is in the audit trail.</div>', unsafe_allow_html=True)
if st.session_state.get("toast"):
    st.toast(st.session_state.pop("toast"), icon="✅")

# ---------------- 1. the data ----------------
with T[1]:
    st.markdown('<div class="eyebrow">Why you can trust a briefing you did not read yourself</div>', unsafe_allow_html=True)
    multi = next((c for c in CLEANING if "several structures" in c), "")
    ARGS = [
        ("Every claim points to a page", "Grok must quote the inspector verbatim. We check each quote against the PDF text and drop any that is not there. Click any source to open the exact page.",
         f"{STATS['findings']} findings · file + page + quote"),
        ("The right bridge, not the first match", "One bridge number can cover several structures. We join on BR. DEPT. NO. plus B.I.N., and rating history on the structure number used each year.",
         "12 multi-structure cases resolved"),
        ("Public and mock data never mix silently", "Every flag says public data, mock data or both. A flag that touches the hackathon mock work orders is never shown as public fact.",
         "label on every flag, KPI and audit row"),
        ("All 200 bridges, not just the 96 with PDFs", "Rating collapse and hidden decay come from 33 years of public federal ratings and element data, so bridges without a new report still surface.",
         f"{STATS['flags_by_check'].get('Rating collapse',0)} collapses · {STATS['flags_by_check'].get('Hidden deterioration',0)} hidden-decay bridges · public data"),
        ("Scans are read, then checked", "Scanned reports have no text layer. Grok vision reads them and we compare against the digital copy where one exists.",
         "vision reads cached, no cold API calls in the demo"),
        ("Grok Bot gets tools, not the keys", "Through MCP, Grok Bot reads the same ranked list and bridge files. It can only draft work orders as PENDING; a named engineer signs. Every call is logged.",
         "read-only by default · rate-limited drafts · full audit"),
    ]
    for row in range(2):
        cs = st.columns(3, gap="medium")
        for j, c in enumerate(cs):
            t, b, ev = ARGS[row * 3 + j]
            c.markdown(f'<div class="arg rise" style="animation-delay:{.08*(row*3+j):.2f}s"><div class="eyebrow">0{row*3+j+1}</div><h4>{esc(t)}</h4><p>{esc(b)}</p><div class="ev">{esc(ev)}</div></div>', unsafe_allow_html=True)
        st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.markdown('<div class="eyebrow">Sources</div>', unsafe_allow_html=True)
        df = pd.DataFrame(SOURCES).map(plain); df["rows"] = pd.DataFrame(SOURCES)["rows"]; df["rows"] = df["rows"].map("{:,}".format)
        st.dataframe(df, hide_index=True, width="stretch", column_config={"source": "Table", "label": "Label", "rows": "Rows", "what": "What it is", "used_for": "Used for"})
        st.markdown('<div class="eyebrow">Reports</div>', unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(REPORT_ROWS).map(plain), hide_index=True, width="stretch")
    with c2:
        st.markdown('<div class="eyebrow">How we cleaned it</div>', unsafe_allow_html=True)
        for line in CLEANING:
            st.markdown(f'<div class="side" style="padding:12px 16px;font-size:15px;color:#c9d4e2">{esc(line)}</div>', unsafe_allow_html=True)

# ---------------- 2. bridge file ----------------
with T[2]:
    opts = [r["bridge"] for r in ROWS]
    names = {r["bridge"]: f"{r['bridge']} · {r['town']} · {r['name'].title()}" for r in ROWS}
    pick = st.selectbox("Bridge", opts, index=opts.index("B-16-061") if "B-16-061" in opts else 0, format_func=lambda x: names.get(x, x), label_visibility="collapsed")
    d = engine.bridge_detail(pick); p = d["profile"]; rk = d["rank"]
    st.markdown(f'<h2 style="margin:6px 0 0">{esc(p["FACILITY_CARRIED_007"].strip().title())} over {esc(p["FEATURES_DESC_006A"].strip().title())}</h2>'
                f'<div class="sub">{esc(pick)} · {esc(p["TOWN"])} · built {esc(p["YEAR_BUILT_027"])} · {esc(p["ADT_029"])} vehicles a day · structure {esc(p["STRUCTURE_NUMBER_008"])}</div>', unsafe_allow_html=True)
    m = st.columns(5)
    m[0].metric("Tier", rk["tier"] if rk else "—"); m[1].metric("Score", rk["score"] if rk else "—")
    m[2].metric("Deck · Super · Sub", f"{p['DECK_COND_058']} · {p['SUPERSTRUCTURE_COND_059']} · {p['SUBSTRUCTURE_COND_060']}")
    m[3].metric("Scour code", p["SCOUR_CRITICAL_113"])
    m[4].metric("Federal condition", {"G": "Good", "F": "Fair", "P": "Poor"}.get(p["BRIDGE_CONDITION"], p["BRIDGE_CONDITION"]))
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown('<div class="eyebrow">What Drawbridge found</div>', unsafe_allow_html=True)
        for f in sorted(rk["flags"] if rk else [], key=lambda x: (-engine.SEV.get(x["severity"], 0), x["label"] != "REAL")):
            quote = f'<div class="quote">“{esc(f["quote"])}”</div>' if f["quote"] else ""
            st.markdown(f"""<div class="side" style="padding:16px 20px"><div>{pill(f['label'])}<b style="font-size:17px;color:#fff">{esc(f['check'])}</b> <span class="sub">· {esc(f['severity'])}</span></div>
<div class="body" style="margin-top:6px">{esc(f['text'])}</div>{quote}{src_link(f['source'])}</div>""", unsafe_allow_html=True)
        st.markdown('<div class="eyebrow" style="margin-top:18px">Reports read</div>', unsafe_allow_html=True)
        for r in d["reports"]:
            with st.expander(f"{r['file']} · {r['cycle']} · {plain(r['label'])} · read by {r['read_by']}"):
                if r["findings"]:
                    st.dataframe(pd.DataFrame(r["findings"])[["page", "element", "severity", "urgency", "quote"]], hide_index=True, width="stretch")
                sr = r.get("scan_read")
                if sr and sr.get("findings"):
                    st.markdown(f"**Scanned copy, read by Grok vision** ({esc(sr.get('read_by'))})")
                    st.dataframe(pd.DataFrame(sr["findings"])[["page", "element", "severity", "urgency", "quote"]], hide_index=True, width="stretch")
                elif r.get("scan_copy"):
                    st.caption("A scanned copy exists; Grok vision reads it when connected.")
    with right:
        if rk:
            st.markdown('<div class="eyebrow">Six factors behind the score</div>', unsafe_allow_html=True)
            st.bar_chart(pd.Series({k.replace("_", " "): v for k, v in rk["factors"].items()}), horizontal=True, height=230, color="#4cb8f0")
        st.markdown('<div class="eyebrow">Federal ratings 1992–2025 · public data</div>', unsafe_allow_html=True)
        h = pd.DataFrame(d["rating_history"])
        if not h.empty:
            h = h.set_index("NBI_YEAR")[["DECK_COND_058", "SUPERSTRUCTURE_COND_059", "SUBSTRUCTURE_COND_060"]].apply(pd.to_numeric, errors="coerce")
            h.columns = ["deck", "super", "sub"]; st.line_chart(h, height=220, color=["#4cb8f0", "#ffffff", "#1d6fa8"])
        if d["work_orders"]:
            st.markdown('<div class="eyebrow">Work orders since · mock data</div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(d["work_orders"])[["DATE_OPENED", "WORK_TYPE", "CATEGORY", "STATUS"]], hide_index=True, width="stretch", height=230)
        if d["projects"]:
            st.markdown('<div class="eyebrow">MassDOT projects · public data</div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(d["projects"]), hide_index=True, width="stretch")

# ---------------- 3. ask grok ----------------
with T[3]:
    st.markdown('<div class="eyebrow">Ask in plain words · same tools Grok Bot uses over MCP</div>', unsafe_allow_html=True)
    hist = st.session_state.setdefault("chat", [])
    ex = st.columns(3); preset = None
    for i, s in enumerate(["Which bridges need action first, and why?", "What does the inspector say about A-13-020?", "Draft a work order for B-16-061"]):
        if ex[i].button(s, key=f"ex{i}", width="stretch"): preset = s
    for m_ in hist:
        with st.chat_message(m_["role"]): st.markdown(plain(m_["content"]))
    prompt = st.chat_input("Ask Drawbridge…") or preset
    if prompt:
        with st.chat_message("user"): st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Grok is checking the reports…"):
                try:
                    ans, trace = agent.ask(prompt, history=[{"role": x["role"], "content": x["content"]} for x in hist[-6:]])
                except Exception as e:
                    ans, trace = f"Grok could not answer ({type(e).__name__}). " + agent.offline_answer(prompt, []), []
            st.markdown(plain(ans))
            if trace: st.caption("Tools used: " + ", ".join(t["tool"] for t in trace))
        hist += [{"role": "user", "content": prompt}, {"role": "assistant", "content": ans}]

# ---------------- 4. decisions & audit ----------------
with T[4]:
    st.markdown('<div class="eyebrow">Work orders signed from the briefing</div>', unsafe_allow_html=True)
    wos = [x for x in engine.drafts() if x["status"] != "PENDING"]
    for wo in wos[:6]:
        lines = "".join(f"<tr><td class='sub'>{esc(l['bid_item'])}</td><td>{esc(l['item'].title())}</td><td>{l['qty']:,} {esc(l['unit'])}</td><td>${l['unit_price']:,.0f}</td><td><b>${l['total']:,}</b></td></tr>" for l in wo["cost_lines"])
        cost = "$" + format(wo["cost_total"], ",") if wo["cost_total"] else "—"
        st.markdown(f"""<div class="side"><div style="display:flex;justify-content:space-between;gap:20px"><div style="flex:1">
<div>{tpill(wo['tier'])}<span class="pill p-SIM">{esc(wo['label'].replace('DRAFT · ', ''))}</span><span class="sub">{esc(wo['bridge'])} · {esc(wo['status'])} by {esc(wo['engineer'])}</span></div>
<div class="title">{esc(wo['title'])}</div><div class="body">{esc(wo['because'])}</div>{src_link(wo['cite'])}</div>
<div style="width:320px"><div class="sub">CREW</div><div>{esc(wo['crew'])}</div><div class="sub" style="margin-top:8px">WINDOW</div><div>{esc(wo['window'])}</div>
<div class="sub">{esc(wo['winter_note'])}</div><div class="sub" style="margin-top:8px">COST · 2026 BID PRICES</div><div style="font-size:28px;font-weight:650;color:#fff">{cost}</div></div></div>
<table style="width:100%;margin-top:12px;font-size:14px;border-collapse:collapse;color:#c9d4e2">{lines}</table></div>""", unsafe_allow_html=True)
    pend = engine.drafts("PENDING")
    if pend:
        st.markdown(f'<div class="eyebrow">{len(pend)} drafts from Grok Bot waiting for a signature</div>', unsafe_allow_html=True)
        for wo in pend:
            a1, a2, a3 = st.columns([4, 1, 1])
            a1.markdown(f'<div class="body"><b style="color:#fff">{esc(wo["bridge"])}</b> · {esc(wo["title"])} · requested by {esc(wo["requested_by"])}</div>', unsafe_allow_html=True)
            if a2.button("Sign", key="a" + wo["draft_id"], type="primary", width="stretch"):
                engine.decide(wo["draft_id"], "APPROVED", ENG.strip()); st.rerun()
            if a3.button("Reject", key="r" + wo["draft_id"], width="stretch"):
                engine.decide(wo["draft_id"], "REJECTED", ENG.strip(), "rejected"); st.rerun()
    exp = engine.export_rows("APPROVED")
    if exp:
        st.download_button("Export approved work orders (CSV for the maintenance system)", pd.DataFrame(exp).to_csv(index=False), "drawbridge_approved_work_orders.csv")
    st.markdown('<div class="eyebrow" style="margin-top:18px">Audit trail · who, when, which model, which rules, which data</div>', unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(engine.audit_log()).map(plain), hide_index=True, width="stretch", height=480)
