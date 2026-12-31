# Atlas by Chirality: the project

Public regulator data → a SQLite + Parquet store → a FastAPI + React app and ready-made exports. Setup is in the
[root README](../README.md); what an update does step by step is in
[`backend/pipeline/README.md`](backend/pipeline/README.md). Every number is computed in Python from exact database
queries. (The LLM operator report and the FAISS vector search were removed on 2026-11-30.)

## Menu (`python main.py`)

Each choice says what it will do and asks `Continue? [y/n]` (pipe it: `printf '9\ny\n' | python main.py`). Actions that
change data take a shared lock (`data/atlas.lock`): one at a time across the terminal and the app. Numbered 1-10 in four groups (App, Data, Export
database, Database). After each choice (run or cancelled) the menu comes back; `q` quits (piped input quits at its end).

| # | Does |
|---|---|
| 1 | The app at http://localhost:8000 (rebuilds `frontend/build` when the code changed) |
| 2 | Developer mode: backend :8000 with reload + React dev server :3000 |
| 3 | Update every data source (~5 min routinely, roughly 30+ min the first time). The log outlines the steps; each step opens with "---- [n/N] label ----", every line inside it starts with the source's or step's name ("  bcer: updated, 1,234 rows, 31 s"), and it ends with "[n/N] label: done in m:ss". The run ends at "==== Update finished ... ====" |
| 4 | Update only the sources that failed or were never checked (not a source whose cleaning rules changed: use 3) |
| 5 | CSV exports to `data/exports/`: summaries, the target-list cuts, monthly series, and the Exports page's files (the update builds those too) |
| 6 | Write each target's monthly series to the export database (`EXPORT_DB_*`) |
| 7 | 3, then 6 |
| 8 | Check the database connection (changes nothing) |
| 9 | List the tables: rows, last update, purpose |
| 10 | Database health: integrity, space, tables, Parquet files, stored months, company codes, summary totals, overdue sources (also the update's last step) |

## The app

A front page (what Atlas holds, short screen recordings) leads to the sign-in, which is a **mock** (accounts in
`business_context/demo_accounts.json`; a member sees its own operator's benchmarks and files). The look is dark first
with a light theme (sun / moon in the top bar). Pages sit in a left sidebar that rests as icons and unfolds on hover;
**Ctrl K** searches pages and operators; up to 5 operators can be pinned to the sidebar with their latest rate.

| Group | Page | Shows |
|---|---|---|
| Research | **Map** | Wells, facilities, pipelines, incidents, land sales, mineral rights held (expiring within a year marked); filters (formation, field, rate, top wells, data kinds), area selection, Compare two operators or picked wells, a ruler; a well's details: production, drilling, casing, frac jobs and chemicals, shared files, 3D view and frac stages |
| | **Operators** | One operator: Summary (history, this month, top assets, by area and location), Production, Quarters, Outlook (a decline forecast with P90 / P10 and new wells), Areas (or Facilities) with movers, Water, Flaring, Activity (spuds, rig releases), Fracs (each job opens its well) |
| | **Snapshot** | The industry at a glance and its last 3, 6 or 12 months: province production, top operators, rising and declining, new wells, buyers and sellers, transfers, entrants and exits, drilling, flaring, incidents, rights expiring, next land sales; Size, Type (public / private) and a search narrow the lists, not the totals; panels can be hidden |
| | **Areas** | Every area ranked across operators, or operators ranked by the areas they produce in; an area opens its operators and facilities |
| | **Facilities** | Every facility ranked, by asset type; a facility opens its production and facts |
| | **Well Rankings** | Producing wells ranked by their 12-month rate, by province, formation, field and Type (public / private) |
| Activity | **Land Sales** | Crown sales by month, buyers (joint bids split), each sale's parcels on the map |
| Analysis | **Transfers** | Facility operator changes and each move's wells, facilities and pipelines; Type (public / private) |
| | **Compare** | Two to four operators side by side: production, mix, provinces, figures, wells, deals, incidents, emissions, rights; starter comparisons, a link or PDF to share, recent comparisons kept in the browser only |
| | **Incidents** | Releases and incidents |
| Peers | **Benchmarks** | BC drilling and completions vs anonymous peers: a saved dashboard, Overview, Ranking, every metric as box, histogram, cross-plot, history, wells; one well against the rest |
| | **Shared** | Operators' files on their wells, facilities and pipelines, or tables over several wells (public or private), checked against a data contract and reviewed; Review > Dropped = the dead-letter queue |
| Foot | **Exports** | Monthly, yearly, registers, linked (every completed well's public data on province + licence), completions, land; each file with a description of every column; the large ones also as Parquet |
| | **About the data** | Every source, its licence, freshness and update history |

### API (internal)

The exports are also served to scripts at `/api/v1`, with a key. Keys are for Chirality staff only for now: AER, BCER
and BC land sale data are internal use until they agree.

```
PYTHONPATH=. python -m backend.app.api_keys add "Jane Doe" --until 2027-06-30   # prints the key once (--daily N)
PYTHONPATH=. python -m backend.app.api_keys list                               # names, hints and end dates
PYTHONPATH=. python -m backend.app.api_keys revoke "Jane Doe"
PYTHONPATH=. python -m backend.app.api_keys usage                              # the last 30 days of downloads
```

| Call | Returns |
|---|---|
| `GET /api/v1/exports` | Every export built at the last update: rows, size, columns described, its sources and credit |
| `GET /api/v1/exports/{key}` | One export as CSV (`?format=parquet` for the large ones); the credit in `X-Atlas-Credit` |
| `GET /api/v1/licences` | Every source's credit line and terms |

Send the key as `Authorization: Bearer <key>`; `curl --compressed` saves plain CSV. Keys are kept hashed in
`data/api_keys.json` (never commit or share it). A key works through its end date. Each key may download each export
once a day (`--daily N` allows more): a second try gets 429 with `Retry-After` until midnight; listing and licences don't
count. Every download, refused ones too, is logged in `data/api_usage.jsonl`. Use the API over HTTPS or Tailscale
only: a key sent over plain HTTP can be read on the way. Whoever passes a file on keeps its
credit line with it. The target-list exports are never served. The interactive reference is at `/docs` on a running
server.

Operator logos (internal use; they are the companies' trademarks) are fetched by hand, not by the update:
`python -m backend.app.pages.logos` (add `--force` to fetch again). Names without a logo show initials.

## Failures and error codes

A failing source never stops an update: it keeps its previous data and the rest still load. The run ends with each
failure's code and offers to email that error report (error details only, no target names) to `ALERT_EMAIL`. Codes live in
`backend/core/alerts.py`.

| Code | Meaning | Do |
|---|---|---|
| E101 | Download timed out | Try again later |
| E102 | Could not connect | Check the connection / VPN |
| E103 | Site refused (403), moved (404) or failed (5xx) | If it repeats, the source changed |
| E201 | Quality checks failed: new data not used | If it repeats, the source changed its files |
| E202 | File format changed | Needs a code fix |
| E301 | Database busy | Close the other program using it |
| E302 | Database error (also a failed health check) | Check the file and free disk (menu 8, 10) |
| E303 | File or disk error | Free disk; close programs holding data files |
| E401 | Setting missing | Add it to `.env` |
| E601 | Email not sent | Check `SENDER_EMAIL` / `GMAIL_APP_PASSWORD` |
| E701 | No data yet | Run menu 3 |
| E900 | Unexpected error | See the message and log |

## Data

| Source | What | Terms |
|---|---|---|
| Petrinex (AB, SK) | Reference lists, monthly volumes (operator, facility, well) since 2022-01, well infrastructure, facility operator history, business associates | Crown copyright, non-commercial, acknowledged |
| AER | Well licences, releases, inactive wells, ST37 / ST102 / pipeline / release locations, frac water, proppant, every chemical and water sources | Internal, credited; outside Chirality needs AER's OK |
| BC Energy Regulator | Production, wells, drilling, completions and frac stages, casings, formations, injection, flaring, facilities, pipelines, incidents, dormant wells, FracFocus water, proppant and every chemical, frac treatments per stage, workovers, tests and fluid analyses | Internal, credited; outside needs the Province's OK |
| Saskatchewan | Well, incident and pipeline locations | Standard Unrestricted Use v2.0 |
| Crown land sales (AB, SK, BC) | Parcels, bonus, buyer, outlines | AB non-commercial; SK open; BC internal use |
| Crown mineral rights held (AB, SK, BC) | Agreements / dispositions / titles: holders, zones, expiry, outlines | OGL-Alberta; SK open; OGL-BC |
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
provinces. The company summary and the pages add a group's codes up; `operator_numbers` are assigned once and never reused.

**Summaries.** `operator_summary` = one row per BA code (12-month volumes, boe/d, ratios, facilities, licences,
releases, inactive wells, GHGRP, grants, wells, deals); `company_summary` = one row per group, sums recomputed from the
members (ratios never averaged). Monthly series per target: `target_monthly` and menu 5's `monthly_<date>/` files.

## Storage

- **SQLite** `data/atlas.db` (WAL), tables defined in `backend/db/` by layer; or PostgreSQL (below).
- **Parquet** `data/lake/`: `well_production` and `facility_volumes`, one file per table × province × month, read with
  DuckDB. Only through `backend/db/volume_store.py`. `LAKE_DIR` moves the folder.
- **Map cache** `data/cache/map.pkl` + `.npy`, built by the update.
- **Shared files** (mock) `data/shared/` beside the database. A table can follow a **data contract**
  (Open Data Contract Standard v3.2.0 YAML files in `backend/sharing/odcs/`, read by `backend/sharing/contracts.py`; Stages,
  Monthly, Drilling; a draft until the members agree a data dictionary; change a column = bump the file's `version`;
  `tests/test_contracts.py` checks every file against the standard's JSON Schema kept beside them). Valid rows go to `shared_rows`; rows that break it, rows a source drops or blanks for a
  quality reason (`pipeline/common/dead.py`: `drop`, `blank`, `note`; repeated primary keys automatically) and failed
  loads go to `dead_letters` (`backend/db/dead_queue.py`; same row = same id, a rerun replaces, decisions kept in
  `dead_letter_decisions`). Who reviews what: `backend/sharing/roles.py` (admin, intermediary, reviewer, member).
- **Beside the database too:** `dashboards.json` (each account's Benchmarks dashboard) and `logos/` (operator logos
  with `index.json`).

### PostgreSQL

The tables move to PostgreSQL; the volumes stay Parquet files in `data/lake` (PostgreSQL reads them as SQLite does).
Install `requirements-postgres.txt` (the Docker image has it). On a server, the `postgres` service in
`docker-compose.yml` is the database (`deploy/README.md`); anywhere else, an empty UTF-8 database whose owner is
Atlas's user. Then:

1. `.env`: `DB_TYPE=postgres`, `DB_SERVER`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` (and `DB_PORT` if not 5432).
2. Menu **8** checks the connection, the encoding and that the user can create tables (changes nothing).
3. `python -m backend.db.copy_database` copies every table from `data/atlas.db` (asks first; each table replaced in
   its own transaction and its row count checked; rerun safely; takes the run lock). Or skip it and run menu **3**.
4. Start Atlas. Remove the `DB_` lines to go back to SQLite (the file is untouched by the copy).

`tests/test_postgres.py` runs against a real server when `ATLAS_TEST_POSTGRES_URL` names one (CI's PostgreSQL job does);
that database is emptied.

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
`DB_PASSWORD` only if needed. Run menu **8**, then **3** (it loads the
volumes into the server). Connections are encrypted and certificates checked. Only tables move: bronze files, logs, exports, `business_context/` and `reference/` stay local; `operator_numbers` restart unless copied. Remove
the `DB_` lines to go back to SQLite.

## Tests

`python -m pytest tests` (one file per area; fixtures in `conftest.py`, made-up data in `helpers.py`). Tests never send
email or write to `data/` / `business_context/` (they check), so never run them during an update.
Tests use made-up data only; the checks on the real data are in the health check (menu 10). Checks on a **copy** of the
database (`DATABASE_URL=sqlite:///<copy>/atlas.db`, ports 3001 / 8001) fail one test by design: the export-database test. Frontend: `CI=true npx react-scripts build` with no warnings.

## Layout

```
main.py                 the menu
backend/core/           config, provinces, metrics (boe and every volume metric), geo, alerts, run lock, targets
backend/db/             tables by layer, connection, migrate, catalog (menu 9), volume_store, health (menu 10)
backend/pipeline/       the update: step1_sources/ … step6_exports/, common/ (the source contract), update_log
backend/app/            server, routes/, pages/ (the computations behind each page), jobs, launcher
frontend/src/           React: pages/, components/ by feature, api/client.js, constants/, styles/ (tokens.css, theme.js)
reference/              hand-checked company links (committed)
business_context/       target list and demo accounts (confidential)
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
if it should reach them. Bump `rules_version` whenever the cleaning changes.

## Limitations

- Provinces covered unevenly (see "Not in the data"); formations partial.
- Company groups cover only **confirmed** links.
- Runs on one machine; sign-in is a mock, so not for hosting as is (see `deploy/README.md`).
- No OCR: PDFs are read through their text layer.
