"""The web service: the same engine behind the deployed page."""
import json

from lineguard.service import handle
from conftest import SAMPLE, DEMO_AS_OF


def req(**kw):
    body = {k: (SAMPLE / f"{k}.csv").read_text() for k in ("schedule", "equipment", "orders")}
    body.update(as_of=DEMO_AS_OF, **kw)
    return json.dumps(body).encode()


def test_json_audit_matches_engine(golden):
    status, ctype, data, _ = handle(req())
    d = json.loads(data)
    assert status == 200 and ctype == "application/json"
    assert abs(d["summary"]["total_before"] - golden["total_before"]) < 50
    assert [p["title"] for p in d["plan"]] == [g["title"] for g in golden["plan"]]
    assert sum(d["sites"][0]["histogram"]["counts"]) == 4000
    assert any(r["status"] == "Late, not costly" for r in d["radar"])


def test_files():
    for fmt, magic in [("pdf", b"%PDF"), ("xlsx", b"PK"), ("ledger", b"SQLite format 3")]:
        status, _, data, name = handle(req(format=fmt))
        assert status == 200 and data.startswith(magic) and name


def test_backtest():
    actuals = (SAMPLE.parent / "examples" / "actual_arrivals.csv").read_text()
    status, _, data, _ = handle(req(format="backtest", actuals=actuals))
    d = json.loads(data)
    assert status == 200 and d["n"] == 10 and 0 <= d["share_inside_80"] <= 1


def test_errors_are_plain():
    status, _, data, _ = handle(json.dumps({"schedule": "site_id,mw\nA,1", "equipment": "", "orders": ""}).encode())
    assert status == 400 and "milestone_date" in " ".join(json.loads(data)["errors"])
    status, _, data, _ = handle(b"not json")
    assert status == 400
