# Atlas history (CLAUDE.md before it was shortened, 2026-11-06)

The full working log: every change with its date, measurements and proofs. Older entries name old file paths in
places (see CLAUDE.md for the current layout). Read the section for a feature before changing it; add new history to
CLAUDE.md's "Recent changes" only briefly.


The project lives in `atlas-agent-v1/`: **Atlas by Chirality**, an internal tool for Chirality Research that
turns Alberta's public regulatory data (Petrinex, AER) into source-cited operator prospect reports. It is a
data pipeline + SQLite database with an LLM reporting layer ("structured RAG": evidence comes from exact
database queries, every number computed in Python, one LLM request per report). The METAFOR v2 vector
pipeline (PDF → chunks → `all-MiniLM-L6-v2` → FAISS) is **kept on purpose for company documents** (roadmap 4).
See `atlas-agent-v1/README.md` for setup and menu options, and `business_context/README.md` for how the
company profile and target list work.

## First build: setup tasks to do for a new team member (added 2026-10-05, user asked)
When someone works in a fresh clone, do these for them, in order, without waiting to be asked. A fresh clone has no
`atlas-agent-v1/.env`, no `atlas-agent-v1/.venv` or no `atlas-agent-v1/data/metafor.db`. The root `README.md`
(sections 1–5) is the same procedure for people doing it by hand, with troubleshooting in its section 9. Say in one
line what each step does as you go; these tasks only make setup easier.
1. **Check prerequisites:**
   - Python 3.11–3.13, Node 18+ with npm, and git;
   - about 3 GB of free disk (the first build also downloads ~1.5 GB it doesn't keep);
   - the clone isn't under a temp folder (`python -m venv` fails there on Windows).
   Say what's missing and where to get it. Don't install system software without asking.
2. **Python environment:** create `atlas-agent-v1/.venv` and run
   `pip install -r requirements.txt -r requirements-dev.txt` (~13 min, mostly PyTorch). Add
   `requirements-sqlserver.txt` only if they'll use a company database.
3. **Settings:**
   - If `atlas-agent-v1/.env` doesn't exist, copy `.env.example` to `.env`. **Never overwrite an existing `.env`.**
   - Keep what the example fills in: the shared sender account and `ALERT_EMAIL`.
   - Set `LLM_MODEL` to the model in "Current settings" and uncomment
     `EMAIL_ALLOWED_DOMAINS=chiralityresearch.com`.
   - **Ask** for their `OPENROUTER_KEY` and their own `EMAIL_RECIPIENTS`; never invent them. The key goes only in
     `.env`: never in a committed file, and never echo it back.
   - Leave the database settings commented out (local SQLite).
4. **Business context:** if `business_context/company_profile.md` or `target_operators.csv` is missing, tell them
   to get the current files from the project lead by a secure channel. They're confidential: never commit them or
   copy them elsewhere. Meanwhile, offer to copy the `_example_*` files so they can try Atlas.
5. **Frontend:** `cd atlas-agent-v1/frontend && npm install` (under a minute).
6. **Check the database setting:** run menu 6 (`printf '6\ny\n' | python main.py` from `atlas-agent-v1/`). It
   changes nothing and should report the local SQLite file.
7. **First data build:** menu 3 (`printf '3\ny\n' | python main.py`).
   - It takes ~30 min, downloads ~1.5 GB (+ BCER's ~173 MB, ~1 min) and uses **no LLM requests**. Tell them that, then run it in the background.
   - It's safe to stop and rerun: stored data is skipped.
   - When it ends, report any failures by their error code (the README lists the codes); a failed source keeps
     going on the next run.
8. **Verify:**
   - `python -m pytest tests` from `atlas-agent-v1/`, not during an update. With the real target list all pass and 2
     skip; with only the example list a few fail by design.
   - Menu 7 lists the tables.
9. **Show them around:**
   - `python main.py` → 2 builds the app (first time ~1 min) and opens it at http://localhost:8000 (11 = developer mode on :3000);
   - menu 4 (or the panel) writes a report and uses 1 of the day's 50 free requests;
   - menu 5 exports the dataset.

During setup, never:
- run a report or send email;
- commit or push;
- change code, data sources or `reference/company_review.csv`;
- share the contents of `.env`.

If a step fails, explain it using the README's troubleshooting table and ask before working around it.

## The brief it is working toward
A dataset of the 30–50 target operators covering: production, well count, producing areas/formations,
oil vs. gas weighting, operated infrastructure, produced-water indicators, acquisition activity, technology
initiatives, emissions initiatives, integrity events, and operational priorities — from public sources
(Petrinex, AER, company filings/reports, investor presentations, announcements, job postings, vendor case
studies). **Scope: Alberta, plus Saskatchewan volumes, wells, facility operator history and GHGRP (added
2026-10-02, user asked) and SK official amalgamations in the company groups (2026-10-05); SK facility list and SK
regulator data (releases, inactive wells) not yet. **British Columbia added 2026-10-20 (user asked):** BCER well
production (volumes), wells and drilling, facility operator history (acquisitions) and ECCC GHGRP facilities; then
(2026-10-20, branch `bc-brief-extras`) BC flaring/venting, water injection and disposal with schemes, production by
formation and completions/fracs; then (2026-10-20, branch `bc-registers`) the BC facility list, production per facility,
pipeline incidents, dormant wells and the **BC Map page** (see "BC Map"); BC spills at wells and facilities, inactive
wells as Alberta defines them and fuel gas are not in the data (see "British Columbia (BCER)").
LinkedIn is out of scope** (removed from the brief 2026-09-28).

Status: production, oil/gas weighting, infrastructure, produced-water indicators and emissions
indicators (flared/vented/fuel gas) are covered from Petrinex; integrity events from AER (plus inactive wells); well count
(by status), producing areas (fields) and drilling from Petrinex Well Infrastructure (2026-09-30);
reported GHG emissions from ECCC GHGRP and federally funded technology/emissions projects from federal grants
(both 2026-09-30); BC volumes, wells and facility history from BCER (2026-10-20), plus BC flaring/venting, injection,
formations and fracs (same day); acquisitions (facilities bought/sold, mergers, asset deals) from Petrinex Facility Operator History
(2026-09-30; deal terms not in the data); formations are partial (single-zone wells only: most producing wells are
commingled); priorities and unfunded initiatives are not in the
data yet (listed in `NOT_IN_DATA` in `backend/report/prompt.py`). A first version of the **dataset** exists: `operator_summary` (roadmap step 5, below),
exported to CSV with menu 5; the report doesn't read from it yet.

## Backend layout (reorganised again 2026-10-30 and 2026-11-02, user asked: "easy to follow", pipeline numbered; files
moved with git mv, no logic changed)
- `backend/core/`: config, provinces, metrics, geo, alerts, progress, run_lock, targets (shared, no heavy imports;
  `config.PROJECT_ROOT` now goes up three folders).
- `backend/db/` (was db.py, db_connection.py, db_tables.py): `tables_downloaded / _sources / _companies / _conformed /
  _summaries / _housekeeping.py` (each table with its comments, text unchanged), `metadata.py`, `rows.py`
  (`data_columns`, `unique_rows`), `migrate.py` (ADDED_COLUMNS, `_add_missing_columns`, `_add_missing_keys`),
  `connection.py`, `catalog.py` (menu 7); `__init__.py` keeps `get_engine` / `optimize` and re-exports every table, so
  `from backend.db import x` is unchanged.
- `backend/pipeline/`: `run_update.py` (was update.py) runs, in order, `step1_sources/` (was sources/),
  `step2_companies/` (company_ids, company_candidates), `step3_conformed/` (conformed, conformed_map),
  `step4_summaries/` (was gold/: transfers, operator_summary, `build_gold`), `step5_monthly/`, `step6_exports/`, then
  7 map cache (`map_data.prepare`), 8 link suggestions, 9 statistics; `common/` (base, bronze, silver, quality, runner,
  shapefile, companies); `update_log.py` (was backend/update_log.py). The numbered list is `pipeline/__init__.py`'s
  docstring; each step package has one too. (Python can't import a name starting with a digit, so `stepN_`.)
- Proof: a baseline on the DB copy (the update's build steps run, then 49 tables' content hashes, every target's
  evidence and sources, both summaries, the monthly series, the map summary) identical before and after; the CREATE
  SQL of all 56 tables and their indexes identical for SQLite and SQL Server; tests 264 pass (+2 known data-dependent);
  menu 7 runs.
- **Phase 2 DONE 2026-11-02 (user asked "continue with the code organization"; no logic changed):** `backend/web/` →
  `backend/app/` (uvicorn `backend.app.server:app`; the launcher's two commands updated). `app/server.py` (87 lines, was
  785) makes the app (lifespan → `routes.status._warm_pages`, `ErrorsAsJson`, CORS), includes the routers in the
  original order and serves the build (`mount_frontend`). `app/routes/` (each endpoint moved unchanged, `@app.` →
  `@router.`): `status.py` (warm-up, /warmup, /status, /updates, `_target_provinces`), `actions.py` (`ACTIONS`,
  `JobRequest`, /jobs, /jobs/current, /jobs/alert), `exports.py`, `data_pages.py` (/data/...), `map.py` (/map/...,
  the pipeline-answer cache), `common.py` (`_json`, `_target_codes`). `app/pages/` = map_data, land_data, survey_grid,
  incident_log, acquisitions (moved unchanged from backend/; map_data kept whole: tests and the cache patch its
  module globals). Tests patch where a name is used: `routes.status` (free_requests_left, warm-up functions,
  lock_holder), `routes.actions` (ACTIONS, _update_data), `routes.map` (_target_codes, _pipelines_answers). Proof on
  the DB copy: the pipeline baseline (100 entries) identical; an API baseline of 44 answers (every route, JSON as
  data, zips by entry, error statuses) identical except the summaries' build time (the pipeline baseline had rebuilt
  them in between); every original server line present in the new files (one section comment restored); pyflakes clean;
  265 tests pass (+2 known data-dependent); a real uvicorn start answers. Older notes below name the old paths in places.

## Backend layout (reorganised 2026-09-30: files moved, no logic changed)
`backend/` has one folder per job: `pipeline/` = data in (menu 3: `update.py`, the medallion modules, `sources/`
with every source incl. `petrinex_reference.py`, `petrinex_volumes.py`, `aer.py`, `ghgrp.py`, `grants.py`,
`petrinex_operator_history.py`, `petrinex_files.py` (Petrinex public-data API URL + zip-in-zip CSV reader), and
`step4_summaries/transfers.py`, `step4_summaries/operator_summary.py`; **since 2026-10-20** `sources/bcer.py` = BC Energy Regulator, scoped to
`BC`; `backend/core/provinces.py` (no heavy imports) = the one province registry `PROVINCES`, `code_province`); `documents/` = the vector DB kept for company documents (`base.py`, `registry.py`,
`loaders.py`, `chunking.py`, `embeddings.py`, `vector_store.py`, `retrieval.py`); `report/` = data out (menus 4/1:
`run.py`, `evidence.py`, `sections/`, `prompt.py`, `llm.py`, `output.py`, `mail.py`, `business_context.py`, `quota.py`); `web/` =
the control panel (`server.py` = uvicorn `backend.app.server:app`, `jobs.py`, `launcher.py`). `config.py` and
`db.py` stay at the top. The email writer is `mail.py`, not `email.py` (that would shadow Python's `email`).
**Code-health split (2026-10-07, user asked; no logic changed):** `backend/core/metrics.py` (no heavy imports) is the one
home of the volume and emissions metrics (`VOLUMES`, `EMISSIONS`: summary column, report label, activity, products),
`BBL_PER_M3`, `MCF_PER_10E3M3`, `BOE_PER_10E3M3_GAS`, `MIN_VOLUME_FOR_CHANGE`, `WATER_TYPES`; `by_column` / `by_label`
give the summaries' and the evidence's views. `report/evidence.py` (~200 lines) keeps picking operators, company
groups, the preamble and `build_report_evidence`; the sections moved unchanged into `report/sections/`: `common.py`
(citations, formatting, month windows, `_loads_record`, `_silver_loaded`, `_published_names`), `petrinex.py` (BA,
facilities, volumes, flaring, transfers, wells), `aer.py` (licences/releases/inactive, in-situ passages), `federal.py`
(GHGRP, grants). Tests patch `get_engine` and constants on the section module that uses them (conftest's
`temp_pipeline` patches all four). Proven: evidence and citations for all 39 targets, operator summary, company
summary and monthly series identical before and after; 127 pass, 2 skip.
Proven with a baseline: evidence for all 38 target operators, the system prompt, the data line and the operator
summary identical before and after. **Since 2026-10-02 no import loads the embedding model**: `documents/embeddings.
get_model()` loads it on first use (embedding new chunks; `retrieval._encode` for in-situ passages), and the slow
`langchain_text_splitters` / `langchain_community` imports sit inside `split_documents` and `load_pdf` (their package
imports pull in sentence-transformers + transformers). Importing `report.evidence`, `app.server` or `pipeline.update`
went from ~9 s to ~1 s; a report loads the model only for an operator with in-situ decks. Keep these imports lazy.

## How a report works (keep it this way)
1. Menu 3 (`update_all_sources` in `pipeline/run_update.py`) downloads data — no LLM involved, 0 requests:
   - Petrinex PDFs (BA list, Facility IDs, field/pool codes) → chunks → FAISS in `data/vector_db/`, and the
     BA and Facility ID rows → SQLite `petrinex_ba`, `petrinex_facilities` (`save_reference_tables` in
     `pipeline/step1_sources/petrinex_reference.py`, called from `update_source` in `pipeline/run_update.py`).
   - Petrinex monthly volumetric CSVs (2022-01 →) → totals per operator × activity × product → SQLite
     `volumes` table (`backend/pipeline/step1_sources/petrinex_volumes.py`, tables in `backend/db/`).
   - AER snapshots (Well Licence List, FIS Incident Release Report, Inactive Well Licence List) → SQLite
     `well_licences`, `incidents`, `inactive_wells` (`backend/pipeline/step1_sources/aer.py`, downloads via `bronze.fetch`).
   - Then the **medallion pipeline** (`backend/pipeline/`, added 2026-09-30) runs its sources, one after another:
     bronze (the latest copy of each raw file in `data/bronze/<source>/`, recorded in `bronze_files`; unchanged
     downloads skipped by "not modified"/fingerprint) → silver (`to_silver` builds cleaned tables, quality checks
     are recorded in `quality_checks` and a **fail keeps the previous silver**, then tables + `company_links` +
     `loads` (unit `silver`, fingerprint = bronze files + `rules_version`) are replaced in one transaction).
     Sources: `ghgrp` (→ `ghgrp_emissions`, `ghgrp_sources`, Alberta only) and `federal_grants` (→
     `federal_grants`, one POST for every operator name + GHGRP names linked to operators) and
     `petrinex_operator_history` (→ `facility_operator_history`: every facility's operator periods, 375,747 rows /
     155,797 facilities; `end_month` None = current; ~7 MB zip, nightly, no Last-Modified so fingerprint) and
     `petrinex_well_infrastructure` (→ `well_infrastructure`, 666,037 well events; 67 MB zip, nightly). A source =
     `PipelineSource` subclass (`fetch`, `to_silver`, `checks`) in `pipeline/step1_sources/` + tables in `db.py` + a line
     in `SOURCES`. Bump `rules_version` when cleaning changes: silver rebuilds from bronze with no download.
     A silver table whose columns changed in `db.py` is dropped and recreated inside the load's transaction
     (`silver._columns_changed`, 2026-09-30); the DELETE runs first so SQLite's driver has opened the transaction
     and a failed load undoes the DROP too (tested). Change a table's columns together with a `rules_version`
     bump, so the next update rebuilds it from bronze without waiting for a changed download. **Not for tables several
     sources share by province** (`well_infrastructure`, `facility_operator_history`, `business_associates`, and `volumes`
     for BC's rows): a scoped replace (`provinces=`) raises "columns changed: rebuild every source that writes it" instead
     of recreating them; to change such a table's columns, drop it by hand and bump every writer's `rules_version`.
     `pipeline/common/companies.py` links published names to BA codes by **exact rules only** (cleaned name =
     `match_key`; volumetric names first, then unique ACTIVE BA-list names; grants also via GHGRP's Business
     Numbers). Petrinex and AER live in `pipeline/step1_sources/` but still load their own way; they move onto the contract in the
     cleaning phase (`pipeline/download.py` is gone: since 2026-10-19 every source downloads through `bronze.fetch`).
   - Last, gold: `build_gold` (`pipeline/step4_summaries/__init__.py`) first rebuilds `facility_transfers` (`step4_summaries/transfers.py`:
     operator changes between consecutive periods, grouped by month × seller × buyer; kind = `merger` if the seller
     is a confirmed successor of the buyer or turned AMALGAMATED within 6 months, `internal` if both are in one
     confirmed group, else `asset transfer`; a deal = 10+ facilities in one move; 18,160 moves, 2,363 deals),
     then `operator_summary` (`pipeline/step4_summaries/operator_summary.py`, ~3 s): one row per BA code in the
     volumetric data (612), each table **totalled per BA code first, then joined on the code** (never a
     row-to-row join: different grains multiply rows). Menu 5 exports it to `data/exports/operator_summary_<date>.csv`.
     The module must not import `backend.documents` or `pipeline.update` (they load the embedding model); it takes the metric
     definitions from `backend/core/metrics.py`, as the report's evidence does (a test checks both). Since 2026-09-30 it also has GHGRP columns
     (`ghgrp_year`, facilities, CO2e, change, methane, flaring/venting/fugitive; blank, not 0, when not reported)
     and grant columns (`grants`, `grants_value`, `grants_latest_start`; relevant agreements only). When db.py's
     columns change, the table is dropped and recreated on the next build (`_schema_current`); until then
     `summary_record` returns None, so the panel says "not built yet".
2. Menu 4/1 (`backend/report/run.py`): takes the **first row, in file order** (`REPORT_OPERATORS = 1` since
   2026-10-21, user asked: reports focus on one operator; the prompt judges it against its own history, never against
   or ranked with operators not in the evidence; `PROFILE_BULLETS` 5–8 → 8–12; the panel's New report has one slot and a
   chip replaces the pick; a 1-operator request for CNRL measured 39.8k chars → max_tokens 15.5k, reasoning 8.5k; not
   verified with a real report yet. **Province reports (same day, user asked):** New report's Province = All / Alberta /
   Saskatchewan / British Columbia (`JobRequest.province`, `run_email_report(province=)`, `check_province`): the
   evidence keeps the group's codes of that province (`code_province`), GHGRP facilities of that province (names from the
   whole group), company-wide grants, and leaves the Alberta-only sections (Petrinex facility list, AER, in-situ decks
   and the AER preamble) out of SK/BC reports; SCOPE says the province only (`_scope`), the request and the email
   subject name it, the Report page title adds "<province> only". `/status` target_operators carry `provinces`
   (`operator_provinces`: provinces with volumes for the group's codes, plus AB for any AB code; cached on the
   companies/volumes loads); targets without data in the chosen province are greyed out and a pick without it is dropped.
   Proof: evidence with no province identical to the baseline for all 39 targets; e.g. CNRL 20,091 chars all, AB 16,956,
   BC 11,586; tests 216 pass (+ the known export-database test). Was the first 2 rows from 2026-09-30, the first 2 `high`-priority rows
   until 2026-10-12, when the user removed the priority column and its badges; 5 until 2026-09-30), of
   `business_context/target_operators.csv` (or the operators picked in the web panel);
   `backend/report/evidence.py` gathers each operator's evidence in Python, **all from SQLite** (BA rows,
   facility counts and samples, volumes, AER data, and from silver: GHGRP (`_ghgrp_evidence`: 5 years of
   totals, latest methane and sources, 3 largest facilities) and federal funding (`_grant_evidence`: count,
   total, 8 largest agreements)), and from gold: acquisitions (`_transfer_evidence`: facilities bought/sold over
   36 months and 12 months, mergers first then the 6 largest moves; internal moves and moves between the
   operator's own codes left out)), then the LLM gets everything in **one request**
   (`answer_from_evidence` in `backend/report/llm.py`). There is no agent loop and no chat: with no operators
   to report on, the report stops with an error before any update or request.
3. The answer is JSON table + Markdown (SUMMARY, OPERATOR PROFILES, RELEVANCE TO OUR BUSINESS, DATA GAPS);
   `backend/report/mail.py` builds the HTML email (data-date line, summary, table, report, sources). The raw
   answer is saved to `data/logs/`; no email is sent if the answer has no operator table. Report length is set by
   `REPORT_WORDS` ("1,000–1,300") and `PROFILE_BULLETS` ("5–8") in `prompt.py` (raised from 600 words / 2–4
   bullets on 2026-09-30 for more detail; costs output tokens, not requests). Models sometimes use `##` for the
   sections (and `###` per operator): `split_summary` and `format_report_to_html` handle either level.

The web app (menu 2) is a **control panel, not a chat** (since 2026-09-28): `backend/app/server.py` exposes
`/status` (data age, free requests left, target list, next report's operators, `summary` built_at/rows), `/jobs`
(run "update", "report" or "update_report" = menu 3, 4, 1) and `/export/operator_summary` (the panel's
**Export CSV** button: the stored table as the last update built it, never rebuilt there, so it can't clash
with a running update; 404 until built); `backend/app/jobs.py` runs **one action at a time** in a background
thread (a second start returns 409, so the database never has two writers) and captures printed output as a
live log. **Shared run lock (2026-10-02):** `backend/core/run_lock.py` `RunLock(action, where)` = an OS lock on
`data/atlas.lock` (msvcrt / fcntl, freed when the process ends, even on a crash; holder info in `atlas.lock.json`),
held by every web job and by menu options 1, 3, 4, 8, 9 (`main.LOCKED`), so the terminal and the panel never run two
of them at once (the panel answers 409 with who holds it; the menu prints it). Keep a reference to the acquired lock
(a dropped object closes the file and frees it). Tests point `LOCK_PATH` at tmp (autouse fixture). The panel lets the user **pick up to 2 target-list operators** (default: the first 2 rows) and **edit
the recipients for that run** (prefilled from `.env`, which is never changed); the server validates both
before starting (`pick_operators` in `evidence.py`, email regex in `app/server.py`). Optional
`EMAIL_ALLOWED_DOMAINS` in `.env` (set to `chiralityresearch.com`) limits recipients; `check_recipients` in
`report/mail.py` enforces it in `send_email` (menu and web) and the server checks it before a job starts. The chat,
its agent loop (`ask_llm`) and its search tools were removed (2026-09-28). Menu 2 (`backend/app/launcher.py`) starts
the backend, waits until `/jobs/current` answers (60 s limit), then starts `npm start`; it refuses to start if
port 8000 is already in use (another copy would answer the readiness check). React's dev server prints
"Local" / "On Your Network" URLs on start — that is Create React App output, not a menu option.

- **Failures and error codes (2026-10-01, user asked):** `backend/core/alerts.py` (no heavy imports): `CODES` (E1xx download,
  E2xx file/quality, E3xx database/disk, E401 setting, E5xx LLM, E601 email, E70x no data/operators, E900 other),
  `classify(exception)`, `AtlasError(code, msg)` (a `RuntimeError`; raised by report/run.py and llm.py), a run-level
  failure log (`start_run`, `record`, `failures`). Every catch that keeps a source's previous data also calls
  `alerts.record` (update.py, runner.py, aer.py, petrinex_volumes.py per month); return values unchanged. Menu 1/3/4/5
  (`main.py`) and web jobs (`jobs._run`) start a run, record a stopping error, print `summary_lines()`; the terminal
  then asks `Email this error report to ALERT_EMAIL? [Y/n]` (`finish_run`; not when non-interactive); the panel's job
  card lists codes with an **Email error report** button (`POST /jobs/alert`). The email goes from SENDER_EMAIL to
  `ALERT_EMAIL` (the user's personal Gmail, the developer's; in `.env` and, since 2026-10-05 at the user's request,
  also in the committed `.env.example`, so every member's error reports reach the developer), plain text, error details only, so it
  is exempt from EMAIL_ALLOWED_DOMAINS (reports still aren't). No real email is sent in tests (FakeSMTP).

## Principles and constraints
- **Requests are the scarce resource.** OpenRouter free models allow 50 requests/day per account, shared
  across all free models, resetting 00:00 UTC. A report must stay at 1 request (max 3 on empty answers).
  Never add retries on rate-limit errors (`max_retries=0`; `_write_answer` stops on `RateLimitError`).
  Check remaining quota without spending any: `GET https://openrouter.ai/api/v1/key` →
  `free_model_daily_requests` (`backend/report/quota.py`). Don't rotate multiple accounts to dodge limits.
- **Python computes every number** (counts, totals, ratios, changes); the LLM reports them as given and only
  interprets. Business-context notes are "our notes", never cited as sources.
- **Keep the prompt lean.** Evidence is stated once in a preamble; rows carry short citation IDs:
  `BA-<BA code>` and `FAC-<facility code>` (stable across updates), and `FACILITY-COUNT-n`, `VOLUMES-n`,
  `EMISSIONS-n`, `WELLS-n`, `INCIDENTS-n`, `INACTIVE-n`, `GHGRP-n`, `GRANTS-n`, `TRANSFERS-n` (n = operator's place in the report). A
  5-operator report prompt is ~15k tokens (evidence ~11.4k with GHGRP and funding, measured 2026-09-30; was ~9.7k; acquisitions add ~1k more, ~+14%). **Since 2026-09-30 reports cover 2 operators** (`REPORT_OPERATORS` in `run.py`, the
  user's choice) and the freed tokens go to reasoning: `TOKEN_BUDGET = 30_000` in `llm.py` (prompt + reasoning + answer,
  = the estimated 5-operator total: ~17.5k prompt + ~7k answer + ~6k default reasoning); each request sends
  `max_tokens` = budget − ceil(prompt chars / `CHARS_PER_TOKEN`) (2.5 until 2026-10-02, now **2.75**: a real report
  measured 2.81, 42,674 chars = 15,203 tokens; reasoning for that size 5.9k → 7.5k) and `reasoning.max_tokens` = that − `ANSWER_TOKENS` (7,000), in
  the body (LangChain would rename `max_tokens`). 2 operators: 26.1k chars → cap 19.5k, reasoning ~12.5k (about 2×
  the old default; at 5 operators the formula gives 5.5k). The free Nvidia endpoint lists `reasoning`,
  `reasoning_effort` and `max_tokens` as supported; whether it honours the reasoning budget is **not verified yet**
  (needs 1 real report: the printed `LLM usage:` line shows prompt/reasoning/answer tokens). Timeout 420 s (was 180).
  The report is still 1,000–1,300 words, so with 2 operators each profile gets more room. **Budget:** keep a report
  prompt under ~20–25k tokens (~3–4k per operator); the model accepts ~262k, but mid-size free models get less
  reliable with long prompts (missed facts, empty answers, time-outs). Cap document passages per operator; if
  the prompt grows too big, trim sample rows or use fewer operators per request. This budget is a judgement:
  measure it with a few test reports (all operators/sections present, citations valid, numbers match).
- **Don't over-engineer.** The user prefers simple, incremental changes; propose before large refactors.
- **Updates are manual** (menu 3), not scheduled. Reports print the data's age and warn when stale.
- **Menu 3 runs its steps one after another on purpose** — no parallel runs, so there are never concurrent
  writers to the database. To make updates faster, skip unchanged files or refresh sources on their own
  schedule instead.
- **Verify before building on top**: confirm a change works (tests, and a real report when quota allows)
  before stacking the next phase on it. For changes to where evidence comes from, save a baseline of the
  evidence first and prove the output is identical afterwards.
- **Ask before changes that could fundamentally break the app** (removing a pipeline, changing a data source,
  anything the user said to keep).
- The vector DB stays FAISS files; it does not go into SQLite.

## Data and safety
- Git-ignored, never commit: `.env` (OpenRouter key, Gmail app password), `data/` (FAISS, `metafor.db`,
  logs), and `business_context/*` except README and `_example_*` (company profile and target list are
  confidential — don't copy target-list names into committed files). The business_context README already
  pushed to GitHub names a few example target-list companies (repo is private; low risk; reword only if asked).
- **Company database connector (2026-09-30, set up, not connected):** `backend/db/connection.py` picks the database
  from `.env`: `DB_TYPE` = `sqlite` (default, `data/metafor.db`) | `sqlserver` (company server / SSMS) | `azure_sql`,
  with `DB_SERVER`, `DB_NAME`, `DB_AUTH` (named after SSMS's list: `sql`, `windows`, `entra_mfa`, `entra_integrated`,
  `entra_managed_identity`, `entra_service_principal`), `DB_USER`, `DB_PASSWORD`, optional `DB_PORT`/`DB_DRIVER`/
  `DB_TIMEOUT`/`DB_TRUST_SERVER_CERTIFICATE`; `DATABASE_URL` still overrides all. SQL Server = `mssql+pyodbc` via
  `odbc_connect` (always `Encrypt=yes`, certificate checked by default; values with `;{}` brace-escaped;
  `fast_executemany`, `pool_pre_ping`). `problems()` names the .env setting to fix; `describe()` never shows a
  password. Menu 7 = `db_tables.list_tables` (2026-10-02, user asked): every table by layer with rows, last update
  (from `loads`) and purpose (`TABLES`; a test checks every db.py table has an entry); opens the DB with `make_engine`,
  not `get_engine`, so it creates nothing; flags tables not in db.py and db.py tables not created. Table review that
  day: all 22 tables are read by something; overlaps (not useless): `well_licences` (AER) vs `well_infrastructure`
  (Petrinex, has licence numbers), `petrinex_facilities` vs current `facility_operator_history` periods; the file
  (353 MB) is ~208 MB data + indexes, no free pages (VACUUM gains nothing). Menu 6 = `check_connection` (driver, sign-in, collation (UTF-8 recommended), CREATE TABLE/ALTER
  permission, tables present; changes nothing). `db.get_engine(url=None)` → `make_engine` + `create_all`. pyodbc is
  optional (`requirements-sqlserver.txt`, 5.3.0); this PC has ODBC Driver 17/18 but no pyodbc and no SQL Server
  (verified with pyodbc unpacked in the scratchpad: the driver accepts the strings; fails only on the missing host).
  Checked for SQL Server: schema compiles (a test keeps it so: text in keys needs a length, key sizes ≤ 900/1,700
  bytes, no reserved words), and today's data fits (no over-length text, no >32-bit integers, no case-insensitive
  key clashes, every insert turns NaN into NULL, all IN lists are one report's codes). Never run on a real server.
  Switching loses `operator_numbers` unless copied. Keep SQL portable (SQLAlchemy Core, delete-then-insert in one
  transaction instead of engine-specific upserts).
- Petrinex volumetric storage rules: a month's rows and its `loads` record are replaced together in one
  transaction; months not published return 404 and are skipped; the last 12 stored months are refreshed.
- Petrinex reference tables: `save_reference_tables` replaces both tables and their `loads` record
  (`petrinex_reference`) in one transaction; facility rows repeated across a page break collapse by code
  (first position, last copy); a `position` column keeps the Petrinex list order. A facility's `operator_ba`
  must be a real BA code from the BA list (`_operator_code` in `pipeline/step1_sources/petrinex_reference.py`): the trailing code, else the first
  standalone code after the status date, else a code glued to its own BA name ("PARTNERSHIPA5D1"). Fixed
  2026-09-30: 66 facilities had a misread code (the name's last 4 letters, or a location such as "22W4") or
  none; 3 cut-off rows ("ABGS0122588 16-22-13-17W4 GGS FOR") correctly have none. Proven with a baseline:
  report evidence identical for all 38 target operators; `operator_summary` changed only in facility columns
  (+53 facilities across 29 operators, mostly CNRL `0HE9` +14).
- **BCER** (BC Energy Regulator open data, `bcer.ca`): the terms say the material "may not be reproduced or redistributed
  without the prior written permission of the Province of British Columbia"; no internal-use exception is stated. **The
  user decided (2026-10-19) to use it as an internal tool**; Atlas credits "BC Energy Regulator" in the footer's data line
  and in report citations. Sharing reports or the dataset with BC data outside Chirality needs the Province's permission first
  (BCER's Copyright Permission Request Form).
- **AER** (`static.aer.ca`, `www2.aer.ca`) returns 403 to the default `python-requests` User-Agent; send a
  descriptive one (e.g. `MetaforAgent/1.0 (Chirality Research; …)`). The tool is for **internal research
  only** (decided 2026-09-27), which AER's terms allow with attribution (reports cite AER). Sharing reports
  or the dataset outside Chirality would be redistribution: check with AER (media@aer.ca) first.
- AER snapshots: each table is replaced whole in one transaction with its `loads` record, only when the file
  changed (static.aer.ca answers 304 "not modified"; the Tableau well-licence export has no Last-Modified, so
  it is re-downloaded every run, ~100 s, and compared by fingerprint). Releases without a licensee code
  (~7k old ones) are skipped; releases stay under the licensee at the time (no M&A roll-up).
- Never send email or call the LLM in tests; the test suite fingerprints `data/` and `business_context/` to
  prove it changed nothing.
- **Hosting**: not on Vercel (no long-running jobs, persistent disk or room for the ML libraries). It would
  need an always-on server with a persistent disk (Azure fits the company's Microsoft setup), **company
  sign-in first** (the app has no login), a configurable API URL instead of `http://localhost:8000`, updated
  CORS, and no `--reload`. Not planned yet.

## Current settings
- Model: **`LLM_MODEL=minimax/minimax-m3.1-flash:free` in `.env` since 2026-10-21 (user asked)**; its OpenRouter endpoint
  (Minimax) was up 100% and lists `reasoning`, `max_tokens`, `temperature`; not verified with a real report yet. Before:
  `nvidia/nemotron-3-super-120b-a12b:free` (its Nvidia endpoint was down 2026-10-20/21: 404 "Function ... Not found",
  E502). Code default is still `nvidia/nemotron-3.5-lightning:free`. Earlier verified reports (the Nemotron model):
  - 2026-09-27: 1 request, 20.1k tokens (~11k prompt; the rest is answer plus ~6k hidden reasoning); all 5
    operators, fields and sections present; all citations valid; ~676 words vs. the 600 limit.
  - 2026-09-28, after the move to SQLite evidence: 1 request, 64 s, 5 operators, all sections, 30 citations
    all valid (new `BA-`/`FAC-` IDs), not emailed.
  - 2026-09-28, with emissions indicators: 1 request each, 80–98 s, 5 operators, all sections, all citations
    valid, `emissions_indicators` filled. The first run wrote flared gas in 10³m³ as "m³" (1,000× too
    small), so the prompt now says to keep units exactly; the second run got every unit right.
  - 2026-09-30, with GHGRP, federal funding and the longer report: 1 request, 4.5 min (incl. loading the
    embedding model), 5 operators, all 4 sections, 45 distinct citations all valid (GHGRP-1..5, GRANTS-1..5),
    `reported_ghg_emissions` and `funded_initiatives` filled for 5 of 5, every GHGRP/funding number found in the
    evidence; ~1,645 words vs. the 1,000–1,300 asked, ~9 bullets per operator vs. 5–8. It used `##` sections,
    which the email writer now handles (and the prompt now asks for `###` explicitly). Not emailed.
  - 2026-10-02, 2 operators with company groups, wells, in-situ decks and Saskatchewan volumes: 1 request; usage
    prompt 15.2k + reasoning 3.3k + answer 4.3k = 22.8k tokens (the budget allowed ~5.9k reasoning: it used less;
    the chars/2.5 estimate gave ~17k for the prompt, so it is conservative). All 4 sections, 1,290 words, 29 citations
    all valid (2 INSITU), every table number in the evidence. **Stopped with E503**: one table value unquoted
    (`"sources":[BA-A5T7],...`) broke the JSON. Fixed in `report/output.py`: `split_answer` retries once with
    unquoted values quoted (`_UNQUOTED_VALUE`, table part only; valid values never touched) and turns 【ID】
    citations (36 in that answer) into [ID]. The saved answer now parses. Not emailed.
- `EMAIL_ALLOWED_DOMAINS=chiralityresearch.com` in `.env`.
- **Shared sender (2026-10-05, user's decision):** `.env.example` (committed) holds the real `SENDER_EMAIL` and
  `GMAIL_APP_PASSWORD` of the team's report account, so every member's copied `.env` can email. The user accepted that
  everyone with repo access can read it (and it stays in git history); keep the repo private; if it leaks, revoke the
  app password and replace it. The OpenRouter key stays only in `.env`.
- The user is in Calgary (Mountain Time): the OpenRouter reset is 6 PM MDT / 5 PM MST.

## Current state (2026-09-29)
- Committed through `c53029a` (backend reorganisation, company IDs steps 1–3, numeric IDs). `.gitignore` ignores
  all of `data/`. **Uncommitted (2026-09-30)**: Petrinex Facility Operator History (silver source, gold
  `facility_transfers`, 5 summary columns, `TRANSFERS-n` evidence, Source info card), the Sinopec Daylight review
  correction, the Petrinex research notes and the operator-vs-company note (README, CLAUDE.md, SummaryCard).
  Proven with a baseline (committed code vs. current, same DB): evidence identical for all 38 target operators once
  the new sections are removed; summary identical outside the 5 new columns. No real report run yet.
- **Target list BA codes (2026-09-30):** `business_context/target_operators.csv` had none; 37 of 38 rows now have
  the one code the report already matched (32 exact name matches after clean-up, 5 operating entities with a
  different legal name; one of those codes stopped reporting in 2023-10). One row is left blank because it has
  two codes and the column holds one (blank = name search, which keeps both). The file was edited in place
  (fields quoted as before; a backup was kept outside `business_context/`, whose files all go to the LLM).
  With a code, `_ba_evidence` now looks up exactly that code (a text search found it inside other rows' phone
  numbers) and the BA section lists only the operator's own row instead of every row naming it (68 old,
  related or unrelated rows dropped). Volumes, AER, GHGRP and grants evidence unchanged (already code-based);
  facilities were still matched by name (fixed by step 4). Multi-code operators are handled by their confirmed
  company group (step 4, 2026-09-30).
- **Review follow-ups, steps 3–5 DONE 2026-09-30** (evidence baseline: every pre-existing evidence line kept except
  the ones reworded on purpose; tests 94 pass):
  - Step 3, evidence (0 requests): "Last 12 months" rows (calendar window, `_window`; missing months noted) with
    boe/d, steam-oil ratio (steam ÷ all oil of the codes, labelled), water/gas ratio and change vs. the 12 months
    before; flaring share for the last 12 months; calendar years marked "partial"; ACTIVE facilities by type;
    releases: current year's pace and releases per 1,000 well licences (5 years); inactive wells with no compliance
    status counted (Cenovus 1,241); GHGRP methane share and an indicative kg CO2e/boe (GHGRP facilities ÷ all
    production of the codes); grants labelled company-wide (the fetched grant records have no location: an
    Alberta filter isn't possible; Minnedosa is Manitoba); preamble: ALBERTA ONLY scope, how to read the ratios, AER
    labels quoted as given (not expanded: meanings unverified). Transfers: an amalgamated seller is a "merger" only
    into the buyer that got >= 50% of what it moved within 6 months (617 small or scattered moves became asset
    transfers, e.g. Veren -> Ayik, Crew leftovers; known deals unchanged).
  - Step 4, prompt: slim table (key numbers, ~20 words, no interpretation), profiles interpret and don't repeat it,
    comparisons as ratios on normalized figures, scope stated, group codes named, ranking on NEED and WINNABILITY,
    every engagement point cites its number and says why it favours this operator, notes never the main support,
    grants not presented as Alberta upstream unless the title says so.
  - Step 5, Petrinex Well Infrastructure (`pipeline/step1_sources/petrinex_well_infrastructure.py`, silver
    `well_infrastructure`: 666,037 well events, 19 columns, first facility link kept; 67 MB zip, loads in ~67 s;
    DB 213 -> 333 MB). Evidence `_well_evidence` (WELLINFRA-n, by licensee): producing (FLOW/PUMP/GASLFT) by fluid,
    **active thermal wells = no mode + type SAGD/CYCL** (producers and steam injectors, not told apart: SAGD wells
    have no fluid), active injection/disposal/source/storage, suspended, abandoned; producing areas = top Petrinex
    fields by producing + thermal wells (by count, not volume; e.g. Cenovus: Fisher, Hardy, **Leismer** = Christina
    Lake, so the review's "Leismer isn't Cenovus" was wrong); oil sands areas; producing zones from pool names (suffix
    of 1–3 letters stripped; "***" = masked); commingled share; wellbores spudded per year (well ID minus its last
    character = the wellbore) and horizontal share. Summary columns `wells_producing`, `wells_thermal_active`,
    `wells_injection_active`, `wells_suspended`, `wells_abandoned`, `wells_spudded_12m`, `wells_horizontal_spudded_12m`
    (summed for groups).
  - Cost: the 2-operator request grew to ~37k chars (system prompt ~13k), so the reasoning budget is now ~8.2k
    tokens (was 11.7k; the old default was ~6k); TOKEN_BUDGET unchanged. Trimming the 12 sample facility rows or the
    calendar-year tables would give some back.
- **Step 4 DONE 2026-09-30: the report goes through company groups** (prompted by a review of a Cenovus/Whitecap
  report, which found Cenovus GHG at 2.26 Mt instead of ~12.2 Mt and Whitecap missing half its Alberta volumes).
  `_company_group` in `evidence.py` expands a target's codes to every code of its confirmed group (a subsidiary
  target brings its whole group) and adds a "Company group (our confirmed company links, not a source)" line; every
  section then uses those codes: BA rows by exact code (text search only when no code is known), **facilities by
  the Facility ID list's `operator_ba`** (was: every row naming the operator; fixes the old name-matching issue),
  volumes, AER, GHGRP and grants (**`_published_names` now includes confirmed aliases** from `company_identifiers`,
  e.g. "Cenovus FCCL Ltd." = Christina Lake + Foster Creek 7.45 Mt), and transfers (moves between the group's own
  codes dropped **except mergers**, e.g. Veren into Whitecap Partnership 651 facilities 2025-05; a merger inside the
  group counts as acquired only). Preamble says totals cover the whole group, pro forma. Proven with a baseline:
  27 operators without a group changed only in facilities; ConocoPhillips also GHGRP (its alias); the no-code target
  its BA rows; 11 grouped operators changed as expected; facility counts and latest GHGRP equal `company_summary` for
  36 of 38 targets (the other 2: the no-code target spans 2 separate groups; Suncor's group includes Petro-Canada
  Inc. `0Y8H`, which has no facilities or volumes). Found and fixed: grant rows with a missing title (NaN) crashed
  the formatting. 2-operator prompt 26.1k → 28.2k chars (reasoning budget 12.5k → 11.7k).
  Known leftovers: the transfers "merger" rule (seller amalgamated within 6 months) also labels a soon-to-merge
  seller's small sales to third parties as mergers (e.g. Veren 5 facilities to Ayik 2025-02); another code named
  WHITECAP ENERGY CANADA ULC (`A6GB`) isn't in the group yet (**fixed 2026-10-07**, user approved: confirmed review row
  `A6GB` subsidiary of `A5BE` since 2024-01-01, from Petrinex's Business Associate record "AMALGAMATED 2024-01-01 into
  A5BE"; it has no volumes, facilities or wells, but 58 AER releases 2011-12 to 2023-04. Subsidiary, not successor: as
  a successor its 2013–2024 moves to A6HJ/A5BE became "merger" (transfers.py labels every same-group move by a
  successor a merger). Whitecap evidence: releases since 2010 433 → 491, 5-year 179 → 184; acquisitions since 2023-10
  2,130 → 2,115 facilities (the 2024-04 13-facility move is internal now); summaries changed only in deals_bought_36m
  and last_deal_month; tests 126 pass. Not changed: the SK twin `34440` (automatic SK amalgamation, successor), whose
  2024-05 move of 2 facilities still shows as a merger; and `company_summary` release columns, which sum only codes with
  volumes, so they don't include A6GB's releases while the report evidence does).
  **Suncor group (2026-10-07, user confirmed Suncor operates both):** confirmed review rows `A8NL` SUNCOR ENERGY
  (SYNCRUDE) OPERATING INC. (subsidiary of `0054` since 2021-09-30) and `0XP9` FORT HILLS ENERGY CORPORATION
  (subsidiary, no date); Suncor 2024 annual report (SEC 40-F ex. 99.1): operator of Syncrude "since September 30, 2021",
  "58.74% interest", "sole owner of Fort Hills". Suncor evidence: 2 → 4 codes, GHGRP 2024 14.2 → 30.5 Mt, well licences
  15,779 → 17,116, inactive wells 983 → 1,170, releases 867 → 868; production unchanged (neither code reports volumes);
  summaries and transfers unchanged; tests 126 pass. **Syncrude counted under Suncor (same day, user asked):** confirmed
  row `0362` SYNCRUDE CANADA LTD. subsidiary of `0054` since 2021-09-30 (note: operated by Suncor, not legally a
  subsidiary; counted at 100%, earlier years included). It reported Syncrude to GHGRP until 2022 (A8NL from 2023) and is
  still the licensee (3 facilities, 3,669 wells, 3,865 licences, 64 releases, 77 inactive wells). Suncor GHGRP 2020–24
  now 27.8, 28.5, 29.2, 29.8, 30.5 Mt (no false 2023 jump); licences 17,116 → 20,981, releases 868 → 932, inactive
  1,170 → 1,247; transfers and summaries unchanged; tests 126 pass. **Both follow-ups DONE (same day, user approved):**
  (1) `_ghgrp_evidence` drops the indicative intensity when the latest year's facilities include GHGRP industry
  `MINED_OIL_SANDS_NAICS` = 211142 "Mined oil sands extraction" (mines and upgraders, e.g. Mildred Lake/Aurora, Suncor
  Oil Sands Base, Horizon, Kearl, Scotford Upgrader; in-situ is 211141) and says why instead. 4 targets changed, only
  that line: CNRL (was 62 kg/boe), Suncor (312), Imperial (153), Shell Canada (34,740: Scotford Upgrader over 344 boe/d).
  (2) `compute_company_summary` adds `_member_rows`: group members with no volumes get the same per-code columns
  (`_add_parts`, the PARTS loop moved out of `compute_summary`) and are summed into their group, so company totals match
  the report evidence (which always covered every group code). `operator_summary` unchanged (904 codes); 33 groups
  changed: 31 only `members`/`member_ba_codes`, Suncor (GHGRP 14.18 → 30.49 Mt, licences 15,779 → 20,981, releases
  867 → 932, inactive 983 → 1,247), Whitecap (releases 433 → 491), Saturn (+2 divested), Blue Sky (+16 abandoned
  wells). `member_ba_codes` feeds `monthly.target_groups`, so the monthly series' events now include those members too.
  Tests 127 pass (new: test_group_members_without_volumes_count_in_the_company_summary; the GHGRP evidence test checks
  the mines rule). **Previously open (now resolved):** the evidence's "indicative intensity" (GHGRP ÷ Petrinex production) went 145 → 312 kg CO2e/boe, meaningless when the
  GHGRP facilities include mines; `company_summary` sums only codes with volumes, so it still shows 14.18 Mt.
  **Target list 41 → 39 (2026-10-07, user chose):** NuVista (`A0A7`, merged into Ovintiv 2026-02) and Bonavista
  (`A5RX`, stopped 2023-12, in Tourmaline's group) rows removed from `business_context/target_operators.csv` (the two
  lines only; backup in the session scratchpad, not in business_context/); their acquirers stay. `target_monthly`
  rebuilt (5,320 rows, 39 targets). **Shell Canada linked (same day):** confirmed row `A2F0` SHELL CANADA ENERGY
  subsidiary of `0T03` SHELL CANADA LIMITED since 2007-01-01; Shell Canada Limited 2006 Annual Information Form (SEC
  40-F ex. 99.1): assets transferred "to Shell Canada Energy, an Alberta partnership" effective 2007-01-01, "Shell Canada
  Limited is the principal holder of the partnership units and is the managing partner"; both share GHGRP BNs
  104829000/104829254. Evidence numbers unchanged (the no-code Shell target already matched both codes by name; only a
  group line added); company groups 781 → 780; moves between the two codes now internal (deals 2,702 → 2,701).
  **Ovintiv/NuVista checked 2026-10-07: correct.** Review row line 6 (confirmed 2026-09-30) plus Petrinex records
  (A0A7 "CONTINUED OUT/AMALGAMATED" 2026-02-05 into 0026; SK 09924 into 00026 2026-02-19); Ovintiv's 8-K exhibit 99.1
  "Ovintiv Announces Closing of NuVista Energy Acquisition" (2026-02-03, $2.7 billion). Both targets showing the same
  numbers is expected.
- `data/metafor.db` (~333 MB since Well Infrastructure, 2026-09-30; counts below are older): `volumes` 696,514 rows (56 months, 2022-01 → 2026-08), `well_licences`
  540,892, `incidents` 79,035, `inactive_wells` 77,391, `petrinex_ba` 19,370, `petrinex_facilities`
  125,721, `operator_summary` 612, plus `loads`. FAISS (`data/vector_db/`, ~93 MB) holds 42,906 Petrinex chunks.
  Pipeline (2026-09-30): `ghgrp_emissions` 7,773 Alberta facility-years (2004–2024), `ghgrp_sources` 8,116
  (2022–2024), `federal_grants` 169 agreements (134 relevant, $1.27B; 99 recipients, all linked), `company_links`
  (GHGRP 374 of 736 names linked, grants 99 of 99), `bronze_files`, `quality_checks`; `data/bronze/` ~21 MB.
  In gold: 96 operators have GHGRP facilities (63.8 Mt CO2e in 2024), 47 have relevant grants ($753M).
  Note: Petrinex volume reporters include non-E&P companies (e.g. Dow, NOVA Chemicals, Air Products), which
  hold the largest Strategic Innovation Fund agreements.
- `data/ba_operator_codes.md`: BA code → operator list with status definitions (generated once from the
  DB by a scratch script, not rebuilt by menu 3; `operator_summary` now holds the same information).
- Menu 3 measured **4 min 56 s** on 2026-09-28 with nothing to re-embed (Petrinex PDFs + embedding ~2 min,
  volumetric ~1 min, AER ~2 min); a first run from scratch is **~40–45 min** (measured 2026-10-01 on a fresh clone:
  embedding the 42,917 Petrinex chunks on CPU ~28 min, the rest ~12 min; clean `pip install` ~13 min, `npm install`
  38 s). The fresh build matched this install on every production/facility/GHGRP figure and all 612 `operator_id`s;
  tests on it: 95 pass with the real target list, 7 fail with only the example list (they assume 30+ targets).
  Root `README.md` (2026-10-01) = setup-from-scratch / handover guide.
- Tests are in `tests/` (`python -m pytest tests` from `atlas-agent-v1/`; pytest in `requirements-dev.txt`), **split
  by area on 2026-10-02** (was one 2,486-line `test_project.py`; moved unchanged, same 118 tests collected):
  `test_report.py`, `test_sources.py`, `test_pipeline.py`, `test_companies.py`, `test_gold.py`, `test_app.py`, and since
  2026-10-20 `test_bc.py` (British Columbia) (each
  with a docstring saying what it covers; the README has the table), fixtures in `conftest.py` (also adds `tests/` to
  sys.path), shared made-up data in `helpers.py` (`from helpers import ...`). New tests go in the file for their area.
  125 pass, 2 skip unless `PETRINEX_SAMPLE_ZIP` points at a Petrinex monthly zip. Pipeline tests use a temp DB and
  bronze folder (`temp_pipeline` fixture) with made-up companies and tiny files with the real bilingual headers. A new table in `db.py` must be
  created in the real DB (e.g. by building it) before running the tests: `get_engine()` creates missing tables,
  which changes `data/metafor.db` and fails the fingerprint check. They never email, call the
  LLM or change `data/`/`business_context/` (they fingerprint both), so don't run them during an update.
- **AER in-situ presentations + vector DB in use (2026-10-02, user asked):** the vector DB now holds **narrative text
  only**. `PetrinexSource.embed = False` (`documents/base.py` flag; `update_source` saves its tables, skips embedding and
  removes old vectors via `vector_store.remove_db`): the 42,917 Petrinex chunks (96 MB, ~28 min first build) are gone.
  New document source `pipeline/step1_sources/aer_insitu.py` (`AerInsituSource`, registered in `documents/registry.py`;
  `EMBEDDED` = embed sources): lists the PDFs on AER's in-situ presentations page (131, 2021–2025), downloads only new
  ones (~1.4 GB first time), caches page text in `data/documents/aer_insitu/*.json` (PDFs not kept; copyright footers
  stripped; pages < 80 chars dropped), links each deck to a BA code via the approval number in its file name and AER's
  Active In-Situ Scheme Approval Well List XLSX (`Current Approval Holder ID`; approval numbers carry an amendment
  letter, e.g. 11889C): 116 linked that way, 15 via `FILE_NAME_HOLDERS` (newer schemes / a typo). Table
  `insitu_presentations` (`file_name` key: `file` is reserved in SQL Server). 5,113 chunks (1,200 chars, one slide each
  mostly), 12.5 MB, ~9 min to embed first time; chunk metadata (approval, year, scheme, holder_ba) kept by
  `update_source`. `documents/retrieval.search(key, queries, where, per_query)` = cosine over the filtered chunks
  (vectors from the FAISS index, normalized; `_encode` patchable in tests). Report: `_insitu_evidence` (after wells):
  latest deck *with text* per scheme of the group's codes (Strathcona Orion 2025 is a scanned deck), 5 topic queries
  (technology, development plans, water, emissions, compliance), best passage each with cosine ≥ 0.4 and ≥ 40 words
  (calibrated 2026-10-02: on-topic 0.41–0.59, off-topic 0.28–0.35; title-only chart slides 6–25 words), 700 chars,
  cited `INSITU-<approval>-<year>-p<page>` (URL `pdf#page=n`). 11 of 38 targets get it (34 passages); emissions rarely
  passes (decks say little about GHG). Prompt: attribute passages as the operator's statements, computed figures win.
  Evidence baseline: only the new sections plus data/date drift changed. Cost: 2-operator request ~41.6k chars,
  reasoning budget ~6.3k (was 8.2k). Not verified with a real report yet. Known: some water hits are map labels.
- **Saskatchewan volumes (2026-10-02, user asked):** Petrinex serves SK on the same API
  (`.../Files/SK/Vol/<month>/CSV`, same columns; also SK Well/Facility Infrastructure, Operator History and a Business
  Associate file with 1,018 `AmalgamatedIntoBAID` links: downloaded once for research, **not loaded yet**). Terms:
  petrinex.ca has one terms page (Government of Alberta Crown copyright, non-commercial use OK) covering the SPD pages
  too; no separate Saskatchewan terms found. `volumes.province` (`AB`/`SK`, added to the existing table by
  `db._add_missing_columns` / `ADDED_COLUMNS`: ALTER TABLE with default 'AB', SQL Server syntax without COLUMN);
  `petrinex_volumes` takes `province` (`URL` has `{province}`, `source_key()` = `petrinex_volumetric` /
  `petrinex_volumetric_sk`, `save_month` replaces month × province); `update_all_sources` runs AB then SK (keys
  `volumetric`, `volumetric_sk`). SK: 56 months in 119 s, 189,205 rows, 292 codes (5-digit; never overlap AB codes),
  2025 oil 25.2M m³ (~433k bbl/d, matches SK's output). `company_ids.same_company_links`: an SK code whose
  `match_key(name)` equals exactly one AB code's becomes its child with relation **`same company`** (confirmed review
  rows win; blank names never link): 95 of 292 linked (most SK production; the rest are SK-only operators, their own
  groups). Summary: `operator_summary.province`; `company_summary.provinces` (produced in the period) and
  `boe_per_day_ab` / `boe_per_day_sk`. 904 codes, 791 groups. Report: `_volume_evidence` adds "By province, last 12
  months" when a group spans both (18 of 41 targets; e.g. Whitecap 245k AB + 94.5k SK boe/d, now 44% liquids);
  `_company_group` says "(its Saskatchewan code, for A5BE)"; preamble and prompt SCOPE: volumes AB+SK, everything
  else Alberta only. Data line adds "Saskatchewan volumes". Data sources page: `regions` per source + a Province
  filter. Cost: 2-operator request ~42.7k chars, reasoning ~5.9k. Not verified with a real report yet.
- **Saskatchewan wells, operator history and GHGRP (2026-10-02, user asked):** `petrinex_files.infra_url(name,
  province)`, `PROVINCES`, `code_province(ba)` (5 digits = SK). `WellInfrastructureSource` and
  `FacilityOperatorHistorySource` (both `rules_version = 2`) download `<file>-AB.zip` and `-SK.zip` (`FILES`) into the
  same silver table with a `province` column (SK: +158,113 well events, +83,614 operator periods; facility moves
  18,160 → 19,950). GHGRP keeps Saskatchewan too (`PROVINCES` map, `ghgrp_emissions.province`, rules 2). SK well codes
  differ: producing = `ACTIVE` + type PROD or PROD/INJ, injection = `ACTIVE` + INJ/DISP/SOURCE/STOR
  (`operator_summary.producing_wells` / `injection_wells`, used by evidence too; Alberta never uses ACTIVE, so its
  counts are unchanged); SK has no field names (evidence gives "Saskatchewan producing wells ... top pools" and a
  Saskatchewan drilling split); transfers mark SK moves "(Saskatchewan)" plus an "Of these in Saskatchewan" total;
  GHGRP adds "Of <year>'s total, Saskatchewan facilities". Alberta-only operators read exactly as before. Monthly
  series: SK rows now have wells spudded and facility moves (releases stay blank). SK spuds ~1,200 wellbores/yr vs
  AB ~5,500 (with BC, close to CAOEC's ~6,229 Western Canada wells for 2024): plausible, read as a trend. SK mergers
  show as asset transfers unless confirmed (the SK Business Associate file's 1,018 `AmalgamatedIntoBAID` links aren't
  used yet: user to decide auto vs. review). **Name-index bug fixed** (`companies.ba_code_index`): Alberta volume
  names, then Saskatchewan's, then the BA list; before, a name both an AB and an SK code reported in the latest month
  was dropped, and the next GHGRP/grants rebuild would have unlinked 10 links (incl. CNRL's and Bonavista's GHGRP).
  Now all 489 name links keep their code except Foothills Pipe Lines and Inter Pipeline (midstream; their AB codes
  report no volumes), which move to the SK code that reports. Evidence baseline (all 41 targets): 21 changed only in
  the SCOPE text; the other 20 hold SK codes or SK GHGRP facilities (e.g. Cenovus GHGRP 9.7 → 13.8 Mt with the
  Lloydminster Upgrader, IPC +410 kt Onion Lake Thermal); small Alberta well changes are 2 days of new Petrinex data.
  New companies warning: 2 more shared Business Numbers (119430000, 878704295) from SK GHGRP names: not reviewed.
- **SK amalgamations applied automatically + facility-level volumes (2026-10-05, user asked):**
  - New pipeline source `petrinex_business_associates` (`BusinessAssociatesSource`, silver `business_associates`: both
    provinces' Business Associate CSVs, `infra_url("Business Associate", p)`; 45,338 companies; AB 3,209 and SK 1,018
    `AmalgamatedIntoBAID` links). `company_ids.AMALGAMATION_PROVINCES = ("SK",)`: `apply_amalgamations` makes each SK
    amalgamated code that matters (a company row, or ever a facility operator in SK) a `successor` of the code it merged
    into, `since` = BACorporateStatusEffectiveDate (matches the real dates, e.g. Veren → Whitecap 2025-05-12; the
    "established" date is months later), adding missing parents and following chains; order: confirmed review rows,
    then amalgamations, then same-company names; loops skipped with a warn. Result: 134 applied, groups 791 → 781, SK
    moves labelled merger 262 (16,472 facilities). Alberta's simulated (not applied, user to decide): 0 of 41 targets'
    groups change, 48 reporters regroup, +1,500 shell companies; 3 review rows name a different parent in the same
    group. Evidence: the group line now lists merged predecessors with no volumes since 2022 by code only ("and N
    companies merged in earlier...") and says links come from confirmed links + Petrinex records (kept the 2-operator
    evidence under the 10k-token test). Evidence baseline: changes = group lines and the volumes/facilities of groups
    that gained SK predecessors; per-code AER/well 12-month columns moved only with the build date.
  - Facility-level volumes: `petrinex_volumes` reads each month once (`_read`), saves `volumes` (unchanged) plus
    `facility_volumes` (month × facility × operator × activity × product, PROD/INJ/FLARE/VENT/FUEL, zeros dropped;
    4,863,668 rows, 56 months) and `volume_facilities` (37,043; details from the latest month, IN lists chunked at
    500 for SQL Server) in one transaction; `load_facility_manifest`; stored months without facility totals are
    re-downloaded once (a one-time backfill of 112 files, 2026-10-05). Stored WITHOUT ROWID with no extra index
    (`sqlite_with_rowid=False`; first layout made the DB 1.03 GB, now ~649 MB; migrated in place, rows and totals
    checked equal); the exports scan it (~6 s for one target, ~36 s for all 41). Facility totals equal operator totals exactly
    (checked per activity × product). DB now ~649 MB. `monthly.compute_breakdowns` → by facility type
    (subtype) and by area (AB field / SK pool of linked wells, else township-range); exports: a folder per target
    (`monthly.csv`, `by_facility_type.csv`, `by_area.csv`) + `all_targets_*.csv`; web returns a zip (one target: its
    three files). Not in the report (prompt budget) or `target_monthly` yet. Fixed on the way: `REFRESH_MONTHS = 0`
    refreshed every month (`[-0:]`); the tests' data fingerprint skips `atlas.lock*` (locked while an action runs).
- **British Columbia (BCER) (2026-10-20, user asked; branch `worktree-bc-integration`, built and verified on a copy of the
  DB, never on the real `metafor.db`):**
  - Source `pipeline/step1_sources/bcer.py` (`BCERSource`, key `bcer`, `rules_version = 5`): `prod_csv.zip` ~124 MB, `drill_csv.zip`
    ~46 MB, `facindex.csv` ~4 MB (173 MB, 53 s to download measured; all three answer Last-Modified, so `fetch` sends
    If-Modified-Since and gets 304 when unchanged (1.4 s measured), with the fingerprint as a backstop). Feeds
    `volumes` (province `BC`), `bc_well_production` (per-well monthly rows, new table), `well_infrastructure`,
    `facility_operator_history` and `business_associates`.
  - **Scoped silver replace:** `PipelineSource.provinces` (BCER = `("BC",)`; Petrinex Well Infrastructure, Operator History
    and Business Associates = `("AB","SK")`) makes `silver.replace` delete and insert only those provinces' rows in a
    shared table, in one transaction; GHGRP keeps `provinces = None` (sole writer of its tables).
  - **IDs:** BC operator codes `BC` + 5 digits (never clash with AB 4-char / SK 5-digit), facility IDs `BC` + 8 digits,
    well IDs `BCWI` + well authorization + event + `0` (`well_id[:-1]` = wellbore, as AB/SK). One `well_infrastructure` row per
    well × drilling event; the well's current status sits on its latest event only. BC `facility_type` stays None
    (`facility_subtype_desc` = facindex text; no guessed mapping to Petrinex codes).
  - **Volumes are credited to each well's current operator** (BCER has no operator per production month), so a well sold
    since 2022 moves all its history to the buyer. BC operator names missing from clients.csv are taken from facindex when
    its operator code matches.
  - **Company links:** a BC code joins a group by exact cleaned name (one AB volume reporter, relation `same company`);
    BC-only operators fall back to the single ACTIVE Alberta BA-list code of that name (9 links: PETRONAS, Pacific
    Canbriam, Aitken Creek, Aduro, Pavilion, Kelt (LNG), Falls Creek, Canlin, Coelacanth; their Alberta AER rows now
    count in those groups). `company_summary.boe_per_day_bc` (the column is what switches BC on in the per-province
    loop); `provinces` text 'AB; SK; BC' (column widened to String(20)). Report: `BCER-n` citation (whenever the group has any BC
    code; WELLINFRA-n / TRANSFERS-n sources name the BC Energy Regulator when BC rows are included), preamble/prompt
    SCOPE names BC, "By province" line, GHGRP "Of <year>'s total, British Columbia facilities". GHGRP: `ghgrp_emissions` BC
    2,500 facility-years (2024: 230), rules 3. Web: BC chips, data line "BC volumes and wells (BCER) checked <date>" and "BC volumes <first> to <last>".
  - **Licence:** see "Data and safety" (BCER bullet).
  - **Brief extras (2026-10-20, user asked: "implement the ones useful for the brief"; branch `bc-brief-extras`, plan
    `docs/superpowers/plans/2026-10-20-bc-brief-extras.md`; no new download, no existing table's columns changed;
    `rules_version` 5 → 9; 9 = flaring and injection months capped at production's latest month, because the drilling zip is
    weekly and production monthly; the BC report section's 12-month window ends there too):** from `drill_csv.zip` members Atlas already downloaded. (1) **Flaring/venting**: `f_receipt.csv`
    → `volumes` FLARE/VENT gas, credited to the facility's operator period with start <= month < end (BCER's end month is
    the next operator's first month in 21,553 of 22,204 changes), else BC00000 (warn check: 10,061 10³m³). BC FLARE
    2022 165,037 / 2023 196,519 / 2024 253,206 / 2025 572,894 / 2026 to Aug 269,428 10³m³ = the file; 2025's largest is LNG
    Canada's commissioning (366,913). **BC fuel gas is NOT loaded** (a check fails if any reaches `volumes`): some
    facilities report their whole throughput as `Lease Fuel` (one gas plant, facility 00007834, 4,506,031.8 in 2025, then
    ~1,300 a month from 2026-03). The flaring section names "BC Energy Regulator facility receipts" in its source and says
    once what BC's flaring covers; the gas-equality check compares PROD gas only. (2) **Injection/disposal**: new silver
    `bc_well_injection` (wtr_inj, gas_inj, water_gas_disposal; kind × well × month, scheme type from `projects.csv`) and
    `bc_codes` (all of codes.csv: FORT formation names, PROJ scheme types...); water injected + disposed → `volumes`
    INJ WATER (Alberta's water_injected_m3 includes disposal too). Since 2022: water injected 44,052,823 m³ (257 wells, all
    PMWF pressure-maintenance waterfloods), disposed 21,472,213 m³ (103 wells), gas injected 7,035,455 and disposed
    319,542 10³m³; BC INJ WATER 65,525,036 = the sum. (3) **Report section** `report/sections/bcer.py` `bc_evidence(ba_codes,
    number, today)` after the wells section, cited `[BCER-n]`: BC production by formation (share of boe, top 5, last 12
    months), injection and disposal with schemes, and (4) **completions**: new silver `bc_completions` (compl_wo.csv from
    2022, one row per workover key; `read_member` now replaces undecodable bytes, compl_wo has 0x9d): wells fractured per
    year and fracture operations by formation. FRAC operations 2022 15,720 / 2023 16,717 / 2024 19,255 / 2025 15,839 / 2026
    4,131 (71,662); wells fractured 417 / 454 / 519 / 381 / 111. E.g. one BC-heavy target: Montney 99.0% of BC boe, 130
    wells fractured in 2025. Prompt: 2 BC-heavy targets +976 chars (~350 tokens). Prompt SCOPE: formations and schemes are
    BC only, not to be compared with Alberta. Proof on the DB copy: evidence for AB/SK-only targets identical after every
    task; BC groups changed only in the new/affected lines; summaries 949 → 984 operators (BC codes that only flare or
    inject now have volume rows; one such code joined a target's group by exact name: +109 BC wells). Left out on
    purpose: `f_flaring_app.csv` (actual flaring dates end 1995), `f_design.csv` (44 plants, units unclear), abandonment
    files (not in the brief). Data sources page: BCER feeds technology and emissions too; "BC fuel gas" is a not-in-data
    chip. Tests: 168 pass, 2 skip (copy).
  - **Measured on the DB copy (2026-10-20, after BCER source + `build_companies` + `build_gold` + `build_target_monthly`,
    24 s; the load itself was 18 s on 2026-10-19):** BC volumes 6,888 rows, 45 BC operators, **2025 gas 83,791,015.6
    10³m³ = the file's 2025 total**; BC wells 43,344 (39,907 wells in the real file; producing ACT/PROD 10,798);
    `bc_well_production` 505,579; BC operator periods 46,367 / 24,146 facilities; 89 BC moves since 2022-01 = 2,748
    facilities; BC transfers 1,841 (all time, since 1985: 17,994 facilities, 231 deals of 10+; 89 moves / 2,748 facilities since 2022-01), all `asset transfer`; AB/SK volumes identical to
    the real DB (AB 696,536 rows, SK 189,205). `operator_summary` 949 rows (45 BC), `company_summary` 798 groups (37 with
    BC boe/d), `target_monthly` 6,104 rows. Evidence for all 39 targets vs. the pre-branch baseline (fixed date): 19
    differ in wording only (SCOPE + wells source line), 6 also in GHGRP (BC facilities), 14 in BC volumes/wells/transfers;
    identical to the Task 10 baseline since. Tests: 152 pass,
    2 skip (+ the known export-database test, which can't run under a DATABASE_URL copy).
  - **Review fixes (2026-10-20, final wave):** `BCERSource` is now FIRST in `SOURCES` (GHGRP's and grants' name linking,
    `ba_code_index`, includes BC volume names, so BCER must write them first; its `to_silver` reads nothing from the DB; a
    test pins the order). `data_status` names BC's volume months (placed after the BCER "checked" part: the sources page
    matches the first part starting "BC volumes") and warns when BC's latest month differs from Alberta's ("the latest month
    lacks BC"). `stored_summary` selects only the columns the stored table has (missing ones read blank), so the pages and
    exports keep working between the merge and the first update; BC numbers appear after it (the first gold build recreates
    `company_summary`).
  - **Real report: NOT verified.** The attempt (2 BC-heavy targets, `send=False`, the copy; evidence 22.9k chars with
    BCER-1/2, WELLINFRA, TRANSFERS and GHGRP citations all present in the sources) stopped with E502: OpenRouter's Nvidia
    provider answered 404 "Function ... Not found" three times, before any answer; the free quota stayed 0 of 50 used.
    Rerun once the model answers (check `LLM_MODEL`), and check the 4 sections, `BCER-n` citations and BC numbers.
  - **Open items:** (1) Advantage: BC00727 "Advantage Oil & Gas Ltd." and AB `0TD9` "Advantage Energy Ltd." share
    GHGRP BN 101101418, but BC00727 is not in Advantage's group; needs a confirmed row in `reference/company_review.csv`
    (the user's decision; not edited). (2) The real DB already has one EMPTY `bc_well_production` table (a test ran without
    `DATABASE_URL`; `get_engine()` creates missing tables); it is harmless and the first menu 3 after merge needs it. (3)
    `data_status` warns "BC Energy Regulator not downloaded yet" until that first menu 3 (the real DB has no `bcer`
    load). (4) Data gap: 8,167 historic BC operator periods (210 operators no longer in any BCER file) have no name; ~28 of
    the 89 BC moves since 2022 show no seller name. (5) All BC moves are `asset transfer`: BCER has no amalgamation
    records. (6) BC releases (spills) and inactive wells: no source yet, so BC rows of the releases/inactive columns stay
    blank. (7) Deferred minors: `transfers.py` sorts by facility and start month only (409 pre-2022 BC ties make old BC
    moves order-nondeterministic).
- **BC Map (2026-10-20, user asked: Atlas towards a data integration tool with spatial analysis; BC first, the boss's
  deadline end of October; branch `bc-registers`, spec `docs/superpowers/specs/2026-10-20-bc-map-design.md`, plan
  `docs/superpowers/plans/2026-10-20-bc-map.md`; built and checked on the DB copy only):**
  - **Conformed tables** (`backend/pipeline/step3_conformed/conformed.py`, `build_conformed` after company groups, before gold):
    `incident_events` = every source's incidents (AER's projected unchanged, BC's from `bc_incidents`, `source`
    aer/bcer); the report, summaries and monthly series count `source = "aer"` only, the Incidents page shows all (BC
    rows with AER-only columns blank). `inactive_well_events` (the earlier plan's Task 2) is NOT built yet.
  - **BCER additions** (`bcer.py`, rules 10–12): `bc_well_locations` (wells.csv NAD83 lat/long, packed DDMMSSss, west
    negative; 39,817 of 39,907 placed), `bc_facilities` (facindex.csv, every status; coordinates: a well at the same
    surface location (22,855), else the NTS quarter unit's centre (`geo.nts_point`, checked on 26,379 wells: median
    0.17 km, 99% within 0.35 km; units run east→west on every row, a unit may carry a letter), else the mean of wells in
    the DLS section / township; `location_precision` says which), and BC facility volumes in `facility_volumes` /
    `volume_facilities` from facility receipts (PROD gas/oil/water, FLARE, VENT; operator of the month; 2025-08 facility
    gas 99.7% of well gas). "Cancelled" BC facilities (12,162 permits never built; `metrics.BC_NOT_BUILT`) are left out
    of counts and the map. The report's BC section adds a facilities line; summary facility counts include BC codes.
  - **New source `bcer_registers`** (after BCER): the "Incidents in BC" map service (pipelines only, 484, `outSR=4326`,
    paged) → `bc_incidents`; the Dormant Well Population CSV (10,523; BC's dormancy rule, NOT Alberta's inactive) →
    `bc_dormant_wells`; names linked by exact name (`company_links` source bcer_registers: 81.6% of incidents, 98.9% of
    dormant wells; unlinked are mostly pipeline companies and merged predecessors: candidates for the company review).
  - **`backend/app/pages/map_data.py`** (no heavy imports): layers (compact tables), `detail(kind, id)`, `selection(wells,
    facilities, shapes, codes)` (listed IDs ∪ points inside any shape, each once; production = wells only; incidents =
    inside shapes, 5 years) and `export_zip`; cached on the `loads` times of bcer, bcer_registers, companies and
    conformed; each well's monthly boe is a numpy matrix row; BC facility volumes held in the cache (facility_volumes'
    key starts with the month, so a per-facility read scanned 4.9M rows). All outputs are plain JSON (NaN → null).
    Endpoints `GET /map/layers[?target=]` (gzipped), `GET /map/detail`, `POST /map/selection`, `POST /map/export`
    (400 for a shape under 3 points or off the globe); layers warmed at backend start.
  - **Map page** (`#/map`, after Data overview; `pages/MapPage.js`, `components/map/`): MapLibre GL **4.7.1** over
    **OpenFreeMap's dark style** (`constants/map.js`; no key, no request limits, commercial use allowed per
    openfreemap.org/tos, read 2026-10-20; attribution OpenFreeMap / OpenMapTiles / OpenStreetMap shown by MapLibre).
    Layers: wells (colour by status / production / operator), facilities (gold squares), pipeline incidents, dormant
    wells, operator changes since 2022; click = details; Shift+click / Draw area = selection with combined numbers and
    Export; search by name, WA number, facility code or survey location. Colours validated with the dataviz validator
    on the map surface #0c0c0c (status: 3 hues all-pairs + greys; production: one blue ramp; operators: top 3 + Other).
    Gotchas found: MapLibre's CSS makes its container `position: relative` (size it with width/height); the details
    column keeps its width (resizing the map moved points under the pointer); box zoom is off (it took Shift+click);
    the hover name has `pointer-events: none`.
  - **Measured in Edge on the DB copy:** page ready 1.8–1.9 s (1400 / 420 px), longest task while panning ≤ 67 ms, a
    well's details 0.27–0.30 s, a facility's 0.14 s, a whole-map selection 0.41 s end to end; layers cold 2.4 s, warm
    0.06 s, 1.2 MB gzipped (before the location field). Tests `tests/test_map.py`.
  - **Pipelines (2026-10-20, user asked; branch `bc-pipelines`):** `bcer_registers` (rules 2) also loads BCER's permitted
    pipeline segments (`PASR_PL_SEGMENT_LN`, paged, `maxAllowableOffset` 0.00005° ≈ 5 m: 375k → 78k route points) into
    `bc_pipelines` (segment_id = project-segment, type, status, length, approval/cancel dates, operator name, `paths` JSON
    in degrees). 6,145 segments, 21,545 km, 68 operators; 90.8% of segments (68.8% of length) link to a code (unlinked:
    midstream, e.g. NorthRiver, Trans Mountain, Pacific Northern Gas). Coverage: routes recorded since 2016-07-11, which
    include 2,052 segments (~9,860 km) approved before then; not every older pipeline. Licence: Open Government Licence –
    British Columbia (commercial use allowed; attribution "Contains information licensed under the Open Government Licence
    – British Columbia", on the Data sources page). `GET /map/pipelines[?target=]` (GeoJSON, 0.52 MB gzipped, sent only
    when the layer is switched on: page open unchanged); selections count pipelines with a route point inside a drawn
    area (whole length) by type; click = pipeline details. Colour: a light neutral line (#e0e0e0; no fourth hue passes
    next to the status colours on all pairs), solid = Active/New, dashed = the rest. Fixed on the way: the hover label
    was anchored to the feature's coordinates, which throws for lines (now at the pointer).
  - **Terrain shading (2026-10-20, user asked; branch `map-terrain`):** a hillshade layer from Terrain Tiles on AWS
    (Terrarium PNG, `constants/map.js` TERRAIN_TILES; no key; no commercial restriction found; credit "Terrain: USGS (3DEP,
    SRTM, GMTED2010), NOAA ETOPO1 and others" linking tilezen/joerd's attribution list, shown by MapLibre). Its docs say the
    S3 copy is "meant for efficient networking with EC2 resources": swap the URL if that becomes an issue. Added under
    the base map's roads and labels once the points are drawn (`addTerrain` on the first `idle` after data), so page
    open is unchanged (measured: terrain requests start after the data is ready). Exaggeration 0.8 zoomed out → 0.55 at
    zoom 10. Note: dev-mode React requests `/map/layers` twice (StrictMode), so dev timings overstate production.
  - **Basin redesign (2026-10-20, user asked: "modern, not boring, keep the branding, more colours"; first impression:
    "the dashboard isn't cluttered"; branch `basin-redesign` (from `map-terrain`), spec
    `docs/superpowers/specs/2026-10-20-basin-redesign-design.md`, plan `docs/superpowers/plans/2026-10-20-basin-redesign.md`):**
    - Tokens in `styles/theme.js`: `C` = bg #121821, surface #171f2b, raised #1d2838, line #243041, text #e8edf3, muted
      #8a98aa, gold #FFD757 (brand: main button, current page, Atlas highlights), cyan #48b8c8 (second colour: single
      data lines, progress, selected chips; text #7fd3de on a 16% tint), good #7fd99b / bad #ff9a8f; the old palette names
      (`header`, `panel`, `border`, `red`...) are aliases of the new values. `FONT` = IBM Plex Sans (`@fontsource/ibm-plex-sans`
      5.3.0, bundled), `FONT_DISPLAY` = Roboto Condensed (headings, wordmark, big figures); `R` radii (floating 14, panel
      12, control 8, chip 999); `ui.chip` / `ui.chipOn`. Every text colour >= 5.06:1 on every surface; chart series keep
      the validated blue / aqua / orange (gold + cyan fail the chart lightness band, so they stay interface accents).
    - No all-caps labels anywhere (no `textTransform: "uppercase"` in the app), sentence case, soft corners by
      hierarchy, filter chips as round pills with the cyan selected state.
    - **Home (`#/`, old `#/map` links too) is the BC map** (`pages/HomePage.js`, the former ControlPanel + MapPage,
      both removed): left floating `components/home/StatusPanel.js` (data month, free requests with a cyan meter,
      operators; Update data, Exports on demand; compact `ReportComposer`; compact `JobCard` with its last log line and
      "Show log"; the data credit line, since Home has no footer), top-centre toolbar (map operator filter, search,
      Click / Draw area / Clear), right column (details or selection, then collapsible layers). Home stays mounted
      (App), so job, report choices, map view and selection survive page switches; MapView resizes when shown
      (`visible`) and fits the data between the panels (`fitPadding`). Phone (<= 640 px, `hooks/useMediaQuery.js`):
      toolbar, map (58vh), then tabs Status and report / Layers / Details. An operator with no BC data: "No British
      Columbia data for <operator>". Top bar translucent over the map on Home.
    - Measured in Edge (dev server): Home ready 1.77 s warm, a well's details 0.21 s; every page at 1400 / 420 px with no
      console errors or overflow.
  - **Data overview as one screen (2026-10-21, user asked: "I don't want the page to scroll, the person selects which
    visualization to see, each with relevant KPIs"; zoom more intuitive; cleaner charts):** `pages/DataPage.js` = a bar
    (operator, province, rate, Export CSV), a list of views on the left (`components/data/ViewList.js`: each view's headline
    figure + small trend; ↑ ↓ move) and the stage (`#data-stage`: the view's own picks, Chart / Table, `StatTiles` KPIs, the
    chart filling the rest, then the range row). Views in `components/data/views.js` (replaces OverviewPanels.js and
    OverviewHeader.js): Summary (key figures + mix), Production (Show / Compare), Where it's produced (bars fitted to the
    height; KPIs areas, largest, top 3, facilities), Water (Volumes / Water per boe / Steam-oil ratio), Flaring and venting
    (Volumes / Share of gas), Activity (Wellbores spudded / Facilities bought and sold / AER releases); each returns rail,
    kpis, controls, legend, render(height), table. Zoom = presets (All, 3 / 2 / 1 years, 6 months) + `RangeBrush.js` (the
    whole series; drag the window, drag a handle, draw a new window, click to centre it; ← → Shift+← → Home End), shared
    by every view; drag-on-chart zoom removed. Charts: no box, no dot per month, the latest value at each line's end
    (`labelEnds`, `formatEnd`, `units.compact`), hover marks every line. On a wide screen App fixes the shell to 100vh and
    hides the footer (the credit sits under the view list); at <= 860 px the views are a row of tabs and the page scrolls.
    Palette re-validated on the panel #171f2b (all pass). Also: the gold left bar of the old header card and the gold
    underline of the active top-bar tab removed; Home's job log wraps long URLs (it was the only panel scrolling sideways).
    Checked in Edge at 1400×900, 1280×720, 1100×700, 420×860: no page scroll on wide screens, no sideways overflow, no
    console errors; `CI=true` build clean.
  - **Deal markers and More details (2026-10-21, user asked: "more intuitive ways to display the acquisition changes,
    markers for when acquisitions were made"; Home's details/selection pane "More details" with more information and a
    more detailed production graph; branch `acq-details`):**
    - `TimeSeriesChart` / `ColumnChart` take `marks` ([{ i, kind buy | sell | change, lines }]): a dashed line and a flag
      above the plot (gold = purchase or operator change, hollow grey = sale), the hovered month's tooltip lists the lines
      (`Marks`, `MarkLines` exported from TimeSeriesChart). `utils/deals.js` `dealMarks(moves, months, { min })` turns
      /data/acquisitions moves into marks (deal = `DEAL_FACILITIES` 10+ facilities or a merger; internal and within-group
      moves left out; up to 4 lines a month, largest first) and `monthsBetween`.
    - Data overview: DataPage loads the target's moves too; Production marks its deals (Deals: Show / Hide, a legend
      entry), Activity's "Facilities bought and sold" marks them always; filtered to the province picked.
    - Acquisitions: a **Timeline** card (`components/data/DealTimeline.js`) above Moves: for a target, its group's
      production (avg boe/day, all provinces) with its deals marked + facilities bought (up) / sold (down) per month,
      Mark = Deals (10+) / All moves (starts on deals, or on all moves when it made none); for every operator, facilities
      moved per month (asset transfers vs mergers) with the 8 largest moves marked. Months from 2022-01.
    - Home: "More details" on a well's or facility's pane and on the selection pane opens `components/map/MoreDetails.js`
      (a portal on document.body, so Home's layout can't put the top bar over it; Esc / × / outside click closes): tiles,
      a chart with its own picks (Production by product / Gas / Water / Flared and vented / By operator (top 3 + Other) /
      Wells reporting, as the item has data) and a range brush, operator changes marked (a facility's history; a
      selection's changes of 10+ facilities, else all), then lists (a well's details, facilities, nearby incidents; a
      facility's history and wells; a selection's operators, formations, largest wells, wells by status, facilities by
      type, incidents, operator changes; listed points open their details). Backend `map_data.selection_details` /
      `POST /map/selection/details`: per-product monthly volumes per day (the cache now keeps oil / condensate / gas /
      water matrices as float32 next to the boe one, and each well's last-12-month boe by formation), wells reporting,
      the top 5 operators' monthly boe/day, formation shares, top 10 wells, facilities by type, incidents (5 years) and
      moves since 2022 (month × seller × buyer). Tests `test_selection_details_*` in test_map.py.
    - Checked in Edge against test servers on :3001 / :8001 (the user's own app held :3000 / :8000; Playwright forwarded
      the page's :8000 calls): deal marks and their tooltips, Hide, both timelines, Mark switch, well / facility /
      selection windows, Esc, no overflow (1400 px and 420 px), no console errors; `CI=true` build clean; tests 213 pass,
      2 skip (+ the known export-database test under a DATABASE_URL copy).
  - **Button icons (2026-10-21, user asked: small, relevant icons on the buttons across the site):** lucide-react
    **1.52.0** (ISC licence, exact pin, tree-shaken). `components/common/Icon.js` = `<Icon as={Glyph} size={14} />`
    (decorative, aria-hidden: the button's text names the action); `ui.button`, `ui.linkBtn` and `ui.chip` lay icon and text
    out in a row (inline-flex, gap), `ui.iconRow` for custom-styled buttons; `DownloadIcon` now draws Lucide's Download.
    Icons on actions (write/update report, update data, exports, print, email, more details, close, filter, columns,
    pages, show/hide, click/draw/clear on the map, hide/show panel, chart/table) and on the top bar's page tabs;
    choice chips (provinces, measures, ranges, colour modes) stay text only. Checked every page at 1400 / 420 px: no
    sideways overflow, no page errors; `CI=true` build clean.
  - **Table Filter and Columns reworked (2026-10-21, user asked: "unintuitive"; auto-suggest, A–Z dropdowns):**
    `components/data/PickList.js` = a search box over a list sorted A–Z (numbers inside text in order; label matches
    first, then hint-only matches), one choice or checkboxes, ↑ ↓ Enter, at most 200 rows drawn ("type to narrow"),
    "Tick all" only when every match is drawn. Filter: the column is picked from a searchable A–Z list (group as a
    tag; a new filter opens on it); any text column = "Is one of" its own values (A–Z with row counts, kind `values`;
    the old 12-value checkbox limit is gone) or "Contains" typed text; chips name up to 3 values then "+N more".
    Columns (on every table now): hide or show single columns from a searchable A–Z list, group chips toggle a whole
    group, Show all; at least one column stays; the CSV follows the columns shown. Checked on Incidents (79,594 rows,
    30 columns) and a Data overview table; `CI=true` build clean.
  - **Month filter as a calendar (2026-10-21, user asked: not a long list):** `components/data/MonthPicker.js` = a button
    with the month that opens the year (‹ 2025 ›, limited to the data's years) over a 3×4 grid of months: months
    without data greyed out, the From–To range tinted, ← → ↑ ↓ Enter, Esc closes only the calendar (stopPropagation).
    Used for the Filter's Month From / To. Checked on the Data overview's production table (Mar 2024 – Apr 2026 →
    26 of 56 rows); `CI=true` build clean.
  - **BC land / acquisition footprint (2026-10-21, user asked: explore mineral and land rights, "start with BC"; branch
    `bc-land`):** new pipeline source `bc_tenure` (`pipeline/step1_sources/bc_tenure.py`, after `bcer_registers`): the Provincial
    Oil and Gas Tenure Registry Extract (`ips_extract.zip`, ~40 MB, monthly, pipe-separated latin-1 CSVs in a month-named
    folder; Open Government Licence – BC) → `bc_titles` (44,817; 11,043 active, ~5.77 M ha), `bc_title_owners`,
    `bc_title_tracts`, `bc_title_rights`, `bc_title_wells`, `bc_title_shapes`; holders linked by exact name (`company_links`
    source bc_tenure; 92.4% of held area). The catalogue's title/tract polygons and PNG grid are "Access Only", so land is
    drawn from tract locations: `geo.nts_unit_box` (exact NTS units) and `geo.dls_section_box` with `geo.fit_dls` (a linear
    fit to BC wells' DLS locations + per-township offsets; median 0.14 km, 99% within 0.38 km; `DLS_FIT` fallback), boxes
    merged per row and the outline kept (`geo.land_shape`); drawn area ÷ registry hectares median 0.996 (p10 0.993, p90
    1.011); 100% of 70,435 cells placed. **Expiry:** the registry's `expiry_date` is filled only for ended titles; active
    titles' first term ends on `initial_expiry_date` (10,865 of 11,043 are past it and continue), so "expiring" = first term
    ends within 365 days (44 on 2026-10-21). `backend/app/pages/land_data.py` (cached on bc_tenure + companies loads; each layer cached
    too): `land(codes)` GeoJSON (fill per title + outline features with `line`), `title_detail`, `land_selection`;
    `GET /map/land[?target=]` (0.88 MB gzipped; cold 1.7 s, warm 0.36 s), `/map/detail?kind=title`, `selection()["land"]`.
    Home: **Land (PNG titles)** layer (off by default, loaded on first switch-on, under the points), coloured by main holder
    (top 3 by area in the operator hues + Other holders, legend in the rail), click = Title details (holders and shares,
    rights by zone, land, wells as links), drawn areas add a Land block (titles, hectares, first term ends within a year,
    titles without wells, hectares by holder). Data sources: "BC petroleum and natural gas tenure". Tests
    `tests/test_land.py` (6); suite 222 pass, 2 skip (+ the known export-database test). Checked in Edge on :3001/:8001.
    Alberta (PNG agreements) not done.
  - **3D REMOVED 2026-10-30 (user: "it is useless"):** the 2D / 3D and Terrain buttons, the well columns and facility
    blocks, raised terrain, sky and tilt are gone; the map is flat (`maxPitch: 0`, compass without pitch); the 2D hill
    shading and the satellite base map stay. The note below is history.
  - **2D / 3D map (2026-10-21, user asked: wells and facilities as small 3D shapes; branch `map-3d`):** Home's toolbar
    2D / 3D (remembered, `atlas.map.3d`). 3D = pitch 60° over raised terrain (`terrain-3d`, its own raster-dem source on
    the same Terrain Tiles; exaggeration 1.4; sky/fog in the page colours), wells as fill-extrusion columns (80 m square,
    150 m + 45 m × √boe/day capped at 2,500; same colour and status filter as the dots) and facilities as gold blocks
    (220 m, 120 m tall), fading in from zoom 9 to 10.5 while the flat dots fade out (they stay queryable, so clicks and
    hovers work the same; the extrusions are clickable too). **Made fast the same day (user asked):** measured while
    rotating/panning in Edge on Intel Iris Xe, raised terrain was the cost (3D 8–14 fps vs 2D 56–60; basemap + terrain
    alone 15; with lower pitch, a coarser DEM or 512 px DEM tiles still 6–17), the columns, dots, hillshade and sky barely
    mattered. So 3D = pitch 50° over the hillshaded flat map (61 fps at field zoom, 50 zoomed out), and raised terrain is
    a **Terrain** button shown only in 3D (off by default, remembered, `atlas.map.terrain`). Terrain findings (same day):
    the map loads only tiles in view already; the cost is rendering: bare MapLibre page 30–41 fps with terrain, Atlas
    6–15; panels/blur no effect; the 12k facility icons (symbol layer re-placed on terrain each frame) cost most
    (6 → 16 fps zoomed out without them); MapLibre 5.24.0 ~20% faster zoomed out on the bare page. Offered, not built:
    facilities as circles with terrain on + MapLibre 5 upgrade (expected ~15–30 fps). **Satellite base map (same day, user
    asked; branch `satellite`):** Layers panel "Base map: Dark / Satellite" (remembered, `atlas.map.base`); EOX
    Sentinel-2 cloudless 2025 (`constants/map.js` SATELLITE_TILES, raster maxzoom 14, ~10 m/pixel; licence CC BY-NC-SA 4.0
    non-commercial with attribution, commercial needs EOX's paid licence; credit shown by MapLibre) under the base map's
    roads and labels, its fill layers hidden, no hillshade, dark edge on well dots. Esri World Imagery not used (free
    terms outside Esri software not confirmed). Real models (pumpjacks,
    tanks: three.js, close zoom only) offered as a next step, not built. `window.__atlasMap` is set in development builds
    only, for browser checks.
  - **Not done (the earlier plan's Tasks 2, 6, 7):** BC incidents and dormant wells in the report evidence and
    summaries; their labels on the Incidents page.
  - **Alberta and Saskatchewan on the map (2026-10-26, user asked: "same functionality as BC"; applied in the main
    checkout, not committed; built and checked on a copy of the real DB, never on the real `metafor.db`):**
    - New pipeline sources (after `bc_tenure`): `aer_spatial` (`sources/aer_spatial.py`: ST37 Excel → `ab_well_locations`
      540,379 licences with surface lat/long; ST102 shapefile → `ab_facility_locations` 125,162; FIS release shapefile →
      `ab_release_locations` 86,317; Enhanced Pipeline shapefile → `ab_pipelines` 323,510 segments, routes ~59 MB) and
      `sk_energy` (`sources/sk_energy.py`, gis.saskatchewan.ca ArcGIS, paged: `sk_well_locations` 174,072 completions,
      `sk_incidents` 51,752, `sk_pipelines` 99,695 pipelines + flowlines). `pipeline/common/shapefile.py` reads .shp/.dbf
      without a GIS library. Licences: AER copyright (internal non-commercial, AER named; whole-file redistribution needs
      permission); SK Standard Unrestricted Use Data Licence v2.0 (attribution required; the Pipelines service states no
      licence: assumed the same, not confirmed with the ministry).
    - Per-well volumes: `petrinex_volumes._well_totals` keeps PROD oil/cond/gas/water and INJ water/gas/steam per well
      event (FromToIDType WI) → `well_production` (WITHOUT ROWID), loads `petrinex_well_volumes[_sk]`; a one-time
      backfill re-downloads every stored month (measured 13 min AB + 5.5 min SK). Per-well oil equals the operator
      totals exactly (2026-07: AB 13,031,753, SK 2,089,252 m³). 11.47M rows with BC's copy; **DB copy 829 MB → 2.07 GB**.
    - Conformed map tables (`pipeline/step3_conformed/conformed_map.py`, built in `build_conformed`): `well_locations` (a map well = a
      licence; BC = WA number), `facility_locations` (BC list, AB ST102, Petrinex facilities without a point placed at
      their wells by LSD → section → township; all SK ones: 12,408 by section), `pipeline_segments`, `inactive_well_events`
      (BC dormant + AB inactive), AER release points and SK incidents (source `sk`) in `incident_events`, BC per-well rows
      copied into `well_production` (well_id = WA-event). The report and summaries still count `source = "aer"` only.
    - `backend/app/pages/map_data.py` reads only conformed tables, every province: well ids BC = WA, AB/SK = "AB-<licence>",
      "SK-<licence>" (`map_id`, `well_key`, `label` "WA n" / "Licence n"); a licence's status = the most active of its
      events (`_status` covers AB modes, SK ACTIVE, BC ACT); production matrices only for wells with production
      (`prow`), filled with bincount from chunked raw-SQLite reads. Points per view: `view(bbox)` / `GET /map/view` (≤
      `VIEW_LIMITS` points per layer, else a 64×64 grid of counts; well cells carry their most common status/operator and
      mean boe/day); `layers()` = summary (counts, extent, provinces, top 3 operators); `search` / `GET /map/search`;
      `pipelines(codes, bbox, limit)` (≤ 10,000, longest first, `partial`; Home asks 3,000 below zoom 7). The built cache
      is pickled to `data/cache/map.pkl` with its key (cold build ~56 s and ~1.3 GB RAM; loading it ~1 s; file ~740 MB);
      tests point `CACHE_FILE` at tmp (conftest). Incident map ids are "source:id".
    - Frontend: Home asks for the view's points after each move (200 ms), MapView draws grid cells (click = zoom in),
      frames the summary's extent, search is server-side, labels province-neutral ("Incidents", "Inactive / dormant
      wells", "Licence n", each regulator named on pipeline/incident panels), pipeline legend "In service".
    - Measured on the built copy (Edge, :3001/:8001): whole map 631 cells; Calgary region 6,340 wells as points; a view
      0.03–0.7 s warm; well details 0.2 s; a drawn area's totals and More details work; no console errors; no overflow at
      420 px. Tests: `tests/test_map_provinces.py` (6) + `test_map.py` updated (20); suite 239 pass, 2 fail as expected
      (the export-database test; `test_data_status_staleness`, whose DB copy hasn't run the two new sources).
    - **Two operators and a formation filter (2026-10-28, user asked):** the toolbar's operator dropdown is
      `components/map/MapPicker.js` `OperatorPicker` (PickList, tick up to `MAP_TARGETS` = 2; remembered as
      `atlas.map.operators`); every map endpoint takes `target` repeated (server `_targets` → 400 beyond 2, `_map_codes`
      = the union of the groups' codes; `/map/layers` returns `targets` [{name, codes}] so "colour by operator" gives each
      operator one colour across its group). `FormationPicker` lists `layers()["formations"]` (A–Z with wells, for the
      province and operators shown); `formation` filters wells in `layers` (counts, extent: the map frames them), `view`
      and selections (`_formation_mask`). Per-well formations (`d["well_formations"]`): AB = the pool name cleaned
      (`_formation_label`: pool letters/codes, MFP numbers and leading pool letters dropped; commingled / temp / masked
      pools left out: 9,863 pool names → 195 formations, 137,482 wells), SK = every formation a completion lists
      (`sk_formation_names`, "[code] - x%" removed), BC = every formation the well produced from since 2022 (BCER FORT
      names). `CACHE_VERSION` (3) is part of the map cache key. Checked in Edge: two operators (a third refused),
      Clearwater in Alberta for them 267 wells framed, SK 59 formations; tests 33 map tests pass.
    - **Township grid layer (2026-10-28, user asked: an official township grid, Canada-wide):** Home's layers panel
      "Township grid" (Lines and areas, off by default). `backend/app/pages/survey_grid.py` (no heavy imports) fetches every
      Dominion Land Survey township once from two official map services and keeps it gzipped in
      `data/cache/survey_grid.json.gz` (delete it to fetch again; tests point `GRID_FILE` at tmp in conftest):
      Alberta's ATS v4.1 (layer 7, 7,237 townships, Open Government Licence – Alberta) and Indigenous Services Canada's
      DLS grid (ATRIS_PRD/DOMINION_LAND_SURVEY_E layer 2, 22,137 townships, MB/SK/AB/BC Peace River Block, meridians
      E1–W6; **no licence stated on the service**); a township in both comes from Alberta's (22,153 drawn). First fetch
      34 s, 0.88 MB gzipped. `GET /map/grid` (502 when the services can't be reached). Frontend: outlines from zoom 6,
      labels "T24 R1 W5" from zoom 8.5; zoomed in on Alberta (zoom 12+) the province's own sections, quarters and LSDs
      with labels come straight from its ATS export service as raster tiles (`constants/map.js` ATS_DETAIL_TILES,
      layers 1–6 and 15–20; brightness inverted so they read on the dark map). Saskatchewan's official ISC grid needs a
      token (not used), so outside Alberta there are townships only. Compared at one corner: Alberta's and Canada's
      outlines differ by ~70 m. Facility icons now ignore label placement (they hid township labels). Data sources page:
      two entries. Test `test_township_grid_alberta_first_kept_and_served`; map/app/land tests 72 pass; build clean;
      checked in Edge on :3001/:8001 (Alberta, Calgary at zoom 9.5 and 13, SE Saskatchewan, no errors, no overflow).
    - **Type filter, stepper and Clear filters (2026-10-28, user asked):** toolbar **Type** dropdown (Wells /
      Facilities / Wells and facilities, in that order; **defaults to Wells** = `FIRST_TYPE`, so the map opens with the
      Facilities layer off) = the Wells and Facilities switches in Layers (derived from `show`; changing either changes
      the other). Row 2 always shows `StepThrough` (MapPicker.js: "‹ 39,817 wells ›", then "3 of 39,817"); **Clear
      filters** shows when anything differs from the defaults (operators, formation, a status unticked in Layers, type
      other than Wells) and resets them (type back to Wells; keeps the province). ‹ › call `GET /map/step` (`map_data.step`: placed wells kept by the filters,
      best producers first (`_orders`, boe/day then id, cached), then facilities by name; `index` wraps, none = counts)
      and fly to the point and open its details. Test `test_step_through_filtered_wells_and_facilities`. Checked in Edge
      (Alberta, producing only: 151,026 wells, next ×3 / previous, Clear filters).
    - **Two operators shown as pills, field filter (2026-10-28, user asked: the operator box spilled over the province
      box with 2 picked):** `OperatorPicker` shows each picked operator as a pill with a dot in its map colour
      (OPERATOR_COLOURS by pick order, the same as /map/layers `targets` and "colour by operator"); the dropdown box
      shrinks in its row (`maxWidth` 300, button `width: 100%`) and long names are cut with an ellipsis (full names in
      the button's title). Picking a 2nd operator switches wells to colour by operator (`pickOperators`, `autoColour`
      ref); going back below 2 returns to status unless the user chose a colouring meanwhile. **Field** filter
      (`FieldPicker`, names title-cased for display, kept as published): `field` beside `formation` in `layers`, `view`,
      `step`, selections and exports (`map_data._field_mask`, `_wells_mask` = both; `_fields` / `_formations` narrow to
      the other's choice: e.g. Hardy for CNRL + Cenovus lists 3 formations); every map endpoint and `MapSelection` take
      `field`. Fields: AB (Petrinex field names) and BC (BCER field names); SK wells have none. Toolbar rows: operators,
      province, search / type, formation, field / select, stepper, Clear filters (also clears the field).
      Test `test_field_filter_with_formation_and_stepping`. Checked in Edge: no overlap, Hardy 3,338 wells, stepper and
      Clear filters, no errors, no overflow at 420 px.
    - **Update only failed / unchecked / picked sources (2026-10-28, user asked):** `update_all_sources(keys)` takes the
      update log's source names one by one (`aer_incidents`, `sk_energy`, `petrinex_volumetric_sk`...; `update_log.
      UPDATE_NAMES` maps the three that the update names differently) as well as the groups; `_picked` splits them into
      document sources, volume provinces, AER datasets and pipeline sources (each run alone). The rebuild steps always
      run. `update_log.start(engine, sources=)` records `covered(keys)`, and a partial run logs only those sources;
      `freshness` now takes each source's last result and check from the latest run that ran it.
      `retry_sources` = last result failed + never checked. `/updates` returns `retry`; `POST /jobs` takes `sources`
      (update only; unknown names → 400). Menu **10** and the Sources page's update section (`UpdatesPanel`: **Update
      failed and unchecked (N)**, tick boxes + **Update selected (N)**, a "Not checked yet" badge; the job shows in Home's
      activity card too). Found and fixed on the way: `test_update_rebuilds_operator_summary_last` didn't stub
      `build_conformed_safely`, so every run of it rebuilt the REAL database's conformed tables (~3.5 min; it was the cause
      of the 13:41 fingerprint error, not the user's app). Tests: `test_partial_update_logs_its_sources_and_retry_lists_
      failed_and_unchecked`, `test_update_runs_only_the_sources_named`, `test_update_job_takes_sources`.
      **Update log box (same day, user asked):** under those buttons, `UpdateLog` shows the current or last web update job
      (kind update / update_report, from App's shared job): state badge (Running / Finished / Finished with N failures /
      Stopped), started time, "running for" (ticks each second) or "took … · finished …", the sources it covers (as
      picked on the page, else `result.sources`, else "Every source") and the job's log (`job.log`, kept scrolled to the
      newest line while running; Hide / Show log). Updates run from the terminal don't show here (no shared job).
    - **Map table drawer (2026-10-30, user asked):** `components/map/MapTable.js` along the bottom of Home (a "Table" tab on
      phones): the wells or facilities the map's filters keep (operators, province, formation, field, statuses; the kind
      toggle shows only the layers switched on), 100 a page (« ‹ › »), in the stepper's order until a header is clicked
      (sort; again reverses; a third time back), "Only what's in view" (the map's bbox), **Export CSV** (every filtered row,
      headers in words), Hide / a "Table · N wells" pull-up tab, drag the top edge to resize (remembered:
      `atlas.home.table`, `atlas.home.tableHeight`); the Well / Facility, Name and location cells fly to the point and open
      its details (the picked row is tinted); columns blank on every row of the page are left out (Alberta wells have no
      names). While open, the side panels and the map's controls sit above it (`.table-open`, `--table-h`). Backend:
      `map_data._filtered` (the one filter the stepper, table and CSV share), `TABLE_COLUMNS`, `table` / `table_csv`;
      `GET /map/table` (gzipped), `GET /map/table.csv`. Text sorts ignore case with empty text last (pandas 3 text columns
      aren't `object`: check "not numeric"). Test `test_map_table_pages_sorts_and_exports_what_the_filters_keep`.
      **Selection rows (same day, user asked):** the drawer's Rows switch = All filtered / In view / Selection (shown while
      a selection exists; picked automatically when one is made, back to All filtered when it's cleared; the selection
      panel's **Show in table** opens the drawer on it). Selection = `_select`'s masks (points picked + inside drawn
      areas, with the map's filters) intersected with `_filtered`; `table(..., selection=)` / `table_csv`; `POST
      /map/table` and `POST /map/table.csv` (body `TableSelection` = MapSelection + kind, page, sort, desc; shapes are
      checked: 400). Test `test_map_table_lists_a_selection`; Edge: a drawn area of 229 wells = the selection panel's 229,
      CSV 229 rows.
    - **Map cache built by the update (2026-10-30, user asked: faster loading):** `map_data.prepare()` (= `_data(report)`:
      in memory, else the saved `data/cache/map.pkl`, else built and saved; returns (built?, seconds)) is the update's step
      after the exports (`update.py` "Map", `prepare_map`; a failure is `map_cache`, the map then builds on the first
      visit). Measured on the DB copy: the step built it in 108 s (735 MB file), again 0.00 s, and a fresh process's first
      map summary took 1.2 s (it was the first visit's ~1–2 min before). Matrices on demand (mmap) not done: the production
      matrices are ~275 MB of the 745 MB in memory and the file loads in 0.7 s. Tests patch `prepare_map` (never the real
      DB's cache); `test_map_cache_prepared_once_then_ready`.
    - **Menu 2 serves the built app (2026-10-30, user asked: faster loading):** `launcher.start_app` builds the frontend
      (`npm run build`) only when `build_is_stale` (no `build/index.html`, or a file in src/, public/, package.json or
      package-lock.json is newer), then starts ONE uvicorn without `--reload` and opens http://localhost:8000; the backend
      serves `frontend/build` at `/` (`server.mount_frontend`, mounted after every endpoint, so they match first). The
      client calls `API = ""` (same address) in production, `http://localhost:8000` in development. Menu **11** = the old
      menu 2 (developer mode: reload + React dev server on :3000). **Build targets changed to the last 2 Chrome / Edge /
      Firefox / Safari versions** (package.json browserslist production): with `>0.2%` Babel rewrote MapLibre's worker
      and the built map failed with empty "Error"s (no points). Measured on the DB copy (median of 3 cold loads, built vs
      dev): page shown 0.27 vs 0.62 s, first map points 2.14 vs 2.67 s, Sources 0.37 vs 0.43 s, /map/layers 2 vs 3
      requests; every page opened in the built app with no errors. Tests: `test_build_is_stale_when_missing_or_older_than_
      the_code`, `test_menu2_builds_when_stale_then_serves_one_app_without_reload`, `test_menu2_stops_when_the_build_fails`,
      `test_backend_serves_the_built_app_next_to_its_endpoints`. `frontend/build` is git-ignored (`build/` in atlas-agent-v1/.gitignore).
    - **Side navbar (2026-10-30, user asked: layers, map filter and report panel in a compact side navbar for every
      device; the user picked "icon rail + one panel"):** `components/home/SideNav.js`: a 52 px icon rail on the left
      (Filters with a count of active filters, Layers, Report and status with a dot while a job runs) and ONE panel
      beside it (320 px, as tall as its content; the open icon again, its × or Esc closes it; remembered as
      `atlas.home.side`, Filters at first). The old floating toolbar, left status panel and Layers box are gone: the
      Filters panel stacks operators, province, type, formation + field, search, Click / Select area, the stepper and
      Clear filters; details / selection still float on the right; the table drawer stays at the bottom (rail and panel
      stop above it). Phone (<= 760 px, was 1100): the rail is a bottom tab bar (Filters, Layers, Report, Table, plus
      Details when a point is picked) and the panel a sheet above it (max 62vh); picking a point opens Details. The top
      bar is one row at every width now (its links scroll sideways) and writes its real height to `--nav-h`, which the
      rail and panels sit under. **Filters kept in step with Layers:** the Wells count follows the status ticks (as the
      stepper and the table do); the inactive / dormant wells layer follows formation and field (`map_data._layer_mask`,
      test `test_formation_and_field_filters_keep_only_those_inactive_wells`). Checked in Edge at 1400×900, 1024×768 and
      390×844: no overflow, no errors. **Dropdowns in place (same day, user asked: they spilled out of the panel):**
      MapPicker's lists (Operators, Formation, Field) open in the flow under their button, as wide as it, inside the
      panel (the panel scrolls); Formation and Field have a row each; their wrappers are divs, not labels (a label would
      turn a click in the list into a click on the button); Esc closes just the list (`preventDefault`, which SideNav's
      Esc respects). Checked: each list inside the panel (290 of 320 px; phone 360 of 390), no sideways scroll, picks work.
      **Selection in the navbar (same day, user asked):** a Selection icon (between Layers and Report) holds the
      selection's combined numbers (`SelectionPanel inNav`: no own title or ×, a Clear selection button); while a
      selection exists the icon is lit gold (`lit`) and its badge counts the drawn areas (a dot for picked points only);
      drawing an area or picking the first point opens it; with none it says how to make one, with Select area. The
      right side now holds only a picked point's details. Checked: badge 1 then 2, auto-open, Clear, phone tab.
    - **Facility markers by kind (2026-10-30, user asked: icons instead of the hollow gold square):**
      `constants/facilityKinds.js` groups the ~80 facility type names (Petrinex AB/SK, BCER BC) into 13 kinds by ordered
      keyword rules: waste, water sources (incl. brine), injection and disposal, compressors and pumps, gas plants and
      processing (incl. dehydrators, refineries, LNG), meter stations, gathering and pipeline points, tanks and terminals,
      oil and bitumen batteries, gas batteries, BC batteries (oil or gas not stated), well sites, other. On the copy's
      150k placed facilities only 91 fall to "other" (registry summaries, cycling schemes, blanks). `utils/facilityIcons.js`
      draws each kind as a gold rounded square with its Lucide icon in dark ink (SVG -> image, `fac-<kind>`, pixelRatio
      2); MapView sets each facility's `kind` and the layer's icon-image once the images load (the hollow square until
      then); size grows with zoom (0.5 at z4 -> 1.3 at z14). Layers shows the 13 kinds as a key under Facilities.
    - **Suspended and abandoned wells off by default (2026-10-30, user asked):** Home's status filter starts as
      `FIRST_STATUSES` (producing, injection / disposal, other); Clear filters returns to it and the Filters badge counts
      the statuses only when they differ from it; Layers' Show all turns every status on. Checked on the copy (BC):
      23,251 wells on opening (39,817 with Show all), the same in the stepper, table and Layers count.
    - **Database: WAL + planner statistics (2026-10-30, user asked: database optimizations):** `db_connection.
      make_engine` sets every SQLite connection to `busy_timeout` 30 s, `journal_mode = WAL` and `synchronous = NORMAL`
      (`_sqlite_settings`; a one-time switch of the file, which then stays WAL). Measured on the DB copy while a write
      transaction deleted Alberta's per-well production rows: a read waited 39.8 s in the old rollback-journal mode, 0.02 s
      in WAL. `db.optimize()` = sampled `ANALYZE` (`analysis_limit` 1000; 7.4 s on the copy, 56 tables; SQLite only) is the
      update's last step ("Database statistics", failure key `db_statistics`). Tests patch `optimize_database` (never the
      real DB) and the data fingerprint skips `-wal` / `-shm` files. **The real `metafor.db` was NOT switched yet** (the
      user's Atlas was running): it switches the first time Atlas opens it with this code. Test
      `test_sqlite_opens_in_wal_mode_and_statistics_are_kept`; 92 tests pass against the copy.
    - **BC well details fast again (2026-10-30, user: "takes so long to load when clicking"):** a BC well's details
      took 1.5–1.7 s per click (Alberta 0.28 s): `map_data._bc_events` listed the well's completion events with
      `well_id LIKE '<WA>-%'` on `well_production`, which can't use the key (LIKE is case-insensitive), so it scanned all
      ~11.5M rows (slow since AB/SK per-well rows joined the table, 2026-10-26). Now a key range (`>= '<WA>-'` and
      `< '<WA>.'`, `_bc_events_query`): 1.37 s → 0.0003 s, identical for 26 sampled BC wells; a BC well's details 0.3 s.
      Test `test_bc_well_events_found_by_key_not_by_scanning` (also checks the query plan searches the key). Also put
      back the same day: a map click opens Details (`pick`), after the user's revert; their tab had likely kept the old
      code (a single-page app reloads its data after a restart, not its code).
    - **Primary keys on every table (2026-10-30, user asked after a database review):** 14 tables had none. Natural keys
      (checked unique and never blank on the real DB first): `volumes` (province, month, operator, activity, product),
      `incidents` (incident_number), `well_licences` and `inactive_wells` (licence_number), `petrinex_ba` (position: 9 BA
      codes appear twice in the list), `petrinex_facilities` (facility_code), `facility_transfers` (month, from, to),
      `ghgrp_emissions` (id, year), `ghgrp_sources` (id, year, source), `federal_grants` (agreement_key),
      `company_identifiers` (company, type, value, source). A generated `id` for `facility_operator_history` (BCER gives
      409 facilities two periods starting the same month), `company_links` (blank BN / BA code columns) and
      `quality_checks`. `db._add_missing_keys` (run by `get_engine`, SQLite only) rebuilds an existing table with its key
      in place, rows and indexes kept, in an explicit BEGIN/COMMIT (the driver would otherwise commit the RENAME at once:
      happened once on the copy and was repaired); a repeated key is left out and counted. Measured on the 2 GB copy:
      17 s once, every row kept, then 0.01 s. **No update needed**: the real DB is migrated the first time Atlas opens it
      with this code. Writers: `db.data_columns(table)` (skips the generated id) in silver; `db.unique_rows(table, df)`
      drops rows repeating a key (last kept, counted) in silver, AER snapshots and company identifiers, so one repeated
      row in a published file can't fail a load. Also fixed: commit 1d5cab5 had moved `@lru_cache` from `get_engine` onto
      `optimize`, so every request built a new engine and re-checked every table, and a second update in one process
      skipped ANALYZE (test `test_engine_is_made_once_and_statistics_refresh_every_time`). Tests: 264 pass on the copy;
      2 data-dependent fails (staleness: the copy gained 2026-09; the export-database test).
    - **Map cache beside its database (2026-10-30, after "map is taking a long time to load"):** the saved map cache was
      one file (`data/cache/map.pkl`) for every backend, so a check server on a DB copy (DATABASE_URL) replaced the real
      database's cache and the user's app rebuilt it on its next start (~80 s measured, 13:37:21 → 13:38:43). Now
      `map_data._cache_file()`: Atlas's own database keeps `data/cache/map.pkl`; any other SQLite file keeps
      `<its folder>/cache/map.pkl`. Test `test_map_cache_kept_beside_its_database`. Open from the same look: both
      updates on 2026-10-30 (12:49, 13:09; web jobs) logged Petrinex volumes AB and SK as failed [E900] although the
      refreshed months were saved; the same AB step on the DB copy in a plain process finished with 0 failed. The
      update log keeps only the code, not the message, so the cause is unknown.
    - **3D well view PROTOTYPE (2026-11-02, user asked; client data, local only):** a client workbook (sheets
      WellSurvey, Formations, FluidLosses, StripLog, WellLog, HVFR_Gummy_per_Stage, TreatmentSummary; first one = licence
      0523679, UWI 100/12-18-034-05W5/00, a ~2.05 km Ostracod lateral) is read straight from `data/well_data/` (git-ignored)
      with `index.json` = {map well id: {file, uwi}}; nothing goes into the database yet. Backend `app/pages/well_3d.py`
      (openpyxl, cached on the file's mtime; survey X/Y taken as east/north of the surface location — an assumption to
      confirm; formation depths are MD (Ostracod C top 3,108.5 m is below the deepest TVD 2,841 m), each drawn top to the
      next top; -999.25 = blank; log kept every 1 m; porosity = mean of the strip log's cells) and `app/routes/wells.py`
      (`GET /wells/3d`, `GET /wells/3d/{id}`, 141 KB gzipped, 1.4 s first read). Frontend: a **3D well view** button next
      to More details in a well's Details (only for wells listed by /wells/3d) opens `components/map/Well3DView.js`
      (three.js **0.169.0**, MIT, loaded on demand: a 130 kB chunk, the main bundle unchanged): path tube, lateral
      coloured by Gamma / Total gas / ROP / Porosity (one blue ramp, 2nd–98th percentile), gold rings at formation tops
      (labels only 80 m+ apart), 39 frac stages as spheres coloured by proppant with hover details, a surface grid with N /
      E, orbit / pan / zoom, Reset view; **formation layers** (same day, user asked; a **Layers** chip, on by default):
      a flat translucent slab per formation from the TVD where this well enters it to where it enters the next (MD → TVD
      along the survey; at least 3 m thick), coloured sand → brown shallow to deep (`EARTH`, matching swatches in the
      formation list), with its top outline; flat because one well gives no dip. The well's meshes are put in
      three.js's translucent pass after the layers (renderOrder 2), otherwise every layer blended over the path;
      **tabs 3D / Log / Section / Data** (same day, user asked: "view the data and graph it using the standard industry
      geologists practices"; the window is titled "Well view"): **Log** = `WellLogView.js`, a composite (mud) log in SVG,
      MD down the page, tracks Formation · MD (frac stage tops) · Lithology (each 0.5 m strip-log interval as
      percentages of its described cells: SS / SLTST / SHALE / SHGY colours) · Gamma ray 0–250 API with sand / shale
      shading at a 75 API cutoff · ROP 0–100 m/h · Total gas 0–5,000 units · C1–C5 log scale 1–10⁶ ppm · visual porosity
      0–15% + show evaluation strip; scales in the header, formation tops across every track, curves averaged per
      pixel row (intervals merged per pixel on long windows), windows Whole log / 500 / 200 / 100 / 50 m, wheel and ▲▼
      to move, a hover readout (MD, TVD, curves, lithology %, porosity, show, formation) **on its own line with
      fixed-width slots** (user asked 2026-11-02: it jittered; the fields always show, "—" off the log; the depth range
      moved into the controls row; checked: one layout over 25 pointer positions); data from
      `GET /wells/3d/{id}/logs` (every 0.2 m sample + lithology intervals, 798 KB gzipped, fetched only for this tab, so
      the 3D data stays 141 KB). **Log along the lateral (2026-11-05, user asked: "horizontal and lateral"; now the
      default, Layout = Along the lateral / Vertical, remembered `atlas.well.logLayout`):** `WellLogLateral.js`: MD left
      to right (heel to toe), every track a band across the page (weights fill the height, least heights then scroll):
      well path in TVD coloured by the formation the bit is in, with a dashed line at the TVD where the well entered each
      formation (no flat layer bands: this lateral climbs ~20 m inside the Ostracod C Sand it entered lower, which flat
      bands drew as a 2 m sliver above the path), stage dots on the path; formations along MD (the 3D tab's colours and
      filter); MD axis with stage ticks; lithology stacked up its band; GR with sand / shale shading about a horizontal
      75 API cutoff; ROP; total gas; C1–C5 log scale; porosity bars and the show strip. Wheel (either direction) or drag
      moves the window, ‹ › step half a window toward heel / toe; the readout (`readoutAt`, `Readout`, now shared with
      the vertical layout, nearest sample) keeps one layout; phones get an 84 px name column with short names. Checked
      in Edge at 1400 / 390 px (:8001): whole log 3,140–5,531 m, 200 m window, drag / wheel / buttons, Vertical and back,
      no overflow, no errors. **View dropdown and stage picking (same day, user asked):** a **View** select = Horizontal
      view / Vertical view (same remembered key); **Stages** (`WellLogStages.js`): a searchable multi-pick of the 39 frac
      stages (each "Stage 45 · 3,217.2–3,277.6 m · date time"), ‹ › to the stage before / after along the hole, Clear;
      a stage's interval = its top to the next stage's top (the workbook has interval tops only; the toe stage runs to
      TD, 5,148.6–5,505 m); picked stages are tinted gold across every band / track, named at the top of the well path
      band, the window zooms to them (12% margin, at least 50 m), the readout gains a Stage field, and the pick is kept
      when switching view. Fixed on the way (both views): curves broke into dots when zoomed past one sample per pixel;
      they now join across empty pixels and break only at gaps over 2 m. Checked in Edge at 1400 / 390 px (:8001): pick
      45 → 3,210–3,283 m, › → 44, 44 + 43 → 3,263–3,388 m, Esc closes only the list, Vertical keeps the pick, no errors.
      **Section** = `WellSectionView.js`: vertical section (TVD against distance along the
      closure bearing, 16° here, with the formation layers and stages; hover a stage) and plan view (north against east
      at one scale, surface and TD marked). **Data** = each workbook sheet as a DataTable (search, filters, sorting,
      columns, CSV) from `GET /wells/3d/{id}/sheet/{name}` (StripLog 21,231 rows 1.6 MB gzipped); Excel time-of-day
      fractions shown as hh:mm. Checked in Edge at 1400 / 390 px: every tab, the 100 m window and readout, sheet
      switching, back to 3D, no errors. Side facts (TD, deepest TVD, reach, stages, proppant, losses) and the formation
      list; phones stack the side under the view. Checked in Edge (:8001, DB copy) at 1400 and 390 px: buttons, render,
      curve switch, hover (stage 45 at 3,217.2 m), Esc, no errors. No tests yet (a spike; the real workbook can't be a
      fixture). Not in Atlas yet: the standard template, the importer, database tables, sign-in. The original workbook
      also sits untracked in `atlas-agent-v1/` (move or delete it; never commit it).
    - **Parquet volume store (2026-11-05, user asked: "DuckDB and Parquet for the larger files"; plan
      `docs/superpowers/plans/2026-11-05-parquet-volume-store.md`, built in the main checkout, checked on the DB copy):**
      `well_production` and `facility_volumes` go through `backend/db/volume_store.py` only (every reader and writer):
      **parquet** = `<lake>/<table>/province=XX/<month>.parquet` (all columns, fixed schema from the Table, zstd, 10,000-row
      groups, sorted by key; read with DuckDB **2.0.0**, pyarrow 25.0.1; imports lazy) or **database** = the tables as
      before. `store_kind`: `VOLUME_STORE` if set; SQL Server / Azure SQL → database; SQLite → parquet when both lake
      folders have `_ready.json` or the database holds no rows in either table, else database (an old install keeps
      working; `data_status` adds `NOT_MIGRATED_NOTE`). `lake_dir`: `LAKE_DIR`, else beside the SQLite file (`data/lake`;
      a copy or test DB gets its own), else `data/lake`. `get_engine` creates the two tables only for the database
      store. Writes: `replace_month` (Petrinex `save_month`; file swapped in before the SQLite transaction commits, so a
      failed commit = no `loads` record = rewritten next update) and `replace_provinces` (BCER's facility volumes via
      `silver.replace`, conformed's BC well rows; new folder beside the old, then swapped); `os.replace` retried on
      Windows' file-in-use. `update_volumetric` re-downloads a month whose `loads` record counts rows but whose file is
      missing (`_months_with_files`). Reads: `read(conn, table, columns, filters {col: value | list | Range}, distinct,
      chunksize)`, rows in key order, typed like the Table; `months`, `partitions`; `query()` = the database store's
      SELECT. Readers moved: the map (cache build, months, BC facility volumes, well / facility details with their
      province, `_bc_events` by key range), Acquisitions, operator monthly + breakdowns, the Facility × month export.
      `backend/db/volume_migration.py`: **menu 12** `move_to_parquet` (WAL checkpoint, copy month by month, `verify_table`
      = rows + sum of every Float column + distinct keys per province × month, then the markers; asks before dropping
      the old tables; `VACUUM` only with free disk ≥ the file) and **menu 13** `move_to_database` (into the database in
      .env, checked, markers removed; the way back or onto a company server). Menu 7 counts lake tables from the files.
      Menu 8's export database is unaffected (`target_monthly` reads neither table). Spike on the copy: the two tables
      ~916 MB in SQLite (2,168 → 1,083 MB compacted without them) vs ~148 MB of files; SQLite → DuckDB: map full read
      21.4 → 7.2 s, Acquisitions 3.0 → 1.0 s, whole facility_volumes 10.4 → 3.7 s, 120 operators' breakdown rows 5.7 → 1.7
      s, one well 0 → 0.025 s, one facility 0 → 0.022 s. Tests: `test_volume_store.py` (both stores), `test_volume_migration.py`;
      `helpers.put_rows` / `stored`; the suite passes under `VOLUME_STORE=parquet` and `=database` (296 each). Real DB
      NOT migrated yet: run menu 12 with Atlas stopped. **Final review fixes (same day):** `store_kind` reads the lake's
      `_ready` markers on every call (any marker = parquet), so a running Atlas follows menu 12 / 13 run elsewhere; only
      "the database holds rows" is cached. Old tables kept on "n" are renamed `<table>_before_parquet` (no longer
      updated, so they can never be read or copied back as current); "y" later drops them. Rollback = menu 13 only.
      Deferred minors from the review: no duplicate-key check on the Parquet path; a future column change needs
      `union_by_name` or a rewrite; the file-in-use error is a raw WinError 5; DuckDB spills to `.tmp` in the working
      folder (set `temp_directory`); migration checks don't hash text columns; VACUUM's size printed before a WAL
      checkpoint; `:memory:` engines would use data/lake; `VOLUME_STORE=database` after the old tables were dropped shows
      empty pages without a warning; `_months_with_files` scans both tables each update on a database-store install;
      menu 13 inserts 50,000 per batch (plan said 10,000); brief gaps between BC folder renames; 0 → 0.0 in some well
      details' JSON.
    - **Updates over IPv4 (2026-11-05, user: "updating data sources is taking 40 plus minutes"):** root cause: on the
      office network IPv6 connections to gis.saskatchewan.ca (and openrouter.ai) never answer; Python tried their 4 IPv6
      addresses first, ~20 s each, so every Saskatchewan page cost ~80 s (measured 84.7 s; the source pages ~160 times) and
      `/status` waited 30 s on the quota check. Petrinex, AER and the federal sites have IPv4 only. `backend/core/network.py`
      `prefer_ipv4()` (urllib3 `allowed_gai_family` = AF_INET; applied in `backend/__init__.py` after `core.config` loads
      .env) and `http_client()` (httpx bound to 0.0.0.0, the LLM's client in `report/llm.py`); `ATLAS_IPV6=1` in .env turns
      both off. Measured: the same Saskatchewan request 84.7 → 0.43 s. Tests `test_downloads_connect_over_ipv4`,
      `test_ipv6_can_be_switched_back_on`, `test_llm_client_connects_over_ipv4`. Also fixed the same day: menus 12/13 had
      no `RUN_LABELS` entry, so menu 12 crashed with KeyError '12' before doing anything (test
      `test_every_locked_menu_option_has_a_run_label`). The user then ran menu 12 on the real DB (removed the old tables:
      1.09 GB).
    - **Map cache memory + facility and pipeline status filters (2026-11-05, user asked; plan
      `docs/superpowers/plans/2026-11-05-map-cache-memory-and-status-filters.md`, checked on the DB copy):** `map_data`
      `CACHE_VERSION` 4: `CATEGORY_COLUMNS` (fixed per frame) stored as pandas categories, `_as_text()` turns one back to
      text where it is counted or filled (value_counts would list absent categories, fillna refuses new values);
      `pipe_points.seg` int32 (lon/lat stay float64: float32 would move rounded routes); `_row_of` = a `pd.Index` made on
      first use (the 51 MB `by_id` dict is gone); the boe matrix and the 4 product matrices are saved as
      `map.<stamp>.<name>.npy` beside `map.pkl` and opened memory-mapped (`_save` returns the mapped cache; a missing file
      = rebuilt; older stamps removed when not open). Not done: an unordered read for the build (float sums would vary
      between builds). DuckDB's `temp_directory` = the system temp folder. Measured on the copy: cache in memory 785 →
      308 MB (matrices 275 MB on disk), loading the saved cache 0.2 s, a well's details 0.48 s first (pages in) then 0.24 s,
      a selection's More details 0.08 s, build 35.6 s. Status filters: `FACILITY_STATUS_GROUPS` (active, planned,
      suspended, closed, unknown) and `PIPELINE_STATUS_GROUPS` (in_service, planned, discontinued, abandoned, other) map
      the registries' raw values (AB / SK / BC; unknown values fall in the last group) to a `status_group` column built in
      the cache; `facility_statuses` / `pipeline_statuses` (None = all) go through view, stepper, table + CSV, selections,
      More details, export and `/map/pipelines` (its answer cache key too); `layers()` counts each group (all groups
      listed, 0 when none). Home's Layers panel: tick boxes under Facilities and Pipelines (at least one stays ticked,
      Show all), the layer counts follow them, the Filters badge and Clear filters include them; every group on by
      default (the map opens as before). **In the Filters panel too (same day, user asked):** the Type dropdown is
      replaced by **Layers** (`MapPicker.TickPicker`: every layer ticked on or off, the same `show` switches as Layers;
      "Reset" = `FIRST_SHOW`, which Clear filters now restores whole) and, while their layer is on, **Well status**,
      **Facility status** and **Pipeline status** lists (the same sets as Layers' ticks, counts beside each, at least
      one stays ticked); the badge counts a layer change once. Checked in Edge at 1400 / 390 px on the copy (:8001): no
      overflow, no errors. **Layers panel revamped (same day, user asked: "more intuitive, ensure it fits, quality of
      life"):** `LayerRail.js`: a top bar that stays in view while the panel scrolls ("N of 8 layers on", **Defaults** =
      `FIRST_SHOW`, **Hide all**); three groups that fold (Wells and facilities / Activity / Lines and areas, remembered as
      `atlas.map.layerGroupsFolded`), each header with "n of m on" and a Show all / Hide all for the group; a layer's
      options open only from its chevron (remembered, `atlas.map.layerOptions`, wells open at first) and a folded layer
      shows one line of what they're set to ("By status · 3 of 5 statuses", "1 of 5 statuses"); status ticks have an
      **Only** shortcut on the row under the pointer (always shown on touch screens), Show all, and for wells Default
      (`firstStatuses`); empty statuses dimmed; the 13-kind facility marker key sits behind "Marker key", in 2 columns;
      long names wrap. Every layer on: panel 1,195–1,302 → 754 px. Checked in Edge at 1400×900, 1280×720, 390×844
      (:8001, copy): every control, no overflow, no errors. **Province borders (same day, user asked):** layers
      `borders-province` / `borders-country` in MapView from the base map's own `openmaptiles` tiles (source-layer
      `boundary`, admin_level 4 / 2, maritime left out), a light neutral line (`BORDER_COLOUR` #aebbcb; the base map's own
      are a dark dashed grey) over the base map and under every Atlas layer, kept on satellite; a **Province borders**
      switch in Layers (Lines and areas), on by default (`FIRST_SHOW.borders`). **Reset to defaults (same day, user
      asked):** the Filters panel opens with "N filters changed" / "Default filters" and **Reset to defaults** (greyed
      out at the defaults; `clearFilters` now also returns the province to `FIRST_PROVINCE`, and the badge counts a
      changed province; the old Clear filters chip by the stepper is gone); the Layers panel's top bar has **Reset to
      defaults** (`resetLayers`: switches, well / facility / pipeline statuses, colour by status, dark base map; it leaves
      operators, province, formation and field alone). Checked in Edge at 1400 / 390 px (:8001). **Filters panel slimmed
      (2026-11-06, user asked):** the Layers and Well status pickers are gone from Filters (both stay in Layers); Filters
      = operators, province, Facility / Pipeline status (while that layer is on), formation, field, search, select,
      stepper; its Reset to defaults and badge no longer count layer switches or well statuses (Layers' own reset does).
      **More details as pages
      (same day, user asked: "look better, no scrolling, compact, stored on pages"):** `MoreDetails.js` is a fixed-size
      window (min(1180 px, 100%) × min(760 px, 100%)) that never scrolls, with tabs (← → when focused; the last page
      remembered, `atlas.more.page`): **Overview** (tiles, the first chart sized to the space left, the facts beside it),
      **Charts** (the chart picks, the chart filling the page, the range brush), then list pages from each section's
      `page` (well: Nearby; facility: History and wells; selection: Operators and formations, Wells, Facilities and
      incidents, Operator changes), two sections side by side or stacked when narrow (< 700 px: the facts get their own
      page, Overview = tiles only, tabs wrap). Every list fills its space and pages with ‹ › ("1–15 of 29"); operator and
      formation shares are paged bars (the backend's shares are fractions). Checked in Edge at 1400×900, 1280×720,
      390×844 on a well, a facility and two drawn selections: no element scrolls or sits outside the window, paging
      forward and back, no errors. **Per day / Per month (2026-11-06, user asked):** a Rate switch on the Overview chart
      and the Charts page (`RATES`, `atRate`, `RateSwitch`; remembered `atlas.more.rate`): every chart whose unit is
      "average …/day" (production, gas, water, flared and vented, by operator) shows the month's total = the daily
      average × the month's days, unit "…/month"; Wells reporting has no switch; the tiles stay per day. Checked in Edge
      (:8001): the demo well's Sep 2026 74 boe/day → 2.2k boe/month (73.6 × 30). **Home-wide rate + operator labels
      (same day, user asked):** `utils/rate.js` (`RATES` Avg per day / Per month, `avgAtRate` = a 12-month average × 365.25/12,
      `monthAtRate` = a month's figure × its days, `rateUnit`); one remembered setting (`atlas.more.rate`, HomePage `rate`)
      with its switch in Layers ("Production", above Base map), passed to the well hover ("28 average boe/day, last 12
      months" / "852 boe/month, average of the last 12 months"), Details (well production trend; facility trends were
      already monthly totals), Selection (latest month, sparkline, per area), the table's column ("Avg boe/day" / "Avg
      boe/month"; the CSV stays per day from the server), the production colour key (labels converted to two figures:
      Under 300 … 6,100 or more; the colours stay on the daily thresholds) and More details (props override its own).
      MapView layer `well-operator`: the current operator's name (the map summary's `operators[code][0]`, property
      `opname`) in 10 px under each well from zoom 11 (`OPERATOR_LABELS_FROM`), overlapping labels give way, same status
      filter and visibility as the wells. Checked in Edge (:8001). **Names on facilities and pipelines + ticks (same
      day, user asked):** `facility-operator` (the facility's operator, `opname` from the map summary, under its icon) and
      `pipeline-operator` (the registry's `operator_name`, else the code, along the line every 400 px, under the
      highlight), both from zoom 11 with the wells' style (`NAME_LAYERS`, `nameText`, `namePaint` in MapView); Layers'
      **Operator names** section = a tick for Wells / Facilities / Pipelines (HomePage `names`, remembered
      `atlas.map.names`, all on at first = `FIRST_NAMES`; Reset to defaults and its "at default" check include them); a
      label shows while its layer is on and its tick is. Checked in Edge (:8001). **Base map dropdown (same day, user
      asked):** the first thing in Layers = a Base map select: **Satellite (the default now, `FIRST_BASEMAP`)**, Dark,
      Light, None; remembered under a new key `atlas.map.basemap` (so every browser opens on Satellite once; the old
      `atlas.map.base` is ignored); Reset to defaults returns to Satellite. Light = the dark OpenFreeMap style's own layers
      recoloured in place (`LIGHT`, `lightPaint` by source layer / type; the positron style has different layer ids, 55 vs
      47, so it isn't swapped in), each layer's own values kept for going back (`baseLayers` now holds them); Atlas's
      pipelines, borders, grid and name labels darker on it, softer hill shading, a dark edge on well dots
      (`atlasOnGround`); None = every base layer hidden but the background (Atlas's layers alone, no hill shading).
      Checked in Edge (:8001): opens on Satellite, all four, zoomed out and in, no errors. **3D well view "not loading"
      (2026-11-06, user reported):** backend fine (/wells/3d, the well and its logs answered on :8000 and :8001; a fresh
      browser opened it on both); cause = a tab open since before a rebuild: the view is loaded on demand (React.lazy),
      each build renames its file and removes the old one, the server answers 404, and `<Suspense fallback={null}>` just
      showed nothing. Fix: `utils/lazyWithReload.js` (reloads the page once per tab session when an on-demand file fails,
      then lets the error through), used for Well3DView (the only lazy import). Checked: the chunk files 404'd once →
      one reload → the view opens. **Stacked wells chooser (same day, user: "you can't select them, it just says 2"):**
      the "2" = wells drawn on one surface point (`stacks`, the `well-stack` number from zoom 9). MapView keeps
      `stackAt` (each such well's id → every well on its point, busiest first; keyed by id because a rendered feature's
      coordinates come back rounded), the hover adds "2 wells here, click to choose", and a click on the dot or near its
      number (`STACK_PX` 18 px: the number is drawn with ignore-placement, so it can't be clicked itself) opens a small
      chooser popup (`stackChooser`, `.map-chooser` in global.css: name / licence, status, avg boe/day per row); picking a
      row closes it and opens that well (onPick); Shift+click still adds the top well to the selection. Details' "Other
      wells at this point" list stays. Checked in Edge (:8001): hover text, chooser with both wells, pick → Details,
      second click and number click reopen it, no errors. **Wells and facilities on top of each other (same day, user
      asked):** the chooser now covers every well and facility drawn within `OVERLAP_PX` (8 px) of the one clicked
      (`pointsAt`: rendered features of the visible wells / facilities layers, each once, by on-screen distance, so it also
      catches Alberta pads whose ST102 facility point and ST37 well points differ by metres); facilities first, then wells
      busiest first; `pointChooser` rows say Well / Facility with status (and avg boe/day or facility type); the title and
      hover say e.g. "2 wells and 2 facilities here, click to choose"; picking opens that well or facility. Checked in
      Edge (:8001) at the demo well's pad: 2 facilities (Bearberry single-well batteries) + 2 wells, facility picked →
      its Details; stacked wells still work. Proof: the 82-entry baseline identical to the Parquet stage's except the new
      `status_group` column (equal once it is dropped) and the new count fields. AB on the copy: facilities 28,353 active,
      89,066 suspended, 7,522 closed, 252 not stated; pipelines 168,722 in service, 2,052 planned, 47,489 discontinued,
      105,246 abandoned, 1 other.
    - **Well view: operation, stages, formations (2026-11-02, user asked):** the 3D tab gains **Operation** = Whole well /
      Drilling / Completion with a slider and ‹ ›. Drilling = the workbook's FluidLosses rows, which are a daily drilling
      record (date, start → end depth, 28 days 2026-05-23 → 06-20, 625 → 5,468 m): the path drawn to that day's depth,
      the day's interval in gold, the rest faint, no stages; a card names the day, metres drilled, fluid lost and the
      formation at the bit. Completion = the stages kept, in pumping order (date + start time, now in the stage data:
      zones 7–45, 2026-07-23 08:11 → 07-25): earlier ones as usual, the current one gold and larger with its numbers, later
      ones faint. **Stages** row: pick one (gold, details card; a click in the scene picks too), filter by pumping day and
      From / To stage number (Clear). **Formations**: Colour = Formation (one of 8 hues each, neighbours differ, none gold
      or the stage blue; layer, top ring, label edge and list swatch share it) or Rock type (mud-log colours,
      `components/map/wellColours.js`, shared with the Log tab: from the strip log's cells where it describes the
      formation, `MIN_ROCK_CELLS` 20, else words in the name: Shale / Sd / Ss / Sand / Coal, else "not described"; the
      strip log covers 3,140–5,530 m only, so Ostracod C Sand = shale 90% by its cuttings and 4 formations come from their
      names, 11 not described); a tick box per formation + All / None hides layers, rings and labels; the Section tab
      follows both. Backend `well_3d._build`: formations' `rock`, stages' `start`. Checked in Edge on :8001.
    - **Guided demo (2026-11-02, user asked: a demo using licence 0523679, companies anonymized, started from the bottom
      of the side navbar):** a **Demo** button at the bottom of Home's rail (SideNav `footer`; last tab on a phone) starts
      `demo/DemoTour.js` over every page: 23 steps (`demo/steps.js`: welcome, map, rail, Filters, Search typing 0523679,
      Details, More details, Well view 3D / Log / Section / Data, Select area (a ~4 km box around the well), its More
      details, the table, Layers with pipelines + incidents on, Report and status, then Operator Data, Acquisitions,
      Incidents, Report, Exports, Sources, end); Back / Next (← →), Play (9 s a step), Exit (Esc); a gold ring around the
      part described. Each step sets Home's whole state (HomePage's demo effects; SearchBox `preset`, Well3DView
      `tabRequest`), so any step works from any other; start resets the map to Alberta with no filters, Finish resets it
      to how it opens. **Anonymized at the API client** (`demo/anonymize.js`, `call()`): at start `prepareDemo` reads the
      map's operator list, the target list and the demo well's operator as they are; while on, every answer's company
      names and BA codes become made-up ones (same company = same fake; name fields learned as met; compact tables read
      by column name), the target list's and the demo well's companies are blacked out in free text by full name and
      distinctive first word (the workbook's treatment comments name the client), file names → client_workbook.xlsx;
      requests send the real target names back (`real`). The dataVersion gains `|demo<run>`, so every page reloads under
      the fake names, and again with the real ones after. Blocked in the demo: reports and updates (`startJob`), error
      emails, every download, Exports page links; the Report page shows no report. Numbers stay real (a large operator's
      production could still be recognised). Checked in Edge (built app :8001, DB copy): all 23 steps, page text scanned
      for the well's operator, its code and every target-list name: none; Finish brings the real names back; no errors.
    - **Point details in the side navbar (2026-10-30, user asked; revised the same day):** a picked well / facility /
      incident / pipeline / title shows in Home's side navbar **Details** panel (desktop and phone); the floating details
      box on the right is gone (map fit padding right 24). Rail order: Filters, Layers, Details, Selection, Report and
      status (phone + Table). Details is always in the rail; with nothing picked it says to select something on the map.
      **Clicking a point on the map opens Details** (`pick` in HomePage.js); other ways of picking (the stepper, links in
      panels) only light Details (gold + dot); drawing an area lights Selection (badge = areas) without opening it;
      picking a point inside the More details window opens Details. (Briefly reverted the same day when the user's tab
      still ran the old code; put back.) **Fixed 2026-11-02:** the selection's More details window required no point to
      be picked (`!picked`, left from when a picked point replaced the selection panel), so after clicking any well the
      Selection panel's More details did nothing; now it opens either way (checked in Edge: an area with and without a
      picked well, and a Shift+click selection). Closing a panel keeps the point; clicking empty map lets go of
      it. Checked in Edge at 1400 and 390 px (:8001, DB copy): stepping to a well keeps Filters open and lights Details;
      opening Details shows the well; no errors.
    - **Sources page as one screen (2026-10-30, user asked: compact, one page, dropdowns, sub side navigation,
      scrolling):** `pages/SourceInfo.js` = the Data overview's layout (App's `fixed` covers `source-info` too): a left
      list of sections (`ViewList`, now with `controls` / `label` props; each section's headline figure) and the picked
      section in a panel whose content scrolls inside (`#sources-stage`); sections Update sources (`UpdateSources`:
      buttons, log, freshness list), Update history (`UpdateHistory`: what's new + the last 10), Sources (Provider and
      Province dropdowns, provider headings stick while scrolling), Coverage of the brief (bar + matrix), Production
      numbers (CoverageNote open), Not in the data yet. `UpdatesPanel.js` now exports those two components (the combined
      default export is gone). Every section stays mounted (hidden), so ticks, the log and scroll positions survive
      switching; the pick is remembered (`atlas.sources.section`). Phone (<= 860 px): the sections are a row of tabs and
      the page scrolls. Checked in Edge (built app on :8001, DB copy) at 1400×900 and 1024×768: page = window height for
      every section, no sideways overflow, no errors; 390×844 scrolls; filters AER + British Columbia = 0 sources.
      Also fixed: a pasted command had corrupted DataPage's chip style (`alignItems: "cenpython -m pip install …"`,
      commit 41dd608), now `center`.
    - Open: SK incident volume units aren't stated; SK facilities have no published points under Petrinex IDs (the SK
      facility layer uses its own `INFRAID`); AB/SK land rights not on the map (SK PNG dispositions exist in the
      Petroleum service, layer 13); the first Update data after this takes ~20 extra minutes (backfill + ~400 MB of
      AER/SK downloads; bronze measured AER 370 MB, SK 279 MB before the incident fields were trimmed).
- **Terminal progress display (2026-10-05, user asked):** `backend/core/progress.py` `progress(label, total=None)`, a
  context manager: `.item(text)`, `.advance(n)`; no total = a spinner with elapsed time. One redrawn bottom line;
  nested displays share it (outer step › inner bar; outer shrinks to `3/11` when the line is too long); while
  active, sys.stdout is a proxy that clears the bar before printed text and redraws it after a complete line, so
  code keeps using print(). Draws only when stdout `isatty()` (silent for the web job log `_Tee`, pipes and tests;
  `ATLAS_PROGRESS=0` turns it off); a refresh thread redraws every 0.12 s. The web job log `_Tee` answers
  `isatty()` False and passes other attributes to the console (fixed 2026-10-05: transformers calls
  `sys.stdout.isatty()` when the embedding model loads, so web reports with in-situ decks stopped with E900). Used by: `update_all_sources` (steps),
  Petrinex volume months (`_download_months`, advance in `finally`), AER datasets, pipeline sources, AER in-situ
  decks (`_read_deck`), embedding (chunks of 512, replaces sentence-transformers' own bar), the report (steps +
  an LLM spinner), menu 5 exports and menu 8. Tests: a fake terminal (`_FakeTerminal` in test_app.py).
- **Decision (2026-09-28): keep the vector DB and RAG code** (now `backend/documents/`: `vector_store.py`,
  `retrieval.py`, `embeddings.py`; the embed step in `pipeline/run_update.py`) for company documents (roadmap 4). Today menu 3 still embeds
  the Petrinex PDFs, but the report doesn't search them, so `documents/retrieval.py` has no callers yet. Don't remove
  these without asking.
- Also still open from earlier reviews: steps 2–11 of the roadmap.
- The old `data/volumetric/` CSVs were deleted 2026-09-27 and the React boilerplate (`setupTests.js`,
  `reportWebVitals.js`, `web-vitals`) on 2026-09-28; the database is the only store for structured data.
- `langchain` (agents) is no longer a dependency; `langchain-core`, `-openai`, `-community` (PDF loader) and
  `-text-splitters` remain, plus `openai` (imported directly).
- Frontend layout (split out of the single `App.js`, 2026-09-29): **top navigation bar** (no sidebar),
  `frontend/src/`: `App.js` (TopNav over the page), `pages/ControlPanel.js` (the page's state), `components/`
  by feature (`layout/TopNav` + `layout/SectionNav`, `status/` (`StatusBand`, `ExportsCard`), `run/ReportComposer` +
  `JobCard`, `report/OperatorTable` + `SourcesList`, `data/` (the Data overview's charts and panels), `common/Card` + `Button`),
  `hooks/` (`useStatus`, `useJob` polling), `api/client.js` (all backend calls, `API` URL), `constants/`
  (`operatorFields.js`, which a backend test compares with `prompt.py`; `actions.js`), `utils/format.js`,
  `styles/theme.js` (palette `C`, font, shared styles `ui`) and `styles/global.css`. Inline style objects: shared
  ones in `theme.js`, the rest next to each component.
- **Redesign (2026-10-02, user asked: modern, less text, info icons, easy navigation):** `common/InfoTip` (an ⓘ that
  shows a section's explanation on hover, focus or tap; Esc/click-away closes; flips left near the right edge; a
  120 ms fade, none with reduced motion) used by `Card` (`info` prop) and tiles; long explanations moved into tips.
  Control panel: a sticky `SectionNav` under the top bar (buttons, not `#` links, since the hash picks the page;
  marks the section in view; Activity shows a Running / N failed badge), four status `Tile`s, operators and Run side
  by side, the job log folded once finished, `ExportsCard` (all / target list × operators / companies). (**Control panel
  redesigned 2026-10-07, user asked: "interesting but concise":** `status/StatusBand` = one card in three parts with
  hairline dividers: Data (green/gold dot, "Through <latest volume month>", warnings, built time, and the **Update data**
  button right there), Free requests (remaining of 50 + a meter bar, red when ≤ 10%, reset time), Dataset (operators,
  company groups, targets); `run/ReportComposer` = "New report": one slot card per operator (numbered, ×
  to remove, dashed when empty), the target list as compact toggle chips with search / Default / Clear, delivery (Email it
  + recipients), then **Write report** (primary) and **Update + Report** (renamed 2026-10-12), each with its request cost (time
  estimates removed 2026-10-12, user asked). The composer sits
  beside the Activity `JobCard` when a job exists, else full width. No section bar on the control panel (removed the
  same day, user asked; the Report page keeps its own `SectionNav`). Starting an action still scrolls to Activity.
  `OperatorPicker`, `RunPanel`, `StatusTiles` and `Tile` removed (unused). Checked at 1400/420 px, and with a mocked
  finished job (Playwright route, nothing run).) **Simplified 2026-10-12 (user asked: no unnecessary text, an even layout,
  a footer on every page):** no info tips or explanatory lines on the control panel; `StatusBand` parts share one layout
  (`Part`: label, figure, one line, a bottom row pinned to the bottom: Update data / the meter / target count; data
  warnings show as "Needs an update" with the full text in its title); New report and Activity are always two equal
  columns of the same height (`JobCard` with no job = an empty "Activity" card; its log is always shown and fills the
  card); Exports' three panels show counts only. `layout/Footer.js` (in `App.js` under every page; the shell is a
  full-height column): "Atlas by Chirality Research" and "Data: Petrinex © Government of Alberta · AER · Government of
  Canada" linking to Data sources (Petrinex's terms ask for the Crown copyright acknowledgement). Checked at 1400/420 px
  with and without a mocked job: both cards 451 px, status parts 140 px with aligned bottom rows, no overflow. Sources page
  ("Data sources" in the nav): one-line intro with About in a tip, provider filter chips, compact cards (name,
  provider, summary, citation IDs, links; details in the tip), gaps as chips with tips. Narrow screens (≤640 px): the
  top bar scrolls away, the section bar sticks at the top, the logo hides (CSS in `global.css`). Checked with
  screenshots at 1400 and 420 px (no horizontal overflow).
- **Report page (2026-10-02, user asked: the report on its own page, not in the control panel):** `#/report`
  (`pages/ReportPage.js`, between Control panel and Data sources). `App.js` now holds `useStatus` + `useJob` (passed to
  `ControlPanel` as `statusState` / `jobState`) and `lastReport` (the last finished report job's result, kept when a
  later update replaces the job; a page refresh brings it back only while it is the server's latest job). The page:
  header (operator names, finished time, emailed to, data note, Print or save as PDF), its own `SectionNav`, cards for
  Summary, Operators (table) and each upper-case report section (`splitSections`: `##`/`###` headings in capitals),
  Sources; an empty / "being written" / failed state links to the control panel. Top bar badge "New" until opened,
  "Writing" while a report runs (`TopNav badges`); the job card shows "Open the report". `ReportCard.js` removed.
  Print CSS in `global.css` (`.no-print`, black on white). Checked with screenshots at 1400 and 420 px (a saved
  answer fed in via Playwright routes; no request). `split_answer` now puts a space before each 【ID】 citation.
- **Data page (2026-10-05, user asked: a tab with a production time series per target; tab renamed "Data overview" the
  same day):** `#/data`
  (`pages/DataPage.js`, between Report and Data sources), fed by `GET /data/production?target=` (server.py:
  `compute_monthly` for that target, ~0.4 s; rows month × province with days, oil, condensate, gas, water, boe/d,
  liquids share). Operator dropdown (the target list from /status), province chips (only when the group reports
  in both), measure chips: production boe/d stacked oil/condensate/gas (bbl/d and gas at 6 Mcf = 1 boe) or oil m³,
  gas 10³m³, water m³ per month as single lines (one y-axis only: no dual axis). Three tiles (latest boe/d, vs a
  year earlier, liquids share), a show-as-table toggle. `components/data/TimeSeriesChart.js` = dependency-free SVG
  (stacked areas or a line, crosshair + tooltip listing every series, arrow keys, ResizeObserver width). Colours
  from the dataviz skill's validated categorical order (blue #3987e5, aqua #199e70, orange #d95926) on the chart's
  own darker surface `C.header` #333333, where all clear 3:1 (on the #454545 panel they don't). Also fixed: on
  phones the four top-bar tabs scroll sideways (`.topnav-links`) and the current tab scrolls into view. Checked
  with screenshots at 1400 and 420 px, no console errors, no horizontal overflow on any page.
  **Revised the same day (user asked):** no stacked chart: plain lines with a marker on every month (production view:
  Total boe/d as a neutral #d9d9d9 reference line + oil, condensate, gas; Oil shown in bbl/month = m³ × 6.2898);
  zoom = Range presets (All, 3 years, 2 years, 12 months, 6 months) and drag across the chart (`onZoom`, a gold
  selection while dragging; Reset zoom); month ticks adapt to the width (every 1/2/3/6 months, or years); the y-axis
  fits the data when every value is > 35% of the max (lines may start above 0), tick labels as precise as the step;
  the table follows the range. Fixed: a hover index from before a zoom crashed the chart (blanked the app):
  `components/common/ErrorBoundary.js` now wraps each page in App.js. Ranges now also include 1 year and 3 months.
  **Compare vs last month (same day, user asked):** Compare chips = Values / Change vs last month / % change vs last
  month (`COMPARE`, `vsLastMonth` in DataPage.js). Changes are worked out on the full series, then cut to the range,
  so the first month shown still compares with the month before (only Jan 2022 has none: "—"). Change views always
  include 0 (`includeZero`; the zero line `ZERO` #7a7a7a, 1.5 px when negatives show) with signed ticks
  (`tickFormat`); the tooltip adds a column (`detail`): "+x% vs last month" next to values, "of N" next to changes.
  A "vs last month" tile compares the latest boe/d with the month before (per day, so short months don't look like
  drops; monthly totals such as Oil bbl/month do dip in February, which the card's info tip says).
  **Table export (same day, user asked):** under the open table, **Export table (CSV)** saves exactly what the table
  shows, in the browser (`saveCsv`, no backend call): month, province and each series for the months in range,
  oldest first, values unformatted (1 decimal, % to 2), headers name the comparison; file
  `<target>_<measure>[_change|_pct][_<province>]_<first>_<last>.csv`. Beside it, **All monthly columns (zip)** =
  `downloadMonthly(target)` (the operator's monthly + by facility type + by area files from `/export/target_monthly`).
  `DownloadIcon` moved to `components/common/` (shared with ExportsCard).
  **Rate (same day, user asked):** Rate chips Per day / Per month (`RATES`, default per day) apply to every measure
  (`chartFor(measure, rows, rate)` returns the title, unit and lines): per day = the month's total ÷ its days, per
  month = the total (February dips). Measures are Production (boe), Oil (bbl), Gas (10³m³), Water produced (m³);
  units are spelled "/day" (not "/d") on this page. Petrinex has monthly totals only, so "per day" is labelled as the
  month's average daily rate ("Per day (average)", titles "…/day, monthly average", the latest-month tile "daily average").
  **KPI tiles follow the picks and are grouped (same day, user asked):** 8 tiles in 4 titled groups (`TileGroup`, two
  groups per row, one on phones), all in the chart's unit and rate for the province and range shown: **Latest month**
  (or "Last month shown" when zoomed) = the main line (Total production, or the measure) + a companion (`companion`:
  Oil in average bbl/day, or Total production when Oil is the measure); **Change** of the main line = vs last month and
  vs a year earlier (looked up in every month, so they work at the start of a range); **Range average** = the same two
  lines (range total ÷ its days per day, ÷ its months per month); **Mix** = the measure's ratio (`ratioFor`: liquids /
  oil / gas share of boe, or water-oil ratio) for the month and over the range (on the range's totals). Compare modes
  change the chart only; tiles show values. **Gas tile (same day, user asked):** Latest month also shows Gas (`gasLine`)
  in average 10³m³/day or 10³m³/month with "≈ N MMcf/day|month" under it (`MCF_PER_E3M3` 35.3147), left out when Gas is
  the measure; a group of 3+ tiles spans the whole row (`TileGroup`: `groupWide`, tiles wrap on phones). **Range
  average moved to the top and gained Gas (same day, user asked):** order is Range average, Latest month, Change, Mix;
  the range's Gas tile is in boe (`gasRangeBoe` = range gas × 35.3147 ÷ 6, "average boe/day" or "boe/month") with
  10³m³ and MMcf under it (the latest month's Gas tile is still in 10³m³). **boe verified (same day, user asked):** every
  boe in Atlas = (oil + condensate) m³ × 6.2898 + gas 10³m³ × 35.3147 ÷ 6 (6 Mcf : 1 bbl, the convention in company
  reports): `DataPage.js`, `step5_monthly/monthly.py`, `step4_summaries/operator_summary.py`, `report/sections/` (the last two from `backend/core/metrics.py`). Recomputed from raw `volumes` for all 41 targets × 5,600 month-province rows: backend and page match within
  0.0002% (beyond the 0.1 rounding). Every Total production tip and the coverage note say boe is an energy
  equivalence, not a value equivalence (`BOE_NOTE`). **Gas is never shown as barrels (same day, user asked):** both
  Gas tiles (`GasTile`) headline the volume in 10³m³ with "≈ N MMcf · N boe as oil equivalent" under it; the production
  chart's gas line is "Gas as oil equivalent (average boe/day)".
  **Coverage note (same day, user asked after checking Atlas against company reports):** `components/data/CoverageNote.js`
  on the Data page (summary always shown, "Details and sources" toggle) and open on the Data sources page, from
  `PRODUCTION_COVERAGE` in `constants/sources.js` (included / not included / how to read; each statement cites a
  document link or "Atlas"; no company names, the target list is confidential). Verified 2026-10-05 against fetched
  sources: Petrinex learning aid (units; the file "excludes Waste Plant and Oil Sands volumetric reporting", in-situ
  facilities still appear), AER ST98 2025 (Alberta crude oil 547.7 + in-situ 1,950.0 = 2,497.7 thousand bbl/d vs
  Atlas 2,484.7; mined 1,768.1 not in Atlas), Q2 2026 company reports (two companies' thermal/heavy oil within ~1%;
  their reported gas did not match Atlas's raw gas, reason not established; NGLs and mining not in Atlas).
  **Redesign (2026-10-07, user asked: "a more interesting design"):** top filter row = Operator, Province, Rate, Range
  (Show and Compare moved into the production chart's card, the only thing they affect). Then: `OverviewHeader`
  (operator, company group, BA codes, provinces, months; ONE hero figure = Total production in the last month shown,
  52px, province named in its caption, changes vs last month / a year earlier with ▲▼ in neutral ink, 12-month
  `Sparkline`); `KeyFigures` table (rows Total production, Oil, Condensate (hidden when none), Gas (with ≈ MMcf · boe
  sub-line), Water produced; columns last month shown, vs last month, vs a year earlier, range average, trend over the
  range) replacing the 8 tiles, plus `MixBars` (oil / condensate / gas share in boe, latest month and range, 2px gaps);
  the production chart; then panels in two flex columns (areas + activity | water + flaring) from
  `components/data/OverviewPanels.js`: `AreaPanel` (top 10 areas + "Other" without a bar, `BarList`, from the new
  `GET /data/areas?target=` = `compute_breakdowns` by area, compact rows [month, province, area index, boe in the month,
  facilities], ~5 s first time for the largest target, cached in `_area_cache` keyed on the operator summary's
  built_at; areas sum exactly to the total, checked for CNRL Aug 2026), `WaterPanel` (produced / injected / source water,
  water per boe, steam-oil ratio when steam > 0), `ActivityPanel` (`ColumnChart`: wellbores spudded, facilities bought
  above / sold below the zero line, AER releases (Alberta only; SK says so)), `FlaringPanel` (flared / vented / fuel +
  (flared + vented) ÷ gas %). `/data/production` rows gained water_injected/steam/source water, flared/vented/fuel and
  the event counts. Shared factors and formats in `components/data/units.js`; `TimeSeriesChart` takes `height` and
  exports `monthTicks`. Checked at 1400 and 420 px (CNRL all provinces; Cenovus Saskatchewan 1 year per month: 3,968,128
  boe/month in Aug 2026), no console errors, no page overflow (the key-figures table scrolls inside its card on phones);
  tests 127 pass (the data-page test covers the new columns and /data/areas). GasTile/TileGroup/ratioFor removed.
  **Key figures revised after a design critique (same day, user pasted it):** `Sparkline` is zero-based by default (heights
  compare across rows), draws a faint range-average line, labels the first/last month and shows "Mon YY: value" on hover
  in its own date row; `KeyFigures` columns = latest month (gold "preliminary" badge when it's one of the 2 latest data
  months) · vs last month · last 3 months · vs a year earlier (last 3 months vs the same 3 a year before) · range
  average · trend; every change = % (coloured, ▲▼ 12px) over the absolute change (e.g. "−135 bbl/day"); visible colour
  legend and caption (per day definition, preliminary, the 3-month comparison); rows: Total (no longer highlighted),
  **Liquids (oil + condensate)** (shown when condensate exists), Oil, Condensate, Gas (≈ MMcf · boe sub-line, brighter
  text), **Water produced in bbl** with its water cut (water ÷ (water + oil + condensate)); `MixBars` titled "by energy
  content (boe)" with a visible note that 6:1 is energy, not value (Atlas has no prices: no value split), shares under 1%
  listed in text "(too small to draw)" with no swatch. Hero: "· preliminary" in its caption, changes with absolute values
  (vs last month; last 3 months vs a year earlier). Card aside names the operator's actual provinces. **Explanations
  moved into info boxes (same day, user asked):** the per-day / preliminary / 3-month caption and what "favourable"
  means are in the Key figures ⓘ (the visible legend is just "▲▼ favourable · ▲▼ unfavourable"); the energy-not-value
  note is a ⓘ beside the mix title (`MixBars` `info`); Activity's "Alberta releases only" line removed (its ⓘ says it),
  Saskatchewan's empty-chart line kept. **Then removed altogether (same day, user: "no need to overexplain the features
  in the frontend, explain them in our conversation"):** the Data overview has no ⓘ boxes or explanatory hints (hero,
  Key figures, product rows, mix, chart, panels, button titles, "drag to zoom" all gone); labels, units, legend,
  preliminary badge and the province note stay. Converted gas is labelled "BOE": chart line "Gas (BOE, average
  boe/day)", mix "Gas (BOE)", mix title "Production mix (BOE)"; the gas row/tiles with MMcf are unchanged.
  **Pie on Where it's produced (2026-11-06, user asked):** `components/data/PieChart.js` (SVG pie + legend with each
  share + a hover / focus readout "name value unit · share"; 2 px gaps in the panel colour; slices under 0.5% not drawn)
  beside the bars (`views.js` areas: wraps under on narrow screens; `flow: true` so a phone shows both at their natural
  height). Slices = the operator's 5 largest areas over ALL its months (`ctx.areaRank` = `areaTotals` on every row, in
  DataPage), so an area keeps its colour whatever range is picked, + "Other" (the rest of the range); colours = the
  dataviz order blue, orange, aqua, yellow #c98500, magenta #d55181 (validated on the panel #171f2b: all pass, orange ↔
  yellow ΔE 8.4 under protan, so the legend names every slice), Other #6b7686 (3.6:1). The dataviz skill prefers a
  segmented bar over a pie; built as a pie because the user asked for one, the bars stay. Checked in Edge at 1400×900,
  1280×720, 390×844 (CNRL: Leismer 9%, Moore 9%, Devenish 8%, Northern Montney 6%, Brintnell 5%, Other 63%; same
  colours on 1 year), no overflow, no errors. **Renamed "Production by area"** (2026-11-06, user picked it over a
  second "Production"). **Show on map (same day, user asked):** a **Show on map** button in Operator Data's bar, and
  every area row / pie slice / legend row in Production by area (BarList and PieChart items take `onClick`, Enter too,
  title "Show on the map"): App's `showOnMap(request)` stores `mapRequest` {targets, province, area, at} and goes to
  `#/`; HomePage applies it once per `at`: operators = that target, province (All → every province; an area → its
  province), formation and field cleared, Filters panel opened; an area becomes the Field filter when the map's field
  list for that operator has the name (case-insensitive, applied when the new /map/layers arrives; Saskatchewan pools and
  township areas have no field, so the map shows the operator and province only). Checked in Edge (:8001): ARC Resources
  → map ARC, all provinces; Kakwa (AB) → ARC, Alberta, field Kakwa, framed. No errors. **Bar hover card (same day,
  user asked: no expanding rows):** `BarList` no longer adds a detail line under the hovered row; a card
  (`role=tooltip`, position fixed, pointer-events none, 260 px, kept inside the window) beside the pointer, or under a
  focused row, shows the area, value + unit and share, the item's `detail` lines (an area: province, its rank "number 3
  of 575 areas in <range>", reporting facilities in the latest month; Other: how many areas, their facilities) and
  "Click to show it on the map". Checked in Edge at 1400 / 390 px (:8001): rows don't move, the card follows, stays on
  screen.
  **Active wells tile (2026-11-05, user asked):** the Summary view's KPI row = "Active wells · current status" =
  producing + injection / disposal wells of the target's group in the province picked, with the split under it, from
  `GET /map/layers?target=&province=` `counts.statuses` (one per licence, statuses as the map's `_status`; the same
  number Home shows for that operator); "…" while loading, "—" if it fails. Checked on the copy for one target: All
  54,097, Alberta 42,549, BC 1,773 = the map's counts.
  **Simplified 2026-10-12 (user asked: concise KPIs, no clutter):** header = operator name, one muted line (company
  group when its name differs · N BA codes), Export CSV, and the hero (Total production · <month>, value, ▲▼ % vs the
  previous month and vs the same month a year earlier, 12-month sparkline); no "Data overview" label, province/month
  chips or "last 12 months" label. Key figures = 5 columns: <month> (preliminary badge) · vs last month · vs a year
  earlier (**now the same month a year earlier**, was last 3 months vs the same 3 a year before; the Last 3 months column
  is gone) · range average · trend; changes show % only (absolute change in the tooltip); rows Total, Oil, Condensate
  (when any), Gas (≈ MMcf under the month's value), Water produced (water cut under it); the Liquids row, the colour
  legend and the card's range caption are gone. Mix rows "<month>" and "Range", shares under 1% as "<1%". Removed: the
  note under the province chips, the chart's source line and range aside (Reset zoom stays), the CSV caption.
  **Export CSV in the header (same day, user asked):** `OverviewHeader` takes an `action`; the Data overview passes an
  **Export CSV** button (`exportMonthly` in DataPage.js, in the browser from the loaded `/data/production` rows, no backend
  call): the operator's whole series, oldest month first, a row per month for All + each province, 24 columns (volumes
  in m³/10³m³ as reported, plus bbl, MMcf, gas boe, total boe, average boe/day, liquids share, water, steam, flared,
  vented, fuel, wellbores spudded, facilities bought/sold, AER releases); file
  `<operator>_monthly_production_<first>_<last>.csv`. Checked: CNRL 168 rows, Aug 2026 All 903,284.6 boe/day, oil
  16,178,890.2 bbl (521,900/day), AB 882,194.5, SK 21,090.1 (match the earlier checks).
  **Sticky filter bar (same day, user asked):** the Operator / Province / Rate / Range row is a full-width bar
  (`className="section-nav data-filters"`, so it sticks at 60px under the top bar, at 0 on phones, like the control
  panel's section bar), its content at the page width, compact chips; on phones (global.css `.data-filters`) no labels
  or notes, one sideways-scrolling row per filter (bar 145px; 81px on desktop). Show/Compare stay in the chart card.
  **Changes coloured by meaning (same day, user asked):** `changeColor(value, upIsGood)` in `units.js`: green `#9BE39B`
  when the change is in the operator's favour, red `#FFA097` when against (lightened from the theme's #FF8A80, 4.2:1, to
  pass 4.5:1 on the panel and the highlighted row), grey when |change| < 0.05%; always with the ▲/▼ glyph. Production
  rows (and the hero) are `upIsGood`; Water produced is not (more water to handle = red). Key figures' info tip says so.
  **Province filter always shown (same day, user asked):** All / Alberta / Saskatchewan are always listed; a province
  the operator's group has no volumes in is greyed out and struck through (`Chips` `disabled` + `disabledTitle`
  tooltip), and a note under the chips says "Data in Alberta only (none in Saskatchewan)" or "Data in Alberta and
  Saskatchewan". Switching to an operator without the selected province falls back to All.
  Every per-day unit reads "average …/day" (`u()` in `chartFor`: titles, legend, tooltip, table and CSV headers, tiles);
  per-month units read "…/month". Tile headlines put the unit in smaller type (`headline`, `s.tileUnit`). The table CSV's file name includes `per_day` / `per_month`.
- **Data sources page redesigned (2026-10-07, user asked: "a much more interesting design"):** `pages/SourceInfo.js`
  (gets `status` from App for freshness). Header band (title "Where every number comes from", 11 sources, 4 providers,
  a segmented bar of the brief's 11 variables: covered / partial / limited); **Coverage of the brief** =
  `components/sources/CoverageMatrix.js` (brief variables × sources grouped by provider, a gold dot where a source feeds
  a variable, status chip ●/◐/○ and a note per variable, row/column hover highlight; the variable column is sticky
  and on phones 140px without notes, `.matrix-var` / `.matrix-note` in global.css); **The sources** = provider and
  province filter chips, then per provider a heading with its count and `components/sources/SourceRow.js` rows (name,
  province badges, freshness with a green dot matched from /status's data note via each source's `fresh` prefix (none for
  in-situ decks), summary, "Feeds: …", citation IDs, links, Details expands contains/used for/updates/notes in place);
  then the coverage note (open) and "Not in the data yet" as cards with where each could come from. `constants/sources.js`
  gained per source `short`, `feeds` (brief keys) and `fresh`, plus `BRIEF` (11 variables, status, note: keep in step
  with the status line above and NOT_IN_DATA). `SourceCard.js` removed. Checked at 1400/420 px; the sources URL test passes.
  **Simplified 2026-10-12 (user asked: less text):** header = "Data sources" + the figures (no tagline, lead or ⓘ); the
  matrix has no aside or ⓘ and each variable's note is its row's tooltip (column 260px); "Sources" rows drop the
  "Feeds:" line (the matrix shows it) and the card's ⓘ/count; the coverage note starts folded (its 3-line summary
  shows); "Not in the data yet" = chips, each one's possible source in its tooltip. Page 3,320 → 2,317 px at 1400.
- Pages (2026-09-29): **Control panel** (`#/`) and **Source info** (`#/sources`: "About Atlas", one card per
  data source from `constants/sources.js` with site/file links, and what's not covered yet). Navigation is by
  the address hash (`hooks/usePage.js`, `constants/pages.js`), no router library; Back/Forward work. The control
  panel stays mounted while hidden, so a running job, the chosen operators and the last report survive a page
  switch. A new page = an entry in `constants/pages.js` + a file in `pages/` + a line in `App.js`. A backend test
  checks `sources.js` links every URL the reports cite (Petrinex PDFs and volumetric page, AER landing pages):
  update both when a source changes. The AER inactive-well citation still points at the XLSX itself; its
  Directive 013 page (verified) is only used on Source info.
- Web UI is branded **"Atlas by Chirality"** in the style of chiralityresearch.org: grey `#525252`, gold
  `#FFD757`, white text, square corners, palette `C` in `frontend/src/styles/theme.js`. Font is Roboto
  Condensed (npm `@fontsource/roboto-condensed`), a free stand-in for the site's licensed Univers Condensed —
  don't copy the Univers files. Logo/favicon are in `frontend/public/` (the logo is the site's animated GIF,
  chosen by the user).

## Roadmap (agreed order)
**Done:** real reports verified (2026-09-27/28), tests in the repo, leftovers removed, chat agent removed,
Petrinex rows in SQLite with stable citation IDs, web control panel with operator picker and recipients
(2026-09-28). Step 1, Petrinex flare/vent/fuel (2026-09-28, `_emissions_evidence` in `evidence.py`: gas only,
share = (flared + vented) ÷ gas produced, same-months change skipped under 1,000 10³m³). AER Well Licence List, FIS incidents and Inactive Well List (2026-09-27, `aer.py`: add a dataset
by adding a `DATASETS` entry, a parser and a table).

**To complete the brief** (agreed 2026-09-28): 9 more sources plus the dataset. Build in this order, one at a
time, each verified (tests, baseline comparison, a real report) before the next. Reports stay at **1 LLM
request**; everything below is computed in Python.

How each step fills the dataset's missing columns: "Filling the `operator_summary` gaps" below the table.

| Step | Work | Fills | Notes |
|---|---|---|---|
| 1 | ~~**Petrinex flare/vent/fuel** from the existing `volumes` table~~ DONE 2026-09-28 | Emissions performance | Indicators, not measured emissions |
| 2 | **Company IDs** (was "`operators` name table"). **Steps 1–2 DONE 2026-09-30**: `companies` + `company_identifiers`, the review file with 102 candidates; waiting for the user's review. Then step 3 (gold by company group) and step 4 (report through companies, fixes facility name matching and multi-code operators) | Matching for every name-keyed source; M&A roll-up | See "Company IDs" below |
| 3 | ~~**ECCC GHGRP facility data**~~ **DONE 2026-09-30** (first version: exact-name links only, so subsidiaries such as Cenovus FCCL are missing until step 2) | Emissions performance | Checked 2026-09-29. Rows without an emission source (facility total only, 27 in Alberta) are dropped from `ghgrp_sources`. open.canada.ca dataset `a8ba14b7-7f23-462a-bdbb-83b0ef629823`; files on ECCC Data Mart, listed by `data-donnees.az.ec.gc.ca/api/path_contents?path=/substances/monitor/greenhouse-gas-reporting-program-ghgrp-facility-greenhouse-gas-ghg-data`, fetched by `…/api/file?path=…` (no key, ~6 s each, `If-Modified-Since`/ETag → 304). Two CSVs: by gas 2004–2024 (11 MB, 20,685 facility-years, 82 cols) and **by source 2022–2024 only** (10 MB, long format: `Emission Source` = flaring, venting, fugitive, stationary combustion, on-site transport...). **UTF-8 with BOM** (read `utf-8-sig`), bilingual headers. Has company legal/trade name and **CRA Business Number** (always filled). Annual (published ~July). Alberta oil & gas (NAICS 211/486) 2024: 561 facilities, 113 companies, 106 Mt CO2e; only facilities over the reporting threshold. Name match to Petrinex operators: 83 of 112 exactly (after suffix clean-up), but only 50% of CO2e: the big misses are subsidiaries/partnerships (Suncor oil-sands LPs, Cenovus FCCL, ConocoPhillips Surmont, Fort Hills), midstream, "&"/"and" → needs step 2's aliases. OGL-Canada; Easy |
| 4 | ~~**Federal Grants & Contributions**~~ **DONE 2026-09-30** (POST with all ~1,300 name variants = 1 request, ~5 s; employment programs flagged `relevant = 0`; some agreements have no program name or title) | Technology + emissions initiatives | Checked 2026-09-29. Querying every GHGRP reporter's name pulled in utilities and municipalities (61% linked): only GHGRP names already linked to an operator are queried. open.canada.ca datastore API (resource `1d15a62f-5656-49ad-8c88-f40ce689d831`), 1.33M agreements, updated quarterly; full CSV is 2.3 GB, so use the API. **Full-text `q` search is refused** (over 100k rows): only exact filters; `filters={"recipient_legal_name": [list]}` works (40 operators, 80 name variants → 1 call, 2.6 s, 45 rows for 16 of the 40). Names are in UPPER or Mixed case: query both. `recipient_business_number` 52% filled, formats vary (`897686440` / `897686440RT0001`). Amendments: same `agreement_number`, rising `amendment_number`, and `agreement_value` is the **amended total, not the change** → keep the highest amendment per agreement (never sum). Filter programs (keep e.g. Emissions Reduction Fund, Energy Innovation Program, Clean Fuels, Green Industrial Facilities; drop Canada Summer Jobs). OGL-Canada; Easy |
| 5 | **Dataset**: `operator_summary` (one row per operator, dated) + export. **First version DONE 2026-09-29** (built before step 2 at the user's request): 612 volumetric BA codes, 51 columns, rebuilt at the end of menu 3, CSV export = menu 5 | The brief's deliverable | Still open: report evidence reading from it (needs an evidence baseline; facilities are counted by `operator_ba` there but matched by name in `evidence.py`), M&A roll-up once step 2 exists, Excel export if wanted (web-panel CSV button DONE 2026-09-29). Later: long `facts` table for document variables, `reports` archive, batch reports |
| 6 | **AER ST37 well list + ST103 code lists** | Producing areas/formations (+ producing vs. suspended wells) | 184 MB zip, monthly; formation code = pool code // 100; names only, so join on licence number to `well_licences`; first check whether Petrinex has an easier well-level file; Medium |
| 7 | **ERA funded projects** | Technology + emissions initiatives (detail) | eralberta.ca WordPress API (422 projects), recipient/funding only on HTML pages; licence wording differs between ERA's Open Data Licence and site terms, so internal use only; Medium |
| 8 | **Alberta Emission Offset Registry** | Emissions initiatives (actual projects) | alberta.csaregistries.ca "Export Registry" XLSX via form postback (fragile); 417 projects; misses aggregator-run projects; CSA terms, internal use; Medium |
| 9 | **Company documents (the RAG part)**: annual/sustainability reports, investor presentations, vendor case studies, in a drop folder per operator | Operational priorities, technology, emissions initiatives/targets, acquisitions | Index with the kept vector pipeline, tagged by operator; Python retrieves a **capped** number of passages per operator × topic; SEC EDGAR's open API can feed cross-listed operators' filings; **never automate SEDAR+** (terms forbid it, bot protection) |
| 10 | **Public announcements** (company press releases/news) | Acquisition activity (deals), priorities | Drop folder or company news pages; Medium |
| 11 | **Job postings** from operators' own careers sites (Workday JSON, e.g. Cenovus, Whitecap, Strathcona) | Technology signal | One request per operator per run; **never Indeed/LinkedIn** (terms forbid it); Job Bank open data has no employer names; Medium |

### Filling the `operator_summary` gaps (analysed 2026-09-29; items marked NEW are proposals, not yet agreed)
Coverage today, for the 398 operators producing in the latest 12 months: production, weighting, water,
flaring/venting, facility counts, licences, releases and inactive wells are filled. Missing or partial:
producing areas/formations, acquisitions, technology/emissions initiatives, priorities, measured emissions,
producing (vs. licensed) wells, pipelines, M&A roll-up. 12 producers have 0 facilities and 23 have 0
licences under their own BA code (probably held under a partner's or predecessor's code: check with step 2).

**A. From data already stored (NEW, small, 0 new sources):** add to `operator_summary`: facilities by other
statuses (suspended...); inactive wells by AER risk class; releases in 5 years split pipelines/wells/facilities
and the largest liquid release in 12 months (same rules as `_aer_evidence`); data-date columns (volumes
through, Petrinex lists retrieved, each AER dataset retrieved, from `loads`). Optional: include the ~1,200 codes
with facilities or licences but no volumes (midstream, water disposal), with a flag.

**B. Petrinex volumetric at facility level (NEW; verified 2026-09-29 on the 2026-07 file):** the monthly CSV
also has `ReportingFacilityID`, `ReportingFacilitySubTypeDesc` (e.g. "IN-SITU OIL SANDS", "CRUDE OIL MULTIWELL
PRORATION BATTERY"), `ReportingFacilityLocation` and township/range/meridian columns, which `_summarize` drops. A
second table (e.g. `facility_volumes`: month × facility × operator × activity × product for PROD/INJ/FLARE/VENT/FUEL,
plus subtype and location) would be ~53k rows/month, ~3M rows for 56 months (`volumes` is 0.7M). It fills:
producing **areas** (production by township/range and by facility subtype); **acquisition activity**
(facilities whose reporting operator changed between months = transfers: from whom, to whom, when, how much
production moved); successor evidence for step 2; producing-facility counts. It needs a one-time re-download of
all 56 months (the unchanged-fingerprint skip would otherwise skip them). Keep `volumes` unchanged (the report
reads it). **Ask before building**: it changes the volumetric pipeline and grows the DB.

**C. Step 2, `operators` table:** predecessor → successor links from B's facility transfers, the BA status
(AMALGAMATED...) and manual entries; then roll-up columns in `operator_summary` (the group's codes, combined totals).

**D. New sources (roadmap above), one summary column group each:** step 3 GHGRP → reported CO2e/CH4, flaring/
venting/fugitive split (measured emissions); step 4 grants and step 7 ERA → count and amount of funded projects
(technology/emissions initiatives); step 8 offsets → offset projects; step 6 ST37 + ST103 → producing vs.
suspended wells and wells by formation (check a Petrinex well-level file first); steps 9–11 (documents, news,
jobs) → a long `facts` table (operator, variable, value, source, date), not more columns. Pipelines: AER
pipeline data is not researched yet (source, size, licence).

**E. Afterwards:** the report's evidence reads from `operator_summary` (evidence baseline first); Excel export if
wanted (the web panel's CSV button is done).

Suggested order: A → B (after asking) → 2 → 3 → 4 → 6 → 7 → 8 → 9 → 10 → 11, each verified before the next.

### Company IDs (steps 1–2 built 2026-09-30)
- `companies` (`company_id` = `CO-` + main BA code; `parent_company_id`, `group_company_id` = top of the chain,
  `relation` subsidiary/successor, `since`) and `company_identifiers` (company, `id_type` ba_code/business_number/
  name, value, source, method), rebuilt on every update by `pipeline/step2_companies/company_ids.py` (`build_companies`, between the
  pipeline sources and gold): 706 companies (every Petrinex reporter plus codes GHGRP/grants names link to), 2,120
  identifiers. Checks: every reporter has a company, no parent cycles (fail), confirmed rows that can't be applied,
  a BN shared by two groups, placeholder BNs (GHGRP has `123456789`).
- Parents come **only** from rows marked `confirmed` in `reference/company_review.csv` (committed; public names only;
  `reference/README.md` explains the columns). Kinds: `subsidiary` (child code → parent code), `successor` (merged
  code → buyer, `since`), `alias` (a published name without a BA code, e.g. a GHGRP partnership → parent).
- `pipeline/step2_companies/company_candidates.py` suggests rows (status `candidate`): shared CRA Business Numbers (strong, but
  direction must be checked: 7 pairs, one of them the wrong way round and one false, a forestry company paired with
  a power producer), facilities still named after a merged code now under another operator
  (strong if ≥50% and ≥5 facilities; the best reach 88–100%), shared brand words (check;
  many false, e.g. BLUE/RED/WHITE), unlinked GHGRP oil & gas reporters with a brand-matched parent (15; the biggest are
  oil-sands partnerships and subsidiaries, 14.2 Mt for the largest; an earlier ad-hoc figure of 42.5 Mt
  triple-counted it through a join on company_links, where one name has several rows) First run wrote the review file
  (102 rows, strongest first); later updates write only new ones to `data/company_candidates.csv`.
- Proven: evidence, prompt, data line and operator summary identical after steps 1–2 (nothing reads the tables yet).
- User's review (2026-09-30): 25 confirmed, 77 rejected; one child (Sinopec Daylight `A6GD`) is confirmed under two
  parents (lines 13 and 71), so `compute_companies` applies neither and warns (a child with two different
  confirmed parents is never guessed). Result: 16 companies with a parent, 7 confirmed aliases.
  **Corrected 2026-09-30** (user asked): line 13 (Sinopec Daylight → a midstream code) rejected; line 71 made
  `successor` of Sinopec Canada `A97N` since 2024-01-01 (973 facilities moved 2024-01 in Facility Operator
  History). Now 24 confirmed, 17 companies with a parent (16 successors, 1 subsidiary); 596 groups.
  **Whitecap (2026-09-30, user confirmed):** lines 74–75 reversed and confirmed: `A5D1` WHITECAP PARTNERSHIP and `A6HJ`
  WHITECAP ENERGY CANADA are subsidiaries of `A5BE` WHITECAP RESOURCES (the rejected candidates had the partnership as
  parent). Group = A5BE, A5D1, A6HJ + successors Veren `A2J6` and Hammerhead `A5T7` (via A5D1): 245k boe/d (the report
  had 121k). 26 confirmed, 19 companies with a parent, 594 groups; the A6HJ → A5BE move (381) is now `internal`.
- **Step 3 DONE 2026-09-30**: `operator_summary` gained `company_id`, `group_company_id`, `group_name`,
  `parent_ba_code`, `relation` and the prior-period totals `oil_prior_m3`, `gas_prior_e3m3`, `ghgrp_prior_co2e_t`;
  confirmed aliases now count under the company's own code (`_linked_names` adds `company_identifiers` rows
  with source `review`), in the summary only. New gold table `company_summary` (one row per group, built in the
  same transaction; `compute_company_summary`): `SUM_COLUMNS` summed, shares/ratios/changes recalculated from
  the sums, top failure/cause recounted over the group's releases; successors count pro forma. 612 codes →
  597 groups. Proven: evidence, prompt and data line identical; in `operator_summary` only the new columns and
  the GHGRP columns of the 7 alias parents changed; group sums equal per-code sums for all 46 summed columns.
  Menu 5 and the panel (`/export/company_summary`, "Export companies") export both.
- **Target-list exports (2026-09-30, user asked):** `target_summaries(targets)` in `step4_summaries/operator_summary.py` cuts the
  stored tables to the target list: operators = one row per target × BA code in the list's order (`target_name`
  first; `target_priority` removed 2026-10-12; the list's code, else the report's name search; no match = a blank row kept),
  companies = the groups holding those codes (`target_names` first). Menu 5 writes `target_operators_<date>.csv`
  and `target_companies_<date>.csv` (`export_target_csv`); the panel has `/export/target_operator_summary` and
  `/export/target_company_summary` ("Target list: operators / companies"). Real data: 38 targets → 39 operator
  rows (the blank-code row matches 2 codes), 37 groups; codes identical to the report's for all 38. The target
  reader (`load_target_operators`, `search_term`, `TARGET_LIST_FILES`) moved unchanged to `backend/core/targets.py`
  (evidence.py imports it) so gold and menu 5 don't load the embedding model; evidence baseline identical.
- **Monthly series per target (2026-10-02, user asked: time-series analysis):** `backend/pipeline/step5_monthly/monthly.py`
  (no embedding import; patched in the `temp_pipeline` fixture). `target_groups` = each target's codes from
  `target_summaries` expanded to their whole groups' `member_ba_codes`; `compute_monthly` = rows month × province
  (`All` + each province with volumes), 2022-01 → latest month, `VOLUME_METRICS` + `EMISSION_METRICS`, `boe_per_day`
  (the month's days), liquids share, water/oil, flared+vented share; Alberta-only events (blank on SK rows): wellbores
  spudded (well ID minus last char), facilities acquired/divested (`facility_transfers`, internal moves and moves
  between own codes dropped except mergers), AER releases. Computed on export, never stored. Menu 5 writes
  `data/exports/monthly_<date>/` (one CSV per target + `all_targets_monthly.csv`); web `/export/target_monthly`
  (`?target=` = one CSV, none = zip; CORS exposes Content-Disposition) and a Monthly row in the Exports card. Real
  data: 41 targets, 5,600 rows, ~4 s, 2 MB; last-12-month oil/gas/flared equal `company_summary` for all 40
  single-group targets (two groups are each held by two targets, so their files repeat).
  **Stored + external DB (2026-10-02, user asked):** `year` column added; gold table `target_monthly` (db.py; key
  target × month × province) rebuilt by `build_target_monthly` at the end of every update (own try/except in
  update.py, after `build_gold`; `loads` source `target_monthly`). Menu 8 = `export_monthly_to_db` (rebuild for the
  current target list, then replace `target_monthly` in the **export database** = `.env` `EXPORT_` + the DB_* names,
  `export_settings`, via `db_connection`; `write_monthly`: one transaction, DELETE first, table recreated if its
  columns differ, nothing else touched); menu 9 = `check_export_settings` first, then menu 3, then the copy.
  Refused (E401): no settings, `EXPORT_DB_TYPE=sqlite` without a URL, or Atlas's own database. CSV exports still
  compute afresh. Not run against a real server (tested with a temp SQLite file as the external DB).
- **Operator vs. company summary** (explained in the README's "Operator summary" section and the panel's summary
  card): `operator_summary` = one row per BA code, as reported; `company_summary` = one row per confirmed company
  group (parent + subsidiaries + successors), numbers summed and ratios recalculated, successors pro forma.
- **Numeric IDs (2026-09-30, the user found `CO-` IDs hard to read):** `operator_summary` starts with
  `operator_id` (1..n) and has `group_id` (the group's top parent's `operator_id`) instead of `company_id` /
  `group_company_id`; `company_summary` is keyed by `group_id`. Numbers live in `operator_numbers` (never
  rebuilt): assigned in `build_operator_summary` via `assign_operator_ids` the first time a code appears,
  first batch A–Z by name (1–612), later ones the next number; never changed or reused. Deleting
  `data/metafor.db` loses them (a rebuild renumbers A–Z). `CO-` IDs remain inside `companies` /
  `company_identifiers` only. `group_ba_code` is computed for grouping but not stored. Proven: evidence,
  prompt and data line identical; all other summary values and the 596 groups identical. Not done: AER-only codes
  (4,212) as companies. (Step 4, the report through companies: DONE 2026-09-30, see Current state.)

### Petrinex public data research (2026-09-30): replaces proposal B and most of step 6
Petrinex publishes far more than the volumes and PDFs we use (Alberta Public Data page, petrinex.ca/public-data/apd/;
each download has a "Learning Aid" PDF with its layout). All are zip-in-zip UTF-8 CSVs (or XML) via
`https://www.petrinex.gov.ab.ca/publicdata/API/Files/AB/{Vol|Infra}/{FileName}/CSV`, no key, fast, no
Last-Modified on the API (compare fingerprints); nightly snapshots except volumes (monthly).
| File (Infra/…) | Size zip → CSV | Rows | What it gives |
|---|---|---|---|
| Facility Operator History (**BUILT 2026-09-30**, source `petrinex_operator_history`) | 7 → 49 MB | 375,720 (155,773 facilities) | every facility's operator periods (StartDate/EndDate YYYY-MM, 9999-12 = current) → **acquisitions**: same-month batches of facilities moving between operators = deals (93 batches of ≥20 since 2024; biggest: 3,169 Torxen→CNRL 2025-07, Bonavista→Tourmaline 2024-01, Sinopec Daylight→Sinopec Canada 973 2024-01, Veren→Whitecap, Gear→Cenovus, NuVista→Ovintiv; also divestitures) |
| Well Infrastructure (**BUILT 2026-09-30**, source `petrinex_well_infrastructure`) | 67 → 295 MB | 679,667 (665,999 wells; 2 rows when linked to 2 facilities) | per well: licence number (100% match AER licences after the digits clean-up), licensee BA, linked facility + operator, Field (100%), Area (25%), Pool/Deposit (51%, masked if confidential), status fluid/mode/type (FLOW 80k, PUMP 60k, SUSP 58k, ABAN 246k…), spud date (99%; ~9–10k/yr), horizontal (49%), depths, licence status (mixed case) → **real well counts, producing areas, drilling activity** |
| Well to Facility Link | 15 → 63 MB | 235,494 | wells ↔ facilities with status |
| Facility Infrastructure | 8 → 36 MB | 125,048 | facility location, licence, licensee vs operator, operational status, `TierAggregateID` (Alberta TIER), orphan flag, pipeline/terminal links |
Also: Facility Licence, Well Licence, NGL and Marketable Gas Volumes, Business Associate downloads (not checked).
- **The reference lists exist as CSV** (`bbreports/PRABAIdentifiers.csv`, `PRAFacilityIds.csv` 125,724 rows with an
  `OperatorId` column, `PRAFieldandPoolCodes.csv`, `PRAFormationCodes.csv` 1,453 formations; with Last-Modified).
  Checked: CSV facility operators equal our PDF parse for 99.998% (the rest are the 3 cut-off rows, which the CSV
  has); status differs only in case. Replacing the PDF parsing with the CSVs is a cleaning-phase candidate
  (changes a data source: ask first; the PDFs also feed FAISS).
- **Formations**: pool codes don't embed formation codes (first-4-digit test: 1.7%, nonsense). Pool *names* start
  with the formation: matching the name minus its pool letter to the formation list works for 66% of pools but
  only 18% of producing wells, because 60% of producing wells are COMMINGLED (several zones). Producing areas are
  fully covered by Field; formations stay partial (commingled wells would need AER zone data, e.g. ST37).
- **Volumetric file** at facility/well level (2026-07): 524k rows, 20,225 facilities; PROD rows are per well
  (From/To = well, 244k rows, 135k wells); facility×activity×product 192k rows/month; facility-to-facility REC/DISP
  61k (producer → gas plant links). 56 months ≈ 13.7M per-well or 10.7M per-facility rows: too big to keep whole;
  keep only what a use needs. Security blanket: TM, MS, PL, CT, RF and GP subtype 407 are left out of the public
  file; oil sands and waste plants are excluded; confidential wells show `***`.
- **Terms of use (petrinex.ca/terms)**: Government of Alberta Crown copyright; may be used for **non-commercial**
  purposes with Crown copyright acknowledged; **commercial use needs consent first** (Communications Coordinator,
  sheryl.moody@gov.ab.ca). Applies to all Petrinex data Atlas already uses. **Decided 2026-09-30 (user): Atlas is
  purely research and non-commercial**, so it uses Petrinex data under these terms without asking for consent.
  Commercial use (selling reports or the dataset, a paid product) would need consent first.

### Direction: medallion cleaning pipeline (user, 2026-09-29)
The data is to be cleaned **automatically on every update** with a **medallion** layout: bronze = files as
downloaded (latest copy + fingerprint), silver = one cleaned, typed table per source (published values that
reports cite kept as-is; cleaned values in added columns, e.g. `licence_key`, clean status), gold = tables for
use (`operator_summary`, a company roll-up; the report reads gold, after an evidence baseline). Menu 3 runs
bronze → silver → gold per source, one step after another. **The user's order: add as many sources as
possible first, then build the cleaning pipeline.** The layer structure was set up first (user, 2026-09-30):
`backend/pipeline/` with the per-source contract, bronze, silver, quality checks and gold; GHGRP and grants are
its first sources. Still to come: more sources in this shape, then moving Petrinex/AER in and the silver
cleaning rules below.
Company matching (a `companies` table with our own `company_id` + `company_identifiers`: BA code, CRA BN,
LEI, name aliases, with match method and dates) is the shared silver key; measured 2026-09-29: 72% of GHGRP
Alberta O&G Business Numbers link to a BA code by cleaned-up name; ~15–25 real company families and ~12
still-producing merger successors need review by hand.
Profile findings for the silver rules (2026-09-29): facility status "NONREPORT ING" stored as `ING` (34 rows);
4 duplicate BA rows; licence numbers `W 0319903` (well list) vs `0000007` (inactive list) match 100% only
after keeping digits without leading zeros; `Re-entered`/`Re-Entered`; incident cause "Conversion" is legacy
(1975–2003 only, 42,919 rows); incident units `m3`/`103m3`/none must never be summed together; 15,135
negative volumes in accounting activities (DIFF, INVADJ, FRAC; not used); 1 future licence date.

Optional extras: AER ST60B (venting by cause, 2020→, via `petrinex_facilities.operator_ba`), AER ST49 drilling,
casing failures / gas migration, Oil Sands Alliance and OGMP 2.0 membership (as target-list notes). **LinkedIn
is out of scope.** After steps 1–11 all 11 brief variables are covered (document-based ones as complete as the
collected documents).

**Console:** control panel DONE; next screener and operator pages (read `operator_summary`, 0 requests) and
cheap follow-up questions on a saved report (1 request each). Later: company database, hosting (see above).

**Reviewed 2026-09-28, not needed yet:** replacing the deprecated `langchain-community` PDF loader — only with a baseline
comparison, since it feeds the reference tables; hosting prep. **Offered, not decided:** low reasoning effort for
the report (one line; verify with 1 request); skip embedding the Petrinex chunks (saves ~2 min per update).

### Proposed features (2026-10-19, user asked; F1–F3 built the same day, F4 not built)
All four are 0 LLM requests (console work, computed in Python). Build one at a time, each verified, as the roadmap
says. Suggested order, cheapest first: F2 → F1 → F4 → F3.
- **Tables and dropdowns tidied (2026-10-19, user asked: targets A–Z, quality of life, logical and easy to traverse):**
  - **Targets A–Z in the UI only** (`utils/targets.js` `sortedTargets`, a case- and accent-insensitive Collator): the
    control panel's report picker list, the Exports monthly dropdown and every operator dropdown. The target list
    file keeps its order on purpose: the report's default operators are its first rows (`REPORT_OPERATORS`), and the
    Data overview still starts on the file's first target.
  - **`common/OperatorSelect.js`** = the operator dropdown of Data overview, Incidents and Acquisitions ("All
    operators" first where it applies), with ‹ › to step to the previous / next operator (disabled at the ends; a
    `div role=group`, not a label, so clicking "Operator" doesn't press ‹). Each page remembers its last pick
    (`hooks/useRemembered.js`, localStorage keys `atlas.data.operator`, `atlas.incidents.operator`,
    `atlas.acquisitions.operator`, wrapped in try/catch; a pick no longer on the list falls back).
  - **`DataTable`**: click a header to sort (numbers largest first, text A–Z with numbers in order, again to reverse,
    a third time back to the table's own order; blanks last; `aria-sort`; the arrow glyph `aria-hidden`); the first
    column stays in view when scrolling sideways; striped rows with a hover highlight (`.data-table` rules in
    global.css); « First / Last » page buttons; optional column `group`: a header band names each group, **Columns**
    shows or hides whole groups (one always stays), the CSV follows the columns shown; the filter menu's Column
    dropdown is grouped (`<optgroup>`).
  - **Groups:** Incidents = Release (date, incident, source) · Licensee · Cause · Substance and volume · Where
    (location, field centre, jurisdiction, licence) · Impact · Follow-up. Acquisitions moves = Move (month, kind, side,
    province) · Seller · Buyer · Facilities · Production, 6 months before vs after. By buyer = Buyer · Activity (moves,
    facilities, producing, first, last) · Production. The Data overview's small tables have no groups.
  - Checked in Edge at 1400 and 420 px: lists A–Z, report defaults unchanged (CNRL + Suncor), › then reload keeps the
    pick, Date sort 1932 → 2026 and back, Fatalities largest first = 8, hiding Impact 30 → 22 columns, » = page 792
    of 792, first column fixed after a 900 px sideways scroll, no errors or overflow. Tests 131 pass, 2 skip.
- **Code bloat removed (2026-10-19, user asked; no behaviour change):** found with pyflakes + vulture (installed in the
  session scratchpad only), a frontend import scan and a duplicate-lines scan. Backend: `pipeline/download.py` deleted
  (`bronze.fetch` takes `since` as a datetime or ISO string; aer.py and aer_insitu.py use it; checked live: AER answers
  304 to both); unused `pipeline/__init__` re-exports, `SOURCES_BY_KEY` and the never-read `site` attribute of the
  pipeline sources removed; report sections now cite the sources' own `SITE` constants (`GHGRP_SITE`, `GRANTS_SITE`,
  `TRANSFERS_SITE`/`WELLS_SITE` = `petrinex_files.SITE`) instead of repeating the URLs; `operator_summary._release_counts`
  = the 5-year failure-type / cause query used per code and per group; unused imports and f-strings without
  placeholders fixed; tests' unused imports. Frontend: `hooks/useTargetPage.js` (target list, remembered pick, loading
  for Incidents and Acquisitions), `common/PageHeader.js`, `utils/rows.js` `namedRows` (the backend's compact
  {fields, rows} tables), `utils/saveFile.js` `saveBlob` (table CSVs and the API client's downloads, now one `download`
  helper); TimeSeriesChart exports `useChartFrame` (width, hovered month, arrow keys), `niceStep`, `GRID`/`ZERO` and
  `tipStyles`, which ColumnChart uses instead of its copies; the unused `compact` deleted; Acquisitions' production
  columns defined once (`production(before)`). Kept on purpose: the `evidence.py` re-exports (run.py, web and tests use
  them), `sections/common.py`'s metric re-exports, the pyodbc availability import, `documents/` (RAG, kept for company
  documents), Petrinex volumes' own download (a 404 = "not published", not an error). Proof: report evidence for all 39
  targets plus the operator and company summaries identical before/after (fixed date); tests 131 pass, 2 skip; build
  clean; browser smoke test of every touched page (charts' hover/keys/Esc, three downloads, both target pages).
- **F1. Incident log for all operators. DONE 2026-10-19 (user asked; user chose the richer columns and a page).**
  **Incidents** tab (`#/incidents`, `pages/IncidentsPage.js`, between Data overview and Data sources): Operator picker
  (All operators, or a target = its whole company group's codes via `monthly.target_groups`), four figures (releases,
  in the last 12 months, licensees, recorded since), then the **Release log** = `DataTable` with `collapsible={false}`
  `height={640}`, newest first, search + filter menu + pages + CSV (`aer_releases_<operator|all_operators>_<first>_<last>`).
  Columns: date, incident, licensee, BA code, company group (ours; blank outside our links), source, cause category,
  cause, failure type, substance, released / recovered split by unit (m³ and 10³m³ columns: never added together),
  other substances, location, licence, licence type, field centre, injuries, fatalities, sensitive area, off-site,
  environment / area / public / wildlife affected, jurisdiction, cleanup and completed dates. The filter menu gained a
  **date** kind (all values YYYY-MM-DD: From / To date inputs, either end may be open). Backend: `parse_incidents` keeps
  the 12 old columns unchanged and adds 18 (`db.incidents`: volume_recovered, other_substances = 2nd–4th substances as
  text "Fresh Water 26.6 m3 (26.6 recovered); …", location, licence_number/type, field_centre, jurisdiction,
  notification/complete/cleanup dates, injuries, fatalities, release_offsite, sensitive_area, public/environment/
  wildlife/area affected; labels as AER gives them, incl. the legacy "Conversion from ENV system"). **New AER rule**
  (`aer.columns_changed`): a table whose columns differ from db.py is re-downloaded (no If-Modified-Since, fingerprint
  ignored) and recreated inside `save_snapshot`'s transaction (DELETE first, as silver); `operator_rows` reads only the
  stored columns, so reports work before the reload. `backend/app/pages/incident_log.py` (no heavy imports): the whole log read
  once and cached (key = `loads` times of aer_incidents and companies), gzipped JSON built once
  (`full_log_json`); `GET /data/incidents[?target=]` sends it with Content-Encoding gzip (~3.6 MB, ~33 MB unzipped;
  first request after an update ~5 s, then ~0.3 s; one target filtered from the cache). Proof: old vs new parser on the
  same file (fingerprint = the stored one): 79,110 rows, the 12 original columns identical; table reloaded the same day
  (Claude ran `update_aer(["aer_incidents"])` under `RunLock`; same fingerprint, 79,110 rows, index kept); report AER
  evidence identical for all 39 targets (fixed date); tests 130 pass, 2 skip (new: parser, rebuild of an old-layout
  table, /data/incidents). Data now: 63,351 releases with a licence number, 25,513 with more than one substance, 682
  injuries and 114 fatalities in total. Browser (Edge, 1400/420 px): 79,110 rows in 1–2 s; 2025 → 948, + injuries ≥ 1 →
  12, 2025 + Pipeline Licence → 418 (all equal SQL), CSV 418 rows; one target (CNRL group) 5,786; no errors or overflow.
  Before (measured): **Incident log for all operators** (a page listing every AER release, filterable by operator/group, date,
  source, cause, substance). Data: `incidents` holds all 79,110 releases (1932 → 2026-10-05; all `Release`), 2,318
  licensee codes, every code found in `business_associates` (names resolve); ~950–1,100 a year since 2020 (2025: 948);
  5,104 since 2021-10, 4,682 of them under a code in `operator_summary` (the rest: midstream/AER-only codes, which
  `companies` doesn't cover: 36,404 of 79,110 rows map to a company today). Volumes: `m3` 63,821, `103m3` 13,039, none
  2,250: never sum across units. **Gap:** `parse_incidents` keeps 12 of the file's ~70 columns (header read
  2026-10-19); the file also has `Location` (LSD) + LSD/Section/Township/Range/Meridian, `LicenceNumber` +
  `LicenceType` (links a release to its well/pipeline/facility licence), notification/complete/cleanup dates,
  injuries, fatalities, `SensitiveArea`, `EnvironmentAffected`, `AreaAffected`, `ReleaseOffsite`, volume recovered,
  pipeline details (diameter, material, damage type), and up to 4 substances (only the first is kept). A useful log
  needs these added (a change to how an existing source is parsed: ask first; new `incidents` columns + baseline that
  the report's release evidence is unchanged). Group roll-up through `company_group` as the report does. Plausible: high.
- **F2. Table view for every chart/panel on the Data overview. DONE 2026-10-19 (user asked).**
  `components/data/DataTable.js` = "▸ Show as table" + the table + **Export table (CSV)** of exactly those rows, in the
  browser (`saveCsv` moved there from DataPage.js; `fileName(...)` builds `<operator>_<what>[_per_day|_per_month]
  [_<province>]_<first>_<last>.csv`). Columns: `{ key, label, value (the CSV's raw value), format (the table's text),
  digits, csvOnly }`; number columns right-aligned; `newestFirst` shows months newest first while the CSV stays oldest
  first. Used by: the production chart (replaces its own table; keeps "All monthly columns (zip)" as an `actions`
  button), the production mix (Oil / Condensate / Gas (BOE) / Total: boe and share, last month shown and range), Where
  it's produced (**every** area, not just the chart's top 10 + Other: name, province, average over the range, share,
  reporting facilities in the last month), Water (each line + water per boe + steam-oil ratio when steam), Flaring
  (flared/vented/fuel + share of gas), Activity (spudded, bought, sold, AER releases unless Saskatchewan). Key figures was
  already a table. Panels take `fileFor(what, perRate)` from DataPage. Checked in Edge (Playwright, CNRL, all
  provinces): 6 toggles, 7 tables, 6 CSVs (56 months; 527 areas), Aug 2026 oil 521,900 bbl/day as before, no console
  errors, no page overflow at 1400 and 420 px; `CI=true react-scripts build` compiles with no warnings.
  **Search, filter menu and pages (same day, user asked; the first version's per-column boxes with typed syntax such as
  `>100` / `10..20` were replaced the same day as not intuitive):** above each table a toolbar: **Search** (any column,
  shown text or raw value, ignoring case), **+ Filter**, one chip per filter ("Share of production ≥ 5.0%",
  "Month: Jan 2025 – Dec 2025", "Province: Saskatchewan"; click = edit, × = remove), "N rows" / "N of M rows" and
  Clear all. + Filter opens an inline panel (`components/data/TableFilters.js` `FilterEditor`): pick the Column, then
  a control that suits its values (`columnKinds`): numbers = Condition at least / at most / between / equal to + value
  box(es) (raw values, so 5 on a share column = 5%; equal at the typed precision); months (all values YYYY-MM) = From /
  To dropdowns; text with ≤ 12 different values = checkboxes ("Show only"); other text = Contains. Apply is disabled
  until the filter is complete; Enter applies, Esc / a click outside / + Filter again closes (`data-filter-trigger`
  marks the buttons that toggle it). All filters and the search must match; a filter on a column the table no longer
  has (another measure picked) is dropped. Controls carry explicit aria-labels (a select inside its label otherwise gets
  its options in its accessible name). More than `PAGE_SIZE` (100) rows after filtering = pages (‹ Prev · "101–200 of
  527 · page 2 of 6" · Next ›; back to page 1 on any change). The CSV exports every row kept (all pages). Checked in
  Edge (CNRL) at 1400 and 420 px: areas 527 rows → 6 pages; share at least 5 → 4 rows, edited to between 2 and 5 → 6;
  + Province Saskatchewan → 0 ("No rows match."); production Month Jan–Dec 2025 → 12 of 56 and a 12-row CSV; mix
  Product = 4 checkboxes; Esc, outside click and toggle close the panel; no console errors or page overflow.
  **Found on the way:** the `.gitignore` rule `data/` also matched `frontend/src/components/data/`, so none of the Data
  overview's components (TimeSeriesChart, KeyFigures, OverviewPanels, units.js, …) had ever been committed (a fresh
  clone's frontend would not build). Now `/data/` (the top-level folder only); `data/metafor.db` still ignored.
- **F3. Acquisitions page: DONE 2026-10-19 (user asked; facility level, no new data).** **Acquisitions** tab
  (`#/acquisitions`, `pages/AcquisitionsPage.js`, after Incidents): Operator picker (All, or a target's company group:
  moves it bought, sold or made "Within the group", a `side` column); figures (deals of `DEAL_FACILITIES`+ facilities
  not internal, moves, facilities moved, mergers, latest deal, production moved / taken on in avg boe/day over the 6
  months before, and after: change, typical, vs typical); **Moves** table (every `facility_transfers` row, 19,977: month,
  province, kind, seller/buyer + codes + buyer group, facilities, types, producing, before/after avg boe/day, change,
  typical change, vs typical); **By buyer** = per buying company group (or name outside our links), moves with
  production before, totals and vs typical. **Only these three (figures, Moves, By buyer) since the same day (user
  asked):** a per-move card (click a row: its facilities, their combined monthly production with the move marked) was
  built and removed together with its code (`move_detail`, `/data/acquisitions/move`, `TimeSeriesChart` marks/bands,
  `DataTable` onRowClick; never committed, so rebuild it if wanted back). `common/Figures.js` (shared with
  Incidents). Backend `backend/app/pages/acquisitions.py` (no heavy
  imports; `_compute` ~16–20 s, cached on the facility_transfers `loads` time behind a lock; the backend warms it and the
  incident log in a thread at startup via a FastAPI lifespan handler, so visits answer in ~0.5–1 s): facility moves from
  `facility_operator_history` (consecutive periods, as `step4_summaries/transfers.py`), production = `facility_volumes` PROD oil +
  condensate (bbl) + gas (6 Mcf = 1 boe) per facility × month (raw rows summed in pandas: faster than SQL GROUP BY, ~6 s),
  running totals for the windows. **Method:** `WINDOW` = 6 months before vs 6 after, the move month left out; only moves
  2022-07..2026-02 (both windows inside the data). **Typical** = facilities that did not change operator within 6
  months of that month, same province × facility subtype (`volume_facilities.subtype_desc`; under `MIN_BASELINE` = 20
  facilities: the province), their total after ÷ before; each moved facility's expected = before × that ratio; **vs
  typical** = Σ after ÷ Σ expected − 1. (A first version compared with all unmoved facilities: big in-situ sites
  dominated it, e.g. Tourmaline −9.8% vs typical; per subtype −2.4%.) Endpoints `GET /data/acquisitions[?target=]`
  (gzipped JSON via `_json`, ~344 KB) and `GET /data/acquisitions/move?month&from_ba&to_ba` (404 if none);
  `_target_codes` shared with /data/incidents. Results (real data): 458 moves compared (454 not internal), 1.12M boe/d
  moved: after −3.3%, typical −3.9%, **vs typical +0.6%** (no general effect); buyers spread, e.g. Whitecap +3.5%,
  Ovintiv +3.0%, Tamarack +5.7%, Peyto +18.8%, Saturn −13.0%, ARC −11.0%, Advantage −14.7% (read as indications:
  production can move between facilities after a deal, and small buyers rest on few facilities). Test
  `test_acquisitions_compare_moved_facilities_with_typical` (+33.3% vs typical by construction, side, summary,
  endpoint); tests 131 pass, 2 skip. Browser (Edge, 1400/420 px): loads in ~1.5 s, figures + Moves + By buyer only,
  CNRL group 1,159 moves (CSV 1,159), taken on 153,171 boe/d = its By buyer row; no errors or overflow. Not done:
  well-level production (see below).
  Before (measured): **Acquisitions and mergers tracker + "does production change after a well changes hands".** Deals exist already:
  `facility_transfers` since 2022-07 = 1,655 asset-transfer moves (24,374 facilities), 100 merger moves (10,423), 20
  internal (2,415); `facility_operator_history` has 34,142 operator changes (32,196 facilities) from 2022-07 to 2026-02.
  Before/after at **facility** level (from `facility_volumes` PROD oil+condensate+gas in boe, 6 months before vs 6
  after the change month): 6,652 changes have production on both sides (AB 4,197, SK 2,455; 4,426 of them asset
  transfers), 101 seller→buyer pairs with ≥10 such facilities. Median after/before **0.91** (p25 0.77, p75 1.05, 31%
  up) vs **0.92** for a control of non-moved facilities over the same months (56,216 samples, 33% up): across all deals
  a change of operator shows no effect beyond normal decline. So the feature must compare against a decline baseline
  (non-moved facilities of the same subtype/area and months, i.e. difference-in-differences), per buyer, and show the
  spread, not a single number; facility totals also move when wells are tied in/out. **Well level is not in the DB:**
  per-well volumes are in the Petrinex monthly file (PROD rows From/To = well; ~244k rows / ~135k wells a month in AB,
  measured 2026-09-30) but `_read` keeps facility totals only; all 56 months ≈ 13.7M rows, estimated ~0.9 GB at
  `facility_volumes`' size per row (DB is 663 MB today), plus a re-download of every month. Leaner options: keep per-well
  rows only for wells on facilities that changed operator, or per-well yearly totals. Well ownership has no history
  table (`well_infrastructure` is a snapshot; licensee ≠ facility operator for 18,529 AB / 6,658 SK linked wells), so a
  well's operator over time comes from its linked facility's `facility_operator_history`. Plausible: deal tracker high
  (data exists); facility before/after medium; well-level needs a volumetric pipeline change and DB growth (ask first).
- **F5. Automatic mergers and land roll-up (POTENTIAL TASK, 2026-10-21: user asked to keep it on the list, not now).**
  Goal: acquisitions and land follow the buyer without hand-edited review rows (prompted by Leucrotta → Vermilion,
  added by hand as a confirmed row that day). Measured on the real DB (2026-10-21), BC active land 5.77 M ha: under codes
  Petrinex lists as amalgamated 34,058 ha (Leucrotta 31,318 → Vermilion, Sinopec Daylight 2,740 → Sinopec Canada; both now
  confirmed); unlinked holders 121 / 438,533 ha, of which 78,176 ha match exactly one BA code by name of any status (Storm
  Gas Resource Corp. `A5R9` 28,643 ha, AMALGAMATED into CNRL) and the rest have no Petrinex code (Woodside 99,289 ha,
  INPEX 43,378, Sinopec Huadian 30,707; Storm Resources Ltd. 59,931 has no unique name match). Steps:
  (1) apply Alberta amalgamations too (`company_ids.AMALGAMATION_PROVINCES` = ("SK",) today; `apply_amalgamations`
  already handles chains, confirmed rows win, loops skipped): re-run the 2026-10-05 simulation first and show which
  groups change; (2) link tenure holders (and other name-keyed sources) to BA-list names of any status, not only volume
  reporters and ACTIVE names (`companies.ba_code_index`), so merged holders roll up through (1); (3) land changing hands:
  keep each monthly extract's holders (the registry has no history), compare months → title transfers and new Crown-sale
  titles (issue date, bonus) on Acquisitions; history only from the first stored month; (4) after each update list
  unlinked holders by hectares for review (like `data/company_candidates.csv`).
- **F6. Time snapshot on the map (POTENTIAL TASK, 2026-10-21: user asked to keep it on the list, not now).** A time
  slider on Home: pick a date and the map shows the state then, then play it forward to today. E.g. a well drawn as
  producing in an earlier year, then turning abandoned; facilities changing operator; land titles appearing and ending;
  pipelines approved and cancelled; incidents as they happen. Dates Atlas already stores (to confirm per source when
  building): wells' spud dates (`well_infrastructure`), BC monthly production per well since 2022-01
  (`bc_well_production`: producing or not per month), facility operator periods (`facility_operator_history`, back to
  the 1980s for BC), operator changes (`facility_transfers`), pipeline incidents' dates, dormancy dates
  (`bc_dormant_wells`), title issue / first-term-end / end dates (`bc_titles`), pipeline approval / cancel dates
  (`bc_pipelines`). Gap to check first: well status is stored as the current status only (no status history), so
  "producing then abandoned" needs an abandonment/status date from the BCER files or would be inferred from production
  stopping; history before 2022 has no production. BC only on the map (AB/SK wells have no coordinates yet).
- **F7. Faster pipeline loading on the map. PARTLY DONE 2026-10-28 (user asked: "it fails to fetch").** Not reproduced on
  the user's data (every direct and browser request answered 200), but found: (a) a backend error reaches the browser
  without CORS headers, which it reports only as "Failed to fetch" → `ErrorsAsJson` ASGI middleware in `app/server.py`
  (added before CORS, so CORS wraps it) answers 500 `{"detail": "<Type>: <message>"}` and prints the traceback; (b)
  pipeline requests piled up (up to 8 open, slowest 9.2 s) → Home cancels superseded view and pipeline requests
  (AbortController), retries a pipelines request once on a dropped connection, shows pipeline failures in their own note
  (they used to stick in the shared error until a points request succeeded); (c) the view asked for snaps outward to a
  quarter-tile grid (`pipeView`), so small pans reuse the loaded lines; (d) `pipelines(..., zoom)` thins routes to ~1 point
  per pixel (`_route` tolerance = 360 / (256 × 2^zoom) degrees; zoomed-out Alberta keeps ~5% of points, zoom 8 ~26%) and
  rounds coordinates to match; (e) the last 40 answers are kept as gzipped bytes keyed by the map cache key + query
  (`_pipelines_answers`). After: 1 request open at a time, slowest 1.2 s, no failures (14 cancelled as intended). Tests:
  `test_server_errors_reach_the_page_as_json`, `test_pipeline_answers_kept_and_sent_with_one_cors_header`,
  `test_pipelines_thinned_by_zoom`. (Checked on the way: Starlette's CORS middleware does not duplicate headers on a
  reused Response.) Still open below: vector tiles, binary coordinates.
  Original note (2026-10-26):
  Today (`map_data.pipelines`, `GET /map/pipelines`): 429,366 segments (AB 323,510, SK 99,695, BC 6,161), ~3.5M route
  points kept as flat numpy arrays in the map cache; each view asks again after every move (200 ms wait) and gets
  GeoJSON for the segments with a point in the view, at most 10,000 (3,000 below zoom 7), longest first, `partial` when
  cut. Measured on the DB copy: whole map 0.7 s warm / ~4.5 MB gzipped; Calgary region 0.7 s / 0.6 MB; SE
  Saskatchewan at zoom 9 already hits the 10,000 cap (flowlines). Ideas, to measure before picking: (1) simplify routes
  by zoom on the server (drop points closer than a pixel at that zoom; most AB segments are short and straight);
  (2) vector tiles (`/map/pipelines/{z}/{x}/{y}`, cached per tile, MapLibre loads only tiles in view and keeps them;
  needs an MVT encoder, no dependency today); (3) cache each answer by bbox rounded to a grid, so panning back costs
  nothing; (4) send only in-service lines when zoomed out, others from zoom ~10; (5) binary coordinates (e.g. flat
  Float32 arrays) instead of JSON for the routes.
- **F4. Map of wells, selectable, with each well's details and history.** No coordinates are stored, but every well ID
  embeds its DLS location (`ABWI100010100115W400` = 100/01-01-001-15W4/00): 824,725 of 824,739 parse (the 14 others
  use a lowercase `w`), AB and SK. Also locatable: facilities (`volume_facilities` township/range for 37,038 of
  37,045), GHGRP facilities (lat/long on 9,415 of 9,460 rows), inactive wells (UWI on all 77,070), and releases once
  F1 keeps their LSD. Needs: a DLS → lat/long conversion (approximate formula or an open survey-grid file: source,
  licence and accuracy to verify), a map library and base-map tiles (new frontend dependency + an external tile server:
  check its terms; the frontend has no map library today), and drawing at scale: 210,538 producing/active/thermal wells,
  166,112 wells for the largest licensee alone, so canvas/WebGL or clustering with a per-operator / viewport query, not
  SVG markers. Per-well details available now: licence, licensee, linked facility + operator, field, pool, status,
  spud date, direction, orphan flag, inactive status (D13), the facility's operator history and production; per-well
  production history only with F3's well-level data. Plausible: medium (no new data, but new conversion + dependency).

## Code bloat trimmed (2026-11-06, user asked)
pyflakes + vulture (backend) and a frontend import / CSS-class scan. Removed: `map_data.well_key` and
`conformed_map.paths_points` (never called) with `conformed_map`'s unused `json` / `incidents` imports; unused `text`
imports in `db/tables_downloaded.py` and `db/tables_sources.py`, `inspect` in `db/__init__.py`;
`frontend/src/components/ui/card.js` (shadcn Card copied 2026-10-26, never used); CSS of Home's old layout in
`global.css` (`.home-toolbar`, `.home-left`, `.home-right`, `.home-show`, `.home-side`, `.home-tabs`, `.panel-hidden`,
`.visually-hidden`, a dead `.home-phone .home-map` rule). Kept on purpose: `backend.db`'s table re-exports,
`report/evidence.py` and `sections/common.py` re-exports, side-effect imports (`backend/__init__` config, the IPv4 test,
pyodbc's availability check), `_summarize` (the real-file test's entry), `documents/retrieval.reload_databases` (RAG kept).
Checked: `CI=true` build clean; tests 317 pass, 2 skip, the 2 known data-dependent fails on the copy.

## Working notes
- Run commands from `atlas-agent-v1/` (`python main.py`); scripts importing `backend` need `PYTHONPATH=.`.
- The terminal menu (`main.py`) asks `Continue? [y/n]` after every choice (2026-10-02, user asked): `OPTIONS` =
  {option: (menu line, what it does)}, the menu is built from it; `confirm` re-asks until y/n, end of input = no.
  Scripts that pipe menu input must answer it (e.g. `printf '7\ny\n' | python main.py`).
- Windows machine: the Bash tool is Git Bash; PowerShell is also available. Heredoc Python scripts in Git
  Bash mangle backslash escapes (`\b`, `\n`, `\d`): write such code with the Write/Edit tools instead.
- Embedding model load prints noisy progress bars; filter them when reading output.
- Delete `__pycache__` after any bulk `sed` over `backend/` (sed also rewrites `.pyc` files).

## After the split (2026-11-06 to 11-09): CLAUDE.md entries as written before the second clean-up

**Direction (2026-11-06, user):** from now on Atlas is a **sandbox that receives operator data from clients who share
it with Chirality Research**, for now as a **non-profit data-sharing platform**. Client-shared data is confidential
by default (the first example is the well workbook in `data/well_data/`). **Anonymous benchmarking** is the model
(user, same day): e.g. drilling and completions are benchmarked across contributors so an operator can compare itself
with the others anonymously, without anyone gaining a competitive advantage: an operator sees its own data in full
and the others only as anonymous aggregates. Benchmarks cover **historical performance** too (user, same day), not
only the latest wells. **The context (user, same day): an informal joint industry project (JIP) on the Montney
formation** (Canada: northeast BC and northwest Alberta), where operators share data to improve every operator's
Montney operations. The Montney is the first case, not the limit (user, same day): the platform and its
environmental layers should work for every formation and province Atlas covers. The public regulator data stays as context
around it. **Idea (user, 2026-11-09, not designed yet):** members upload files; any file that can be tied to a UWI
appears under a Files tab on that well (Details), and information can be pulled from it. The architecture waits on
the user's talks with Chirality's stakeholders (which file types). **Visibility (user, same day):** every member can
see what has been uploaded, and the uploader decides what to make public. **Completions benchmark idea:** score an
operator's work on a specific well against other operators anonymously, e.g. "50th percentile of all operators who
worked on this licence" (what the comparison group is, is not settled yet). Environmental layer research:
`docs/research/2026-11-06-environmental-layers.md`. Not decided yet: who sees which client's data, sign-in, how clients send data, and whether the public-data
licences allow showing regulator data to people outside Chirality (AER and BCER need permission for that; see
"Data and safety").

## Recent changes
- 2026-11-06: code bloat trimmed (unused functions, imports, the old Home layout's CSS); the regulator-link work was
  already gone. **Tailwind and shadcn removed**: `components/ui/`, `lib/utils.js`, `tailwind.config.js`,
  `styles/tailwind.css` and the packages tailwindcss, tailwind-merge, clsx, class-variance-authority and
  @radix-ui/react-popover; the What's new bell (`updates/UpdatesBell.js`, its own portal panel: Esc / outside click
  closes), the Sources update sections (`updates/UpdatesPanel.js`, `WhatsNewLines.js`) and a new
  `components/common/Badge.js` use inline styles; sonner's Toaster is styled in `App.js`. CLAUDE.md shortened, the old
  text moved to `docs/history.md`.
- 2026-11-09 (user asked): **the BC land layer "Land (PNG titles)" removed with everything that existed only for it**:
  the `bc_tenure` source, its six `bc_title*` tables (db.py, catalog), `app/pages/land_data.py`, `GET /map/land`, title
  details and the selection's land block, the land-grid helpers in `core/geo.py` (NTS unit / DLS section boxes, the
  DLS fit, `land_shape`), the `bc_land_holdings` export, `tests/test_land.py`, the Layers entry, the Sources entry and
  the demo text. The real database keeps its old `bc_title*` tables and `company_links` rows with source `bc_tenure`
  (unused; menu 7 lists the tables as not in db.py). BC land rights are no longer in Atlas (F5's land roll-up is moot).
