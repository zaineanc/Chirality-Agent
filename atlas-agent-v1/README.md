# Atlas by Chirality: the project

Public regulator data → a SQLite + Parquet store → a FastAPI + React app and source-cited operator reports. Setup is
in the [root README](../README.md); what an update does step by step is in
[`backend/pipeline/README.md`](backend/pipeline/README.md).

- **Facts come from exact database queries**, every number computed in Python; the LLM only writes the report, in
  **one request** per report.
- The **FAISS vector DB holds narrative documents only** (today the AER in-situ decks; later company documents). Rows
  are never embedded.

## Menu (`python main.py`)

Each choice says what it will do and asks `Continue? [y/n]` (pipe it: `printf '7\ny\n' | python main.py`). Actions that
change data or use the LLM take a shared lock (`data/atlas.lock`): one at a time across the terminal and the app.

| # | Does |
|---|---|
| 1 | Update, then email the report |
| 2 | The app at http://localhost:8000 (rebuilds `frontend/build` when the code changed) |
| 3 | Update every data source (no LLM; ~5 min routinely, roughly 30+ min the first time). The log outlines the steps, prints each one's start and finish ("[n/N] ...: finished in m:ss"), and ends at "==== Update finished ... ====" |
| 4 | Email the report from the stored data |
| 5 | CSV exports to `data/exports/`: summaries, the target-list cuts, monthly series, and the Exports page's files (the update builds those too) |
| 6 | Check the database connection (changes nothing) |
| 7 | List the tables: rows, last update, purpose |
| 8 | Write each target's monthly series to the export database (`EXPORT_DB_*`) |
| 9 | 3, then 8 |
| 10 | Update only the sources that failed or were never checked (not a source whose cleaning rules changed: use 3) |
| 11 | Developer mode: backend :8000 with reload + React dev server :3000 |
| 12 | Move per-well / per-facility volumes from SQLite to Parquet (installs made before 2026-11-05) |
| 13 | Copy the Parquet volumes back into the database (or onto a company server) |
| 14 | Database health: integrity, space, tables, Parquet files, overdue sources (also the update's last step) |

## The app

Sign-in is a **mock** (accounts in `business_context/demo_accounts.json`; a member sees its own operator's benchmarks
and files). Pages: **Home** (the map: wells, facilities, pipelines, incidents, land sales; filters, selection, compare,
details: production, drilling, casing, frac chemicals, files, 3D), **Operators** (production, areas, water, flaring,
activity, fracs: each frac job opens its well), **Benchmarks** (BC drilling and completions vs anonymous peers),
**Shared** (operators' files on their wells, facilities and pipelines, reviewed by Chirality), **Transfers**,
**Incidents**, **Report**, **Exports** (monthly, yearly, registers, completions, land; each file with a description of
every column), **Sources**.

## The report

One operator (`REPORT_OPERATORS` in `backend/report/run.py`; the target list's first row or the one picked in the app),
its whole confirmed company group. `evidence.py` gathers the evidence from the database; the LLM gets it in one request
and answers a JSON table plus SUMMARY, OPERATOR PROFILES, RELEVANCE TO OUR BUSINESS and DATA GAPS, every fact cited
(`[BA-A5D4]`, `[VOLUMES-1]`, `[INSITU-<approval>-<year>-p<page>]`…). No table, no email; every raw answer is kept in
`data/logs/`. Free models allow 50 requests a day (reset 00:00 UTC); a report uses 1 (at most 3 on empty answers).

## Failures and error codes

A failing source never stops an update: it keeps its previous data and the rest still load. The run ends with each
failure's code and offers to email that error report (no report text, no target names) to `ALERT_EMAIL`. Codes live in
`backend/core/alerts.py`.

| Code | Meaning | Do |
|---|---|---|
| E101 | Download timed out | Try again later |
| E102 | Could not connect | Check the connection / VPN |
| E103 | Site refused (403), moved (404) or failed (5xx) | If it repeats, the source changed |
| E201 | Quality checks failed: new data not used | If it repeats, the source changed its files |
| E202 | File format changed | Needs a code fix |
| E301 | Database busy | Close the other program using it |
| E302 | Database error (also a failed health check) | Check the file and free disk (menu 6, 14) |
| E303 | File or disk error | Free disk; close programs holding data files |
| E401 | Setting missing | Add it to `.env` |
| E501 | LLM daily limit reached | Resets 00:00 UTC |
| E502 | LLM returned empty answers | Retry later or change `LLM_MODEL` |
| E503 | No operator table in the answer | Nothing emailed; raw answer in `data/logs/` |
| E504 | LLM request failed / timed out | Check `OPENROUTER_KEY` and the model |
| E505 | Prompt over the token budget | Report on fewer operators |
| E601 | Email not sent | Check `SENDER_EMAIL` / `GMAIL_APP_PASSWORD` |
| E701 | No data yet | Run menu 3 |
| E702 | No operator to report on | Pick one, or fix the target list |
| E900 | Unexpected error | See the message and log |

## Data

| Source | What | Terms |
|---|---|---|
| Petrinex (AB, SK) | Reference lists, monthly volumes (operator, facility, well) since 2022-01, well infrastructure, facility operator history, business associates | Crown copyright, non-commercial, acknowledged |
| AER | Well licences, releases, inactive wells, in-situ decks (vector DB), ST37 / ST102 / pipeline / release locations, frac water, proppant and every chemical | Internal, credited; outside Chirality needs AER's OK |
| BC Energy Regulator | Production, wells, drilling, completions and frac stages, casings, formations, injection, flaring, facilities, pipelines, incidents, dormant wells, FracFocus water, proppant and every chemical | Internal, credited; outside needs the Province's OK |
| Saskatchewan | Well, incident and pipeline locations | Standard Unrestricted Use v2.0 |
| Crown land sales (AB, SK, BC) | Parcels, bonus, buyer, outlines | AB non-commercial; SK open; BC internal use |
| ECCC GHGRP, federal grants | Facility emissions; grants and contributions | OGL-Canada |

boe = (oil + condensate) m³ × 6.2898 + gas 10³m³ × 35.3147 ÷ 6. Not in the data: SK facility list and releases, BC
spills at wells / facilities, BC fuel gas, operational priorities. Most Alberta producing wells are commingled, so
formations are partial.

**Layers.** Each newer source is a `PipelineSource` (bronze: the raw file in `data/bronze/`; silver: cleaned tables,
quality-checked, replaced in one transaction; a failed check keeps the old silver). Gold is rebuilt last: company
groups, conformed tables (every province in one shape), facility transfers, operator / company summaries, monthly
series, exports, the map cache.

**Company groups.** Every BA code is a company (`CO-<code>`). Parents come only from `confirmed` rows in
[`reference/company_review.csv`](reference/README.md), plus Saskatchewan amalgamations and same-name links across
provinces. Reports and the company summary add a group's codes up; `operator_numbers` are assigned once and never reused.

**Summaries.** `operator_summary` = one row per BA code (12-month volumes, boe/d, ratios, facilities, licences,
releases, inactive wells, GHGRP, grants, wells, deals); `company_summary` = one row per group, sums recomputed from the
members (ratios never averaged). Monthly series per target: `target_monthly` and menu 5's `monthly_<date>/` files.

## Storage

- **SQLite** `data/metafor.db` (WAL), tables defined in `backend/db/` by layer.
- **Parquet** `data/lake/`: `well_production` and `facility_volumes`, one file per table × province × month, read with
  DuckDB. Only through `backend/db/volume_store.py`. `LAKE_DIR` moves the folder.
- **Map cache** `data/cache/map.pkl` + `.npy`, built by the update.
- **Shared files** (mock) `data/shared/` beside the database.

### Company database (SQL Server / Azure SQL)

Built, never run against a real server. Install `requirements-sqlserver.txt` and ODBC Driver 18; IT creates an empty
database (UTF-8 collation, e.g. `Latin1_General_100_CI_AS_SC_UTF8`) and a login:

```sql
CREATE USER [you@chiralityresearch.com] FROM EXTERNAL PROVIDER;   -- or FOR LOGIN [COMPANY\atlas-users]
ALTER ROLE db_ddladmin ADD MEMBER [you@chiralityresearch.com];
ALTER ROLE db_datareader ADD MEMBER [you@chiralityresearch.com];
ALTER ROLE db_datawriter ADD MEMBER [you@chiralityresearch.com];
```

Then in `.env`: `DB_TYPE` (`sqlserver` / `azure_sql`), `DB_SERVER`, `DB_NAME`, `DB_AUTH` (SSMS's choices: `sql`,
`windows`, `entra_mfa`, `entra_integrated`, `entra_managed_identity`, `entra_service_principal`), and `DB_USER` /
`DB_PASSWORD` only if needed (prefer Entra: no password stored). Run menu **6**, then **3** (or **13** to bring the
Parquet volumes over). Connections are encrypted and certificates checked. Only tables move: the vector DB, bronze
files, logs, exports, `business_context/` and `reference/` stay local; `operator_numbers` restart unless copied. Remove
the `DB_` lines to go back to SQLite.

## Tests

`python -m pytest tests` (one file per area; fixtures in `conftest.py`, made-up data in `helpers.py`). Tests never send
email, call the LLM or write to `data/` / `business_context/` (they check), so never run them during an update.
`test_real_*` tests read the real database and skip when it isn't built. Checks on a **copy** of the database
(`DATABASE_URL=sqlite:///<copy>/metafor.db`, ports 3001 / 8001) fail two tests by design: the export-database test and
`test_data_status_staleness`. Frontend: `CI=true npx react-scripts build` with no warnings.

## Layout

```
main.py                 the menu
backend/core/           config, provinces, metrics (boe and every volume metric), geo, alerts, run lock, targets
backend/db/             tables by layer, connection, migrate, catalog (menu 7), volume_store, health (menu 14)
backend/pipeline/       the update: step1_sources/ … step6_exports/, common/ (the source contract), update_log
backend/documents/      the FAISS vector DB
backend/report/         evidence, prompt, the one LLM request, output, mail, quota
backend/app/            server, routes/, pages/ (the computations behind each page), jobs, launcher
frontend/src/           React: pages/, components/ by feature, api/client.js, constants/, styles/ (tokens.css, theme.js)
reference/              hand-checked company links (committed)
business_context/       company profile and target list (confidential)
tests/                  pytest
data/                   generated, git-ignored
```

## Code style

- **No ternary operators** (`a if c else b`, `a ? b : c`): write `if` / `else`, a lookup, or a small named helper;
  `x or y` / `x || y` / `x ?? y` only when exactly equivalent. Helpers: `styleIf(base, when, extra)` in
  `frontend/src/styles/theme.js`; `pass_or` / `share` in `backend/pipeline/common/quality.py`. Enforced by
  `tests/test_style.py` and eslint `no-ternary` (the CI build fails on it).
- **Comments say why**, in plain sentences; keep them true.
- Lines up to 120 characters. Never a literal colour in a component: add a token with light and dark values to
  `frontend/src/styles/tokens.css`. In JSX, `{cond && <X />}` needs a real boolean.

## Adding a data source

A `PipelineSource` in `backend/pipeline/step1_sources/<name>.py` (`fetch`, `to_silver`, `checks`; see `ghgrp.py`), its
tables in `backend/db/`, a line in `SOURCES`, an entry in `update_log.SOURCES` and `db/catalog.py`; then summary columns
and a report evidence section if it should reach them. Bump `rules_version` whenever the cleaning changes. Documents
for the vector DB: a `Source` in `backend/documents/` registered in `registry.py`.

## Limitations

- Provinces covered unevenly (see "Not in the data"); formations partial.
- A report covers one operator and only its **confirmed** company group.
- 50 free LLM requests a day; runs on one machine; sign-in is a mock, so not for hosting as is.
- No OCR: PDFs are read through their text layer.
