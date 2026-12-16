# LineGuard MVP: build plan and test plan (written before code)

Source: VentoryOS Doc 1 (MVP technical design), Doc 5 (MVP hypotheses), the data center brief,
Doc 3 (technical roadmap) and the live demo artifact "LineGuard Risk Audit".

## What the MVP is

The **Long-Lead Risk Audit**. A data center builder sends three spreadsheets. I run the engine
myself and send back within 48 hours:

| Output | Contents |
|---|---|
| Risk Radar | Per item: chance late, milestone it gates, slip P50/P80, dollars at risk, whether it sets the date |
| Site exposure | Per site: expected exposure, chance of slipping, which item sets the date |
| Recovery Plan | Fixes ranked by exposure removed per dollar (RVD), re-ranked after each pick, while RVD > 1 |
| Decision Records | Per fix: situation, choice, cost, effect by site, options, confidence, what would change it |
| Baseline log | Today's no-action forecast for every item, stored (the seed of the Value Ledger) |
| Reports | PDF and Excel, every assumed value labelled |

**Out of scope** (Doc 1): email/PDF reading, tracking APIs, P6/SAP/Procore connectors, logins,
dashboards, auto-approval, other industries. The demo web page stays the front end.

**It must prove three things**: pricing works (4 of 5 top risks agreed), ranking finds money
(≥ $500K fix the team missed), and someone pays (1 pilot from 3 audits).

## Design rules that keep the $1T path open

1. **General core + industry template.** The core never names a transformer or a data center.
   Item types, install days, supplier slip, transit routes and the fix catalogue live in
   `templates/data_center.json`. (Doc 1 target: 100% of the core has no data-center logic.)
2. **Baseline from day one.** Every audit writes its no-action forecast to SQLite before anything else.
3. **Every number comes from the engine.** Decision Records are filled from engine numbers;
   a language model may later only rephrase them.
4. **Same random draws for every option** so fixes are compared fairly (common random numbers).
5. **Reproducible.** Same input + same seed = same report, byte for byte in the numbers.

## Step-by-step build

| # | Step | Module | Done when |
|---|---|---|---|
| 1 | Template file: install days, supplier slip, transit by route, fix catalogue | `templates/data_center.json`, `template.py` | Loads and validates |
| 2 | Ingest and validate the three CSVs; join items to sites and POs; label assumed values | `ingest.py` | Clear errors for every bad input |
| 3 | Map each item to its milestone; need-by = milestone date − install days | `ingest.py` | Need-by matches hand calculation |
| 4 | Predict arrivals: confirmed ship + supplier slip + transit, 4,000 scenarios, seeded | `engine.py` | Matches the demo's engine draw for draw |
| 5 | Simulate: a site energizes when its last critical item arrives; price exposure = value of a day × mean slip | `engine.py` | Hand-checkable on a 1-site toy case |
| 6 | Radar: chance late, P50/P80, dollars at risk (exposure removed if this item alone were on time), date setter | `engine.py` | "Late, not costly" item found |
| 7 | Build fixes from the template catalogue, including cross-site transfers | `fixes.py` | Each fix type appears where its rule says |
| 8 | Rank by RVD across all sites; greedy plan with re-ranking while RVD > 1 | `rank.py` | Same plan as the demo |
| 9 | Decision Records from engine numbers | `records.py` | Every number in the text traces to the engine |
| 10 | Baseline store + outcomes + value-protected range (Value Ledger seed) | `ledger.py` | Audit can be re-read; outcomes compared to baseline |
| 11 | Back-test calibration: share of actual arrivals inside the 80% range | `backtest.py` | Reports a % against the 70–90% target |
| 12 | Reports: Excel workbook, PDF, JSON for the web page | `report.py` | Files open; numbers equal the engine's |
| 13 | CLI: `audit`, `outcome`, `backtest`, with timestamps for the 48-hour measure | `cli.py` | One command runs a full audit |

## How it is tested, before any code is written

### Layer 1: golden parity with the demo (the strongest test)
The demo already runs a JavaScript version of the engine. Before writing the Python engine, I run the
demo's own engine in Node on the sample portfolio and save its numbers to `tests/golden/demo_sample.json`.
The Python engine uses the same seeded generator (mulberry32 + Box-Muller), so on the same data it must
reproduce: total exposure, exposure per site, P50/P80 per site, every item's chance late and dollars at
risk, every option's RVD, and the exact plan steps, to within 0.01%.
This proves the port is faithful, so the demo shown to prospects and the report sent to them agree.

### Layer 2: unit tests on hand-checkable cases (written first, they fail until the code exists)
| Test | Input | Expected |
|---|---|---|
| Need-by | Energization 1 Apr, transformer (70 install days) | Need-by 21 Jan |
| Zero spread | One item, no slip, no transit spread, arrives 10 days after need-by, $100K/day | Exposure exactly $1.0M |
| Max, not sum | Two items late 10 and 30 days at one site | Site slip 30 days, not 40 |
| Delivered | Item marked delivered | Never late, no fixes offered |
| Early is free | Item arrives before need-by | Exposure $0 (no negative credit) |
| Late, not costly | Item late 10 days behind one late 60 days | Its dollars at risk ≈ $0 |
| Transfer | Same type and rating, donor ≥ 14 days earlier, other site | Transfer offered and counts both sites |
| Greedy stop | All fixes cost more than they remove | Empty plan |
| Seed | Same input twice | Identical numbers |
| Default value of a day | Schedule without value column | $7,890 × MW, labelled "assumed" |

### Layer 3: input validation (what real customer files will break)
Missing column, unknown site, item without a PO, bad date, empty file, extra spaces, quoted commas,
unknown supplier (falls back to default, labelled). Each must give a plain-English error or a label,
never a crash.

### Layer 4: Value Ledger and back-test
Write an audit, read it back unchanged. Record actual arrivals; check calibration % and the
value-protected range (conservative: low end uses the no-action P20, high end the P50).

### Layer 5: architecture rule
A test scans the core modules for data-center words (transformer, switchgear, chiller, …) and fails if
any appear. This is Doc 1's "engine reuse = 100% of the core" measure, enforced automatically.

### Layer 6: end-to-end
`lineguard audit sample_data` produces the PDF, the Excel file, the JSON and a ledger row; the Excel
headline numbers equal the engine's.

## How you test it with real people (Doc 5, after the code passes)

| Hypothesis | What you do with the MVP | Pass mark |
|---|---|---|
| H3 Data access | Ask every interviewee for the three files under NDA | 5 shares by week 8 |
| H4 Credible model | Send the Radar; ask the procurement lead to mark the top 5 | 4 of 5 agreed; 70–90% calibration on a back-test |
| H5 Money found | Compare the plan with what the team did | ≥ $500K fix missed, per audit |
| H6 Transfers | Count audits where a transfer is a top-3 fix | 1 of 3 audits |
| H7 Pays | Ask for a $25K–$50K 90-day pilot after each audit | 1 signed of 3 |
| H8 Proof wanted | Show the baseline log | They ask to show it to bosses, lenders or insurers |

Run the back-test on one closed project first (`lineguard backtest`, with `--as-of` set to a past date):
it is the cheapest way to check calibration before a live audit.
