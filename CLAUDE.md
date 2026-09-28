# Chirality Agent — context for Claude

The project lives in `metafor-agent-v3/`: **Atlas by Chirality**, an internal tool for Chirality Research that
turns Alberta's public regulatory data (Petrinex, AER) into source-cited operator prospect reports. It is a
data pipeline + SQLite database with an LLM reporting layer ("structured RAG": evidence comes from exact
database queries, every number computed in Python, one LLM request per report). The METAFOR v2 vector
pipeline (PDF → chunks → `all-MiniLM-L6-v2` → FAISS) is **kept on purpose for company documents** (roadmap 4).
See `metafor-agent-v3/README.md` for setup and menu options, and `business_context/README.md` for how the
company profile and target list work.

## The brief it is working toward
A dataset of the 30–50 target operators covering: production, well count, producing areas/formations,
oil vs. gas weighting, operated infrastructure, produced-water indicators, acquisition activity, technology
initiatives, emissions initiatives, integrity events, and operational priorities — from public sources
(Petrinex, AER, company filings/reports, investor presentations, announcements, job postings, vendor case
studies). **Scope is Alberta only for now. LinkedIn is out of scope** (removed from the brief 2026-09-28).

Status: production, oil/gas weighting, infrastructure and produced-water indicators are covered from
Petrinex; well count and integrity events from AER (plus inactive wells); acquisitions and formations are
partial; emissions, technology and priorities are not in the data yet (listed in `NOT_IN_DATA` in
`backend/rag/prompt.py`). Reports exist, but the **dataset itself does not yet** (roadmap 3).

## How a report works (keep it this way)
1. Menu 3 (`update_all_sources`) downloads data — no LLM involved, 0 requests:
   - Petrinex PDFs (BA list, Facility IDs, field/pool codes) → chunks → FAISS in `data/vector_db/`, and the
     BA and Facility ID rows → SQLite `petrinex_ba`, `petrinex_facilities` (`save_reference_tables` in
     `sources/petrinex.py`, called from `build_db.update_source`).
   - Petrinex monthly volumetric CSVs (2022-01 →) → totals per operator × activity × product → SQLite
     `volumes` table (`backend/ingestion/volumetric.py`, tables in `backend/db.py`).
   - AER snapshots (Well Licence List, FIS Incident Release Report, Inactive Well Licence List) → SQLite
     `well_licences`, `incidents`, `inactive_wells` (`backend/ingestion/aer.py`, `download.py`).
2. Menu 4/1 (`backend/mailer/executor.py`): takes the **first 5 `high`-priority rows, in file order**, of
   `business_context/target_operators.csv` (or the operators picked in the web panel);
   `backend/mailer/evidence.py` gathers each operator's evidence in Python, **all from SQLite** (BA rows,
   facility counts and samples, volumes, AER data), then the LLM gets everything in **one request**
   (`answer_from_evidence` in `backend/rag/llm.py`). There is no agent loop and no chat: with no operators
   to report on, the report stops with an error before any update or request.
3. The answer is JSON table + Markdown (SUMMARY, OPERATOR PROFILES, RELEVANCE TO OUR BUSINESS, DATA GAPS);
   `backend/mailer/writer.py` builds the HTML email (data-date line, summary, table, report, sources). The raw
   answer is saved to `data/logs/`; no email is sent if the answer has no operator table.

The web app (menu 2) is a **control panel, not a chat** (since 2026-09-28): `backend/server.py` exposes
`/status` (data age, free requests left, target list, next report's operators) and `/jobs` (run "update",
"report" or "update_report" = menu 3, 4, 1); `backend/jobs.py` runs **one action at a time** in a background
thread (a second start returns 409, so the database never has two writers) and captures printed output as a
live log. The panel lets the user **pick up to 5 target-list operators** (default: first 5 `high`) and **edit
the recipients for that run** (prefilled from `.env`, which is never changed); the server validates both
before starting (`pick_operators` in `evidence.py`, email regex in `server.py`). Optional
`EMAIL_ALLOWED_DOMAINS` in `.env` (set to `chiralityresearch.com`) limits recipients; `check_recipients` in
`writer.py` enforces it in `send_email` (menu and web) and the server checks it before a job starts. The chat,
its agent loop (`ask_llm`) and its search tools were removed (2026-09-28). React's dev server prints
"Local" / "On Your Network" URLs on start — that is Create React App output, not a menu option.

## Principles and constraints
- **Requests are the scarce resource.** OpenRouter free models allow 50 requests/day per account, shared
  across all free models, resetting 00:00 UTC. A report must stay at 1 request (max 3 on empty answers).
  Never add retries on rate-limit errors (`max_retries=0`; `_write_answer` stops on `RateLimitError`).
  Check remaining quota without spending any: `GET https://openrouter.ai/api/v1/key` →
  `free_model_daily_requests` (`backend/rag/quota.py`). Don't rotate multiple accounts to dodge limits.
- **Python computes every number** (counts, totals, ratios, changes); the LLM reports them as given and only
  interprets. Business-context notes are "our notes", never cited as sources.
- **Keep the prompt lean.** Evidence is stated once in a preamble; rows carry short citation IDs:
  `BA-<BA code>` and `FAC-<facility code>` (stable across updates), and `FACILITY-COUNT-n`, `VOLUMES-n`,
  `WELLS-n`, `INCIDENTS-n`, `INACTIVE-n` (n = operator's place in the report). A 5-operator report prompt is
  ~11k tokens. Up to 5 operators per request keeps free-model answers reliable.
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
- `DATABASE_URL` (default `sqlite:///…/data/metafor.db`) can point at a company DB later; keep SQL portable
  (SQLAlchemy Core, delete-then-insert in one transaction instead of engine-specific upserts).
- Petrinex volumetric storage rules: a month's rows and its `loads` record are replaced together in one
  transaction; months not published return 404 and are skipped; the last 12 stored months are refreshed.
- Petrinex reference tables: `save_reference_tables` replaces both tables and their `loads` record
  (`petrinex_reference`) in one transaction; facility rows repeated across a page break collapse by code
  (first position, last copy); a `position` column keeps the Petrinex list order.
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
- Model: `LLM_MODEL=nvidia/nemotron-3-super-120b-a12b:free` in `.env` (code default is still
  `nvidia/nemotron-3.5-lightning:free`). Verified with real reports:
  - 2026-09-27: 1 request, 20.1k tokens (~11k prompt; the rest is answer plus ~6k hidden reasoning); all 5
    operators, fields and sections present; all citations valid; ~676 words vs. the 600 limit.
  - 2026-09-28, after the move to SQLite evidence: 1 request, 64 s, 5 operators, all sections, 30 citations
    all valid (new `BA-`/`FAC-` IDs), not emailed.
- `EMAIL_ALLOWED_DOMAINS=chiralityresearch.com` in `.env`.
- The user is in Calgary (Mountain Time): the OpenRouter reset is 6 PM MDT / 5 PM MST.

## Current state (2026-09-28)
- Commits `8931119` (data, database, AER, report) and `4070a95` (Atlas styling) are pushed. **Uncommitted**:
  control panel (`jobs.py`, `server.py`, `App.js`), operator picker and recipients, allowed domains,
  `.env.example`, tests in `tests/`, removal of the chat agent and React boilerplate, Petrinex reference
  tables, and doc updates.
- `data/metafor.db` (~143 MB): `volumes` 696,514 rows (56 months, 2022-01 → 2026-08), `well_licences`
  540,892, `incidents` 79,035, `inactive_wells` 77,391, `petrinex_ba` 19,370, `petrinex_facilities`
  125,721, plus `loads`. FAISS (`data/vector_db/`, ~93 MB) holds 42,906 Petrinex chunks.
- Menu 3 measured **4 min 56 s** on 2026-09-28 with nothing to re-embed (Petrinex PDFs + embedding ~2 min,
  volumetric ~1 min, AER ~2 min); a first run from scratch is roughly 13–20 min.
- Tests are in `tests/` (`python -m pytest tests` from `metafor-agent-v3/`; pytest in `requirements-dev.txt`):
  49 pass, 2 skip unless `PETRINEX_SAMPLE_ZIP` points at a Petrinex monthly zip. They never email, call the
  LLM or change `data/`/`business_context/` (they fingerprint both), so don't run them during an update.
- **Decision (2026-09-28): keep the vector DB and RAG code** (`vector_store.py`, `rag/retrieval.py`,
  `rag/model.py`, the embed step in `build_db.py`) for company documents (roadmap 4). Today menu 3 still embeds
  the Petrinex PDFs, but the report doesn't search them, so `rag/retrieval.py` has no callers yet. Don't remove
  these without asking. Optional, offered but not decided: skip embedding the Petrinex chunks (saves ~2 min).
- The old `data/volumetric/` CSVs were deleted 2026-09-27 and the React boilerplate (`setupTests.js`,
  `reportWebVitals.js`, `web-vitals`) on 2026-09-28; the database is the only store for structured data.
- `langchain` (agents) is no longer a dependency; `langchain-core`, `-openai`, `-community` (PDF loader) and
  `-text-splitters` remain, plus `openai` (imported directly).
- Web UI is branded **"Atlas by Chirality"** in the style of chiralityresearch.org: grey `#525252`, gold
  `#FFD757`, white text, square corners, palette `C` at the bottom of `frontend/src/App.js`. Font is Roboto
  Condensed (npm `@fontsource/roboto-condensed`), a free stand-in for the site's licensed Univers Condensed —
  don't copy the Univers files. Logo/favicon are in `frontend/public/` (the logo is the site's animated GIF,
  chosen by the user).

## Roadmap (agreed order)
1. DONE: real reports verified (2026-09-27/28), tests in the repo, leftovers removed, chat agent removed,
   Petrinex rows in SQLite with stable citation IDs, web control panel (2026-09-28).
2. AER: Well Licence List, FIS incidents and Inactive Well List are DONE (2026-09-27, in `aer.py`; add a
   dataset by adding a `DATASETS` entry, a parser and a table). **Next two sources → two variables** (plan
   agreed 2026-09-28, one at a time, each verified before the next):
   a. **AER ST37 well list + ST103 code lists → producing areas/formations** (formation code = pool code // 100;
      ST37 has licensee names only, so join on licence number to `well_licences` for the BA code). First check
      whether Petrinex offers an easier well-level file.
   b. **Emissions indicators**: flare/vent/fuel volumes already in `volumes` (0 new downloads), then **AER ST60B**
      (annual xlsx, venting by source 2020→) joined facility → operator via `petrinex_facilities.operator_ba`.
      Fills the *performance* side of "emissions initiatives"; the initiatives themselves need documents (4).
   Later: casing failures, gas migration, ST49 drilling.
3. Dataset (next big step). Design agreed: **no table that joins raw rows** (different grains would multiply
   rows and give wrong totals). Instead an `operators` hub (name, several BA codes for mergers, priority,
   notes) and an **`operator_summary`** table: one row per operator with the calculated metrics, rebuilt by
   Python at the end of menu 3 (0 requests), dated for history, exported to Excel. Covers all ~423 active
   operators, not just the targets; the evidence code should then read from it so email and Excel agree.
   Later: a long `facts` table for document-derived variables, a `reports` archive, batch reports.
3b. **Located sources for emissions + technology initiatives** (researched and spot-checked 2026-09-28; none
   built yet). All name operators by company name (GHGRP and grants also give the CRA Business Number), so
   they need an alias table: BA code → legal names/BN, incl. predecessors (fits the `operators` hub in 3).
   - Emissions performance: **ECCC GHGRP facility CSVs** (open.canada.ca dataset a8ba14b7…; two ~11 MB CSVs,
     2004–2024, per facility CO2e/CH4 and flaring/venting/fugitive split; OGL-Canada; Easy).
   - Emissions initiatives: **Alberta Emission Offset Registry export** (alberta.csaregistries.ca, XLSX via an
     "Export Registry" form postback; 417 projects: pneumatics, solution gas, AGI, CCS, EOR; CSA terms, internal
     use; Medium, misses aggregator-run projects).
   - Technology + emissions: **federal Grants & Contributions** (open.canada.ca datastore API, exact
     `recipient_legal_name` filter, one call per operator; OGL-Canada; Easy) and **ERA projects**
     (eralberta.ca WordPress API, 422 projects; recipient/funding only on the HTML pages; licence wording
     differs between its Open Data Licence and site terms, so internal use only; Easy–Medium).
   - Technology signal: operators' own **Workday careers JSON** (e.g. Cenovus, Whitecap, Strathcona; one request
     per operator per run). Never Indeed/LinkedIn (terms forbid it); Job Bank open data has no employer names.
   - **SEDAR+ must not be automated** (terms forbid scraping; bot protection). Company PDFs via IR pages or the
     manual drop folder (4); SEC EDGAR's open API covers cross-listed operators' filings.
4. Company documents (drop folder for annual reports / investor decks) for technology, emissions, priorities:
   the RAG part. Index them with the existing vector pipeline (tagged by operator), have Python retrieve the
   top passages per operator × topic, and add them to the report evidence (still one LLM request).
5. Console: control panel DONE (2026-09-28); next screener and operator pages (read `operator_summary`, 0
   requests) and cheap follow-up questions on a saved report (1 request each). Later: company database.
- Reviewed 2026-09-28, **not needed yet**: splitting `evidence.py` (~320 lines) and `App.js` (~490 lines) —
  do it with roadmap 3/5; replacing the deprecated `langchain-community` PDF loader — only with a baseline
  comparison, since it feeds the reference tables; hosting prep. **Worth doing, offered**: low reasoning
  effort for the report (one line; verify with 1 request).

## Working notes
- Run commands from `metafor-agent-v3/` (`python main.py`); scripts importing `backend` need `PYTHONPATH=.`.
- Windows machine: the Bash tool is Git Bash; PowerShell is also available. Heredoc Python scripts in Git
  Bash mangle backslash escapes (`\b`, `\n`, `\d`): write such code with the Write/Edit tools instead.
- Embedding model load prints noisy progress bars; filter them when reading output.
- Delete `__pycache__` after any bulk `sed` over `backend/` (sed also rewrites `.pyc` files).
