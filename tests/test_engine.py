"""Layer 2: hand-checkable cases."""
from lineguard.ingest import build_model
from lineguard.engine import run_audit
from lineguard.fixes import build_fixes

from conftest import flat_template, texts

SCHED = """site_id,site_name,mw,milestone_date,value_per_day_usd
A,Site A,10,2027-04-01,100000"""
EQUIP_HEAD = "item_id,site_id,item_type,rating,supplier"
PO_HEAD = "item_id,confirmed_ship,status,delivered_date,route,price_usd"


def audit(template, equip_rows, po_rows, sched=SCHED, as_of="2026-11-02", **kw):
    t = texts(sched, EQUIP_HEAD + "\n" + "\n".join(equip_rows), PO_HEAD + "\n" + "\n".join(po_rows))
    model = build_model(t, template, as_of=as_of)
    return model, run_audit(model, template, seed=7, **kw)


def test_need_by_is_milestone_minus_install_days(template):
    t = flat_template(template)
    model, _ = audit(t, ["T1,A,Power transformer,x,Any"], ["T1,2026-12-01,Open,,Truck,1000"])
    # 2027-04-01 minus 70 days = 2027-01-21
    assert model.date_str(model.items[0].need_by) == "2027-01-21"


def test_zero_spread_exposure_is_exact(template):
    t = flat_template(template)
    # Need-by 2027-01-21; ship (= arrival) 2027-01-31 -> 10 days late x $100K
    _, a = audit(t, ["T1,A,Power transformer,x,Any"], ["T1,2027-01-31,Open,,Truck,1000"])
    assert a.base.total == 1_000_000
    assert a.site_rows[0].prob_late == 1.0
    assert a.site_rows[0].setter.item.id == "T1"


def test_site_waits_for_the_last_item_not_the_sum(template):
    t = flat_template(template)
    # Transformer need-by Jan 21, UPS need-by Mar 4 (28 days)
    _, a = audit(t, ["T1,A,Power transformer,x,Any", "U1,A,UPS,y,Any"],
                 ["T1,2027-01-31,Open,,Truck,1000", "U1,2027-04-03,Open,,Truck,1000"])
    assert a.base.total == 30 * 100_000  # max(10, 30), not 40
    assert a.site_rows[0].setter.item.id == "U1"


def test_late_is_not_the_same_as_costly(template):
    t = flat_template(template)
    _, a = audit(t, ["T1,A,Power transformer,x,Any", "U1,A,UPS,y,Any"],
                 ["T1,2027-01-31,Open,,Truck,1000", "U1,2027-04-03,Open,,Truck,1000"])
    by_id = {r.item.id: r for r in a.radar}
    assert by_id["T1"].prob_late == 1.0
    assert by_id["T1"].marginal == 0  # rushing it alone protects nothing
    # Fixing U1 alone leaves T1 10 days late, so it removes 30 - 10 = 20 days
    assert by_id["U1"].marginal == 2_000_000


def test_early_items_cost_nothing(template):
    t = flat_template(template)
    _, a = audit(t, ["T1,A,Power transformer,x,Any"], ["T1,2026-12-01,Open,,Truck,1000"])
    assert a.base.total == 0


def test_delivered_items_are_never_late_and_get_no_fixes(template):
    t = flat_template(template)
    _, a = audit(t, ["T1,A,Power transformer,x,Kessler"], ["T1,2026-10-01,Delivered,2026-10-20,Truck,1000"])
    assert a.base.total == 0
    assert a.ranked == []


def test_seed_makes_results_reproducible(template, sample_texts):
    m = build_model(sample_texts, template, as_of="2026-11-02")
    a1, a2 = run_audit(m, template, seed=3, runs=500), run_audit(m, template, seed=3, runs=500)
    assert a1.base.total == a2.base.total
    assert [p.title for p in a1.plan] == [p.title for p in a2.plan]


def test_transfer_is_offered_between_sites_and_counts_both(template):
    t = flat_template(template)
    sched = """site_id,site_name,mw,milestone_date,value_per_day_usd
A,Site A,10,2027-03-01,100000
B,Site B,10,2027-09-01,100000"""
    # A's transformer arrives late (Mar 1 vs need-by Dec 21); B's is early and B does not need it until June
    model, a = audit(t, ["TA,A,Power transformer,same,Any", "TB,B,Power transformer,same,Any"],
                     ["TA,2027-03-01,Open,,Truck,1000000", "TB,2026-12-01,Open,,Truck,1000000"], sched=sched)
    transfers = [o for o in a.ranked if o.kind == "Transfer"]
    assert len(transfers) == 1 and transfers[0].title.startswith("Move TB from Site B to Site A")
    assert a.plan[0].kind == "Transfer"
    # A gains, B is unaffected because TA still reaches B before B's need-by
    assert a.plan[0].per_site[0] > 0 and abs(a.plan[0].per_site[1]) < 1


def test_no_plan_when_nothing_pays(template):
    t = flat_template(template)
    for f in t["fixes"]:
        f["cost"] = {"fixed": 10**12}
    _, a = audit(t, ["T1,A,Power transformer,x,Any"], ["T1,2027-01-31,Open,,Truck,1000"])
    assert a.ranked and a.plan == []
    assert a.after.total == a.base.total


def test_default_value_of_a_day_is_labelled(template):
    sched = """site_id,mw,milestone_date
A,10,2027-04-01"""
    model, _ = audit(flat_template(template), ["T1,A,Power transformer,x,Any"], ["T1,2026-12-01,Open,,Truck,1000"], sched=sched)
    assert model.sites[0].vpd == 78_900 and model.sites[0].vpd_assumed
    assert any("value of a day" in s.lower() for s in model.assumptions)


def test_fix_catalogue_follows_template_rules(sample_audit):
    kinds = {}
    for o in sample_audit.ranked:
        kinds.setdefault(o.kind, set()).add(o.title.split()[0])
    assert {"Temporary power", "Air freight", "Factory expedite", "Broker unit", "Resequence", "Transfer"} <= set(kinds)
    temp = [o for o in sample_audit.ranked if o.kind == "Temporary power"]
    assert len(temp) == 1 and temp[0].cost == 40 * 45000
