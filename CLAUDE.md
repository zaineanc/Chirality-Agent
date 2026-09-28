# Chirality Agent — context for Claude

The project lives in `metafor-agent-v3/`: an internal tool for Chirality Research that builds source-backed
profiles of **Alberta** oil & gas (E&P) operators from public data and emails an operator report. It reuses
the METAFOR v2 RAG pipeline (PDF → chunks → `all-MiniLM-L6-v2` → FAISS). See `metafor-agent-v3/README.md`
for setup and menu options, and `business_context/README.md` for how the company profile and target list work.

## The brief it is working toward
A dataset of the 30–50 target operators covering: production, well count, producing areas/formations,
oil vs. gas weighting, operated infrastructure, produced-water indicators, acquisition activity, technology
initiatives, emissions initiatives, integrity events, and operational priorities — from public sources
(Petrinex, AER, company filings/reports, announcements). **Scope is Alberta only for now.**

Status: production, oil/gas weighting, infrastructure and produced-water indicators are covered from
Petrinex; well count and integrity events from AER (plus inactive wells); acquisitions and formations are
partial; emissions, technology and priorities are not in the data yet (listed in `NOT_IN_DATA` in `backend/rag/prompt.py`).

## How a report works (keep it this way)
1. Menu 3 (`update_all_sources`) downloads data — no LLM involved:
   - Petrinex PDFs (BA list, Facility IDs, field/pool codes) → chunks → FAISS in `data/vector_db/`.
   - Petrinex monthly volumetric CSVs (2022-01 →) → totals per operator × activity × product → SQLite
     `volumes` table (`backend/ingestion/volumetric.py`, tables in `backend/db.py`).
   - AER snapshots (Well Licence List, FIS Incident Release Report, Inactive Well Licence List) → SQLite
     `well_licences`, `incidents`, `inactive_wells` (`backend/ingestion/aer.py`, `download.py`).
2. Menu 4/1 (`backend/mailer/executor.py`): takes the **first 5 `high`-priority rows, in file order**, of
   `business_context/target_operators.csv`; `backend/mailer/evidence.py` gathers each operator's evidence in
   Python (BA rows and facility counts by text search over the FAISS chunk store; volumes and AER data from
   SQLite), then the LLM gets everything in **one request** (`answer_from_evidence` in `backend/rag/llm.py`).
3. The answer is JSON table + Markdown (SUMMARY, OPERATOR PROFILES, RELEVANCE TO OUR BUSINESS, DATA GAPS);
   `backend/mailer/writer.py` builds the HTML email (data-date line, summary, table, report, sources).

Web UI chat (`backend/server.py` → `ask_llm`) is a LangChain agent loop capped at 3 model calls
(`MAX_AGENT_CALLS`); it can search the PDF chunks but **not** the SQLite volumes. The user considers the chat
of little value; the plan is to replace it with a console (screener, operator pages, report builder).

## Principles and constraints
- **Requests are the scarce resource.** OpenRouter free models allow 50 requests/day per account, shared
  across all free models, resetting 00:00 UTC. A report must stay at 1 request (max 3 on empty answers).
  Never add retries on rate-limit errors (`max_retries=0`; `_write_answer` stops on `RateLimitError`).
  Check remaining quota without spending any: `GET https://openrouter.ai/api/v1/key` →
  `free_model_daily_requests`. Don't rotate multiple accounts to dodge limits.
- **Python computes every number** (counts, totals, ratios, changes); the LLM reports them as given and only
  interprets. Business-context notes are "our notes", never cited as sources.
- **Keep the prompt lean.** Evidence is stated once in a preamble,
  rows carry short citation IDs (`PETRINEX-n`, `FACILITY-COUNT-n`, `VOLUMES-n`, `WELLS-n`, `INCIDENTS-n`,
  `INACTIVE-n`). A 5-operator report prompt is ~11k tokens.
- **Don't over-engineer.** The user prefers simple, incremental changes; propose before large refactors.
- **Updates are manual** (menu 3), not scheduled. Reports print the data's age and warn when stale.
- **Menu 3 runs its steps one after another on purpose** — no parallel runs, so there are never concurrent
  writers to the database. To make updates faster, skip unchanged files or refresh sources on their own
  schedule instead.
- **Verify before building on top**: confirm a change works (tests, and a real report when quota allows)
  before stacking the next phase on it.
- The vector DB stays FAISS files; it does not go into SQLite.

## Data and safety
- Git-ignored, never commit: `.env` (OpenRouter key, Gmail app password), `data/` (FAISS, `metafor.db`,
  logs), and `business_context/*` except README and `_example_*` (company profile and target list are
  confidential — don't copy target-list names into committed files).
- `DATABASE_URL` (default `sqlite:///…/data/metafor.db`) can point at a company DB later; keep SQL portable
  (SQLAlchemy Core, delete-then-insert in one transaction instead of engine-specific upserts).
- Petrinex volumetric storage rules: a month's rows and its `loads` record are replaced together in one transaction;
  months not published return 404 and are skipped; the last 12 stored months are refreshed each update.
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

## Current settings
- Model: `LLM_MODEL=nvidia/nemotron-3-super-120b-a12b:free` in `.env` (code default is still
  `nvidia/nemotron-3.5-lightning:free`). Not yet verified with a real report as of 2026-09-27.
- The user is in Calgary (Mountain Time): the OpenRouter reset is 6 PM MDT / 5 PM MST.

## Current state (2026-09-27)
- **Nothing since commit `d5101cf` is committed**: Petrinex volumetric data, SQLite database, AER integration, report
  format changes, business-context docs and this file are all uncommitted.
- `data/metafor.db` (~118 MB): `volumes` 696,514 rows (56 months, 2022-01 → 2026-08), `well_licences`
  540,892, `incidents` 79,035, `inactive_wells` 77,118, plus `loads`.
- Menu 3 takes ~6–11 min routinely (Petrinex PDF step ~3–8 min estimated, Petrinex volumetric ~1 min, AER ~2 min
  measured); a first run from scratch ~13–20 min. It uses **0 LLM requests**.
- Tests (40, all passing) and a model check script exist only in a Claude session scratch folder, not in the
  repo — recreate or move them into `tests/`.
- Unused leftovers, safe to delete once the user agrees: `frontend/src/setupTests.js`,
  `frontend/src/reportWebVitals.js`. (The old `data/volumetric/` CSVs were deleted 2026-09-27; the database
  is the only store.)
- `.env.example` is stale: email is needed for menu 1 and 4 (not just 1), and it lacks `DATABASE_URL`.
- Web UI is branded **"Atlas by Chirality"** in the style of chiralityresearch.org: grey `#525252`, gold
  `#FFD757`, white text, square corners, palette `C` at the bottom of `frontend/src/App.js`. Font is Roboto
  Condensed (npm `@fontsource/roboto-condensed`), a free stand-in for the site's licensed Univers Condensed —
  don't copy the Univers files. Logo/favicon are in `frontend/public/` (the logo is the site's animated GIF, chosen by the user).

## Roadmap (agreed order)
1. Verify a real report on the new model (it now includes the AER sections); commit; add the test suite to
   the repo (`tests/`); remove the unused leftovers listed above.
2. AER: Well Licence List, FIS incidents and Inactive Well List are DONE (2026-09-27, in `aer.py`; add a
   dataset by adding a `DATASETS` entry, a parser and a table). Next: ST37 + ST103 for formations (first
   check whether Petrinex has an easier well-level file); casing failures, gas migration, ST49 drilling.
3. Dataset: `facts` + `reports` tables, batch all target operators (groups of 5), Excel export,
   "report on specific operators" option; allow several BA codes per operator (mergers).
4. Company documents (drop folder for annual reports / investor decks) for technology, emissions, priorities.
5. Console replacing the chat. Later: company database, replace the deprecated `langchain-community` PDF loader.

## Working notes
- Run commands from `metafor-agent-v3/` (`python main.py`); scripts importing `backend` need `PYTHONPATH=.`.
- Windows machine: the Bash tool is Git Bash; PowerShell is also available.
- Embedding model load prints noisy progress bars; filter them when reading output.
