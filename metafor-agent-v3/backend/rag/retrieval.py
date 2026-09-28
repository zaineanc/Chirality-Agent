from ..ingestion.sources import SOURCES
from ..ingestion.vector_store import load_db

# Reads the vector DBs built by ingestion. Kept for company documents (annual reports, investor
# presentations), where the report will retrieve passages by semantic search. The operator report doesn't
# use it today: its Petrinex, volumetric and AER facts come from SQLite (see mailer/evidence.py).

_databases = None


def normalize(text):
    # Table rows wrap across lines in the PDFs ("CANADIAN NATURAL\nRESOURCES LIMITED")
    return " ".join(text.split()).upper()


def get_databases():
    """Load every ingested source's DB once, on first use: {key: {"index", "chunks", "search_text"}}."""
    global _databases
    if _databases is None:
        _databases = {}
        for key in SOURCES:
            db = load_db(key)
            if db is None:
                print(f"No vector DB for '{key}' yet — run 'Update data sources' from the menu.")
                continue
            index, chunks, _ = db
            _databases[key] = {
                "index": index,
                "chunks": chunks,
                "search_text": [normalize(c["text"]) for c in chunks],
            }
    return _databases


def reload_databases():
    global _databases
    _databases = None


def format_results(databases, hits):
    """hits: [(key, chunk_index)] → (text for the LLM, {source_id: citation info})."""
    blocks = []
    source_map = {}
    for key, i in hits:
        chunk = databases[key]["chunks"][i]
        # IDs are the chunk's row in its source's store (they shift when the PDFs are re-ingested)
        source_id = f"{key.upper()}-{i}"
        page = chunk.get("page")
        source_map[source_id] = {
            "source": f"{chunk['title']}, p. {page}" if page else chunk["title"],
            "url": f"{chunk['url']}#page={page}" if page else chunk["url"],
            "retrieved_at": chunk.get("retrieved_at"),
        }

        header = f"[{source_id}] {source_map[source_id]['source']} (retrieved {chunk.get('retrieved_at')})"
        if chunk.get("columns"):
            header += f"\nColumns: {chunk['columns']}"
        blocks.append(f"{header}\n{chunk['text']}")

    return "\n\n".join(blocks), source_map


def keyword_hits(databases, term, document=""):
    """Every [(key, chunk_index)] whose text contains `term`, optionally only in documents titled like `document`."""
    needle = normalize(term)
    return [(key, i) for key, db in databases.items() for i, text in enumerate(db["search_text"])
            if needle in text and (not document or document.lower() in db["chunks"][i]["title"].lower())]
