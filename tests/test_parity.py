"""Layer 1: the Python engine must reproduce the demo's JavaScript engine on the sample portfolio."""
import pytest

REL = 1e-4  # 0.01%


def close(a, b, abs_tol=1.0):
    return a == pytest.approx(b, rel=REL, abs=abs_tol)


def test_headline_numbers(sample_audit, golden):
    assert close(sample_audit.base.total, golden["total_before"])
    assert close(sample_audit.after.total, golden["total_after"])
    # The figures quoted in Doc 1
    assert round(sample_audit.base.total / 1e5) / 10 == 49.9
    assert round(sample_audit.after.total / 1e5) / 10 == 20.1


def test_sites(sample_audit, golden):
    for row, g in zip(sample_audit.site_rows, golden["sites"]):
        assert row.site.id == g["id"]
        assert close(row.exposure, g["exposure"])
        assert close(row.p50, g["p50"], abs_tol=1e-6)
        assert close(row.p80, g["p80"], abs_tol=1e-6)
        assert row.prob_late == g["prob_late"]
        assert (row.setter.item.id if row.setter else None) == g["setter"]


def test_radar(sample_audit, golden):
    assert [r.item.id for r in sample_audit.radar] == [g["id"] for g in golden["radar"]]
    for r, g in zip(sample_audit.radar, golden["radar"]):
        assert r.prob_late == g["prob_late"]
        assert close(r.marginal, g["marginal"])


def test_every_option(sample_audit, golden):
    assert len(sample_audit.ranked) == len(golden["ranked"])
    for o, g in zip(sample_audit.ranked, golden["ranked"]):
        assert (o.kind, o.title, o.cost) == (g["kind"], g["title"], g["cost"])
        assert close(o.removed, g["removed"])


def test_plan(sample_audit, golden):
    assert [(p.kind, p.title, p.cost) for p in sample_audit.plan] == [(g["kind"], g["title"], g["cost"]) for g in golden["plan"]]
    for p, g in zip(sample_audit.plan, golden["plan"]):
        assert close(p.removed, g["removed"])
        assert p.rvd == pytest.approx(g["rvd"], rel=REL)
    assert sample_audit.plan[0].kind == "Transfer"  # H6: a transfer is the top fix in the demo
