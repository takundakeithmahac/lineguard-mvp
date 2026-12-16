"""Command line: run an audit, record outcomes, back-test calibration."""
import argparse
import hashlib
import os
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

from . import backtest, report, store
from .engine import run_audit
from .ingest import InputError, build_model, parse_csv, read_inputs, to_day
from .records import money
from .template import load_template


def _store(where):
    """'supabase' uses SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from the environment; anything else is a SQLite file path."""
    if where == "supabase":
        s = store.store_from_env({k: v for k, v in os.environ.items() if k.startswith("SUPABASE_")})
        if s is None:
            raise InputError(["Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to use --ledger supabase."])
        return s
    return store.SqliteStore(where)


def cmd_audit(a):
    t0 = time.time()
    led = _store(a.ledger) if a.ledger else None
    template = load_template(a.template)
    texts = read_inputs(a.data)
    model = build_model(texts, template, as_of=a.as_of or date.today().isoformat())
    audit = run_audit(model, template, seed=a.seed, runs=a.runs)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report.write_json(audit, out / "audit.json", a.fictional)
    report.write_excel(audit, out / "audit.xlsx", a.fictional)
    report.write_pdf(audit, out / "audit.pdf", a.fictional, a.customer)
    s = report.summary(audit)
    print(f"Audit of {len(model.items)} items at {len(model.sites)} sites, {audit.runs:,} scenarios, seed {audit.seed}")
    print(f"  Expected exposure today: {money(s['total_before'])}")
    print(f"  After the recovery plan: {money(s['total_after'])} ({s['plan_steps']} actions costing {money(s['plan_cost'])}, "
          f"{s['removed_per_dollar']:.1f}x per dollar)")
    for p in audit.plan:
        print(f"  {p.step}. [{p.kind}] {p.title}: {money(p.cost)} removes {money(p.removed)} ({p.rvd:.1f}x)")
    for line in model.assumptions:
        print("  Assumed: " + line)
    if a.ledger:
        h = hashlib.sha256("".join(texts[k] for k in sorted(texts)).encode()).hexdigest()
        aid = led.save_audit(audit, customer=a.customer, input_hash=h, received_at=a.received)
        print(f"  Baseline saved to {a.ledger} ({led.kind}) as audit {aid}")
    if a.received:
        recv = datetime.fromisoformat(a.received)
        recv = recv if recv.tzinfo else recv.astimezone()
        hours = (datetime.now(timezone.utc) - recv).total_seconds() / 3600
        print(f"  Time to audit: {hours:.1f} hours since data was received (target 48)")
    print(f"  Reports in {out}/ ({time.time() - t0:.1f}s)")


def _actuals(path):
    return {r["item_id"]: to_day(r["actual_arrival"]) for r in parse_csv(Path(path).read_text()) if r.get("actual_arrival")}


def cmd_outcome(a):
    s = _store(a.ledger)
    data = s.load_audit(a.audit_id)
    items, sites = [], []
    if a.arrivals:
        items = [{"item_id": r["item_id"], "actual_arrival": float(to_day(r["actual_arrival"])), "action_taken": r.get("action_taken", "")}
                 for r in parse_csv(Path(a.arrivals).read_text()) if r.get("actual_arrival")]
    if a.sites:
        planned = {x["site_id"]: to_day(str(x["milestone_date"])[:10]) for x in data["site_forecasts"]}
        sites = [{"site_id": r["site_id"], "actual_slip_days": float(max(0, to_day(r["actual_milestone_date"]) - planned[r["site_id"]])),
                  "recovery_spend": float(r.get("recovery_spend_usd") or 0)} for r in parse_csv(Path(a.sites).read_text())]
    s.add_outcomes(a.audit_id, items=items, sites=sites)
    for v in store.value_report(s.load_audit(a.audit_id)):
        print(f"{v['name']}: slipped {v['actual_slip_days']:.0f} days; value protected {money(v['value_low'])} to {money(v['value_high'])}; "
              f"net of {money(v['recovery_spend'])} spend: {money(v['net_low'])} to {money(v['net_high'])}")


def cmd_backtest(a):
    data = _store(a.ledger).load_audit(a.audit_id)
    res = backtest.calibration(data["forecasts"], _actuals(a.arrivals))
    if not res["n"]:
        print("No matching open items with actual arrivals.")
        return
    print(f"{res['n']} items; {res['share_inside_80']:.0%} arrived inside the 80% range (target 70-90%): {res['verdict']}. "
          f"{res['early']} earlier, {res['late']} later than the range.")


def main(argv=None):
    p = argparse.ArgumentParser(prog="lineguard", description="LineGuard Long-Lead Risk Audit")
    sub = p.add_subparsers(dest="cmd", required=True)
    au = sub.add_parser("audit", help="Run an audit on a folder holding schedule.csv, equipment.csv and orders.csv")
    au.add_argument("data")
    au.add_argument("--out", default="out")
    au.add_argument("--template", default="data_center")
    au.add_argument("--as-of", help="Audit date, YYYY-MM-DD (default today; set a past date to back-test)")
    au.add_argument("--seed", type=int, default=7)
    au.add_argument("--runs", type=int, default=4000)
    au.add_argument("--ledger", help="Where to store the baseline: a SQLite file path, or supabase")
    au.add_argument("--customer", default="")
    au.add_argument("--received", help="When the customer's data arrived, ISO time, for the 48-hour measure")
    au.add_argument("--fictional", action="store_true", help="Label the report as fictional sample data")
    au.set_defaults(fn=cmd_audit)
    oc = sub.add_parser("outcome", help="Record actual arrivals and milestone dates; print value protected")
    oc.add_argument("--ledger", required=True)
    oc.add_argument("--audit-id", type=int, required=True)
    oc.add_argument("--arrivals", help="CSV: item_id, actual_arrival, action_taken")
    oc.add_argument("--sites", help="CSV: site_id, actual_milestone_date, recovery_spend_usd")
    oc.set_defaults(fn=cmd_outcome)
    bt = sub.add_parser("backtest", help="Share of actual arrivals inside the forecast's 80% range")
    bt.add_argument("--ledger", required=True)
    bt.add_argument("--audit-id", type=int, required=True)
    bt.add_argument("--arrivals", required=True, help="CSV: item_id, actual_arrival")
    bt.set_defaults(fn=cmd_backtest)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except store.StoreError as e:
        print("Ledger error: " + str(e), file=sys.stderr)
        sys.exit(3)
    except InputError as e:
        print("The audit could not run:\n  " + "\n  ".join(e.errors), file=sys.stderr)
        sys.exit(2)
