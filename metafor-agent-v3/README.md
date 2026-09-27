# Chirality Agent v1 — Oil & Gas

A RAG tool for building source-backed profiles of E&P operators. It downloads public data, stores it
in a FAISS vector database and answers questions through an LLM on OpenRouter. Answers come back as an
operator table plus a report, either by email or in a React web UI.

v3 reuses the v2 pipeline (PyPDFLoader → text splitter → `all-MiniLM-L6-v2` embeddings → FAISS),
repurposed for oil and gas.

**MVP source:** Petrinex public reference reports for Alberta: Business Associate identifiers,
Facility IDs, Field Codes, and Field & Pool Codes.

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
| `3` | **Update data sources.** Downloads every registered source and rebuilds its vector DB. Run this first. Only new or changed chunks are embedded, so the first build is slow and later updates are quick. |
| `2` | **Web UI.** FastAPI on `http://localhost:8000`, React on `http://localhost:3000`. |
| `1` | **Update + email.** Updates the data, asks for an operator report and emails it to `EMAIL_RECIPIENTS`. |
| `4` | **Email only.** Same report from the data you already have, with no re-scrape (just the LLM time). |

The email is only sent if the LLM's answer contains an operator table. Otherwise nothing is sent and the
raw answer is saved to `data/logs/`.

## Project structure

```
metafor-agent-v3/
├── main.py                        # Menu entry point
├── business_context/              # Files the LLM gets as business context (.md/.txt/.csv/.xlsx)
├── backend/
│   ├── config.py                  # Paths and .env settings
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
│   │   └── vector_store.py        # Save/load FAISS index + chunks
│   ├── rag/
│   │   ├── model.py               # Embedding model
│   │   ├── retrieval.py           # `retrieve` tool, searches every source
│   │   ├── business_context.py    # Reads business_context/
│   │   ├── prompt.py              # System prompt + operator fields
│   │   ├── output.py              # Splits JSON/report, links citations
│   │   └── llm.py                 # LangChain agent, ask_llm()
│   └── mailer/                    # Email report
├── frontend/                      # React web UI
└── data/vector_db/                # <source>_index.faiss + <source>_chunks.json (generated)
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

- **Petrinex reference data only.** It covers operator identity and status, facilities and their
  operators, fields and pools. It has no production volumes, well counts, emissions or corporate
  events, and the LLM is told to report those as "Not in sources". Candidate next sources are the
  Petrinex volumetric CSV downloads (via Playwright), the Petrinex `.htm` code lists, AER data and
  company filings.
- **Semantic search returns the top matches, not full tables.** "How many facilities does X
  operate?" can't be answered exactly through RAG. Aggregate questions will need a structured
  (table-based) path as more sources are added.
- **No OCR.** Ingestion reads the PDFs' text layer, which is fine for Petrinex.
