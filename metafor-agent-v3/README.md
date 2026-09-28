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
| `3` | **Update data sources.** Downloads the Petrinex PDFs (saving their rows to the database and the vector DB), then the Petrinex volumetric and AER data. Run this first. Uses no LLM requests. Only changed chunks are re-embedded, only missing volumetric months (plus the last 12, for amendments) are downloaded, and unchanged AER files are skipped: about 5 minutes routinely, 13–20 minutes the first time. |
| `2` | **Web control panel.** FastAPI on `http://localhost:8000`, React on `http://localhost:3000`. Runs options 3, 4 and 1 from the browser (one at a time, with a live log) and shows the report, the data's age and the free requests left. Pick up to 5 operators from the target list and edit the recipients for that run (`.env` stays unchanged). No chat. |
| `1` | **Update + email.** Updates the data, then builds the report and emails it to `EMAIL_RECIPIENTS`. |
| `4` | **Email only.** Same report from the data you already have. |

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

`backend/ingestion/aer.py` downloads three Alberta Energy Regulator snapshots into the database: the Well
Licence List (daily CSV, ~60 MB, ~2 min to download), the FIS Incident Release Report (monthly CSV, ~42 MB)
and the Inactive Well Licence List (daily XLSX, ~12 MB). Each table is replaced whole, in one transaction,
and only when the file changed; a failed or incomplete download keeps the previous snapshot. AER blocks
Python's default User-Agent, so `backend/ingestion/download.py` sends a descriptive one. This is an internal
research tool: AER's terms allow that use with attribution (reports cite AER as the source). Sharing reports
or the dataset outside Chirality would need AER's permission first.

### Database

Structured data lives in a SQLite file, `data/metafor.db` (git-ignored, ~140 MB), with the tables defined in
`backend/db.py`:

| Table | Holds |
|---|---|
| `petrinex_ba`, `petrinex_facilities` | Petrinex BA and Facility ID rows |
| `volumes` | Petrinex monthly totals per operator × activity × product |
| `well_licences`, `incidents`, `inactive_wells` | AER snapshots |
| `loads` | What each source stored and when |

To use a company database instead, set `DATABASE_URL` in `.env`, e.g. `mssql+pyodbc://...` or
`postgresql+psycopg://...` (plus that database's driver); the code only uses portable SQL. The vector DB
(FAISS) stays in `data/vector_db/`. To browse the data, open the file in a SQLite viewer such as DB Browser
for SQLite, in read-only mode while an update might be running.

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
├── backend/
│   ├── config.py                  # Paths and .env settings
│   ├── db.py                      # Database connection + table definitions
│   ├── server.py                  # FastAPI control panel API (/status, /jobs)
│   ├── jobs.py                    # Runs one menu action at a time in the background
│   ├── run_processes.py           # Starts the backend and frontend
│   ├── ingestion/
│   │   ├── sources/               # One scraper per document source
│   │   │   ├── base.py            # Source base class (the scraper contract)
│   │   │   ├── petrinex.py        # Petrinex PDF reports + their database tables
│   │   │   └── __init__.py        # SOURCES registry
│   │   ├── loaders.py             # File loaders (PDF, as in v2)
│   │   ├── chunking.py            # Row-aware, change-stable chunking for tables
│   │   ├── build_db.py            # Update: chunk → tables → embed (reusing unchanged) → save; runs every source
│   │   ├── vector_store.py        # Save/load FAISS index + chunks
│   │   ├── volumetric.py          # Petrinex monthly volumes → per-operator totals in the database
│   │   ├── aer.py                 # AER well licences, incidents, inactive wells → database
│   │   └── download.py            # Shared HTTP download (User-Agent, "not modified" check)
│   ├── rag/
│   │   ├── model.py               # Embedding model
│   │   ├── retrieval.py           # Reads the vector DBs (kept for company documents)
│   │   ├── business_context.py    # Reads business_context/
│   │   ├── prompt.py              # System prompt + operator fields
│   │   ├── output.py              # Splits JSON/report, links citations
│   │   ├── quota.py               # Free-request check (costs no request)
│   │   └── llm.py                 # The report's single LLM request
│   └── mailer/                    # evidence.py gathers the evidence, executor.py runs the report,
│                                  # writer.py builds and sends the email
├── frontend/                      # React control panel (Atlas by Chirality)
├── tests/                         # pytest suite
└── data/                          # Generated, git-ignored
    ├── metafor.db                 # SQLite database
    ├── vector_db/                 # <source>_index.faiss + <source>_chunks.json
    └── logs/                      # Raw LLM answer of each report
```

## Adding a data source

**A table of records** (like the volumetric and AER data): add a table to `backend/db.py` and a download,
check and save step (see `aer.py`, where a new dataset is a `DATASETS` entry plus a parser), call it from
`update_all_sources` in `build_db.py`, and add an evidence section in `mailer/evidence.py` that queries it.

**Documents** (PDFs or pages of text, for the vector DB):

1. Create `backend/ingestion/sources/<name>.py` with a `Source` subclass. Set `key`, `name` and a
   `description` of what the data can and can't answer (the LLM reads this). Implement
   `fetch_documents()` so it returns LangChain `Document`s with `title`, `url`, `page`, `columns` and
   `retrieved_at` in their metadata.
2. If you need a new file type (HTML, CSV, a Playwright download), add a loader to `loaders.py`.
   Prose documents can use the default chunking (v2's text splitter). For tables, override
   `split_documents()` like `petrinex.py` does. It uses `chunking.py` to keep whole rows together,
   with chunk boundaries that don't move when rows are added, so unchanged chunks are never re-embedded.
3. Register an instance in `backend/ingestion/sources/__init__.py`.
4. Run menu option 3.

Each document source gets its own vector DB. The report doesn't search the vector DB yet: a source whose
rows the report needs saves them to the database too (see `save_tables` in `petrinex.py`), and
`mailer/evidence.py` queries them.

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
