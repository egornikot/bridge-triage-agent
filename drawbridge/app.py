"""Drawbridge · team Proxima. From a pile of inspection reports to an approved, ranked, cited action list.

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

def _font(name, fam, weight):
    p = ASSETS / name
    if not p.exists(): return ""
    return f"@font-face{{font-family:'{fam}';src:url(data:font/woff2;base64,{base64.b64encode(p.read_bytes()).decode()}) format('woff2');font-weight:{weight};}}"

st.markdown("<style>" + _font("chakra-petch-latin-600-normal.woff2", "Chakra Petch", 600) + _font("chakra-petch-latin-500-normal.woff2", "Chakra Petch", 500)
            + _font("metrophobic-latin-400-normal.woff2", "Metrophobic", 400) + _font("GeistMono-Variable.woff2", "Geist Mono", "100 900") + """
:root{--navy:#00375e;--ink:#0b1f33;--blue:#118cc8;--orange:#f27405;--mute:#6a7282;--line:#e4e9ef;--mist:#f5f7fa}
html,body,[class*="css"],.stMarkdown,p,li,label,input,textarea{font-family:'Metrophobic',-apple-system,'Segoe UI',sans-serif!important;font-size:16px}
h1,h2,h3,h4,.dw-h{font-family:'Chakra Petch','Segoe UI',sans-serif!important;color:var(--navy);letter-spacing:-.015em}
header[data-testid="stHeader"]{display:none} footer{display:none}
.block-container{padding:1.6rem 3rem 4rem;max-width:1440px}
.stApp{background:#fbfcfd}
.dw-top{display:flex;align-items:baseline;gap:18px;margin-bottom:2px}
.dw-logo{font-family:'Chakra Petch';font-weight:600;font-size:34px;color:var(--navy);letter-spacing:-.02em}
.dw-team{font-family:'Geist Mono';font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:var(--mute)}
.dw-lede{font-size:19px;color:#364153;max-width:70ch;margin:2px 0 6px}
.dw-note{font-family:'Geist Mono';font-size:12.5px;color:var(--mute);letter-spacing:.02em}
.eyebrow{font-family:'Geist Mono';font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--blue);margin:0 0 6px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin:18px 0 8px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px 22px;box-shadow:0 1px 2px rgba(11,31,51,.04)}
.kpi .n{font-family:'Chakra Petch';font-weight:600;font-size:44px;line-height:1;color:var(--navy)}
.kpi .n.o{color:var(--orange)}
.kpi .l{font-size:15px;color:#364153;margin-top:8px;line-height:1.35}
.card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px 24px;margin:0 0 14px;box-shadow:0 1px 2px rgba(11,31,51,.04)}
.card h4{margin:0 0 6px;font-size:21px}
.row{display:flex;justify-content:space-between;gap:24px;align-items:flex-start}
.meta{font-family:'Geist Mono';font-size:13px;color:var(--mute);letter-spacing:.02em}
.quote{font-family:'Chakra Petch';font-weight:500;font-size:19px;line-height:1.35;color:var(--ink);border-left:3px solid var(--orange);padding:4px 0 4px 14px;margin:10px 0}
.score{font-family:'Chakra Petch';font-weight:600;font-size:40px;color:var(--navy);line-height:1;text-align:right}
.score small{display:block;font-family:'Geist Mono';font-size:11px;color:var(--mute);letter-spacing:.12em}
.pill{display:inline-block;font-family:'Geist Mono';font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;padding:3px 9px;border-radius:99px;margin-right:6px;vertical-align:middle}
.p-REAL{background:#e6f4ea;color:#0f5b2e}.p-SIM{background:#fdeee6;color:#9a3d06}.p-MIX{background:#eef3f8;color:#00375e}
.t-Immediate{background:var(--orange);color:#fff}.t-Spring{background:#118cc8;color:#fff}.t-Next{background:#e4e9ef;color:#364153}
.src a{color:var(--blue);text-decoration:none}.src{font-family:'Geist Mono';font-size:12.5px;color:var(--mute)}
div[data-baseweb="tab-list"]{gap:6px;border-bottom:1px solid var(--line)}
button[data-baseweb="tab"] p{font-family:'Chakra Petch'!important;font-size:17px!important}
.stButton>button{border-radius:12px}
.stButton>button[kind="primary"]{background:var(--navy);border-color:var(--navy)}
[data-testid="stMetricValue"]{font-family:'Chakra Petch';color:var(--navy)}
</style>""", unsafe_allow_html=True)

def esc(x): return html.escape(str(x if x is not None else ""))
def pill(label):
    cls = "p-REAL" if label == "REAL" else ("p-SIM" if label == "SIMULATED" else "p-MIX")
    return f'<span class="pill {cls}">{esc(label)}</span>'
def tpill(t): return f'<span class="pill t-{t.split()[0]}">{esc(t)}</span>'

@st.cache_data(show_spinner="Reading the reports and checking 200 bridges…")
def boot():
    engine.load_reports(); engine.action_list()
    return agent.summary_stats(), inventory.sources(), inventory.reports(), inventory.cleaning()
STATS, SOURCES, REPORT_ROWS, CLEANING = boot()
REPORTS = engine.load_reports()

def src_link(source):
    """Turn 'file.pdf p.3 + X' into a link to that PDF page in the organizers' repo."""
    s = esc(source)
    for r in REPORTS:
        if r["file"] in source:
            page = next((t[2:] for t in source.split() if t.startswith("p.")), "1")
            s = s.replace(esc(r["file"]), f'<a href="{REPO_DOCS}{r["path"]}#page={page}" target="_blank">{esc(r["file"])}</a>', 1)
    return f'<span class="src">Source: {s}</span>'

with st.sidebar:
    st.markdown("#### Ranking weights")
    st.caption("Visible and adjustable. Critical findings always rank first.")
    W = {k: st.slider(k.replace("_", " ").capitalize(), 0.0, 1.0, v, 0.05) for k, v in engine.WEIGHTS.items()}
ROWS = engine.action_list(weights=W, limit=999)

live = client.has_key() and not config.OFFLINE
model = ""
if live:
    try: model = client.text_model()
    except Exception: live = False
st.markdown(f"""<div class="dw-top"><span class="dw-logo">Drawbridge</span><span class="dw-team">team Proxima · MassDOT bridges</span></div>
<div class="dw-lede">Reads every inspection report, catches the urgent findings nobody acted on, and hands the engineer a ranked, costed, cited plan to sign.</div>
<div class="dw-note">{'● Grok live · ' + esc(model) if live else '○ Grok offline · rules engine and cached Grok reads'} · {esc(engine.RULES_VERSION)} · Hackathon exercise with public and SIMULATED data. Not an official MassDOT inspection or work order.</div>""", unsafe_allow_html=True)

st.markdown(f"""<div class="kpis">
<div class="kpi"><div class="n">200</div><div class="l">bridges checked against 33 years of federal ratings</div></div>
<div class="kpi"><div class="n">{STATS['reports_read']}</div><div class="l">inspection reports read, {STATS['findings']} findings with page and quote</div></div>
<div class="kpi"><div class="n o">{STATS['of_which_no_followup_in_90_days']} of {STATS['bridges_with_urgent_findings']}</div><div class="l">bridges with ASAP or Immediate findings got no matching work order in 90 days <span class="pill p-SIM">simulated</span></div></div>
<div class="kpi"><div class="n">{STATS['tiers'].get('Immediate', 0)}</div><div class="l">bridges to act on now, {STATS['bridges_flagged']} flagged in total</div></div>
</div>""", unsafe_allow_html=True)

T = st.tabs(["The data", "Fix first", "Bridge", "Ask Grok", "Engineer sign-off", "Audit trail"])

# ---------------- 0. the data ----------------
with T[0]:
    st.markdown('<div class="eyebrow">What we read, and what is real</div>', unsafe_allow_html=True)
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.markdown("#### Sources")
        df = pd.DataFrame(SOURCES); df["rows"] = df["rows"].map("{:,}".format)
        st.dataframe(df, hide_index=True, width="stretch",
                     column_config={"source": "Table", "label": "Label", "rows": "Rows", "what": "What it is", "used_for": "Used for"})
        st.markdown("#### Reports")
        st.dataframe(pd.DataFrame(REPORT_ROWS), hide_index=True, width="stretch")
    with c2:
        st.markdown("#### How we cleaned it")
        for line in CLEANING:
            st.markdown(f'<div class="card" style="padding:14px 18px;font-size:15.5px">{esc(line)}</div>', unsafe_allow_html=True)
        st.markdown("#### Labels")
        st.markdown(f"""<div class="card" style="font-size:15.5px">{pill('REAL')} public NBI ratings, element data, 2026 bid prices, NOAA storms, real town reports<br><br>
{pill('SIMULATED')} hackathon reports, work orders and crews<br><br>{pill('REAL + SIMULATED')} a flag that combines both, never shown as real</div>""", unsafe_allow_html=True)

# ---------------- 1. fix first ----------------
with T[1]:
    a, b = st.columns([3, 1])
    tiers = a.multiselect("Tier", ["Immediate", "Spring window", "Next budget cycle"], default=["Immediate"], label_visibility="collapsed")
    q = b.text_input("Filter", placeholder="Town, bridge or element", label_visibility="collapsed")
    shown = [r for r in ROWS if r["tier"] in tiers and (not q or q.lower() in json.dumps(r).lower())]
    st.markdown(f'<div class="meta">{len(shown)} bridges · tier first, critical first, then score</div>', unsafe_allow_html=True)
    for r in shown[:30]:
        top = r["primary"]
        quote = f'<div class="quote">“{esc(r["quote"])}”</div>' if r["quote"] else ""
        st.markdown(f"""<div class="card"><div class="row"><div style="flex:1">
<div>{tpill(r['tier'])}{pill(top['label'])}<span class="meta">{esc(r['bridge'])} · {esc(r['town'])} · ADT {r['adt'] or '?'} · lowest rating {esc(r['lowest_rating'])}</span></div>
<h4 style="margin-top:8px">{esc(r['name'].title())}</h4>
<div style="font-size:16px;color:#364153"><b>{esc(top['check'])}.</b> {esc(top['text'])}</div>
{quote}{src_link(top['source'])}
</div><div class="score">{r['score']}<small>SCORE</small></div></div></div>""", unsafe_allow_html=True)

# ---------------- 2. bridge ----------------
with T[2]:
    opts = [r["bridge"] for r in ROWS]
    names = {r["bridge"]: f"{r['bridge']} · {r['town']} · {r['name'].title()}" for r in ROWS}
    pick = st.selectbox("Bridge", opts, index=opts.index("B-16-061") if "B-16-061" in opts else 0,
                        format_func=lambda x: names.get(x, x), label_visibility="collapsed")
    d = engine.bridge_detail(pick); p = d["profile"]; rk = d["rank"]
    st.markdown(f'<h2 style="margin:6px 0 0">{esc(p["FACILITY_CARRIED_007"].strip().title())} over {esc(p["FEATURES_DESC_006A"].strip().title())}</h2>'
                f'<div class="meta">{esc(pick)} · {esc(p["TOWN"])} · built {esc(p["YEAR_BUILT_027"])} · {esc(p["ADT_029"])} vehicles a day · structure {esc(p["STRUCTURE_NUMBER_008"])}</div>', unsafe_allow_html=True)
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
            st.markdown(f"""<div class="card" style="padding:16px 20px"><div>{pill(f['label'])}<b style="font-family:'Chakra Petch';font-size:17px;color:#00375e">{esc(f['check'])}</b> <span class="meta">· {esc(f['severity'])}</span></div>
<div style="margin-top:6px">{esc(f['text'])}</div>{quote}{src_link(f['source'])}</div>""", unsafe_allow_html=True)
        st.markdown('<div class="eyebrow" style="margin-top:18px">Reports read</div>', unsafe_allow_html=True)
        for r in d["reports"]:
            with st.expander(f"{r['file']} · {r['cycle']} · {r['label']} · read by {r['read_by']}"):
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
            st.markdown('<div class="eyebrow">Six factors</div>', unsafe_allow_html=True)
            st.bar_chart(pd.Series({k.replace("_", " "): v for k, v in rk["factors"].items()}), horizontal=True, height=230, color="#00375e")
        st.markdown('<div class="eyebrow">Federal ratings 1992–2025 · REAL</div>', unsafe_allow_html=True)
        h = pd.DataFrame(d["rating_history"])
        if not h.empty:
            h = h.set_index("NBI_YEAR")[["DECK_COND_058", "SUPERSTRUCTURE_COND_059", "SUBSTRUCTURE_COND_060"]].apply(pd.to_numeric, errors="coerce")
            h.columns = ["deck", "super", "sub"]; st.line_chart(h, height=220, color=["#118cc8", "#f27405", "#00375e"])
        if d["work_orders"]:
            st.markdown('<div class="eyebrow">Work orders since · SIMULATED</div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(d["work_orders"])[["DATE_OPENED", "WORK_TYPE", "CATEGORY", "STATUS"]], hide_index=True, width="stretch", height=230)
        if d["projects"]:
            st.markdown('<div class="eyebrow">MassDOT projects · REAL</div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(d["projects"]), hide_index=True, width="stretch")
    if rk and st.button(f"Draft a work order for {pick}", type="primary"):
        wo = engine.draft_work_order(pick, requested_by="Drawbridge app")
        if "error" in wo: st.warning(wo["error"])
        else: st.success(f"Drafted: {wo['title']}. It is waiting in Engineer sign-off.")

# ---------------- 3. ask grok ----------------
with T[3]:
    st.markdown('<div class="eyebrow">Ask in plain words</div>', unsafe_allow_html=True)
    st.caption("Grok answers by calling the same tools Grok Bot uses. Every answer cites its source and says what is simulated.")
    hist = st.session_state.setdefault("chat", [])
    ex = st.columns(3); preset = None
    for i, s in enumerate(["Which bridges need action first, and why?", "What does the inspector say about A-13-020?", "Draft a work order for B-16-061"]):
        if ex[i].button(s, key=f"ex{i}", width="stretch"): preset = s
    for m_ in hist:
        with st.chat_message(m_["role"]): st.markdown(m_["content"])
    prompt = st.chat_input("Ask Drawbridge…") or preset
    if prompt:
        with st.chat_message("user"): st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Checking the reports…"):
                ans, trace = agent.ask(prompt, history=[{"role": x["role"], "content": x["content"]} for x in hist[-6:]])
            st.markdown(ans)
            if trace: st.caption("Tools used: " + ", ".join(t["tool"] for t in trace))
        hist += [{"role": "user", "content": prompt}, {"role": "assistant", "content": ans}]

# ---------------- 4. sign-off ----------------
with T[4]:
    pend = engine.drafts("PENDING")
    st.markdown(f'<div class="eyebrow">Nothing leaves Drawbridge until a licensed engineer signs</div><h3 style="margin-top:0">{len(pend)} work orders waiting</h3>', unsafe_allow_html=True)
    s1, s2 = st.columns([2, 3])
    eng = s1.text_input("Signing engineer", value=st.session_state.get("eng", ""), placeholder="Name Surname, P.E.")
    st.session_state["eng"] = eng
    pe = s2.checkbox("I am the responsible licensed P.E. and I reviewed the cited source pages.", value=st.session_state.get("pe", False))
    st.session_state["pe"] = pe
    can_sign = pe and len(eng.strip()) >= 5
    if not can_sign: st.caption("Enter your name and confirm the P.E. statement to enable signing.")
    for wo in pend:
        lines = "".join(f"<tr><td class='meta'>{esc(l['bid_item'])}</td><td>{esc(l['item'].title())}</td><td>{l['qty']:,} {esc(l['unit'])}</td><td>${l['unit_price']:,.0f}</td><td><b>${l['total']:,}</b></td></tr>" for l in wo["cost_lines"])
        quote = f'<div class="quote">“{esc(wo["quote"])}”</div>' if wo["quote"] else ""
        table = f'<table style="width:100%;margin-top:12px;font-size:14.5px;border-collapse:collapse">{lines}</table>' if lines else ""
        cost = "$" + format(wo["cost_total"], ",") if wo["cost_total"] else "—"
        st.markdown(f"""<div class="card"><div class="row"><div style="flex:1">
<div>{tpill(wo['tier'])}<span class="pill p-SIM">{esc(wo['label'])}</span><span class="meta">{esc(wo['bridge'])} · requested by {esc(wo['requested_by'])}</span></div>
<h4 style="margin-top:8px">{esc(wo['title'])}</h4><div>{esc(wo['because'])}</div>{quote}{src_link(wo['cite'])}</div>
<div style="width:360px"><div class="meta">CREW</div><div>{esc(wo['crew'])}, booked through {esc(wo['crew_booked_through'])}</div>
<div class="meta" style="margin-top:8px">WINDOW</div><div>{esc(wo['window'])}</div><div class="meta">{esc(wo['winter_note'])}</div>
<div class="meta" style="margin-top:8px">COST</div><div class="score" style="text-align:left;font-size:30px">{cost}</div>
<div class="meta">{esc(wo['cost_note'])}</div></div></div>{table}</div>""", unsafe_allow_html=True)
        e1, e2, e3, e4 = st.columns([3, 1, 1, 1])
        note = e1.text_input("Note or edit", key="n" + wo["draft_id"], placeholder="Optional note, e.g. move the window a week", label_visibility="collapsed")
        if e2.button("Approve", key="a" + wo["draft_id"], type="primary", disabled=not can_sign, width="stretch"):
            engine.decide(wo["draft_id"], "APPROVED", eng.strip(), note); st.rerun()
        if e3.button("Approve with edit", key="e" + wo["draft_id"], disabled=not (can_sign and note), width="stretch"):
            engine.decide(wo["draft_id"], "EDITED", eng.strip(), note, {"engineer_edit": note}); st.rerun()
        if e4.button("Reject", key="r" + wo["draft_id"], disabled=not can_sign, width="stretch"):
            engine.decide(wo["draft_id"], "REJECTED", eng.strip(), note or "rejected"); st.rerun()
    done = [x for x in engine.drafts() if x["status"] != "PENDING"]
    if done:
        st.markdown("#### Signed")
        st.dataframe(pd.DataFrame(done)[["decided", "engineer", "status", "bridge", "title", "cost_total", "note"]], hide_index=True, width="stretch")
        exp = engine.export_rows("APPROVED")
        if exp:
            st.download_button("Export approved work orders (CSV for the maintenance system)", pd.DataFrame(exp).to_csv(index=False), "drawbridge_approved_work_orders.csv")

# ---------------- 5. audit ----------------
with T[5]:
    st.markdown('<div class="eyebrow">Every question, tool call, draft and signature: who, when, which model, which rules, which data</div>', unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(engine.audit_log()), hide_index=True, width="stretch", height=560)
