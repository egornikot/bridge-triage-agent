"""What data we used, how much of it, what is real, and what we had to clean. Feeds the first screen."""
from . import config, data, engine

SOURCES = [  # table, label, what it is, what Drawbridge uses it for
    ("derived_bridges", "REAL", "200 bridges, 2025 National Bridge Inventory", "identity, traffic, detour, current ratings"),
    ("derived_rating_history", "REAL", "NBI ratings 1992-2025", "deterioration, rating collapses, checks A/B"),
    ("derived_elements", "REAL", "2025 element condition states (104 NHS bridges)", "hidden deterioration under 'Fair'"),
    ("derived_unit_costs", "REAL", "553 pay items from three 2026 MassDOT bid tabs", "work-order cost"),
    ("public_storm_events", "REAL", "NOAA storm events in MA, 2015-2026", "flood → scour follow-up (check C)"),
    ("derived_projects", "REAL", "MassDOT design-build project list", "already funded?"),
    ("simulated_work_orders", "SIMULATED", "maintenance work orders, Dec 2021-Nov 2026", "did anyone act? (silent drop, A, B, C)"),
    ("simulated_crews_calendar", "SIMULATED", "7 crews: skills, winter limits, booked-through", "who can do it, and when"),
]

def sources():
    out = []
    for t, label, what, use in SOURCES:
        n = data._rows(f"select count(*) n from {t}")[0]["n"]
        out.append({"source": t, "label": label, "rows": n, "what": what, "used_for": use})
    return out

def reports():
    reps = engine.load_reports()
    docs = config.BRIDGES_DIR / "docs"
    groups = [("Simulated reports, current cycle", "SIMULATED", [r for r in reps if r["label"] == "SIMULATED" and r["cycle"] == "current"]),
              ("Simulated reports, prior cycle", "SIMULATED", [r for r in reps if r["cycle"] == "prior"]),
              ("Real town reports (Ashfield, Pittsfield, Plymouth)", "REAL", [r for r in reps if r["label"] == "PUBLIC"])]
    rows = [{"documents": g, "label": l, "files": len(rs), "joined to a bridge": sum(1 for r in rs if r.get("sn")),
             "findings": sum(len(r["findings"]) for r in rs)} for g, l, rs in groups]
    scans = list((docs / "SIMULATED_scanned").glob("*.pdf"))
    rows.append({"documents": "Scanned copies (no text layer: Grok vision)", "label": "SIMULATED", "files": len(scans),
                 "joined to a bridge": len(scans), "findings": sum(len((r.get("scan_read") or {}).get("findings") or []) for r in reps)})
    return rows

def cleaning():
    reps = engine.load_reports()
    unjoined = [r["file"] for r in reps if not r.get("sn")]
    multi = data._rows("""select substr(STRUCTURE_NUMBER_008,1,6) p, count(*) n from derived_bridges group by p having n>1""")
    return [
        f"One BR. DEPT. NO. can cover several structures ({len(multi)} cases in the 200, e.g. B-16-017 has {next((m['n'] for m in multi if m['p']=='B16017'), '?')}). Reports are joined on BR. DEPT. NO. + B.I.N., never on the first match.",
        "Rating history is joined on CURRENT_STRUCTURE_NUMBER_008: the number used each year changed (MHD → DOT in 2010).",
        "Scanned PDFs have no text layer; they are read by Grok vision, and digital quotes are checked word-for-word against the page text.",
        "Every flag carries its source file and page, and a label: REAL only when every input is public data.",
        f"{len(unjoined)} real reports are not in the 200-bridge set (" + ", ".join(unjoined[:3]) + "); shown, not scored." if unjoined else "All reports joined.",
    ]
