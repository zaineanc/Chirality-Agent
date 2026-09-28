# Chirality Agent v1 — Oil & Gas

A RAG tool for building source-backed profiles of E&P operators. It downloads public data, stores it
in a FAISS vector database and answers questions through an LLM on OpenRouter. Answers come back as an
operator table plus a report, either by email or in a React web UI.

v3 reuses the v2 pipeline (PyPDFLoader → text splitter → `all-MiniLM-L6-v2` embeddings → FAISS),
repurposed for oil and gas.

**MVP sources:** Petrinex public reference reports for Alberta (Business Associate identifiers,
Facility IDs, Field Codes, and Field & Pool Codes), plus Petrinex monthly volumetric data from 2022-01
onward for production and water volumes, and three AER datasets: the Well Licence List, the FIS Incident
Release Report and the Inactive Well Licence List (well counts, integrity events, inactive wells).

## Setup

Run these from `metafor-agent-v3/`:

```bash
cp .env.example .env              # add OPENROUTER_KEY (and the email settings for option 1)
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

Then add your business context to `business_context/` (see the README in that folder).

## Running

```bash
python main.py
```

| Option | What it does |
|---|---|
| `3` | **Update data sources.** Downloads every registered source and rebuilds its vector DB, then updates the Petrinex volumetric and AER data. Run this first. Only new or changed chunks are embedded, and only missing volumetric months (plus the last 12, for amendments) are downloaded, so the first run is slow and later updates are quick. |
| `2` | **Web UI.** FastAPI on `http://localhost:8000`, React on `http://localhost:3000`. |
| `1` | **Update + email.** Updates the data, asks for an operator report and emails it to `EMAIL_RECIPIENTS`. |
| `4` | **Email only.** Same report from the data you already have, with no re-scrape (just the LLM time). |

The report uses **one LLM request**: the first 5 high-priority operators in `target_operators.csv`
are looked up in Python (BA rows, facility counts, production and water totals) and sent to the LLM
together. Without a target list, the LLM searches the data itself (at most 3 model calls). Before
querying, the report prints how old the data is, since updates are manual.

The email is only sent if the LLM's answer contains an operator table. Otherwise nothing is sent and the
raw answer is saved to `data/logs/`.

### Petrinex volumetric data

Petrinex publishes one zipped CSV per production month (~8 MB zipped, ~125 MB unzipped). Each month is
totalled per operator × activity × product and stored in the `volumes` table of the database (the zips
are not kept); the `loads` table records every stored month. A month's rows are replaced in one
transaction together with its `loads` record, so nothing is counted twice or half-saved; a month that
fails to download keeps its previous data and is retried on the next update, and months Petrinex hasn't
published yet are skipped.

### AER data

`backend/ingestion/aer.py` downloads three Alberta Energy Regulator snapshots into the database: the Well
Licence List (daily CSV, ~60 MB, ~2 min to download), the FIS Incident Release Report (monthly CSV, ~42 MB)
and the Inactive Well Licence List (daily XLSX, ~12 MB). Each table is replaced whole, in one transaction,
and only when the file changed; a failed or incomplete download keeps the previous snapshot. AER blocks
Python's default User-Agent, so `backend/ingestion/download.py` sends a descriptive one. This is an internal
research tool: AER's terms allow that use with attribution (reports cite AER as the source). Sharing reports
or the dataset outside Chirality would need AER's permission first.

### Database

Structured data lives in a SQLite file, `data/metafor.db` (git-ignored). Tables are defined in
`backend/db.py`. To use a company database instead, set `DATABASE_URL` in `.env`, e.g.
`mssql+pyodbc://...` or `postgresql+psycopg://...` (plus that database's driver); the code only uses
portable SQL. The vector DB (FAISS) stays in `data/vector_db/`. To browse the data, open the file in a
SQLite viewer such as DB Browser for SQLite, in read-only mode while an update might be running.

## Project structure

```
metafor-agent-v3/
├── main.py                        # Menu entry point
├── business_context/              # Files the LLM gets as business context (.md/.txt/.csv/.xlsx)
├── backend/
│   ├── config.py                  # Paths and .env settings
│   ├── db.py                      # Database connection + table definitions
│   ├── server.py                  # FastAPI app (POST /ask)
│   ├── run_processes.py           # Starts the backend and frontend
│   ├── ingestion/
│   │   ├── sources/               # One scraper per data source
│   │   │   ├── base.py            # Source base class (the scraper contract)
│   │   │   ├── petrinex.py        # Petrinex PDF reports
│   │   │   └── __init__.py        # SOURCES registry
│   │   ├── loaders.py             # File loaders (PDF, as in v2)
│   │   ├── chunking.py            # Row-aware, change-stable chunking for tables
│   │   ├── build_db.py            # Chunk → embed (reusing unchanged) → save, per source
│   │   ├── vector_store.py        # Save/load FAISS index + chunks
│   │   ├── volumetric.py          # Petrinex monthly volumes → per-operator totals in the database
│   │   ├── aer.py                 # AER well licences, incidents, inactive wells → database
│   │   └── download.py            # Shared HTTP download (User-Agent, "not modified" check)
│   ├── rag/
│   │   ├── model.py               # Embedding model
│   │   ├── retrieval.py           # `retrieve` tool, searches every source
│   │   ├── business_context.py    # Reads business_context/
│   │   ├── prompt.py              # System prompt + operator fields
│   │   ├── output.py              # Splits JSON/report, links citations
│   │   └── llm.py                 # LangChain agent, ask_llm()
│   └── mailer/                    # Email report (evidence.py gathers the report's data)
├── frontend/                      # React web UI
└── data/                          # Generated
    ├── metafor.db                 # SQLite database: volumes, AER tables, loads
    ├── vector_db/                 # <source>_index.faiss + <source>_chunks.json
    └── logs/                      # Raw LLM answers for each emailed report
```

## Adding a data source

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

Ingestion, retrieval, citations and the prompt pick up the new source automatically. Each source
gets its own vector DB, and citation IDs are prefixed with the source key (e.g. `PETRINEX-1042`).

## Current limitations

- **Petrinex data only.** It covers operator identity and status, facilities and their operators,
  fields and pools, and (in the emailed report) production and water volumes. It has no well counts,
  emissions or corporate events, and the LLM is told to report those as "Not in sources". Candidate
  next sources are the Petrinex `.htm` code lists, AER data and company filings.
- **Volumes are in the emailed report only.** The web UI's chat can't search them yet.
- **Semantic search returns the top matches, not full tables.** "How many facilities does X
  operate?" can't be answered exactly through RAG. Aggregate questions will need a structured
  (table-based) path as more sources are added.
- **No OCR.** Ingestion reads the PDFs' text layer, which is fine for Petrinex.
