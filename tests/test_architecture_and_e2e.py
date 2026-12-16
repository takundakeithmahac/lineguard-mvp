"""Layer 5: the core holds no industry logic. Layer 6: one command produces the full audit."""
import json
import re
import subprocess
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
CORE = ["ingest.py", "engine.py", "fixes.py", "rank.py", "records.py", "ledger.py", "backtest.py", "report.py", "cli.py", "template.py", "service.py", "store.py"]
INDUSTRY_WORDS = re.compile(r"transformer|switchgear|chiller|generator|\bUPS\b|data ?cent|energiz|interconnection|\bmw\b|durban|ocean", re.I)


def test_core_has_no_data_center_logic():
    hits = []
    for name in CORE:
        for n, line in enumerate((ROOT / "lineguard" / name).read_text().splitlines(), 1):
            if INDUSTRY_WORDS.search(line):
                hits.append(f"{name}:{n}: {line.strip()}")
    assert hits == [], "Industry words in the core:\n" + "\n".join(hits)


def test_cli_audit_end_to_end(tmp_path):
    out = tmp_path / "out"
    db = tmp_path / "ledger.db"
    r = subprocess.run([sys.executable, "-m", "lineguard", "audit", str(ROOT / "sample_data"), "--out", str(out),
                        "--ledger", str(db), "--customer", "Demo", "--as-of", "2026-11-02", "--runs", "4000"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "49.9M" in r.stdout and "20.1M" in r.stdout
    for f in ["audit.xlsx", "audit.pdf", "audit.json"]:
        assert (out / f).stat().st_size > 1000, f
    data = json.loads((out / "audit.json").read_text())
    wb = openpyxl.load_workbook(out / "audit.xlsx")
    summary = {row[0].value: row[1].value for row in wb["Summary"].iter_rows(min_row=2) if row[0].value}
    assert round(summary["Expected exposure today (USD)"]) == round(data["summary"]["total_before"])
    assert set(wb.sheetnames) >= {"Summary", "Sites", "Risk Radar", "Recovery Plan", "All Options", "Decision Records", "Assumptions"}
    assert db.exists()


def test_cli_reports_bad_input_plainly(tmp_path):
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "schedule.csv").write_text("site_id,mw\nA,10\n")
    (bad / "equipment.csv").write_text("item_id,site_id,item_type,rating,supplier\n")
    (bad / "orders.csv").write_text("item_id,confirmed_ship\n")
    r = subprocess.run([sys.executable, "-m", "lineguard", "audit", str(bad), "--out", str(tmp_path / "o")],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 2
    assert "milestone_date" in r.stderr and "Traceback" not in r.stderr
