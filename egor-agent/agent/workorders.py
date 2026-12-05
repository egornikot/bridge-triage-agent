"""Draft work orders for engineer approval, and keep an audit log (SQLite).

Nothing is sent anywhere: a draft becomes a work order only when an engineer approves it.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime

from . import data

DB = data.REPO_ROOT / "data" / "approvals.sqlite"


def _db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, bdept TEXT, structure_number TEXT,
        action TEXT, engineer TEXT, draft_json TEXT, note TEXT)""")
    return con


def _short(t: str, n: int = 80) -> str:
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "\u2026"


def draft(r: dict, finding: dict | None = None) -> dict:
    """Template draft from the triage result. Grok rewrites the scope text when a key is set."""
    f = finding or r["headline"]
    rt, cs = f["route"], f["cost"]
    rep = r["report"]
    cost = (f"${cs['low']:,.0f} – ${cs['high']:,.0f}" if cs.get("low") else "Estimate needed")
    flags = [x for x in r["flags"] if x.get("finding") in (f["n"], None) and not x.get("soft")]
    scope = {
        "steel": "Shore or restrict the span now; heat-straighten or plate the damaged member; measure section loss and send for load rating.",
        "bearing": "Inspect and reset or replace bearings; correct anchor bolts; protect from joint leakage.",
        "riprap": "Place riprap scour countermeasure at the affected abutment; survey channel and monitor after high flows.",
        "concrete": "Remove unsound concrete, clean and treat rebar, patch with rapid-hardening repair material.",
        "joint": "Clean and reseal deck joint; flush debris from bearing seats below.",
        "patch": "Saw-cut and patch deteriorated wearing surface; seal cracks.",
        "railing": "Repair or replace damaged railing posts and rail sections.",
        "sign": "Install weight-limit posting signs at both approaches per the rating; notify district permits.",
        "paint": "Spot-clean and paint corroded steel; record section loss for the next inspection.",
    }.get(rt["kind"], "Repair per inspector recommendation.")
    d = {
        "title": f"{r['bdept']} ({r['town']}) – {f['element']}: {_short(f['description'])}",
        "bridge": f"{r['bdept']} / BIN {r['bin']} – {r['carries']} over {r['crosses']}, {r['town']}",
        "priority": r["tier"], "score": r["score"],
        "finding": f"#{f['n']} {f['component']} / {f['element']} – {f['severity']}, {f['urgency']}",
        "evidence": f"“{f['quote']}” – {rep['file']}, p. {f['page']} ({rep['provenance']})",
        "scope": scope,
        "crew": rt["crew"] + (" (contract)" if rt["contract"] else " (in-house)"),
        "earliest_start": f"{rt['start']:%b %d, %Y}",
        "why_this_date": "; ".join(rt["why"]) or "crew available",
        "estimate": cost, "estimate_basis": cs.get("basis", ""),
        "record_gaps": [f"{x['check']}: {x['title']}" for x in flags],
        "drafted_by": "Bridge Triage Agent (template)",
        "status": "DRAFT – needs engineer approval",
    }
    if os.environ.get("XAI_API_KEY") and os.environ.get("GROK_DRAFTS", "1") == "1":
        try:
            from .extract import _call_grok
            out, model = _call_grok([{"type": "text", "text":
                "Rewrite the 'scope' of this bridge work order as 2-3 precise sentences for a MassDOT crew, using only "
                "facts given. Return JSON {\"scope\": \"...\"}.\n" + json.dumps(d)}], "text")
            if out.get("scope"):
                d["scope"], d["drafted_by"] = out["scope"], f"Bridge Triage Agent (Grok {model})"
        except Exception:
            pass
    return d


def record(r: dict, action: str, d: dict, engineer: str = "demo engineer", note: str = "") -> None:
    con = _db()
    con.execute("INSERT INTO audit_log (ts, bdept, structure_number, action, engineer, draft_json, note) VALUES (?,?,?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"), r["bdept"], r["structure_number"], action, engineer,
                 json.dumps(d), note))
    con.commit()
    con.close()


def log(limit: int = 50) -> list[dict]:
    con = _db()
    rows = con.execute("SELECT ts, bdept, action, engineer, note, draft_json FROM audit_log ORDER BY id DESC LIMIT ?",
                       (limit,)).fetchall()
    con.close()
    return [{"time": t, "bridge": b, "action": a, "engineer": e, "note": n,
             "work order": json.loads(j).get("title", "")} for t, b, a, e, n, j in rows]
