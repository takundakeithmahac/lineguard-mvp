"""Baseline store: the seed of the Value Ledger.

Every audit saves its no-action forecast before anything else. Later, actual arrivals and milestone
dates are recorded against it, and value protected is reported as a conservative range.
"""
import json
import sqlite3
from datetime import datetime, timezone

from .ingest import from_day

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY, created_at TEXT, received_at TEXT, customer TEXT, template TEXT,
  as_of TEXT, seed INTEGER, runs INTEGER, input_hash TEXT, total_before REAL, total_after REAL,
  plan_cost REAL, assumptions TEXT);
CREATE TABLE IF NOT EXISTS site_forecast (
  audit_id INTEGER, site_id TEXT, name TEXT, milestone TEXT, milestone_date TEXT, capacity REAL,
  value_per_day REAL, value_assumed INTEGER, expected_exposure REAL, prob_late REAL,
  slip_p20 REAL, slip_p50 REAL, slip_p80 REAL, date_setter TEXT, setter_share REAL);
CREATE TABLE IF NOT EXISTS forecast (
  audit_id INTEGER, item_id TEXT, site_id TEXT, item_type TEXT, supplier TEXT, delivered INTEGER,
  need_by TEXT, prob_late REAL, late_p50 REAL, late_p80 REAL, dollars_at_risk REAL,
  arrival_p10 REAL, arrival_p50 REAL, arrival_p90 REAL, arrival_p50_date TEXT);
CREATE TABLE IF NOT EXISTS fix_option (
  audit_id INTEGER, kind TEXT, title TEXT, cost REAL, removed REAL, rvd REAL, recommended INTEGER, plan_step INTEGER);
CREATE TABLE IF NOT EXISTS decision_record (audit_id INTEGER, step INTEGER, body TEXT);
CREATE TABLE IF NOT EXISTS outcome (
  audit_id INTEGER, item_id TEXT, actual_arrival REAL, action_taken TEXT, recorded_at TEXT);
CREATE TABLE IF NOT EXISTS site_outcome (
  audit_id INTEGER, site_id TEXT, actual_slip_days REAL, recovery_spend REAL, recorded_at TEXT);
"""


def connect(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_audit(path, audit, customer, input_hash, received_at=None):
    m = audit.model
    plan_titles = {p.title: p.step for p in audit.plan}
    with connect(path) as con:
        cur = con.execute(
            "INSERT INTO audit (created_at, received_at, customer, template, as_of, seed, runs, input_hash, total_before, total_after, plan_cost, assumptions) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (_now(), received_at, customer, m.template_name, from_day(m.as_of), audit.seed, audit.runs, input_hash,
             round(audit.base.total, 2), round(audit.after.total, 2), sum(p.cost for p in audit.plan), json.dumps(m.assumptions)))
        aid = cur.lastrowid
        for r in audit.site_rows:
            s = r.site
            con.execute("INSERT INTO site_forecast VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (aid, s.id, s.name, s.milestone, from_day(s.date), s.capacity, s.vpd, int(s.vpd_assumed), round(r.exposure, 2),
                         r.prob_late, r.p20, r.p50, r.p80, r.setter.item.id if r.setter else None, r.setter.share if r.setter else None))
        for r in audit.radar:
            it = r.item
            con.execute("INSERT INTO forecast VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (aid, it.id, it.site, it.type, it.supplier, int(it.delivered), from_day(it.need_by), r.prob_late,
                         r.late50, r.late80, round(r.marginal, 2), r.arrival_p10, r.arrival_p50, r.arrival_p90, from_day(r.arrival_p50)))
        for o in audit.ranked:
            con.execute("INSERT INTO fix_option VALUES (?,?,?,?,?,?,?,?)",
                        (aid, o.kind, o.title, o.cost, round(o.removed, 2), o.rvd, int(o.rvd > 1), plan_titles.get(o.title)))
        for rec in audit.records:
            con.execute("INSERT INTO decision_record VALUES (?,?,?)", (aid, rec["step"], json.dumps(rec)))
    return aid


def load_audit(path, audit_id):
    with connect(path) as con:
        q = lambda sql: [dict(r) for r in con.execute(sql, (audit_id,))]
        return {
            "audit": q("SELECT * FROM audit WHERE id=?")[0],
            "site_forecasts": q("SELECT * FROM site_forecast WHERE audit_id=? ORDER BY rowid"),
            "forecasts": q("SELECT * FROM forecast WHERE audit_id=? ORDER BY rowid"),
            "options": q("SELECT * FROM fix_option WHERE audit_id=? ORDER BY rowid"),
            "decision_records": [json.loads(r["body"]) for r in q("SELECT body FROM decision_record WHERE audit_id=? ORDER BY step")],
            "outcomes": q("SELECT * FROM outcome WHERE audit_id=?"),
            "site_outcomes": q("SELECT * FROM site_outcome WHERE audit_id=?"),
        }


def record_item_outcome(path, audit_id, item_id, actual_arrival_day, action_taken=""):
    with connect(path) as con:
        con.execute("INSERT INTO outcome VALUES (?,?,?,?,?)", (audit_id, item_id, actual_arrival_day, action_taken, _now()))


def record_site_outcome(path, audit_id, site_id, actual_slip_days, recovery_spend=0.0):
    with connect(path) as con:
        con.execute("INSERT INTO site_outcome VALUES (?,?,?,?,?)", (audit_id, site_id, actual_slip_days, recovery_spend, _now()))


def value_report(path, audit_id):
    """Value protected per site, as a conservative range.

    The no-action world never happens, so it is estimated from the baseline: the low end assumes the
    site would only have slipped its P20, the high end its P50. Recovery spend is subtracted for net value.
    """
    data = load_audit(path, audit_id)
    fc = {s["site_id"]: s for s in data["site_forecasts"]}
    out = []
    for o in data["site_outcomes"]:
        s = fc[o["site_id"]]
        low = round(s["value_per_day"] * max(0.0, s["slip_p20"] - o["actual_slip_days"]), 2)
        high = round(s["value_per_day"] * max(0.0, s["slip_p50"] - o["actual_slip_days"]), 2)
        spend = o["recovery_spend"] or 0.0
        out.append({"site_id": o["site_id"], "name": s["name"], "actual_slip_days": o["actual_slip_days"], "recovery_spend": spend,
                    "value_low": low, "value_high": high, "net_low": low - spend, "net_high": high - spend})
    return out
