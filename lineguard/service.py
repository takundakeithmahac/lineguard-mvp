"""Web service: one request in, one response out. Used by the Vercel function and the local dev server."""
import hashlib
import json
import tempfile
from datetime import date
from pathlib import Path

from . import backtest, ledger, report
from .engine import run_audit
from .ingest import InputError, build_model, parse_csv, to_day
from .template import load_template

MAX_BYTES = 2_000_000
MAX_RUNS = 4000


def _audit(req):
    texts = {k: str(req.get(k) or "") for k in ("schedule", "equipment", "orders")}
    if sum(len(v) for v in texts.values()) > MAX_BYTES:
        raise InputError(["Files are too large for the online demo (2 MB in total)."])
    template = load_template(req.get("template") or "data_center")
    as_of = req.get("as_of") or date.today().isoformat()
    runs = max(200, min(MAX_RUNS, int(req.get("runs") or MAX_RUNS)))
    model = build_model(texts, template, as_of=as_of)
    return run_audit(model, template, seed=int(req.get("seed") or 7), runs=runs), texts


def _forecasts(audit):
    return [{"item_id": r.item.id, "delivered": r.item.delivered, "arrival_p10": r.arrival_p10, "arrival_p90": r.arrival_p90}
            for r in audit.radar]


def handle(body):
    """Returns (status, content_type, bytes, filename or None)."""
    try:
        req = json.loads(body or b"{}")
    except ValueError:
        return _json(400, {"errors": ["The request is not valid JSON."]})
    fmt = req.get("format", "json")
    fictional = bool(req.get("fictional"))
    try:
        audit, texts = _audit(req)
        if fmt == "json":
            return _json(200, report.to_dict(audit, fictional))
        if fmt == "backtest":
            actuals = {r["item_id"]: to_day(r["actual_arrival"]) for r in parse_csv(str(req.get("actuals") or "")) if r.get("actual_arrival")}
            res = backtest.calibration(_forecasts(audit), actuals)
            return _json(200, res)
        with tempfile.TemporaryDirectory() as tmp:
            if fmt == "pdf":
                path = Path(tmp) / "audit.pdf"
                report.write_pdf(audit, path, fictional, req.get("customer", ""))
                return 200, "application/pdf", path.read_bytes(), "lineguard-audit.pdf"
            if fmt == "xlsx":
                path = Path(tmp) / "audit.xlsx"
                report.write_excel(audit, path, fictional)
                return 200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", path.read_bytes(), "lineguard-audit.xlsx"
            if fmt == "ledger":
                path = Path(tmp) / "baseline.db"
                h = hashlib.sha256("".join(texts[k] for k in sorted(texts)).encode()).hexdigest()
                ledger.save_audit(path, audit, customer=req.get("customer", ""), input_hash=h)
                return 200, "application/vnd.sqlite3", path.read_bytes(), "lineguard-baseline.db"
        return _json(400, {"errors": [f"Unknown format {fmt}."]})
    except InputError as e:
        return _json(400, {"errors": e.errors})
    except (KeyError, ValueError) as e:
        return _json(400, {"errors": [f"The audit could not run: {e}. Check column names and that dates are YYYY-MM-DD."]})


def _json(status, obj):
    return status, "application/json", json.dumps(obj, default=float).encode(), None
