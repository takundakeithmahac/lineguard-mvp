"""Value Ledger on a local SQLite file: thin wrappers over store.SqliteStore, used by the CLI and tests.

Every audit saves its no-action forecast before anything else. Later, actual arrivals and milestone
dates are recorded against it, and value protected is reported as a conservative range.
"""
from . import store


def save_audit(path, audit, customer, input_hash, received_at=None):
    return store.SqliteStore(path).save_audit(audit, customer=customer, input_hash=input_hash, received_at=received_at)


def load_audit(path, audit_id):
    return store.SqliteStore(path).load_audit(audit_id)


def record_item_outcome(path, audit_id, item_id, actual_arrival_day, action_taken=""):
    store.SqliteStore(path).add_outcomes(audit_id, items=[{"item_id": item_id, "actual_arrival": actual_arrival_day, "action_taken": action_taken}])


def record_site_outcome(path, audit_id, site_id, actual_slip_days, recovery_spend=0.0):
    store.SqliteStore(path).add_outcomes(audit_id, sites=[{"site_id": site_id, "actual_slip_days": actual_slip_days, "recovery_spend": recovery_spend}])


def value_report(path, audit_id):
    return store.value_report(load_audit(path, audit_id))
