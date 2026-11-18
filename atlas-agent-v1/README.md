# Atlas by Chirality — Oil & Gas

Atlas turns Alberta's public regulatory data into source-cited operator prospect reports. It downloads data
from Petrinex and the Alberta Energy Regulator (AER) into a database, calculates each operator's key metrics
in Python (production, oil/gas weighting, infrastructure, produced water, flaring and venting, wells, integrity incidents), and
uses an LLM on OpenRouter to write the report in a single request: an operator table plus an analysis of
which operators to approach and why, delivered by email or from the web app.

How it fits together: a data pipeline and database for the facts, with the LLM as the reporting layer
("structured RAG": the evidence is retrieved by exact database queries, not by similarity search). The
vector pipeline (text → chunks → `all-MiniLM-L6-v2` embeddings → FAISS) holds **narrative documents only**, where
search by meaning fits: today the AER in-situ performance presentations, later company reports and investor decks.
Structured data (the Petrinex lists, volumes, AER lists) lives in SQLite and is never embedded.

**Sources (Alberta):**
- **Petrinex** public reference reports: Business Associate (BA) identifiers, Facility IDs, Field Codes,
  and Field & Pool Codes.
- **Petrinex volumetric data**, monthly from 2022-01: production, water and injection volumes, plus flared, vented and fuel gas (emissions indicators: the
  share of produced gas flared or vented, by year).
- **AER**: the Well Licence List, the FIS Incident Release Report and the Inactive Well Licence List (well
  counts, integrity events, inactive wells).
- **BC Energy Regulator (BCER)** open data (British Columbia): monthly well production, drilling and well status,
  facility operator history and operators; see "BC Energy Regulator" below.

## Setup

Run these from `atlas-agent-v1/`:

```bash
cp .env.example .env              # add OPENROUTER_KEY, and the email settings to email reports
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

Then add your business context to `business_context/` (see the README in that folder): the company
profile, and `target_operators.csv` with the operators to profile.

`.env` settings (see `.env.example` and `backend/core/config.py`):

| Setting | Needed for |
|---|---|
| `OPENROUTER_KEY` | Reports (the one LLM request) |
| `LLM_MODEL` | Optional: another OpenRouter model |
| `SENDER_EMAIL`, `GMAIL_APP_PASSWORD`, `EMAIL_RECIPIENTS` | Emailing reports. The sender and its Gmail app password are the team's shared account, already filled in `.env.example` (keep the repository private; if the password leaks, revoke it at myaccount.google.com/apppasswords and update `.env.example`) |
| `EMAIL_ALLOWED_DOMAINS` | Optional: only email reports to these domains, e.g. `chiralityresearch.com` |
| `ALERT_EMAIL` | Optional: where error reports go after a run with failures (see "Failures and error codes") |
| `DB_TYPE`, `DB_SERVER`, `DB_NAME`, `DB_AUTH`, `DB_USER`, `DB_PASSWORD` (or `DATABASE_URL`) | Optional: a company database (SQL Server or Azure SQL) instead of the local SQLite file; see "Company database" below |

Updating data (menu option 3) needs none of them.

## Running

```bash
python main.py
```

On a new install, run option **3** first: it builds the database the other options use.

After you pick an option, Atlas says what it will do (download time, LLM requests, email) and asks
`Continue? [y/n]`; `n` cancels with nothing done.

Only one action that changes the data or uses an LLM request (options 1, 3, 4, 8, 9 and the web panel's jobs)
runs at a time, across the terminal and the web panel: starting a second one says which action is running
and does nothing (a lock on `data/atlas.lock`, released when the action ends, even after a crash).

While something takes time (an update and each of its steps, downloads, embedding, the report's LLM request,
exports), the terminal shows a progress line at the bottom: the step, a bar with the count and percentage, what it's
working on, the time so far and an estimate of the time left. Messages still appear above it. It only shows on a
real terminal (not in the web panel's log or when output is redirected); set `ATLAS_PROGRESS=0` to turn it off.

| Option | What it does |
|---|---|
| `1` | **Update + email.** Updates the data, then builds the report and emails it to `EMAIL_RECIPIENTS`. |
| `2` | **Web app** at `http://localhost:8000`, opened in the browser: one server (FastAPI) serves both the pages (the built app in `frontend/build`, rebuilt with `npm run build` first when the frontend's code changed since the last build, about a minute) and the backend, with no auto-reload, so pages load faster than the development server. Option `11` is developer mode (the backend with auto-reload plus React's development server on `http://localhost:3000`, for editing the code). **Home** is the British Columbia map with the former control panel floating over it (status, New report, the running action and its log, Exports). The backend starts first; the frontend starts once the backend answers (it stops with a message if the backend fails, or if port 8000 is already taken by another copy). Runs options 3, 4 and 1 from the browser (one at a time, with a live log) and shows the data's age and the free requests left; a finished report opens on its own **Report** page (`#/report`: summary, operator table, each section, sources, print or save as PDF). Pick the operator from the target list and edit the recipients for that run (`.env` stays unchanged). The **Exports** card downloads the operator and company summaries as the last update built them, all rows or just the target list's (same files as option 5). A bar under the top bar jumps between the page's sections (Overview, Run, Activity, Exports); each section's ⓘ explains it on hover. The **Data** page (`#/data`) charts a target operator's monthly production from the Petrinex volumes, for its whole
company group (a dropdown of the target list; province and measure buttons: production in boe/d stacked by oil,
condensate and gas, or oil, gas or water produced in their own units), with the latest month, the change vs. a year
earlier, the liquids share, a hover readout and a table view (`/data/production?target=`). The **Data sources** page
lists every source. No chat. |
| `3` | **Update data sources.** Downloads the Petrinex PDFs (saving their rows to the database), the AER in-situ presentations (new ones only, into the vector DB), then the Petrinex volumetric and AER data, then the pipeline sources (ECCC GHGRP, federal grants, Petrinex Facility Operator History, Petrinex Well Infrastructure), then rebuilds the gold tables (facility transfers, operator and company summaries), and last prepares the map (its cache, ~1–2 minutes, so the map opens at once afterwards). Run this first. Uses no LLM requests. Only changed chunks are re-embedded, only missing volumetric months (plus the last 12, for amendments) are downloaded, and unchanged AER files are skipped: about 5 minutes routinely, about 40–45 minutes the first time (most of it embedding the Petrinex PDFs on CPU; measured 2026-10-01). |
| `4` | **Email only.** Same report from the data you already have. |
| `5` | **Export the summaries** to `data/exports/`: `operator_summary_<date>.csv` (one row per BA code) and `company_summary_<date>.csv` (one row per company group), plus the same cut to the target list: `target_operators_<date>.csv` (one row per target and BA code, in the list's order, starting with `target_name`; a target with no match keeps a blank row) and `target_companies_<date>.csv` (the company groups holding those codes, with `target_names`), and each target's **monthly series** in `monthly_<date>/` (one CSV per target plus `all_targets_monthly.csv`; see "Monthly series" below). All open in Excel. No LLM, about 5 seconds. The summaries are rebuilt at the end of every update (option 3); the monthly files are computed from the stored data when exported. |
| `6` | **Check the database connection.** Shows which database is in use (local file, SQL Server or Azure SQL) and checks the settings, driver, sign-in, collation, permissions and which tables exist. Changes nothing; see "Company database". |
| `7` | **List the database tables**, grouped by layer (downloaded data, silver, companies, gold, bookkeeping): each table's rows, when it was last updated and what it holds, plus the database file's size and the vector DB's. Flags tables Atlas doesn't use (left over from an older version) and ones not created yet. Changes nothing; works on SQLite and a company database. |
| `8` | **Write the monthly series to the export database**: recomputes each target's monthly series for the current target list (stored in Atlas's own `target_monthly` table) and replaces the `target_monthly` table in the external database set by `EXPORT_DB_*` in `.env` (a company SQL Server or Azure SQL database; see `.env.example`). Only that table is touched, in one transaction. No LLM, a few seconds. |
| `9` | **Update data sources, then write the monthly series to the export database**: menu 3 followed by menu 8. The export settings are checked first, so a wrong setting doesn't cost an update. |
| `11` | **Developer mode**: what option 2 used to be: the backend with auto-reload on port 8000 and React's development server (live reload) on `http://localhost:3000`. Slower pages; for editing the code. |
| `10` | **Update only the sources that failed or were never checked**: the sources whose last update failed, plus any no update has checked yet (e.g. a source added since), then the usual rebuild (company groups, summaries, monthly series, exports). Says so and does nothing when there are none. The Sources page has the same as **Update failed and unchecked**, plus **Update selected** for the sources you tick and **Update all** (menu 3). |
| `12` | **Move the per-well and per-facility volumes to Parquet files** (`data/lake`): for a SQLite install made before 2026-11-05, whose two largest tables are still in the database. Copies them month by month, checks every month against the database (rows, the sum of every volume, distinct keys), then Atlas reads the files. Asks before removing the old tables and compacting the database (it needs free disk the size of the file). Stop Atlas first. Run it again later to remove the old tables. |
| `13` | **Copy the Parquet volume files into the database**: the way back, or onto a company SQL Server after switching `DB_TYPE`. Checks every month, then Atlas reads the database; the files are kept. |
| `14` | **Check the database's health** (changes nothing): integrity, unused space, the WAL journal, free disk, missing / empty / leftover tables, tables that shrank since the last check, every Parquet volume file, overdue or failed sources. Every update ends with the same check (kept in `quality_checks` as `db_health`); a failed check is a failure of the update (E302). |

The report uses **one LLM request**. The operator (by default the first row of
`target_operators.csv`, or the one picked in the web panel) are looked up in the database in Python, and all their evidence goes to the LLM
together; every number is calculated in code, and every fact is cited (`[BA-A5D4]`, `[FAC-ABIF0007067]`,
`[VOLUMES-1]`...). With no operators to report on, it stops with an error before using a request. Before
querying, the report prints how old the data is, since updates are manual. Free OpenRouter models allow 50
requests a day, reset at 00:00 UTC; Home shows how many are left.

The email is only sent if the LLM's answer contains an operator table. Otherwise nothing is sent and the
raw answer is saved to `data/logs/` (every report's raw answer is saved there).

## Failures and error codes

A failing data source never stops a run: it keeps its previous data, the other sources still load, and the
summaries are rebuilt from what's stored. Every failure gets an error code. At the end of a run Atlas prints a
summary: each failure with its code, then what to do. If anything failed, it offers to email that error report to
`ALERT_EMAIL` (set in `.env`) from the reporting address:
- **Terminal** (menus 1, 3, 4, 5): a prompt, `Email this error report to …? [Y/n]`.
- **Web panel:** an **Email error report** button on the finished job's card.

The email holds only error details: source, code, message and what to do. It has no report text and no
target-list names, so `EMAIL_ALLOWED_DOMAINS` (which keeps *reports* inside the company) doesn't apply to it.
Codes are defined in `backend/core/alerts.py`.

| Code | What happened | What to do |
|---|---|---|
| `E101` | Download timed out | The site is slow or down. Run the update again later. |
| `E102` | Could not connect | Check the internet connection (or VPN); the site may be down. |
| `E103` | The site refused or failed the download | 403: the site is blocking the request. 404: the file moved. 5xx: the site is having problems. If it repeats, the source's address or access rules have changed. |
| `E201` | Quality checks failed: the new data was not used | The download looks incomplete or different. The previous data is kept; if it repeats, the source has changed its files. |
| `E202` | The file's format changed | Atlas couldn't read the file (columns, layout or zip). Needs a code fix. |
| `E301` | Database busy | Another program was writing to the database at the same time (Atlas itself runs one action at a time). Close it and try again. |
| `E302` | Database error | Check the database file and the free disk space (menu 6 checks the connection). |
| `E303` | File or disk error | Check the free disk space and that no other program has the data files open. |
| `E401` | A setting is missing | Add the setting named in the message to .env (see .env.example). |
| `E501` | LLM daily limit reached | The free requests are used up; they reset at 00:00 UTC. |
| `E502` | The LLM returned empty answers | Try again later, or set LLM_MODEL in .env to another model. |
| `E503` | The LLM's answer had no operator table | Nothing was emailed. The raw answer is saved in data/logs/; try the report again. |
| `E504` | The LLM request failed or timed out | Try again later; check OPENROUTER_KEY and the model name. |
| `E505` | The report's prompt is too big for the token budget | Report on fewer operators. |
| `E601` | The email could not be sent | Check SENDER_EMAIL and GMAIL_APP_PASSWORD in .env. |
| `E701` | No data yet | Run 'Update data sources' (menu 3) first. |
| `E702` | No operators to report on | Mark rows 'high' in the target list, or pick operators in the web panel. |
| `E900` | Unexpected error | See the message and the log; the error report has the details. |

## Data

### Petrinex reference lists

The four Petrinex PDFs (~10,000 pages, re-published daily) are split into whole table rows. The BA and
Facility ID rows go to the `petrinex_ba` and `petrinex_facilities` tables, which the report reads. Rows are cited
by their code, so citations don't change between updates. They aren't embedded: exact lookups by code are what the
report needs (until 2026-10-02 they were also embedded, 42,917 chunks no report searched).

### AER in-situ performance presentations (vector DB)

Every thermal oil-sands scheme (SAGD, cyclic steam) presents its performance to the AER each year, and the AER posts
the slide deck (~130 PDFs since 2021; `backend/pipeline/step1_sources/aer_insitu.py`). Each update reads the
[presentations page](https://www.aer.ca/data-and-performance-reports/activity-and-data/in-situ-performance-presentations),
downloads only decks it hasn't seen, and caches their text page by page in `data/documents/aer_insitu/` (the PDFs
themselves aren't kept; charts aren't read, since their numbers are in the Petrinex volumes). Each deck is linked to an
operator through the approval number in its file name and AER's Active In-Situ Scheme Approval Well List, which names
the approval's current holder by BA code (`insitu_presentations` table). The slides are embedded into the vector DB
(`data/vector_db/aer_insitu_*`). For each report operator with a thermal scheme, Python searches its latest deck per
scheme by meaning for five topics (technology, development plans, water, emissions, compliance) and sends the best
passage for each, capped at 700 characters, cited `[INSITU-<approval>-<year>-p<page>]`. They are the operator's own
statements, and the report attributes them as such.

### Petrinex volumetric data

Petrinex publishes one zipped CSV per province and production month, for **Alberta and Saskatchewan** (Petrinex
runs both registries; same API and layout; Alberta ~8 MB zipped, Saskatchewan ~3 MB). Each month is totalled per
operator × activity × product and stored in the `volumes` table with its `province` (the zips are not kept); the
`loads` table records every stored month (`petrinex_volumetric`, `petrinex_volumetric_sk`). From the same download,
each month is also totalled **per reporting facility** × operator × activity × product for production, injection,
flaring, venting and fuel (zero volumes left out) in `facility_volumes` (4,863,668 rows for 56 months), with each
facility's type, name and location in `volume_facilities` (37,043 facilities; the latest month's description). They
add up exactly to the operator totals. Months stored before 2026-10-05 were downloaded once more to fill them
(`petrinex_facility_volumes` / `_sk` in `loads`); the report still reads `volumes`. Saskatchewan gives
operators their own 5-digit codes (`12746` is Whitecap Resources; never the same as an Alberta code). Each SK code
whose cleaned name equals exactly one Alberta code's joins that company's group (relation `same company`), so a
company's totals cover both provinces; the report adds a "By province" line and the summaries have province
columns. Saskatchewan also comes into wells, acquisitions and GHGRP (below); the facility list and AER data are
Alberta's. A month's rows are replaced in one transaction together with its
`loads` record, so nothing is counted twice or half-saved; a month that fails to download keeps its
previous data and is retried on the next update, and months Petrinex hasn't published yet are skipped.

### AER data

`backend/pipeline/step1_sources/aer.py` downloads three Alberta Energy Regulator snapshots into the database: the Well
Licence List (daily CSV, ~60 MB, ~2 min to download), the FIS Incident Release Report (monthly CSV, ~42 MB)
and the Inactive Well Licence List (daily XLSX, ~12 MB). Each table is replaced whole, in one transaction,
and only when the file changed; a failed or incomplete download keeps the previous snapshot. AER blocks
Python's default User-Agent, so every download (`fetch` in `backend/pipeline/common/bronze.py`) sends a descriptive one. This is an internal
research tool: AER's terms allow that use with attribution (reports cite AER as the source). Sharing reports
or the dataset outside Chirality would need AER's permission first.

### BC Energy Regulator (British Columbia)

`backend/pipeline/step1_sources/bcer.py` (source `bcer`, a medallion source scoped to `BC`, see `backend/core/provinces.py`)
downloads three BCER open-data files: well production (`prod_csv.zip`, ~124 MB), drilling and operator tables
(`drill_csv.zip`, ~46 MB) and the facility index (`facindex.csv`, ~4 MB): ~173 MB, about 1 minute to download
(measured 2026-10-20; all three files answer Last-Modified, so an unchanged file gets a 304 (1.4 s measured), with the fingerprint as a backstop). It fills, for
British Columbia only (the other provinces' rows are never touched):

| Table | BC content |
|---|---|
| `volumes` | Monthly oil, condensate, gas and water per operator from 2022-01, `province` = `BC`. BCER reports per well; each well's volume is credited to the well's **current operator** (BCER has no operator history per production month) |
| `bc_well_production` | The per-well monthly rows behind those totals (505,579 rows) |
| `well_infrastructure` | BC wells (`BCWI…` IDs): status, spud date, field; counted under their current licensee |
| `facility_operator_history` | BC facility operator periods (facility IDs `BC` + 8 digits) → BC acquisitions in `facility_transfers` (all `asset transfer`: BCER has no amalgamation records) |
| `business_associates` | BC operators (codes `BC` + 5 digits) |
| `volumes` (also) | Flared and vented gas from facility receipts (`f_receipt.csv`, mostly gas plants), under the facility's operator that month; water injected + disposed as `INJ` `WATER`. BC fuel gas is not loaded (unreliable) |
| `bc_well_injection` | Water/gas injection and disposal per well and month, with the scheme type (`projects.csv`) |
| `bc_completions` | Completion and workover records from 2022 (fracs, perforations...) |
| `bc_codes` | BCER's code lists (formation names, scheme types) |
| `bc_well_locations` | Each well's surveyed surface coordinates (NAD83) and survey location |
| `bc_facilities` | The facility list (`facindex.csv`), every status, with coordinates: a well's at the same site, else the NTS unit's centre or the wells in its section (`location_precision`) |
| `facility_volumes` / `volume_facilities` (also) | Production, flaring and venting per facility from facility receipts, under the facility's operator that month |

A second source, `bcer_registers` (`backend/pipeline/step1_sources/bcer_registers.py`), downloads BCER's pipeline incidents
(the "Incidents in BC" map service, pipelines only, with coordinates) into `bc_incidents` and the Dormant Well
Population report into `bc_dormant_wells` (BC's dormancy rule, not Alberta's inactive list); their operators are
names, linked to BA codes by exact name. `backend/pipeline/step3_conformed/conformed.py` then puts every source's incidents into
one table, `incident_events` (the report and summaries count AER's rows only; the Incidents page shows all).

BC operator codes never overlap Alberta's (4 characters) or Saskatchewan's (5 digits). A BC operator joins a company
group when its name equals exactly one Alberta volume reporter's (relation `same company`), or, for BC-only
operators, the single ACTIVE Alberta BA-list entry of that name. ECCC GHGRP also keeps British Columbia facilities
(`ghgrp_emissions.province` = `BC`). Summaries gain `boe_per_day_bc`, the report cites `[BCER-n]`, and the web pages
have BC chips. The report adds a BC section: production by formation, injection schemes and wells fractured. **Not in the data:** BC spills at wells and facilities (only pipeline incidents are published by operator), inactive wells as Alberta defines them, and fuel gas. **Terms:** BCER's terms don't allow
reproduction or redistribution without the Province of BC's permission; Atlas is an internal research tool, so
sharing reports or the dataset outside Chirality would need that permission first. Until the first update after
this change, the data line warns "BC Energy Regulator not downloaded yet".

### The Map page (British Columbia)

`#/map` shows every BC well, facility, pipeline incident, dormant well and facility that changed operator since 2022
on a base map (MapLibre GL over OpenFreeMap's dark style: no key, no request limits). Pick an operator (or all), switch
layers, colour wells by status, production or operator, and click a point for its details and history. Shift+click
points or **Draw area** (click the corners, double-click to close, Esc to cancel) to select several places: the panel
then shows their combined wells, facilities, production, incidents and operators, each point counted once, and
**Export selection** saves the selected wells and their monthly totals as CSV. Search finds a well or facility by name,
WA number, facility code or survey location. The **Pipelines** layer draws BCER's permitted pipeline routes (routes
recorded since July 2016, which include many older pipelines; Open Government Licence – British Columbia), solid when
active or new; selections then add pipeline kilometres by type. The data comes from `backend/app/pages/map_data.py`
(`/map/layers`, `/map/pipelines`, `/map/detail`, `/map/selection`, `/map/export`), prepared once after each update. Alberta and Saskatchewan wells have no coordinates
in Atlas yet.

### Medallion pipeline: ECCC GHGRP, federal grants, Petrinex operator history and well infrastructure

Newer sources load through `backend/pipeline/` in three layers, automatically on every update:

- **Bronze**: each file exactly as downloaded, the latest copy kept in `data/bronze/<source>/` (recorded in
  `bronze_files`). Unchanged files aren't downloaded again.
- **Silver**: one cleaned table per source, built from bronze, checked (results in `quality_checks`), and replaced
  in one transaction. A failed check keeps the previous data. Company names are linked to Petrinex BA codes in
  `company_links`, by exact rules only (cleaned name, or a CRA Business Number).
- **Gold**: tables for use, rebuilt last: `facility_transfers` (facilities changing operator), then `operator_summary`
  and `company_summary`.

| Source | Silver tables | What the report gets |
|---|---|---|
| ECCC Greenhouse Gas Reporting Program (two CSVs, ~21 MB, yearly) | `ghgrp_emissions` (Alberta and Saskatchewan facility-years since 2004, with `province`), `ghgrp_sources` (by source, since 2022) | Reported emissions `[GHGRP-n]`: 5 years of totals, methane, sources, largest facilities |
| Federal grants and contributions (datastore API, one query for every operator name) | `federal_grants` (latest amendment of each agreement) | Funded projects `[GRANTS-n]`: count, total, largest agreements; employment programs left out |
| Petrinex Business Associates (zip-in-zip CSVs, ~0.8 MB per province, rebuilt nightly) | `business_associates` (every registered company: status, and for an amalgamated one the code it merged into and the date) | Company groups: Saskatchewan's 1,018 official amalgamations become successor links (a confirmed review row wins); Alberta's 3,209 are stored, not applied |
| Petrinex Facility Operator History (zip-in-zip CSVs, Alberta ~7 MB + Saskatchewan ~1.4 MB, rebuilt nightly by Petrinex) | `facility_operator_history` (every facility's operator periods, by production month, with `province`) | Acquisitions and divestitures `[TRANSFERS-n]`: facilities bought and sold over 36 months, mergers first, then the largest moves |
| Petrinex Well Infrastructure (zip-in-zip CSVs, Alberta ~67 MB + Saskatchewan ~13 MB, rebuilt nightly by Petrinex) | `well_infrastructure` (every well event: province, status, licensee, field, pool, spud date; ~824k rows, only the columns used) | Wells `[WELLINFRA-n]`: producing (flowing, pumping, gas lift; Saskatchewan: active producers), active thermal (SAGD, cyclic steam), injection, suspended and abandoned wells; producing fields and zones (Saskatchewan: pools, as its file has no fields); wellbores drilled per year, with the Saskatchewan part |

**Facility transfers** (`backend/pipeline/step4_summaries/transfers.py`): a facility whose operator changes from one production
month to the next is a move; moves are grouped by month, seller and buyer. Each group gets a kind: **merger** (the
seller is a confirmed successor of the buyer, or its BA status turned AMALGAMATED within 6 months of the move),
**internal** (seller and buyer in the same confirmed company group; left out of the report and the summary) or
**asset transfer** (everything else). An amalgamated seller is a merger only into the buyer that got at least half of
what it moved in those months; its scattered leftovers stay asset transfers. A move of 10 or more facilities at once counts as a deal. Facility counts
include inactive facilities, so they show a deal's size, not its production. Petrinex data is Crown copyright; its
terms allow non-commercial use with acknowledgement and ask for consent before commercial use. Atlas is
purely research and non-commercial, so it uses the data under those terms; commercial use would need consent first.

A new source is a `PipelineSource` subclass in `backend/pipeline/step1_sources/` (fetch, to_silver, checks), its tables in
`backend/db/`, and a line in `SOURCES`. Petrinex and AER live in `backend/pipeline/step1_sources/` too, but still load their own way for now.

### Company IDs

Every Petrinex BA code is a company in `companies` (`company_id` = `CO-` + the code), with its codes, names and CRA
Business Numbers in `company_identifiers`. A company can have a parent (a subsidiary, or the buyer of a merged
company) and a `group_company_id` for adding numbers up. Parents come only from rows marked `confirmed` in
`reference/company_review.csv` (see `reference/README.md`); the data suggests candidates there from shared
Business Numbers, shared brand words, facilities still named after a merged company, and unlinked GHGRP reporters.
Menu 3 rebuilds the tables (`backend/pipeline/step2_companies/company_ids.py`) and writes new suggestions to
`data/company_candidates.csv` (`company_candidates.py`). The summaries and the report use the groups: a report on
an operator covers every BA code of its group (parent, subsidiaries, merged companies), and a company's confirmed
aliases (e.g. a partnership reporting to GHGRP under its own name) count under it.

### Database

Structured data lives in a SQLite file, `data/metafor.db` (git-ignored, ~330 MB), with the tables defined in
`backend/db/`:

| Table | Holds |
|---|---|
| `petrinex_ba`, `petrinex_facilities` | Petrinex BA and Facility ID rows |
| `volumes` | Petrinex monthly totals per operator × activity × product |
| `well_licences`, `incidents`, `inactive_wells` | AER snapshots |
| `operator_summary`, `company_summary` | One row per operator (BA code) / per company group, totalled from the tables above (see below) |
| `ghgrp_emissions`, `ghgrp_sources`, `federal_grants`, `facility_operator_history`, `well_infrastructure` | Pipeline silver tables (above) |
| `facility_transfers` | Gold: facilities moving between operators, one row per month × seller × buyer, with a kind (below) |
| `companies`, `company_identifiers` | Our company IDs, parents and groups; every BA code, name and Business Number |
| `operator_numbers` | Our operator numbers (`operator_id` 1, 2, 3...), assigned once and kept; never rebuilt |
| `company_links`, `bronze_files`, `quality_checks` | Name links, raw files kept, quality check results |
| `loads` | What each source stored and when |

To browse the data, open the file in a SQLite viewer such as DB Browser for SQLite, in read-only mode while an
update might be running.

**The two largest tables live in Parquet files** (since 2026-11-05; `backend/db/volume_store.py`):
`well_production` (monthly volumes per well, ~11.5M rows) and `facility_volumes` (monthly volumes per reporting
facility, ~5M rows) are kept as one Parquet file per table × province × month in `data/lake/` and read with DuckDB.
Measured on a copy of the database: about 916 MB in SQLite became about 148 MB of files, and the database went from
2.0 to 1.1 GB; reading them in bulk (the map, Acquisitions, the exports) is about three times faster; a single well's
or facility's rows take ~25 ms more. Everything that reads or writes them goes through `volume_store`, which also
keeps them in the database instead when Atlas uses SQL Server or Azure SQL (or `VOLUME_STORE=database`). An install
made before that date keeps both tables in SQLite and works as before until **menu 12** moves them (the data status
says so); **menu 13** copies them back. `LAKE_DIR` in `.env` moves the folder.

### Company database (SQL Server or Azure SQL)

The local SQLite file is the default. To keep the data in a company database instead, set a few lines in `.env`;
`backend/db/connection.py` builds the connection and nothing else changes. Supported: **SQL Server** (a company
server, the kind you open in SSMS) and **Azure SQL Database** / Managed Instance.

1. Install the driver: `pip install -r requirements-sqlserver.txt` and
   [Microsoft ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server).
2. Create an empty database, ideally with a UTF-8 collation (e.g. `Latin1_General_100_CI_AS_SC_UTF8`, chosen when it
   is created) so every character in company names is kept.
3. Give Atlas its own login with only what it needs: it creates, replaces, reads and writes its own tables.
   ```sql
   -- in the Atlas database; an Entra user or group (Azure SQL, or SQL Server 2022 with Entra):
   CREATE USER [you@chiralityresearch.com] FROM EXTERNAL PROVIDER;
   -- or a Windows login on a company SQL Server:  CREATE USER [COMPANY\atlas-users] FOR LOGIN [COMPANY\atlas-users];
   ALTER ROLE db_ddladmin ADD MEMBER [you@chiralityresearch.com];
   ALTER ROLE db_datareader ADD MEMBER [you@chiralityresearch.com];
   ALTER ROLE db_datawriter ADD MEMBER [you@chiralityresearch.com];
   ```
4. Add the settings to `.env` (`.env.example` has both examples filled in):

   | Setting | Value |
   |---|---|
   | `DB_TYPE` | `sqlserver` or `azure_sql` (`sqlite` = the local file, the default) |
   | `DB_SERVER`, `DB_NAME` | e.g. `yourserver.database.windows.net` and `atlas`; a named instance is `sql01\INSTANCE` |
   | `DB_AUTH` | The same choice as SSMS's Authentication list: `sql`, `windows`, `entra_mfa`, `entra_integrated`, `entra_managed_identity`, `entra_service_principal` |
   | `DB_USER`, `DB_PASSWORD` | Only what the chosen `DB_AUTH` needs (menu option 6 says what's missing) |
   | `DB_PORT`, `DB_DRIVER`, `DB_TIMEOUT`, `DB_TRUST_SERVER_CERTIFICATE` | Optional; defaults 1433, ODBC Driver 18, 30 s, `no` |

5. Run **menu option 6** (checks the settings, driver, sign-in, collation and permissions; changes nothing), then
   **menu option 3**, which creates the tables and fills them (13–20 minutes the first time).

Security: connections are always encrypted and the server's certificate is checked (set
`DB_TRUST_SERVER_CERTIFICATE=yes` only for a company server with a self-signed certificate). Prefer an Entra option
(`entra_mfa` on a desktop, `entra_integrated` on an Entra-joined PC, `entra_managed_identity` when hosted on Azure):
no password is stored. Any password or secret lives only in `.env`, which is never committed, and is never printed.

With a company database, the per-well and per-facility volumes (`well_production`, `facility_volumes`) are tables
there like the rest. To bring the ones you already have from the local Parquet files, run **menu 13** after the
settings point at the server (it copies and checks every month); otherwise the first update fills them.

Not moved by switching: `operator_numbers` (our permanent `operator_id`s: a new database numbers operators A–Z
again unless the table is copied across), the bronze file fingerprints (so the first update downloads everything),
the vector DB (FAISS files in `data/vector_db/`), `reference/` and `business_context/`. The schema is checked for
SQL Server by the tests (every table compiles; key sizes within limits) and today's data was checked against its
rules (text lengths, integer sizes, keys that would clash case-insensitively: none); it hasn't been run against a
real server yet.

### Operator summary

**Operator summary vs. company summary.** Two exports, differing in what one row is:

| | Operator summary (`operator_summary`) | Company summary (`company_summary`) |
|---|---|---|
| One row per | BA code: one registered Petrinex operator entity | Company group: a parent plus the subsidiaries and bought companies confirmed in `reference/company_review.csv` |
| Key | `operator_id` | `group_id` (the parent's `operator_id`) |
| Example | A buyer and the company it bought are two rows | One row, named after the buyer, with both codes in `member_ba_codes` |
| Numbers | What that BA code reported | The members' numbers added up; shares, ratios and changes recalculated from the sums |
| Use it for | Checking a figure against Petrinex or AER; what one legal entity holds | How big a company really is; comparing and ranking prospects |

A company with no confirmed links has the same numbers in both. A bought company counts under its buyer for the
whole period, including months before the deal ("pro forma"), so a group can show more than its parent reported.

`operator_summary` (`backend/pipeline/step4_summaries/operator_summary.py`) has one row per BA code that reported Petrinex volumetric
data (~610 operators; filter on `last_production_month` for current producers). The source tables hold many
rows per operator (months, facilities, wells, incidents), so they are never joined row to row, which would
multiply the totals: each table is totalled per BA code first, and those results are joined on the code. It
is rebuilt at the end of every update, and menu option 5 exports it (largest producers first). Columns
(comments in `backend/db/`):

| Columns | From |
|---|---|
| `operator_name`, `province`, `ba_status`, `ba_status_date` | Name last reported in the volumes; `AB` or `SK` (each province has its own codes); Petrinex BA list status (ACTIVE, AMALGAMATED...; Alberta codes) |
| `first_month`, `last_month`, `last_production_month` | Months in the volumetric data; last month with oil, gas or condensate |
| `oil_m3` … `steam_injected_m3`, `flared_e3m3`, `vented_e3m3`, `fuel_e3m3` | Petrinex volumes over the last 12 stored months (`period_start`–`period_end`); gas in 10³m³ |
| `boe_per_day`, `liquids_share`, `water_oil_ratio`, `flared_vented_share` | Computed from those totals (6 Mcf = 1 boe; shares 0–1) |
| `oil_change`, `gas_change` | Vs. the 12 months before (0.08 = +8%); blank under 10,000 before |
| `facilities`, `facilities_active`, `active_*`, `water_facilities` | Petrinex Facility IDs, by the facility's Operator ID |
| `well_licences`, `licences_*`, `new_licences_12m` | AER Well Licence List, by licence status |
| `incidents`, `incidents_5y`, `incidents_12m`, `top_failure_type_5y`, `top_cause_type_5y` | AER FIS releases (rolling 5 years / 12 months) |
| `inactive_wells`, `inactive_non_compliant` | AER Directive 013 list |
| `ghgrp_year`, `ghgrp_facilities`, `ghgrp_co2e_t`, `ghgrp_co2e_change`, `ghgrp_ch4_co2e_t`, `ghgrp_flaring_co2e_t`, `ghgrp_venting_co2e_t`, `ghgrp_fugitive_co2e_t` | ECCC GHGRP, latest year (blank when not reported: only facilities over the threshold report) |
| `grants`, `grants_value`, `grants_latest_start` | Federal grants and contributions (employment programs left out) |
| `wells_producing`, `wells_thermal_active`, `wells_injection_active`, `wells_suspended`, `wells_abandoned`, `wells_spudded_12m`, `wells_horizontal_spudded_12m` | Petrinex Well Infrastructure, by the well's current licensee: well events by status (producing = flowing, pumping or gas lift; thermal = active SAGD or cyclic-steam wells, producers and injectors together), wellbores spudded in the last 12 months |
| `facilities_acquired_12m`, `facilities_divested_12m`, `deals_bought_36m`, `deals_sold_36m`, `last_deal_month` | Petrinex Facility Operator History (`facility_transfers`): facilities moved in or out in 12 months; deals = moves of 10+ facilities at once, in 36 months; moves inside a confirmed company group left out |

Counts are 0 when a dataset has no rows for the operator, and blank when the dataset isn't downloaded yet.

Each row starts with `operator_id`, our own number for the operator (1, 2, 3...: assigned A–Z by name the first time an operator appears, then kept for good; a new operator gets the next number and numbers are never reused, see the `operator_numbers` table). Each row also has its company group: `group_id` (the `operator_id` of the group's top parent, its own if it has none), `group_name`, `parent_ba_code` and `relation` (subsidiary or successor), from the confirmed links in `reference/company_review.csv`. Confirmed GHGRP aliases (e.g. a reporting partnership) count under the company's own code. `oil_prior_m3`, `gas_prior_e3m3` and `ghgrp_prior_co2e_t` hold the period before, so changes can be recalculated for groups.

`company_summary` has one row per company group, keyed by `group_id`, with `main_ba_code`, `members`, `member_ba_codes`, `provinces` (where the group produced in the period: `AB`, `SK`, `BC` or e.g. `AB; SK; BC`; sort or filter on it in Excel) and `boe_per_day_ab` / `boe_per_day_sk` / `boe_per_day_bc` (the split of `boe_per_day`). Counts, volumes, emissions and dollars are summed over the group's codes; shares, ratios and changes are recalculated from the sums (never averaged); the top failure type and cause are recounted over every code's releases. A successor's history counts under its buyer for the whole period (pro forma), so a group's totals and changes can include months before the merger. A code with no confirmed links is its own group.
Known limits: a company that bought another is two rows in the operator summary (one row in the company summary
once the link is confirmed in `reference/company_review.csv`); the report computes its own figures from the source
tables with the same rules (facilities by Operator ID, codes of the company group) rather than reading this table.

### Monthly series (time-series analysis)

Each target operator also gets **month-by-month** files: menu 5 writes `data/exports/monthly_<date>/` with a folder
per target (`<target>/monthly.csv`, `by_facility_type.csv`, `by_area.csv`) and `all_targets_monthly.csv`,
`all_targets_by_facility_type.csv` and `all_targets_by_area.csv` with every target (long format: filter or pivot on
`target_name`, `month`, `province` and the breakdown column); the panel's Exports card downloads one target's three
files or all of them, as a zip (`/export/target_monthly?target=<name>`). Computed by `backend/pipeline/step5_monthly/monthly.py` from the stored tables in a
few seconds. Every update also stores it as the gold table `target_monthly` (for the target list at that time), and
menus 8 and 9 copy that table to an external database (see the menu table); the CSV files are computed afresh when
exported, so they follow the current target list.

- **Who:** the target's whole company group (as in the report and `company_summary`: subsidiaries, successors pro
  forma, Saskatchewan codes); `ba_codes` lists the codes. A target that matches no code is left out.
- **Rows:** one per month from 2022-01 to the latest Petrinex month (`month` as YYYY-MM, plus `year`), for `province` = `All` (the group's total) and
  one per province the group reports volumes in (`AB`, `SK`). Months with no production show 0.
- **Volumes** (same definitions as the summaries): oil, gas, condensate, water produced, source water, water and
  steam injected, flared, vented and fuel gas (m³ or 10³m³ as in the column name), plus `days`, `boe_per_day` (the
  month's volume ÷ its days), `liquids_share`, `water_oil_ratio` and `flared_vented_share` (blank when undefined).
- **Events**: `wells_spudded` (wellbores, Petrinex Well Infrastructure, by licensee) and `facilities_acquired` /
  `facilities_divested` (Facility Operator History moves; moves between the group's own codes don't count, except
  mergers, which count as acquired) cover both provinces, each province's row its own; `releases` (AER FIS
  incidents) is Alberta's, blank on `SK` rows.
- **Breakdowns** (`by_facility_type.csv`, `by_area.csv`, from `facility_volumes`): per month × province × facility
  type (Petrinex's subtype, e.g. in-situ oil sands, crude oil multiwell proration battery, gas plant) or area (Alberta:
  the Petrinex field most of the facility's linked wells are in; Saskatchewan: their pool, as its data has no fields;
  a facility with no linked well: its township and range), with `facilities` (how many reported), the volumes and
  `boe_per_day`. They add up to the totals for the same group, month and province.
- The latest month or two can still be revised by Petrinex; the update re-downloads the last 12 months.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

The tests never send email, call the LLM or change `data/` and `business_context/` (they check both are
untouched), so don't run them while an update is running. Two tests are skipped unless `PETRINEX_SAMPLE_ZIP`
points at a saved Petrinex monthly zip (e.g. `https://www.petrinex.gov.ab.ca/publicdata/API/Files/AB/Vol/2026-07/CSV`).

One file per area, so one area can be run on its own (e.g. `python -m pytest tests/test_report.py`):

| File | Tests |
|---|---|
| `test_report.py` | The report: answer parsing and citations, the email, the prompt, evidence, the LLM request (with a fake model), operator choice, recipients and allowed email domains |
| `test_sources.py` | Data sources: Petrinex volumes (Alberta and Saskatchewan), the Petrinex reference lists, AER snapshots, the AER in-situ presentations in the vector DB |
| `test_pipeline.py` | The medallion pipeline: bronze, silver, quality checks, GHGRP, federal grants, Facility Operator History and its transfers, Well Infrastructure |
| `test_bc.py` | British Columbia: the province registry, province-scoped silver tables, the BCER source (operators, wells, production, facility history, flaring, injection, completions, locations, the facility list and facility volumes), the BC registers (pipeline incidents, dormant wells), BC company links, summaries, GHGRP, report evidence and the web pages' BC data |
| `test_map.py` | The BC map: its layers, point details, selections (each point once, production from wells only), the export and the `/map/...` API |
| `test_companies.py` | Company IDs and groups: confirmed links, candidates and the review file, Saskatchewan same-company links, the report through company groups |
| `test_gold.py` | Gold tables and exports: operator and company summaries, target-list exports, monthly series, the export database |
| `test_app.py` | Running Atlas: the terminal menu, the web panel's API and jobs, menu 2, the run lock, error codes and the error-report email, the database connection, the table listing |
| `test_style.py` | Code style: no conditional expressions (`a if c else b`) anywhere in `backend/`, `tests/` or `main.py` |
| `conftest.py` | Shared fixtures: the safety checks every test gets (nothing written, no network, LLM or email) and the temp databases with made-up companies |
| `helpers.py` | Shared made-up test data and small helpers |

Most files also have a few `test_real_*` tests that check the real database (they skip when it isn't built).
A new test goes in the file for what it tests; a fixture used by more than one file goes in `conftest.py`.

## Project structure

```
atlas-agent-v1/
├── main.py                        # Menu entry point
├── business_context/              # Files the LLM gets as business context (.md/.txt/.csv/.xlsx)
├── backend/                       # one folder per job
│   ├── core/                      # Shared by everything (no heavy imports)
│   │   ├── config.py              # Paths and .env settings
│   │   ├── targets.py             # Reads the target list (business_context/target_operators.csv)
│   │   ├── provinces.py, metrics.py, geo.py  # Provinces; volume/emissions metrics; survey-grid geometry
│   │   └── alerts.py, progress.py, run_lock.py  # Error codes; terminal progress; one action at a time
│   ├── db/                        # The database: every table, one file per layer; get_engine()
│   │   ├── tables_downloaded.py   # Petrinex and AER as published (volumes, lists, AER snapshots)
│   │   ├── tables_sources.py      # Cleaned per-source tables (step 1)
│   │   ├── tables_companies.py    # Company groups and name links (step 2)
│   │   ├── tables_conformed.py    # One table per kind, every province (step 3)
│   │   ├── tables_summaries.py    # Transfers, operator/company summaries, monthly series (steps 4-5)
│   │   ├── tables_housekeeping.py # Loads, quality checks, update history
│   │   ├── migrate.py, rows.py    # Bring an old database up to date; what a load writes
│   │   ├── connection.py          # Which database (SQLite / SQL Server / Azure SQL), check (menu 6)
│   │   └── catalog.py             # List the tables: layer, rows, last update, purpose (menu 7)
│   ├── pipeline/                  # DATA IN (menu 3): Update data, steps run in this order
│   │   ├── run_update.py          # The conductor: steps 1 → 9 (update_all_sources)
│   │   ├── step1_sources/         # 1 Download and clean every source, one module per source
│   │   │   ├── petrinex_volumes.py, petrinex_reference.py  # Petrinex volumes; PDF lists → BA/facility tables
│   │   │   ├── petrinex_well_infrastructure.py, petrinex_operator_history.py, petrinex_business_associates.py
│   │   │   ├── aer.py, aer_spatial.py, aer_insitu.py  # AER snapshots; locations; in-situ decks → vector DB
│   │   │   ├── bcer.py, bcer_registers.py  # BC Energy Regulator; registers
│   │   │   ├── sk_energy.py           # Saskatchewan wells, incidents, pipelines
│   │   │   ├── ghgrp.py, grants.py    # ECCC GHGRP, federal grants
│   │   │   └── petrinex_files.py      # Petrinex public-data API URLs, zip-in-zip CSV reader
│   │   ├── step2_companies/       # 2 Company groups (company_ids.py); link suggestions (company_candidates.py, step 8)
│   │   ├── step3_conformed/       # 3 One table per kind, every province (conformed.py, conformed_map.py)
│   │   ├── step4_summaries/       # 4 Facility transfers (transfers.py); operator/company summaries (operator_summary.py)
│   │   ├── step5_monthly/         # 5 Each target's monthly series (monthly.py)
│   │   ├── step6_exports/         # 6 CSV exports (exports.py); 7 map cache, 9 statistics: see pipeline/__init__.py
│   │   ├── common/                # Shared by the steps: source contract, bronze/silver, quality checks, name links
│   │   └── update_log.py          # What each update did (the Sources page's history)
│   ├── documents/                 # The vector DB: narrative documents only
│   │   ├── base.py, registry.py   # Document source contract; the registered sources
│   │   ├── loaders.py, chunking.py    # File loaders (PDF); row-aware, change-stable chunking
│   │   ├── embeddings.py          # Embedding model (all-MiniLM-L6-v2)
│   │   └── vector_store.py, retrieval.py  # Save/load FAISS; search by meaning, filtered by metadata
│   ├── report/                    # DATA OUT (menus 4 and 1): the operator report
│   │   ├── run.py                 # Runs the report (run_email_report, data_status)
│   │   ├── evidence.py            # Gathers every operator's evidence from the database
│   │   ├── prompt.py, llm.py      # System prompt + operator fields; the single LLM request
│   │   ├── output.py              # Splits JSON/report, links citations
│   │   ├── mail.py                # Builds and sends the email
│   │   └── business_context.py, quota.py  # Reads business_context/; free-request check (costs no request)
│   └── app/                       # The web app (menu 2)
│       ├── server.py              # Makes the app (startup, errors, CORS), includes the routes, serves the built pages
│       ├── routes/                # The endpoints, one file per group
│       │   ├── status.py          # Warm-up (loading screen), /status, /updates
│       │   ├── actions.py         # /jobs: update, report, update + report, one at a time; the error report
│       │   ├── exports.py         # /export/..., /exports: downloads
│       │   ├── data_pages.py      # /data/...: Operator Data, Incidents, Acquisitions
│       │   ├── map.py             # /map/...: Home's map
│       │   └── common.py          # Shared: gzipped JSON, a target's company group
│       ├── pages/                 # The computations behind the pages (no web code)
│       │   ├── map_data.py        # The map: points per view, details, selections, the table, the map cache
│       │   ├── survey_grid.py     # The township grid
│       │   ├── incident_log.py    # The Incidents page's log
│       │   └── acquisitions.py    # The Acquisitions page
│       ├── jobs.py                # Runs one menu action at a time in the background
│       └── launcher.py            # Menu 2 (builds and serves the app) and 11 (developer mode)
├── frontend/                      # React control panel (Atlas by Chirality)
│   └── src/
│       ├── App.js                 # Top navigation bar over the current page
│       ├── pages/                 # ControlPanel.js (#/), SourceInfo.js (#/sources: about Atlas + data sources)
│       ├── components/            # By feature: layout/ (TopNav), status/, operators/, run/, report/, sources/, common/
│       ├── hooks/                 # useStatus (/status), useJob (polls a running action), usePage (the #/ page)
│       ├── api/client.js          # Every call to the backend
│       ├── constants/             # Pages, source descriptions and links, operator fields (match report/prompt.py), menu actions
│       ├── utils/format.js        # Headers, times, durations
│       └── styles/                # tokens.css (light and dark colours), theme.js (fonts, shared styles), global.css
├── reference/                     # Hand-checked, committed: company_review.csv (company links), README
├── tests/                         # pytest suite
└── data/                          # Generated, git-ignored
    ├── metafor.db                 # SQLite database
    ├── vector_db/                 # <source>_index.faiss + <source>_chunks.json
    ├── bronze/                    # Latest raw copy of each pipeline source's files
    ├── logs/                      # Raw LLM answer of each report
    └── exports/                   # operator_summary_<date>.csv..., monthly_<date>/ (menu 5)
```

## Code style

Written for the next person to read it:

- **No ternary operators**, in Python (`a if c else b`) or JavaScript (`a ? b : c`). Write an `if` / `else`
  statement, a lookup (dict / object) when one value picks among several, or a small named helper when the same
  choice is made in several places. `x or default` / `x || default` and `x ?? default` are fine when they mean exactly
  that. Shared helpers for the common cases: `styleIf(base, when, extra)` in `frontend/src/styles/theme.js` for a
  picked or switched-off look, and `pass_or` / `share` in `backend/pipeline/common/quality.py` for quality checks.
  In JSX, `{condition && <Thing />}` needs a true boolean condition (a `0` would render as text). Enforced by
  `tests/test_style.py` and eslint `no-ternary` (`frontend/package.json`; `CI=true npx react-scripts build` fails on
  it).
- **Comments say why**, in plain sentences above the code; don't restate what the line does. Keep them true when the
  code changes.
- Lines up to 120 characters. Python computes every number; the frontend never hard-codes a colour (add a token with a
  light and a dark value to `frontend/src/styles/tokens.css`).

## Adding a data source

**A table of records** (the usual case): write a `PipelineSource` in `backend/pipeline/step1_sources/<name>.py`
(`fetch`, `to_silver`, `checks`; see `ghgrp.py`), define its silver tables in `backend/db/`, add it to
`SOURCES` in `backend/pipeline/step1_sources/__init__.py`, then add its columns to
`backend/pipeline/step4_summaries/operator_summary.py` and an evidence section in `backend/report/evidence.py`.

**Documents** (PDFs or pages of text). Only narrative text belongs in the vector DB; for rows, set `embed = False`
and store them with `save_tables` instead:

1. Create a `Source` subclass (`backend/documents/base.py`). Set `key`, `name` and a
   `description` of what the data can and can't answer (the LLM reads this). Implement
   `fetch_documents()` so it returns LangChain `Document`s with `title`, `url`, `page`, `columns` and
   `retrieved_at` in their metadata.
2. If you need a new file type (HTML, CSV, a Playwright download), add a loader to `documents/loaders.py`.
   Prose documents can use the default chunking (v2's text splitter). For tables, override
   `split_documents()` like `pipeline/step1_sources/petrinex_reference.py` does. It uses `documents/chunking.py` to
   keep whole rows together, with chunk boundaries that don't move when rows are added, so unchanged chunks are
   never re-embedded.
3. Register an instance in `backend/documents/registry.py`.
4. Run menu option 3.

Each embedded document source gets its own vector DB. Metadata on each chunk (e.g. `holder_ba`, `year`) is kept,
so `documents/retrieval.search()` can limit a search to one operator's documents. A report section calls it with a
few fixed topic queries and caps what it sends (see `_insitu_evidence` in `report/evidence.py`).

## Current limitations

- **Alberta, Saskatchewan and British Columbia, unevenly.** Production, wells, acquisitions and GHGRP cover all
  three; the facility list and AER data (licences, releases, inactive wells) are Alberta's, and BC has no spills or
  inactive wells yet. Operators with assets in other provinces still look smaller than they are.
- **Not covered yet:** producing formations (needs AER well data), and technology initiatives, emissions
  initiatives and operational priorities (need company documents). The report lists these as data gaps.
  Emissions are only indicators: natural gas flared, vented and burned as fuel as reported to Petrinex, not
  measured emissions (no CO2e, methane or fugitive emissions yet).
- **Two operators per report** (since 2026-09-30; was 5), so the model gets more reasoning within the same token
  budget: `TOKEN_BUDGET` (30,000 tokens for prompt + reasoning + answer) in `backend/report/llm.py` caps each
  request, and whatever the prompt doesn't use goes to reasoning. Each report prints the tokens it used.
- **Company groups only as good as the confirmed links.** A report covers the operator's confirmed company group
  (`reference/company_review.csv`); a subsidiary or bought company not confirmed there is missed. AER releases stay
  under the licensee at the time of the release (a group's totals include its merged companies' past releases).
- **Free-tier limits:** 50 LLM requests a day across all free models.
- **Runs locally.** The web control panel has no sign-in, so it isn't suitable for hosting as is.
- **No OCR.** Ingestion reads the PDFs' text layer, which is fine for Petrinex.
