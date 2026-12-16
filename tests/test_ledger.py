"""Layer 4: the baseline store (Value Ledger seed) and the back-test."""
import numpy as np

from lineguard import ledger, backtest


def test_baseline_round_trip(tmp_path, sample_audit):
    db = tmp_path / "ledger.db"
    aid = ledger.save_audit(db, sample_audit, customer="Demo", input_hash="abc", received_at="2026-11-01T09:00:00")
    saved = ledger.load_audit(db, aid)
    assert saved["audit"]["customer"] == "Demo"
    assert saved["audit"]["total_before"] == round(sample_audit.base.total, 2)
    assert len(saved["forecasts"]) == len(sample_audit.model.items)
    assert len(saved["site_forecasts"]) == 3
    assert len(saved["options"]) == len(sample_audit.ranked)
    assert sum(1 for o in saved["options"] if o["plan_step"]) == len(sample_audit.plan)
    assert len(saved["decision_records"]) == len(sample_audit.plan)
    f = {x["item_id"]: x for x in saved["forecasts"]}["S1-SWG-A"]
    assert f["arrival_p10"] <= f["arrival_p50"] <= f["arrival_p90"]


def test_calibration_counts_arrivals_inside_the_80_range(tmp_path, sample_audit):
    db = tmp_path / "ledger.db"
    aid = ledger.save_audit(db, sample_audit, customer="Demo", input_hash="x")
    fc = ledger.load_audit(db, aid)["forecasts"]
    open_items = [f for f in fc if not f["delivered"]]
    actuals = {}
    for k, f in enumerate(open_items):  # 8 of 10 inside, 2 outside
        actuals[f["item_id"]] = f["arrival_p50"] if k % 5 else f["arrival_p90"] + 30
    res = backtest.calibration(fc, actuals)
    assert res["n"] == len(open_items)
    assert abs(res["share_inside_80"] - 0.8) < 0.05


def test_value_protected_is_a_conservative_range(tmp_path, sample_audit):
    db = tmp_path / "ledger.db"
    aid = ledger.save_audit(db, sample_audit, customer="Demo", input_hash="x")
    sites = ledger.load_audit(db, aid)["site_forecasts"]
    s1 = sites[0]
    # Site 1 actually energizes on its planned date (0 days of slip), having spent $85K
    ledger.record_site_outcome(db, aid, s1["site_id"], actual_slip_days=0, recovery_spend=85_000)
    v = ledger.value_report(db, aid)[0]
    assert v["value_low"] == round(s1["value_per_day"] * max(0, s1["slip_p20"]), 2)
    assert v["value_high"] == round(s1["value_per_day"] * max(0, s1["slip_p50"]), 2)
    assert v["value_low"] <= v["value_high"]
    assert v["net_low"] == v["value_low"] - 85_000
