"""Layer 3: what real customer files will break."""
import pytest

from lineguard.ingest import build_model, InputError
from conftest import texts

SCHED = "site_id,mw,milestone_date\nA,10,2027-04-01"
EQUIP = "item_id,site_id,item_type,rating,supplier\nT1,A,Power transformer,x,Kessler Transformers"
PO = "item_id,confirmed_ship,status,route,price_usd\nT1,2026-12-01,Open,Truck,1000"


def errors_for(template, s=SCHED, e=EQUIP, p=PO):
    with pytest.raises(InputError) as ex:
        build_model(texts(s, e, p), template, as_of="2026-11-02")
    return " ".join(ex.value.errors)


def test_good_files_load(template):
    m = build_model(texts(SCHED, EQUIP, PO), template, as_of="2026-11-02")
    assert len(m.items) == 1 and m.items[0].supplier_known


def test_missing_column(template):
    assert 'missing the column "milestone_date"' in errors_for(template, s="site_id,mw\nA,10")


def test_unknown_site(template):
    e = "item_id,site_id,item_type,rating,supplier\nT1,ZZ,Power transformer,x,K"
    assert "points to unknown site ZZ" in errors_for(template, e=e)


def test_item_without_po(template):
    p = "item_id,confirmed_ship\nOTHER,2026-12-01"
    assert "T1 has no purchase order" in errors_for(template, p=p)


def test_bad_date(template):
    p = "item_id,confirmed_ship\nT1,01/12/2026"
    msg = errors_for(template, p=p)
    assert "T1" in msg and "YYYY-MM-DD" in msg


def test_empty_file(template):
    assert "Schedule has no rows" in errors_for(template, s="site_id,mw,milestone_date")


def test_spaces_case_and_quoted_commas(template):
    s = ' Site_ID , MW ,Milestone_Date, location\n A , 10 , 2027-04-01 ,"Reno, NV"'
    m = build_model(texts(s, EQUIP, PO), template, as_of="2026-11-02")
    assert m.sites[0].id == "A" and m.sites[0].location == "Reno, NV"


def test_unknown_supplier_falls_back_and_is_labelled(template):
    e = "item_id,site_id,item_type,rating,supplier\nT1,A,Power transformer,x,Brand New Co"
    m = build_model(texts(SCHED, e, PO), template, as_of="2026-11-02")
    assert not m.items[0].supplier_known
    assert any("Brand New Co" in a for a in m.assumptions)


def test_bad_number(template):
    s = "site_id,mw,milestone_date\nA,ten,2027-04-01"
    assert "mw" in errors_for(template, s=s).lower()
