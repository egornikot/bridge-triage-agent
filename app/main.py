"""Bridge Triage Agent: Streamlit demo.

Screens: Action list -> Bridge detail -> Draft work order (Approve / Edit / Reject, audit log).
Run:  streamlit run app/main.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import checks, data, triage, workorders  # noqa: E402

st.set_page_config(page_title="Bridge Triage Agent", page_icon="🌉", layout="wide")

ACCENT, DARK = "#E8692C", "#13202E"
st.markdown(f"""
<style>
.block-container {{padding-top: 1.6rem; max-width: 1400px;}}
h1, h2, h3 {{color: {DARK}; letter-spacing: -0.01em;}}
.tier {{display:inline-block;padding:2px 10px;border-radius:12px;font-size:0.8rem;font-weight:600;color:white;}}
.t-Immediate {{background:#B42318;}} .t-Spring {{background:#B5470F;}} .t-Next {{background:#5B6B7A;}}
.flag {{display:inline-block;padding:1px 8px;margin-right:4px;border-radius:6px;font-size:0.75rem;
        background:#FDECE3;color:#8A3A10;border:1px solid #F3C3A8;}}
.quote {{border-left:4px solid {ACCENT};padding:10px 14px;background:#FBF8F3;font-size:1.05rem;margin:6px 0 4px 0;}}
.src {{color:#5B6B7A;font-size:0.8rem;}}
.prov {{font-size:0.7rem;font-weight:700;padding:1px 6px;border-radius:4px;margin-left:6px;}}
.p-PUBLIC {{background:#E3F1E7;color:#1E6B3A;}} .p-DERIVED {{background:#E4ECF7;color:#1F4E8C;}} .p-SIMULATED {{background:#EEE;color:#555;}}
.disclaimer {{color:#7A5A00;background:#FFF7DB;padding:6px 10px;border-radius:6px;font-size:0.8rem;}}
</style>""", unsafe_allow_html=True)


@st.cache_data(show_spinner="Reading every report and checking it against the record…")
def load():
    res = triage.run_all()
    return res, triage.summary(res)


results, summ = load()
by_bdept = {r["bdept"]: r for r in results}


def tier_badge(t: str) -> str:
    return f'<span class="tier t-{t.split()[0]}">{t}</span>'


def prov(p: str) -> str:
    return f'<span class="prov p-{p}">{p}</span>'


def flag_html(fl: list[str]) -> str:
    return "".join(f'<span class="flag">{"Check " + f if len(f) == 1 else f}</span>' for f in fl)


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### 🌉 Bridge Triage Agent")
    st.caption("MassDOT Bridges track · Grokathon, Dec 5 2026")
    page = st.radio("Screen", ["Action list", "Bridge detail", "Work order", "Audit log", "How it ranks"],
                    key="page", label_visibility="collapsed")
    st.divider()
    st.markdown("**Agent status**")
    st.write(f"📄 {summ['reports_read']} reports read · {summ['findings']} findings")
    st.write(f"🌉 {summ['bridges_with_reports']} bridges checked")
    import os
    st.write("🤖 Grok: " + ("connected" if os.environ.get("XAI_API_KEY") else "offline (cached extractions)"))
    st.caption(f"Today: {data.TODAY:%b %d, %Y}")
    st.markdown('<div class="disclaimer">SIMULATED reports and work orders are synthetic, not real bridge conditions. '
                'PUBLIC = real records.</div>', unsafe_allow_html=True)


def go(page_name: str, bdept: str | None = None):
    if bdept:
        st.session_state["bdept"] = bdept
    st.session_state["page"] = page_name


# ------------------------------------------------------------------ action list
if page == "Action list":
    st.title("What needs action, and why")
    c = st.columns(4)
    c[0].metric("Immediate", summ["immediate"])
    c[1].metric("Spring window", summ["spring"])
    c[2].metric("Bridges with urgent findings", summ["urgent_bridges"])
    c[3].metric("…with a silent drop (no work order that fixes it)", summ["unaddressed_urgent"])

    f1, f2, f3 = st.columns([2, 2, 3])
    tiers = f1.multiselect("Tier", list(triage.TIER_ORDER), default=["Immediate", "Spring window"])
    dist = f2.multiselect("District", sorted({r["district"] for r in results}),
                          format_func=lambda d: f"District {int(d)}")
    q = f3.text_input("Search town or bridge", "")
    rows = [r for r in results if r["tier"] in tiers and (not dist or r["district"] in dist)
            and (not q or q.lower() in (r["town"] + r["bdept"]).lower())]

    for r in rows:
        h = r["headline"]
        hard = sorted({x["check"] for x in r["flags"] if not x.get("soft")})
        with st.container(border=True):
            a, b, c2 = st.columns([0.6, 6, 1.3])
            a.markdown(f"<div style='font-size:1.7rem;font-weight:700;color:{DARK}'>{r['rank']}</div>"
                       f"<div class='src'>score {r['score']:.0f}</div>", unsafe_allow_html=True)
            b.markdown(
                f"{tier_badge(r['tier'])} &nbsp;**{r['bdept']}** · {r['town']} · {r['carries']} over {r['crosses']} "
                f"· {r['adt']:,} vehicles/day {prov(r['report']['provenance'])}<br>"
                f"<b>{h['severity']} / {h['urgency']}</b> — {h['element']}: {h['description'][:140]}<br>"
                f"{flag_html(hard)} <span class='src'>{r['report']['file']} · p. {h['page']}"
                f"{' · scanned' if r['report'].get('scanned') else ''}</span>",
                unsafe_allow_html=True)
            c2.button("Open →", key=f"open-{r['bdept']}", on_click=go, args=("Bridge detail", r["bdept"]),
                      use_container_width=True)
            c2.button("Draft WO", key=f"wo-{r['bdept']}", on_click=go, args=("Work order", r["bdept"]),
                      use_container_width=True)

# ------------------------------------------------------------------ bridge detail
elif page == "Bridge detail":
    options = [r["bdept"] for r in results]
    cur = st.session_state.get("bdept", options[0])
    bd = st.selectbox("Bridge", options, index=options.index(cur) if cur in options else 0,
                      format_func=lambda x: f"#{by_bdept[x]['rank']}  {x} · {by_bdept[x]['town']} · {by_bdept[x]['tier']}")
    st.session_state["bdept"] = bd
    r = by_bdept[bd]
    rep, h = r["report"], r["headline"]

    st.markdown(f"## {r['bdept']} · {r['town']} {tier_badge(r['tier'])}", unsafe_allow_html=True)
    st.markdown(f"<span class='src'>{r['carries']} over {r['crosses']} · built {r['year_built']} · District {int(r['district'])} · "
               f"{r['adt']:,} vehicles/day · NBI {r['structure_number']}</span> {prov('DERIVED')}", unsafe_allow_html=True)

    left, right = st.columns([3, 2])
    with left:
        st.markdown("#### What the inspector wrote")
        st.markdown(f"<div class='quote'>“{h['quote']}”</div>"
                    f"<div class='src'>{rep['file']} · page {h['page']} · {h['severity']} / {h['urgency']} · "
                    f"read by {rep['extracted_by']} {prov(rep['provenance'])}</div>", unsafe_allow_html=True)
        st.markdown("#### What the record says")
        for x in r["flags"]:
            icon = "🟠" if x.get("soft") else "🔴"
            st.markdown(f"{icon} **{('Check ' + x['check']) if len(x['check']) == 1 else x['check']} — {x['title']}**  \n"
                        f"<span class='src'>{x['detail']}</span>", unsafe_allow_html=True)
        if not r["flags"]:
            st.write("No gaps found.")

        st.markdown("#### All findings in the newest report")
        st.dataframe(pd.DataFrame([{
            "#": f["n"], "Component": f["component"], "Element": f["element"], "Finding": f["description"],
            "Qty": f"{f['qty']:g} {f['unit']}" if f.get("qty") else "", "Severity": f["severity"],
            "Urgency": f["urgency"], "Crew": f["route"]["crew"], "Earliest": f"{f['route']['start']:%b %d %Y}",
            "Estimate": f"${f['cost']['low']:,.0f}–${f['cost']['high']:,.0f}" if f["cost"].get("low") else "n/a",
            "Gaps": ", ".join(f["flags"]), "Page": f["page"]} for f in r["findings"]]),
            hide_index=True, use_container_width=True)

    with right:
        st.markdown(f"#### Score {r['score']:.0f} / 100")
        fac = pd.DataFrame(r["factors"])
        for _, f in fac.iterrows():
            st.markdown(f"**{f['factor']}** · {f['points']:g} / {f['max']}")
            st.progress(min(1.0, f["points"] / f["max"]) if f["max"] else 0.0)
            st.caption(f["why"])

        st.markdown("#### Ratings over time (lowest of deck / super / sub) " + prov("DERIVED"), unsafe_allow_html=True)
        if r["history"]:
            import altair as alt
            hist = pd.DataFrame(r["history"], columns=["year", "lowest rating"])
            hist["source"] = ["NBI file"] * (len(hist) - 1) + ["newest report"]
            ch = alt.Chart(hist).mark_line(color=ACCENT, point=True).encode(
                x=alt.X("year:Q", axis=alt.Axis(format="d", title=None)),
                y=alt.Y("lowest rating:Q", scale=alt.Scale(domain=[0, 9]), title="rating (0–9)"),
                tooltip=["year", "lowest rating", "source"])
            st.altair_chart(ch.properties(height=190), use_container_width=True)
        fr = r["file_ratings"]
        st.caption("Federal bridge file (NBI, DERIVED): deck {deck} · super {super} · sub {sub} · channel {channel}".format(**fr)
                   + "  |  Newest report: " + " · ".join(f"{k} {v}" for k, v in rep["ratings"].items() if v != "N"))

    st.markdown("#### Memory: earlier reports on this bridge")
    st.dataframe(pd.DataFrame([{
        "Date": x["date"], "Cycle": x["cycle"], "File": x["file"], "Source": x["provenance"],
        "Read by": x["extracted_by"], "Findings": len(x["findings"]),
        "Severe/Critical": sum(f["severity"] in ("Severe", "Critical") for f in x["findings"])} for x in r["reports"]]),
        hide_index=True, use_container_width=True)

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("#### Work orders since the report " + prov("SIMULATED"), unsafe_allow_html=True)
        wo = data.work_orders_for(r["structure_number"])
        wo = wo[wo["DATE_OPENED"] >= pd.Timestamp(rep["date"])]
        st.dataframe(wo[["DATE_OPENED", "WORK_TYPE", "STATUS", "CREW"]].assign(
            DATE_OPENED=wo["DATE_OPENED"].dt.strftime("%Y-%m-%d")), hide_index=True, use_container_width=True, height=240)
        st.caption(f"{len(wo)} work orders · SIMULATED")
    with c2:
        st.markdown("#### Water and storms")
        s = r["storm"]
        if not s["over_water"]:
            st.write("Not over water.")
        else:
            st.write(f"{s['floods']} flood events in {r['county']} County in the last 5 years (NOAA, PUBLIC).")
            g = s.get("gauge")
            if g:
                st.metric(f"USGS {g['site']} peak", f"{g['peak_cfs']:,} cfs", f"{g['peak_ratio']:.0f}× median, {g['peak_date']}",
                          delta_color="inverse")
                st.caption(f"{g['name']} · latest {g['latest_cfs']} cfs · {g['source']}")
    with c3:
        st.markdown("#### Funding")
        p = r["projects"]
        if p["projects"]:
            for pr in p["projects"][:3]:
                cost = float(pr.get("EstimatedTotalContractCost") or 0)
                st.write(f"**{pr['Project']}** · {pr.get('Proj_Type', '')} · {pr.get('Status', '')} "
                         f"{'· $' + format(cost, ',.0f') if cost else ''}")
                st.caption(pr["Descriptn"])
        elif p["projects"] == []:
            st.write("**No MassDOT project names this bridge.**")
        else:
            st.write("Project table not checked.")
        tw = (triage.external.seeds().get("twins") or {}).get(r["bdept"])
        if tw:
            st.info(tw["note"])
        lo, hi = r["urgent_cost"]
        if hi:
            st.markdown(f"Urgent work estimate: **${lo:,.0f} – ${hi:,.0f}** (2026 MassDOT bid prices) {prov('DERIVED')}",
                        unsafe_allow_html=True)
        st.caption(p["source"])

    st.button("Draft the work order →", type="primary", on_click=go, args=("Work order", bd))

# ------------------------------------------------------------------ work order
elif page == "Work order":
    options = [r["bdept"] for r in results]
    cur = st.session_state.get("bdept", options[0])
    bd = st.selectbox("Bridge", options, index=options.index(cur) if cur in options else 0,
                      format_func=lambda x: f"#{by_bdept[x]['rank']}  {x} · {by_bdept[x]['town']}")
    st.session_state["bdept"] = bd
    r = by_bdept[bd]
    fidx = st.selectbox("Finding", range(len(r["findings"])),
                        format_func=lambda i: f"#{r['findings'][i]['n']} {r['findings'][i]['severity']} – "
                                              f"{r['findings'][i]['element']}: {r['findings'][i]['description'][:70]}")
    key = f"draft-{bd}-{fidx}"
    if key not in st.session_state:
        st.session_state[key] = workorders.draft(r, r["findings"][fidx])
    d = st.session_state[key]

    st.markdown(f"## Draft work order {tier_badge(d['priority'])}", unsafe_allow_html=True)
    st.caption(d["status"] + " · " + d["drafted_by"])
    with st.container(border=True):
        st.markdown(f"### {d['title']}")
        a, b = st.columns([3, 2])
        with a:
            st.markdown(f"**Bridge:** {d['bridge']}  \n**Finding:** {d['finding']}")
            st.markdown(f"**Evidence:** {d['evidence']}")
            scope = st.text_area("Scope of work (editable)", d["scope"], height=110)
            if d["record_gaps"]:
                st.markdown("**Why now:** " + " · ".join(d["record_gaps"]))
        with b:
            st.markdown(f"**Crew:** {d['crew']}  \n**Earliest start:** {d['earliest_start']}")
            st.caption(d["why_this_date"])
            st.markdown(f"**Estimate:** {d['estimate']} {prov('DERIVED')}", unsafe_allow_html=True)
            st.caption(d["estimate_basis"])
            st.markdown(f"**Priority score:** {d['score']:.0f} / 100")
    note = st.text_input("Engineer note (optional)")
    c1, c2, c3, _ = st.columns([1, 1, 1, 4])
    edited = {**d, "scope": scope}
    if c1.button("✅ Approve", type="primary"):
        workorders.record(r, "APPROVED" if scope == d["scope"] else "EDITED + APPROVED", edited, note=note)
        st.success("Approved. Logged to the audit trail. (Demo: not sent to MassDOT systems.)")
    if c2.button("✏️ Save edit"):
        workorders.record(r, "EDITED", edited, note=note)
        st.session_state[key] = edited
        st.info("Edit saved to the audit trail.")
    if c3.button("✖ Reject"):
        workorders.record(r, "REJECTED", d, note=note)
        st.warning("Rejected. Logged with your note; the agent will not re-propose it until the next report.")

# ------------------------------------------------------------------ audit log
elif page == "Audit log":
    st.title("Audit log")
    st.caption("Every approve / edit / reject, who and when. Stored locally in SQLite.")
    lg = workorders.log()
    st.dataframe(pd.DataFrame(lg), hide_index=True, use_container_width=True) if lg else st.write("No decisions yet.")

# ------------------------------------------------------------------ how it ranks
else:
    st.title("How the agent ranks")
    st.markdown("""
Every score is the sum of six factors. Every weight is visible; an engineer can change them.

| Factor | Points | From |
|---|---|---|
| **Severity** | worst finding (Critical/Immediate 40 … Minor 3), +2 per other urgent finding, +5 per record gap | Inspection reports (parser + Grok) |
| **Deterioration** | 4 per rating point lost in 10 years (max 12), +6 if lowest rating ≤ 4 | NBI ratings 1992–2025, prior reports |
| **Storms and scour** | over water: scour/channel ≤ 5 +4, floods in county +1 per 3 (max 4), gauge peak ≥ 10× normal +2 | NOAA storm events, NBI item 113, USGS |
| **Traffic and detour** | log(daily traffic)×2.5 (max 10), detour > 5 km +2, trucks ≥ 10% +1, rail below +2 | NBI |
| **Crew and season** | contract-only work +5 (order now), winter-blocked +2 (book for Apr 1) | Crew calendar, Dec 1–Mar 31 rule |
| **Cost and funding** | urgent work with no MassDOT project +2/+4 | 2026 bid prices, MassDOT project table |

**Tiers.** *Immediate*: a Critical finding, Immediate urgency, an inspector's HIGH rerating request, or a weight-limit posting the report requires but the federal file does not show.
*Spring window*: Severe or ASAP findings. *Next budget cycle*: the rest.

**Checks.**
- *Silent drop*: an ASAP/Immediate or Severe/Critical finding with no work order since the report that could fix it.
- *A*: a component rating dropped in the last 10 years and no repair work order on that component since.
- *B* (phantom closure): a repair work order was closed, and the next rating on that component still fell.
- *C*: a county flood in the last two years, the bridge is over water with scour/channel risk, and no debris or shoring work order since.
- *Words vs rating*: the inspector calls a component Critical/Severe while it is rated Fair or better.
- *Data freshness*: report contradicts the federal file, the file lags the report, rerating requested, or inspection overdue.

**Labels.** PUBLIC = real records (NBI via MassDOT, NOAA, USGS, Ashfield reports). DERIVED = organizers' processed real data
(bridge file, rating history, elements, 2026 bid prices). SIMULATED = synthetic reports, work orders, crews.
""")
    st.dataframe(pd.DataFrame([{"Rank": r["rank"], "Bridge": r["bdept"], "Town": r["town"], "Tier": r["tier"],
                                "Score": r["score"], **{f["factor"]: f["points"] for f in r["factors"]}}
                               for r in results]), hide_index=True, use_container_width=True)
