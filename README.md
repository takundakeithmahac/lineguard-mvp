# LineGuard MVP: Long-Lead Risk Audit

The VentoryOS MVP from Doc 1. Three CSVs from a data center builder go in. Out come a priced Risk Radar,
a ranked Recovery Plan, Decision Records, PDF and Excel reports, and a saved no-action baseline
(the seed of the Value Ledger). Read [PLAN.md](PLAN.md) first: it is the build and test plan.

## Web app

`public/index.html` is the front end; `api/audit.py` is a Vercel Python function that runs the same engine.
Upload the three CSVs, see the Radar, Recovery Plan and Decision Records, download the PDF, Excel and baseline
ledger, and back-test against actual arrivals. Files are used for one run and not stored.

Run it locally: `.venv/bin/python dev_server.py 8771`, then open http://localhost:8771.
Deploy: `vercel deploy --prod` from this folder (settings in `vercel.json`).

## Value Ledger on Supabase

Saved audits, recorded outcomes and value protected live in Supabase Postgres (tables `lg_*`).
The browser never talks to Supabase: only the server functions do, with the service role key.

1. Create a Supabase project (or reuse one; every table starts with `lg_`).
2. In Supabase, open SQL Editor -> New query, paste `supabase/migrations/0001_value_ledger.sql`, and run it.
3. In Vercel -> lineguard-mvp -> Settings -> Environment Variables, add for Production:
   - `SUPABASE_URL`: Project Settings -> API -> Project URL
   - `SUPABASE_SERVICE_ROLE_KEY`: Project Settings -> API -> service_role key (keep it secret)
   - `LEDGER_ACCESS_KEY`: a long random password you choose; you type it into the page to save or open audits
4. Redeploy. Section 8 of the page then says "Connected to Supabase".

Without these, the ledger stays locked and the rest of the app still works.
From your Mac: `SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... .venv/bin/python -m lineguard audit <folder> --ledger supabase`.
Locally, `dev_server.py` uses `out/dev-ledger.db` (SQLite) with no access key.

## Setup (once)

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest

## Run an audit

    .venv/bin/python -m lineguard audit sample_data --out out/sample --ledger out/ledger.db --as-of 2026-11-02 --fictional

For a customer: put their `schedule.csv`, `equipment.csv` and `orders.csv` in a folder (column names as in
`sample_data/`), drop `--fictional`, add `--customer "Name" --received 2026-12-01T09:00` to log the 48-hour measure.

## Record outcomes and check calibration

    .venv/bin/python -m lineguard backtest --ledger out/ledger.db --audit-id 1 --arrivals examples/actual_arrivals.csv
    .venv/bin/python -m lineguard outcome  --ledger out/ledger.db --audit-id 1 --arrivals examples/actual_arrivals.csv --sites examples/actual_sites.csv

The files in `examples/` are made-up actuals that show the file format only.
For a back-test on a closed project, run `audit` with `--as-of` set to a date before the equipment arrived,
then `backtest` with the real arrival dates. Target: 70-90% of arrivals inside the 80% range.

## Test

    .venv/bin/python -m pytest -q

| Layer | File | What it proves |
|---|---|---|
| Parity | `tests/test_parity.py` | Reproduces the demo's engine exactly ($49.9M -> $20.1M, same plan) |
| Hand-checked cases | `tests/test_engine.py` | Need-by, max-not-sum, late-not-costly, transfers, stop rule, seeds |
| Bad inputs | `tests/test_ingest.py` | Plain-English errors and labelled assumptions |
| Ledger | `tests/test_ledger.py` | Baseline round-trip, calibration, conservative value range |
| Architecture + end-to-end | `tests/test_architecture_and_e2e.py` | No industry words in the core; one command makes all reports |

To regenerate the golden numbers after changing the demo engine: `node tests/golden/make_golden.js`.

## Layout

- `templates/data_center.json`: everything data-center specific (install days, supplier slip, routes, fix catalogue)
- `lineguard/`: the general core: `ingest`, `engine`, `fixes`, `rank`, `records`, `ledger`, `backtest`, `report`, `service`, `cli`
- `api/audit.py`, `api/ledger.py`, `public/`: the web app
- `lineguard/store.py`: Value Ledger storage (SQLite and Supabase)
- `supabase/migrations/`: the Supabase schema

## Not in the MVP (by design, Doc 1)
Email/PDF reading, tracking APIs, P6/SAP/Procore connectors, logins, auto-approval, LLM phrasing of records.
