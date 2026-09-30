# Atlas by Chirality — Oil & Gas

Atlas turns Alberta's public regulatory data into source-cited operator prospect reports. It downloads data
from Petrinex and the Alberta Energy Regulator (AER) into a database, calculates each operator's key metrics
in Python (production, oil/gas weighting, infrastructure, produced water, flaring and venting, wells, integrity incidents), and
uses an LLM on OpenRouter to write the report in a single request: an operator table plus an analysis of
which operators to approach and why, delivered by email or from the web control panel.

How it fits together: a data pipeline and database for the facts, with the LLM as the reporting layer
("structured RAG": the evidence is retrieved by exact database queries, not by similarity search). The
v2 vector pipeline (PyPDFLoader → text splitter → `all-MiniLM-L6-v2` embeddings → FAISS) is kept for
company documents (annual reports, investor presentations), where semantic search fits; today it indexes
the Petrinex PDFs, which the report itself doesn't search.

**Sources (Alberta):**
- **Petrinex** public reference reports: Business Associate (BA) identifiers, Facility IDs, Field Codes,
  and Field & Pool Codes.
- **Petrinex volumetric data**, monthly from 2022-01: production, water and injection volumes, plus flared, vented and fuel gas (emissions indicators: the
  share of produced gas flared or vented, by year).
- **AER**: the Well Licence List, the FIS Incident Release Report and the Inactive Well Licence List (well
  counts, integrity events, inactive wells).

## Setup

Run these from `metafor-agent-v3/`:

```bash
cp .env.example .env              # add OPENROUTER_KEY, and the email settings to email reports
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

Then add your business context to `business_context/` (see the README in that folder): the company
profile, and `target_operators.csv` with the operators to profile.

`.env` settings (see `.env.example` and `backend/config.py`):

| Setting | Needed for |
|---|---|
| `OPENROUTER_KEY` | Reports (the one LLM request) |
| `LLM_MODEL` | Optional: another OpenRouter model |
| `SENDER_EMAIL`, `GMAIL_APP_PASSWORD`, `EMAIL_RECIPIENTS` | Emailing reports (Gmail app password, not the account password) |
| `EMAIL_ALLOWED_DOMAINS` | Optional: only email reports to these domains, e.g. `chiralityresearch.com` |
| `DATABASE_URL` | Optional: a company database instead of the local SQLite file |

Updating data (menu option 3) needs none of them.

## Running

```bash
python main.py
```

| Option | What it does |
|---|---|
| `3` | **Update data sources.** Downloads the Petrinex PDFs (saving their rows to the database and the vector DB), then the Petrinex volumetric and AER data, then the pipeline sources (ECCC GHGRP, federal grants), then rebuilds the operator summary. Run this first. Uses no LLM requests. Only changed chunks are re-embedded, only missing volumetric months (plus the last 12, for amendments) are downloaded, and unchanged AER files are skipped: about 5 minutes routinely, 13–20 minutes the first time. |
| `2` | **Web control panel.** FastAPI on `http://localhost:8000`, React on `http://localhost:3000`. The backend starts first; the frontend starts once the backend answers (it stops with a message if the backend fails, or if port 8000 is already taken by another copy). Runs options 3, 4 and 1 from the browser (one at a time, with a live log) and shows the report, the data's age and the free requests left. Pick up to 5 operators from the target list and edit the recipients for that run (`.env` stays unchanged). The Operator summary card's **Export operators** and **Export companies** buttons download the summaries as the last update built them (same files as option 5). No chat. |
| `1` | **Update + email.** Updates the data, then builds the report and emails it to `EMAIL_RECIPIENTS`. |
| `4` | **Email only.** Same report from the data you already have. |
| `5` | **Export the summaries** to `data/exports/`: `operator_summary_<date>.csv` (one row per BA code) and `company_summary_<date>.csv` (one row per company group). Both open in Excel. No LLM, about a second. They are rebuilt at the end of every update (option 3). |

The report uses **one LLM request**. The operators (by default the first 5 `high`-priority rows of
`target_operators.csv`) are looked up in the database in Python, and all their evidence goes to the LLM
together; every number is calculated in code, and every fact is cited (`[BA-A5D4]`, `[FAC-ABIF0007067]`,
`[VOLUMES-1]`...). With no operators to report on, it stops with an error before using a request. Before
querying, the report prints how old the data is, since updates are manual. Free OpenRouter models allow 50
requests a day, reset at 00:00 UTC; the control panel shows how many are left.

The email is only sent if the LLM's answer contains an operator table. Otherwise nothing is sent and the
raw answer is saved to `data/logs/` (every report's raw answer is saved there).

## Data

### Petrinex reference lists

The four Petrinex PDFs (~10,000 pages, re-published daily) are split into whole table rows. The BA and
Facility ID rows go to the `petrinex_ba` and `petrinex_facilities` tables, which the report reads; all rows
also go to the vector DB. Rows are cited by their code, so citations don't change between updates.

### Petrinex volumetric data

Petrinex publishes one zipped CSV per production month (~8 MB zipped, ~125 MB unzipped). Each month is
totalled per operator × activity × product and stored in the `volumes` table (the zips are not kept); the
`loads` table records every stored month. A month's rows are replaced in one transaction together with its
`loads` record, so nothing is counted twice or half-saved; a month that fails to download keeps its
previous data and is retried on the next update, and months Petrinex hasn't published yet are skipped.

### AER data

`backend/pipeline/sources/aer.py` downloads three Alberta Energy Regulator snapshots into the database: the Well
Licence List (daily CSV, ~60 MB, ~2 min to download), the FIS Incident Release Report (monthly CSV, ~42 MB)
and the Inactive Well Licence List (daily XLSX, ~12 MB). Each table is replaced whole, in one transaction,
and only when the file changed; a failed or incomplete download keeps the previous snapshot. AER blocks
Python's default User-Agent, so `backend/pipeline/download.py` sends a descriptive one. This is an internal
research tool: AER's terms allow that use with attribution (reports cite AER as the source). Sharing reports
or the dataset outside Chirality would need AER's permission first.

### Medallion pipeline: ECCC GHGRP and federal grants

Newer sources load through `backend/pipeline/` in three layers, automatically on every update:

- **Bronze**: each file exactly as downloaded, the latest copy kept in `data/bronze/<source>/` (recorded in
  `bronze_files`). Unchanged files aren't downloaded again.
- **Silver**: one cleaned table per source, built from bronze, checked (results in `quality_checks`), and replaced
  in one transaction. A failed check keeps the previous data. Company names are linked to Petrinex BA codes in
  `company_links`, by exact rules only (cleaned name, or a CRA Business Number).
- **Gold**: tables for use, rebuilt last (`operator_summary`).

| Source | Silver tables | What the report gets |
|---|---|---|
| ECCC Greenhouse Gas Reporting Program (two CSVs, ~21 MB, yearly) | `ghgrp_emissions` (Alberta facility-years since 2004), `ghgrp_sources` (by source, since 2022) | Reported emissions `[GHGRP-n]`: 5 years of totals, methane, sources, largest facilities |
| Federal grants and contributions (datastore API, one query for every operator name) | `federal_grants` (latest amendment of each agreement) | Funded projects `[GRANTS-n]`: count, total, largest agreements; employment programs left out |

A new source is a `PipelineSource` subclass in `backend/pipeline/sources/` (fetch, to_silver, checks), its tables in
`backend/db.py`, and a line in `SOURCES`. Petrinex and AER live in `backend/pipeline/sources/` too, but still load their own way for now.

### Company IDs

Every Petrinex BA code is a company in `companies` (`company_id` = `CO-` + the code), with its codes, names and CRA
Business Numbers in `company_identifiers`. A company can have a parent (a subsidiary, or the buyer of a merged
company) and a `group_company_id` for adding numbers up. Parents come only from rows marked `confirmed` in
`reference/company_review.csv` (see `reference/README.md`); the data suggests candidates there from shared
Business Numbers, shared brand words, facilities still named after a merged company, and unlinked GHGRP reporters.
Menu 3 rebuilds the tables (`backend/pipeline/company_ids.py`) and writes new suggestions to
`data/company_candidates.csv` (`company_candidates.py`). The summaries use the groups (below); the report doesn't yet.

### Database

Structured data lives in a SQLite file, `data/metafor.db` (git-ignored, ~140 MB), with the tables defined in
`backend/db.py`:

| Table | Holds |
|---|---|
| `petrinex_ba`, `petrinex_facilities` | Petrinex BA and Facility ID rows |
| `volumes` | Petrinex monthly totals per operator × activity × product |
| `well_licences`, `incidents`, `inactive_wells` | AER snapshots |
| `operator_summary`, `company_summary` | One row per operator (BA code) / per company group, totalled from the tables above (see below) |
| `ghgrp_emissions`, `ghgrp_sources`, `federal_grants` | Pipeline silver tables (above) |
| `companies`, `company_identifiers` | Our company IDs, parents and groups; every BA code, name and Business Number |
| `operator_numbers` | Our operator numbers (`operator_id` 1, 2, 3...), assigned once and kept; never rebuilt |
| `company_links`, `bronze_files`, `quality_checks` | Name links, raw files kept, quality check results |
| `loads` | What each source stored and when |

To use a company database instead, set `DATABASE_URL` in `.env`, e.g. `mssql+pyodbc://...` or
`postgresql+psycopg://...` (plus that database's driver); the code only uses portable SQL. The vector DB
(FAISS) stays in `data/vector_db/`. To browse the data, open the file in a SQLite viewer such as DB Browser
for SQLite, in read-only mode while an update might be running.

### Operator summary

`operator_summary` (`backend/pipeline/gold/operator_summary.py`) has one row per BA code that reported Petrinex volumetric
data (~610 operators; filter on `last_production_month` for current producers). The source tables hold many
rows per operator (months, facilities, wells, incidents), so they are never joined row to row, which would
multiply the totals: each table is totalled per BA code first, and those results are joined on the code. It
is rebuilt at the end of every update, and menu option 5 exports it (largest producers first). Columns
(comments in `backend/db.py`):

| Columns | From |
|---|---|
| `operator_name`, `ba_status`, `ba_status_date` | Name last reported in the volumes; Petrinex BA list status (ACTIVE, AMALGAMATED...) |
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

Counts are 0 when a dataset has no rows for the operator, and blank when the dataset isn't downloaded yet.

Each row starts with `operator_id`, our own number for the operator (1, 2, 3...: assigned A–Z by name the first time an operator appears, then kept for good; a new operator gets the next number and numbers are never reused, see the `operator_numbers` table). Each row also has its company group: `group_id` (the `operator_id` of the group's top parent, its own if it has none), `group_name`, `parent_ba_code` and `relation` (subsidiary or successor), from the confirmed links in `reference/company_review.csv`. Confirmed GHGRP aliases (e.g. a reporting partnership) count under the company's own code. `oil_prior_m3`, `gas_prior_e3m3` and `ghgrp_prior_co2e_t` hold the period before, so changes can be recalculated for groups.

`company_summary` has one row per company group, keyed by `group_id`, with `main_ba_code`, `members` and `member_ba_codes`. Counts, volumes, emissions and dollars are summed over the group's codes; shares, ratios and changes are recalculated from the sums (never averaged); the top failure type and cause are recounted over every code's releases. A successor's history counts under its buyer for the whole period (pro forma), so a group's totals and changes can include months before the merger. A code with no confirmed links is its own group.
Known limits: operators are keyed by BA code only, so a company that bought another appears as two rows (the
seller's history stays under its old code) until an operator name table links them; facilities are counted
by Operator ID while the report still finds them by name, so the two counts can differ; the report's
evidence does not read from this table yet.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

The tests never send email, call the LLM or change `data/` and `business_context/` (they check both are
untouched), so don't run them while an update is running. Two tests are skipped unless `PETRINEX_SAMPLE_ZIP`
points at a saved Petrinex monthly zip (e.g. `https://www.petrinex.gov.ab.ca/publicdata/API/Files/AB/Vol/2026-07/CSV`).

## Project structure

```
metafor-agent-v3/
├── main.py                        # Menu entry point
├── business_context/              # Files the LLM gets as business context (.md/.txt/.csv/.xlsx)
├── backend/                       # one folder per job
│   ├── config.py                  # Paths and .env settings
│   ├── db.py                      # Database connection + every table definition
│   ├── pipeline/                  # DATA IN (menu 3): bronze → silver → gold
│   │   ├── update.py              # Runs every source in order, then gold (update_all_sources)
│   │   ├── base.py, runner.py     # The per-source contract, and running it
│   │   ├── bronze.py, silver.py   # Raw files kept; silver transaction + cleaning helpers
│   │   ├── quality.py             # Quality checks, recorded in quality_checks
│   │   ├── companies.py           # Links published company names to BA codes (exact rules)
│   │   ├── company_ids.py         # Company IDs, parents and groups (+ confirmed rows of reference/)
│   │   ├── company_candidates.py  # Suggests company links for review
│   │   ├── download.py            # HTTP download for the older sources (User-Agent, "not modified")
│   │   ├── sources/               # One module per source
│   │   │   ├── petrinex_reference.py  # Petrinex PDF lists → BA/facility tables (+ the vector DB)
│   │   │   ├── petrinex_volumes.py    # Petrinex monthly volumes → per-operator totals
│   │   │   ├── aer.py                 # AER well licences, incidents, inactive wells
│   │   │   └── ghgrp.py, grants.py    # Medallion sources: ECCC GHGRP, federal grants
│   │   └── gold/
│   │       └── operator_summary.py    # One row per operator from every table; CSV export (menu 5)
│   ├── documents/                 # The vector DB, kept for company documents
│   │   ├── base.py, registry.py   # Document source contract; the registered sources
│   │   ├── loaders.py, chunking.py    # File loaders (PDF); row-aware, change-stable chunking
│   │   ├── embeddings.py          # Embedding model (all-MiniLM-L6-v2)
│   │   └── vector_store.py, retrieval.py  # Save/load FAISS; search (no callers yet)
│   ├── report/                    # DATA OUT (menus 4 and 1): the operator report
│   │   ├── run.py                 # Runs the report (run_email_report, data_status)
│   │   ├── evidence.py            # Gathers every operator's evidence from the database
│   │   ├── prompt.py, llm.py      # System prompt + operator fields; the single LLM request
│   │   ├── output.py              # Splits JSON/report, links citations
│   │   ├── mail.py                # Builds and sends the email
│   │   └── business_context.py, quota.py  # Reads business_context/; free-request check (costs no request)
│   └── web/                       # The control panel (menu 2)
│       ├── server.py              # FastAPI API (/status, /jobs, /export/operator_summary)
│       ├── jobs.py                # Runs one menu action at a time in the background
│       └── launcher.py            # Starts the backend, waits until it answers, then the frontend
├── frontend/                      # React control panel (Atlas by Chirality)
│   └── src/
│       ├── App.js                 # Top navigation bar over the current page
│       ├── pages/                 # ControlPanel.js (#/), SourceInfo.js (#/sources: about Atlas + data sources)
│       ├── components/            # By feature: layout/ (TopNav), status/, operators/, run/, report/, sources/, common/
│       ├── hooks/                 # useStatus (/status), useJob (polls a running action), usePage (the #/ page)
│       ├── api/client.js          # Every call to the backend
│       ├── constants/             # Pages, source descriptions and links, operator fields (match report/prompt.py), menu actions
│       ├── utils/format.js        # Headers, times, durations
│       └── styles/                # theme.js (palette, font, shared styles), global.css
├── reference/                     # Hand-checked, committed: company_review.csv (company links), README
├── tests/                         # pytest suite
└── data/                          # Generated, git-ignored
    ├── metafor.db                 # SQLite database
    ├── vector_db/                 # <source>_index.faiss + <source>_chunks.json
    ├── bronze/                    # Latest raw copy of each pipeline source's files
    ├── logs/                      # Raw LLM answer of each report
    └── exports/                   # operator_summary_<date>.csv (menu 5)
```

## Adding a data source

**A table of records** (the usual case): write a `PipelineSource` in `backend/pipeline/sources/<name>.py`
(`fetch`, `to_silver`, `checks`; see `ghgrp.py`), define its silver tables in `backend/db.py`, add it to
`SOURCES` in `backend/pipeline/sources/__init__.py`, then add its columns to
`backend/pipeline/gold/operator_summary.py` and an evidence section in `backend/report/evidence.py`.

**Documents** (PDFs or pages of text, for the vector DB):

1. Create a `Source` subclass (`backend/documents/base.py`). Set `key`, `name` and a
   `description` of what the data can and can't answer (the LLM reads this). Implement
   `fetch_documents()` so it returns LangChain `Document`s with `title`, `url`, `page`, `columns` and
   `retrieved_at` in their metadata.
2. If you need a new file type (HTML, CSV, a Playwright download), add a loader to `documents/loaders.py`.
   Prose documents can use the default chunking (v2's text splitter). For tables, override
   `split_documents()` like `pipeline/sources/petrinex_reference.py` does. It uses `documents/chunking.py` to
   keep whole rows together, with chunk boundaries that don't move when rows are added, so unchanged chunks are
   never re-embedded.
3. Register an instance in `backend/documents/registry.py`.
4. Run menu option 3.

Each document source gets its own vector DB. The report doesn't search the vector DB yet: a source whose
rows the report needs saves them to the database too (see `save_tables` in `petrinex_reference.py`), and
`report/evidence.py` queries them.

## Current limitations

- **Alberta only.** Operators' Saskatchewan and BC assets aren't covered, so some look smaller than they are.
- **Not covered yet:** producing formations (needs AER well data), and technology initiatives, emissions
  initiatives and operational priorities (need company documents). The report lists these as data gaps.
  Emissions are only indicators: natural gas flared, vented and burned as fuel as reported to Petrinex, not
  measured emissions (no CO2e, methane or fugitive emissions yet).
- **Reports, not yet a dataset.** Each report covers up to 5 operators; a stored per-operator table with
  Excel export is the next step.
- **Operators are matched by name** (or one BA code in the target list), so assets reported under an acquired
  company's code are missed, and AER releases stay under the licensee at the time of the release.
- **Free-tier limits:** 50 LLM requests a day across all free models.
- **Runs locally.** The web control panel has no sign-in, so it isn't suitable for hosting as is.
- **No OCR.** Ingestion reads the PDFs' text layer, which is fine for Petrinex.
