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
.status{font-family:'Geist Mono';font-size:12.5px;color:var(--mute);display:flex;gap:10px;align-items:center;flex-wrap:wrap}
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
</style>""", unsafe_allow_html=True)

import re as _re
def plain(x):
    """Judges see 'public data' and 'mock data', never the internal REAL/SIMULATED labels (file names untouched)."""
    t = str(x if x is not None else "").replace("SIMULATED_work_orders", "mock_work_orders").replace("SIMULATED_crews", "mock_crews")
    t = _re.sub(r"\bREAL \+ SIMULATED\b", "public + mock data", t)
    t = _re.sub(r"\bSIMULATED\b(?!_)", "mock data", t)
    t = _re.sub(r"\bsimulated\b(?!_)", "mock", t)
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
            s = s.replace(esc(r["file"]), f'<a href="{REPO_DOCS}{r["path"]}#page={page}" target="_blank">{esc(r["file"])}</a>', 1)
    return f'<div class="src">↗ {s}</div>'

REC = {"Silent drop": "repair", "Repeated": "repair", "Worse": "repair", "A: drop, no repair": "repair",
       "Rating collapse": "rating", "Hidden deterioration": "inspect", "C: flood, no scour follow-up": "inspect",
       "B: repair closed, rating still fell": "inspect", "Data freshness": "inspect"}
WHY = {"repair": "the inspector asked for it and nothing was done", "rating": "a federal rating fell to a level where load capacity is in question",
       "inspect": "the data disagrees with the last report, so eyes on site first", "defer": "no structural urgency, the spring window is cheaper"}
def recommend(r):
    a = REC.get(r["primary"]["check"], "inspect")
    return "defer" if r["tier"] == "Next budget cycle" and a != "rating" else a

ROWS = engine.action_list(weights=engine.WEIGHTS, limit=999)
live = client.has_key() and not config.OFFLINE
model = ""
if live:
    try: model = client.text_model()
    except Exception: live = False

# ---------------- header ----------------
h1, h2 = st.columns([3, 1.1], vertical_alignment="bottom")
with h1:
    st.markdown(f"""<div class="rise"><div class="who">Monday briefing · District Bridge Engineer · MassDOT (exercise)</div>
<div class="logo">Draw<b>bridge</b></div>
<div class="lede">Grok read every inspection report overnight. These are the decisions only you can make today.</div>
<div class="status"><span class="dot{'' if live else ' off'}"></span>{'Grok live · ' + esc(model) if live else 'Grok offline · cached Grok reads + rules engine'} · {esc(engine.RULES_VERSION)} · public data + hackathon mock data · team Proxima</div></div>""", unsafe_allow_html=True)
with h2:
    ENG = st.text_input("Signed in as", value=st.session_state.get("eng", "Demo Engineer, P.E."), help="Every decision is signed with this name in the audit trail.")
    st.session_state["eng"] = ENG

decided = {d["bridge"]: d for d in engine.decisions()}
queue = [r for r in ROWS if r["bridge"] not in decided]
imm = [r for r in queue if r["tier"] == "Immediate"]
T = st.tabs(["Briefing", "The data", "Bridge file", "Ask Grok", "Decisions & audit"])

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
with T[0]:
    st.markdown(f"""<div class="strip rise"><span><b>{STATS['reports_read']}</b> reports read</span><span><b>200</b> bridges checked on 33 years of federal ratings</span>
<span><b>{STATS['of_which_no_followup_in_90_days']}</b> urgent findings never acted on</span><span><b>{len(decided)}</b> decided today</span></div>""", unsafe_allow_html=True)
    f1, f2 = st.columns([2, 1])
    view = f1.radio("Queue", [f"Act now · {len(imm)}", f"Spring window · {sum(r['tier']=='Spring window' for r in queue)}",
                              f"Next budget cycle · {sum(r['tier']=='Next budget cycle' for r in queue)}"], horizontal=True, label_visibility="collapsed")
    q = f2.text_input("Filter", placeholder="Town, bridge, element…", label_visibility="collapsed")
    want = {"A": "Immediate", "S": "Spring window", "N": "Next budget cycle"}[view[0]]
    shown = [r for r in queue if r["tier"] == want and (not q or q.lower() in json.dumps(r).lower())]
    n_show = st.session_state.get("n_show", 5)
    if not shown:
        st.markdown('<div class="side rise">Nothing left in this queue. Every decision is in the audit trail.</div>', unsafe_allow_html=True)
    for i, r in enumerate(shown[:n_show]):
        top = r["primary"]; rec = recommend(r); ev = evidence(r)
        left, right = st.columns([1.25, 1], gap="medium")
        with left:
            st.markdown(f"""<div class="msg rise {'imm' if r['tier']=='Immediate' else ''}" style="animation-delay:{.1 + i*.08:.2f}s"><div class="av">G</div><div style="flex:1;min-width:0">
<div class="mh"><span class="nm">Grok</span><span class="tm">{esc(r['bridge'])} · {esc(r['town'])} · {r['adt'] or '?':,} vehicles/day</span></div>
<div style="margin-top:6px">{tpill(r['tier'])}{pill(top['label'])}</div>
<div class="title">{esc(r['name'].title())}</div>
<div class="body"><b style="color:#fff">{esc(top['check'])}.</b> {esc(top['text'])}</div>{src_link(top['source'])}
<div class="best"><div class="k">Best option</div><div class="v">{esc(engine.ACTIONS[rec][0])}</div><div class="w">Because {WHY[rec]}.</div></div>
</div></div>""", unsafe_allow_html=True)
        with right:
            t_ev, t_pf, t_hi, t_wh = st.tabs(["Evidence", "Bridge profile", "History", "Why it ranks here"])
            with t_ev:
                if ev:
                    rep, page, qf = ev
                    st.markdown(f'<div class="quote" style="margin-top:0">“{esc(qf["quote"])}”</div>', unsafe_allow_html=True)
                    img = page_crop(rep["path"], page, qf["quote"])
                    if img: st.image(img, width="stretch")
                    st.markdown(f'<div class="src">Inspector report, page {page}: <a href="{REPO_DOCS}{rep["path"]}#page={page}" target="_blank">{esc(rep["file"])}</a> · {esc(plain(rep["label"]))}</div>', unsafe_allow_html=True)
                st.markdown(rating_story(r["sn"]), unsafe_allow_html=True)
            with t_pf:
                st.markdown(passport_html(r["sn"]), unsafe_allow_html=True)
            with t_hi:
                st.markdown(history_html(r), unsafe_allow_html=True)
            with t_wh:
                st.markdown(factors_html(r), unsafe_allow_html=True)
        cols = st.columns([1.2, 1.1, 1.05, 1.15, 0.95, 1.05])
        for c, key in zip(cols, ["repair", "inspect", "rating", "defer", "dismiss"]):
            if c.button(BTN[key], key=f"{key}-{r['bridge']}", type="primary" if key == rec else "secondary", width="stretch", help=engine.ACTIONS[key][1]):
                try:
                    res = engine.act(r["bridge"], key, ENG)
                    st.session_state["toast"] = f"{res.get('action', key)} · {r['bridge']}" + (f" · due {res['due']}" if res.get("due") else "") + " · signed and logged"
                except ValueError as e:
                    st.session_state["toast"] = str(e)
                st.rerun()
        if cols[5].button("✦ Ask Grok", key=f"ask-{r['bridge']}", width="stretch", help="Talk it through with Grok before you decide"):
            st.session_state["ask_open"] = r["bridge"]
        if st.session_state.get("ask_open") == r["bridge"]:
            with st.container(border=True):
                cache = st.session_state.setdefault("ask_cache", {})
                if r["bridge"] not in cache:
                    with st.spinner(f"Grok is reviewing {r['bridge']}…"):
                        try:
                            a, tr = agent.ask(agent.ASK_BRIDGE.format(b=r["bridge"]))
                        except Exception as e:
                            a, tr = agent.offline_answer(r["bridge"], []), []
                        cache[r["bridge"]] = (a, tr)
                a, tr = cache[r["bridge"]]
                st.markdown(f'<div class="mh"><span class="nm">Grok</span><span class="tm">on {esc(r["bridge"])}{" · tools: " + esc(", ".join(t["tool"] for t in tr)) if tr else ""}</span></div>', unsafe_allow_html=True)
                st.markdown(plain(a))
                fq = st.text_input("Follow-up", key=f"fq-{r['bridge']}", placeholder=f"Ask Grok anything about {r['bridge']}…", label_visibility="collapsed")
                if fq:
                    k2 = r["bridge"] + "|" + fq
                    if k2 not in cache:
                        with st.spinner("Grok is checking…"):
                            try: cache[k2] = agent.ask(f"About bridge {r['bridge']}: {fq}")
                            except Exception: cache[k2] = (agent.offline_answer(fq, []), [])
                    st.markdown(plain(cache[k2][0]))
        st.markdown('<div style="height:26px;border-bottom:1px solid rgba(255,255,255,.06);margin-bottom:22px"></div>', unsafe_allow_html=True)
    if len(shown) > n_show and st.button(f"Show {min(5, len(shown) - n_show)} more"):
        st.session_state["n_show"] = n_show + 5; st.rerun()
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
