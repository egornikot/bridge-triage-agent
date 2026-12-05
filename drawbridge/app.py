"""Drawbridge: from a pile of inspection reports to an approved, ranked, cited action list.

Run:  streamlit run app.py
Hackathon exercise with public and SIMULATED data. Not an official MassDOT inspection or work order.
"""
import json, os
import pandas as pd
import streamlit as st
from grok_agent import agent, client, config, data, engine

st.set_page_config(page_title="Drawbridge", page_icon="🌉", layout="wide")
st.markdown("""<style>
.block-container{padding-top:1.2rem;max-width:1400px} header[data-testid="stHeader"]{display:none}
.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;margin-right:4px}
.SIM{background:#fde8e8;color:#9b1c1c}.REAL{background:#def7ec;color:#03543f}.MIX{background:#fdf6b2;color:#723b13}
.tier-Immediate{color:#c81e1e;font-weight:700}.tier-Spring{color:#b45309;font-weight:700}.tier-Next{color:#555;font-weight:700}
.quote{border-left:3px solid #c81e1e;padding:4px 10px;background:#fafafa;font-style:italic;margin:6px 0}
</style>""", unsafe_allow_html=True)

def badge(label):
    cls = "SIM" if label == "SIMULATED" else ("MIX" if "SIMULATED" in label else "REAL")
    return f'<span class="badge {cls}">{label}</span>'

# ---------- sidebar ----------
with st.sidebar:
    st.markdown("### 🌉 Drawbridge")
    st.caption("team Proxima")
    st.caption("Reads every inspection report, catches findings nobody acted on, ranks fixes, drafts work orders for engineer approval.")
    engineer = st.text_input("Engineer signing", value=st.session_state.get("engineer", "District Bridge Engineer"))
    st.session_state["engineer"] = engineer
    live = client.has_key() and not config.OFFLINE
    if live:
        try:
            st.success(f"Grok connected · {client.text_model()}")
        except Exception as e:
            live = False; st.warning(f"Grok key set but API unreachable: {type(e).__name__}. Running offline.")
    if not live:
        st.info("Grok offline: rules engine + cached Grok answers. Add XAI_API_KEY to .env to go live.")
    st.markdown("**Ranking weights** (visible, adjustable)")
    w = {k: st.slider(k.replace("_", " "), 0.0, 1.0, v, 0.05) for k, v in engine.WEIGHTS.items()}
    st.markdown(f"{badge('REAL')} NBI ratings, bid prices, NOAA, town reports<br>{badge('SIMULATED')} most reports, work orders, crews",
                unsafe_allow_html=True)
    st.caption("Hackathon exercise. Not an official MassDOT inspection or work order. Read-only on source data.")

@st.cache_data(show_spinner="Reading reports…")
def _boot():
    engine.load_reports(); return agent.summary_stats()
stats = _boot()
rows = engine.action_list(weights=w, limit=999)

tab_list, tab_bridge, tab_ask, tab_appr, tab_audit = st.tabs(["Action list", "Bridge", "Ask Grok", "Approvals", "Audit log"])

# ---------- 1. action list ----------
with tab_list:
    c = st.columns(4)
    c[0].metric("Reports read", stats["reports_read"])
    c[1].metric("Findings (current cycle)", stats["findings"])
    c[2].metric("Urgent, no follow-up in 90 days", f"{stats['of_which_no_followup_in_90_days']} of {stats['bridges_with_urgent_findings']}")
    c[3].metric("Bridges to act on", stats["bridges_flagged"])
    tiers = st.multiselect("Tier", ["Immediate", "Spring window", "Next budget cycle"], default=["Immediate", "Spring window"])
    q = st.text_input("Filter (town, bridge, element)", "")
    shown = [r for r in rows if r["tier"] in tiers and (not q or q.lower() in json.dumps(r).lower())]
    for r in shown[:40]:
        with st.container(border=True):
            a, b = st.columns([5, 1])
            a.markdown(f'<span class="tier-{r["tier"].split()[0]}">{r["tier"]}</span> · **{r["bridge"]}** {r["town"]} · {r["name"]} '
                       f'· ADT {r["adt"] or "?"} · lowest rating {r["lowest_rating"]} {badge(r["label"])}', unsafe_allow_html=True)
            a.markdown(r["reason"])
            if r["quote"]:
                a.markdown(f'<div class="quote">“{r["quote"]}”</div>', unsafe_allow_html=True)
            b.metric("Score", r["score"])
            if b.button("Open", key="open" + r["sn"]):
                st.session_state["bridge"] = r["bridge"]; st.toast(f"{r['bridge']} opened in the Bridge tab")

# ---------- 2. bridge detail ----------
with tab_bridge:
    opts = [r["bridge"] for r in rows]
    cur = st.session_state.get("bridge", opts[0] if opts else "B-16-061")
    pick = st.selectbox("Bridge", opts, index=opts.index(cur) if cur in opts else 0)
    st.session_state["bridge"] = pick
    d = engine.bridge_detail(pick); p = d["profile"]; rk = d["rank"]
    st.markdown(f"## {pick} · {p['FACILITY_CARRIED_007'].strip()} over {p['FEATURES_DESC_006A'].strip()}, {p['TOWN']}")
    m = st.columns(6)
    m[0].metric("Tier", rk["tier"] if rk else "—"); m[1].metric("Score", rk["score"] if rk else "—")
    m[2].metric("ADT", p["ADT_029"]); m[3].metric("Built", p["YEAR_BUILT_027"])
    m[4].metric("Deck / Super / Sub", f"{p['DECK_COND_058']} / {p['SUPERSTRUCTURE_COND_059']} / {p['SUBSTRUCTURE_COND_060']}")
    m[5].metric("Scour code", p["SCOUR_CRITICAL_113"])
    left, right = st.columns([3, 2])
    with left:
        st.markdown("#### What the checks found")
        for f in (rk["flags"] if rk else []):
            st.markdown(f"**{f['check']}** · {f['severity']} {badge(f['label'])}<br>{f['text']}", unsafe_allow_html=True)
            if f["quote"]:
                st.markdown(f'<div class="quote">“{f["quote"]}”</div>', unsafe_allow_html=True)
            st.caption(f"Source: {f['source']}")
        st.markdown("#### Findings in the reports")
        for r in d["reports"]:
            with st.expander(f"{r['file']} · {r['cycle']} · {r['label']} · read by {r['read_by']}" + (" · scan copy available" if r["scan_copy"] else "")):
                if r["findings"]:
                    st.dataframe(pd.DataFrame(r["findings"])[["page", "component", "element", "severity", "urgency", "quantity", "quote"]], hide_index=True, width='stretch')
                if r["ratings"]:
                    st.caption(f"Ratings in this report: {r['ratings']}")
                sr = r.get("scan_read")
                if sr and sr.get("findings"):
                    st.markdown(f"**Scanned copy, read by Grok vision ({sr['read_by']})**")
                    st.dataframe(pd.DataFrame(sr["findings"])[["page", "element", "severity", "urgency", "quote"]], hide_index=True, width='stretch')
                elif r.get("scan_copy"):
                    st.caption("Scanned copy has no text layer: Grok vision reads it once a key is set (python -m grok_agent.prepare).")
    with right:
        st.markdown("#### Six factors")
        if rk:
            st.bar_chart(pd.Series(rk["factors"]), horizontal=True, height=220)
        st.markdown("#### Rating history (real NBI)")
        h = pd.DataFrame(d["rating_history"])
        if not h.empty:
            h = h.set_index("NBI_YEAR")[["DECK_COND_058", "SUPERSTRUCTURE_COND_059", "SUBSTRUCTURE_COND_060"]].apply(pd.to_numeric, errors="coerce")
            h.columns = ["deck", "super", "sub"]; st.line_chart(h, height=220)
        st.markdown("#### Work orders since (SIMULATED)")
        st.dataframe(pd.DataFrame(d["work_orders"])[["DATE_OPENED", "WORK_TYPE", "CATEGORY", "STATUS"]] if d["work_orders"] else pd.DataFrame(), hide_index=True, width='stretch', height=220)
        if d["worst_elements"]:
            st.markdown("#### Worst elements (real 2025 element data)")
            st.dataframe(pd.DataFrame(d["worst_elements"])[["ELEMENT_NAME", "TOTAL_QTY", "pct_poor_or_severe"]], hide_index=True, width='stretch')
    if st.button(f"Draft work order for {pick}", type="primary"):
        wo = engine.draft_work_order(pick, requested_by=st.session_state["engineer"] + " (via app)")
        st.success(f"Drafted {wo['draft_id']}: {wo['title']}. Review it in Approvals.")

# ---------- 3. ask grok ----------
with tab_ask:
    st.caption("Ask in plain words. The agent uses the same tools as Grok Bot: action_list, bridge_detail, draft_work_order, summary_stats.")
    hist = st.session_state.setdefault("chat", [])
    ex = st.columns(3)
    preset = None
    for i, s in enumerate(["Which bridges need action first, and why?", "What does the inspector say about A-13-020?", "Draft a work order for B-16-061"]):
        if ex[i].button(s, key=f"ex{i}"): preset = s
    for m in hist:
        with st.chat_message(m["role"]): st.markdown(m["content"])
    prompt = st.chat_input("Ask Drawbridge…") or preset
    if prompt:
        with st.chat_message("user"): st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Grok is checking the reports…"):
                ans, trace = agent.ask(prompt, history=[{"role": m["role"], "content": m["content"]} for m in hist[-6:]])
            st.markdown(ans)
            if trace: st.caption("Tools used: " + ", ".join(f"{t['tool']}({', '.join(f'{k}={v}' for k, v in t['args'].items())})" for t in trace))
        hist += [{"role": "user", "content": prompt}, {"role": "assistant", "content": ans}]

# ---------- 4. approvals ----------
with tab_appr:
    pend = engine.drafts("PENDING")
    st.markdown(f"### {len(pend)} work orders waiting for an engineer")
    st.caption("Drafts come from the app, the in-app agent or Grok Bot. Nothing is sent anywhere until an engineer approves.")
    for wo in pend:
        with st.container(border=True):
            st.markdown(f"**{wo['bridge']} · {wo['title']}** · {wo['tier']} {badge(wo['label'])} · requested by {wo['requested_by']}", unsafe_allow_html=True)
            c1, c2 = st.columns([3, 2])
            c1.markdown(f"**Because:** {wo['because']}")
            if wo["quote"]: c1.markdown(f'<div class="quote">“{wo["quote"]}”</div>', unsafe_allow_html=True)
            c1.caption(f"Cite: {wo['cite']}")
            c2.markdown(f"**Crew:** {wo['crew']} (booked through {wo['crew_booked_through']})  \n**Window:** {wo['window']}  \n{wo['winter_note']}")
            if wo["cost_lines"]:
                c2.dataframe(pd.DataFrame(wo["cost_lines"])[["item", "bid_item", "qty", "unit", "unit_price", "total"]], hide_index=True)
            c2.markdown(f"**Cost:** {'$' + format(wo['cost_total'], ',') if wo['cost_total'] else 'not estimated'}  \n_{wo['cost_note']}_")
            e1, e2, e3, e4 = st.columns([2, 1, 1, 1])
            note = e1.text_input("Note / edit", key="n" + wo["draft_id"], placeholder="e.g. move window to next week")
            if e2.button("Approve", key="a" + wo["draft_id"], type="primary"):
                engine.decide(wo["draft_id"], "APPROVED", st.session_state["engineer"], note); st.rerun()
            if e3.button("Approve with edit", key="e" + wo["draft_id"], disabled=not note):
                engine.decide(wo["draft_id"], "EDITED", st.session_state["engineer"], note, {"engineer_edit": note}); st.rerun()
            if e4.button("Reject", key="r" + wo["draft_id"]):
                engine.decide(wo["draft_id"], "REJECTED", st.session_state["engineer"], note); st.rerun()
    done = [x for x in engine.drafts() if x["status"] != "PENDING"]
    if done:
        st.markdown("#### Decided")
        df = pd.DataFrame(done)[["decided", "engineer", "status", "bridge", "title", "cost_total", "note"]]
        st.dataframe(df, hide_index=True, width='stretch')
        st.download_button("Export approved (CSV for the maintenance system)", df[df.status == "APPROVED"].to_csv(index=False), "approved_work_orders.csv")

# ---------- 5. audit ----------
with tab_audit:
    st.caption("Every question, draft and decision, with who and when. Stored locally in SQLite.")
    st.dataframe(pd.DataFrame(engine.audit_log()), hide_index=True, width='stretch')
