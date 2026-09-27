from langchain_core.tools import tool
from .model import model
from ..ingestion.sources import SOURCES
from ..ingestion.vector_store import load_db

MAX_RESULTS = 15  # every result is resent to the LLM on each later step, so keep them small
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


def _select(source):
    databases = get_databases()
    if source:
        databases = {key: db for key, db in databases.items() if key == source}
    return databases


def format_results(databases, hits):
    """hits: [(key, chunk_index)] → (text for the LLM, {source_id: citation info})."""
    blocks = []
    source_map = {}
    for key, i in hits:
        chunk = databases[key]["chunks"][i]
        # Stable IDs (source + row) so repeated tool calls never reuse an ID for different text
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


@tool(response_format="content_and_artifact")
def retrieve(query: str, k: int = 6, source: str = ""):
    """Semantic search over the ingested public oil & gas data. Best for descriptive questions
    ("gas plants", "water disposal facilities"). For exact names or codes use keyword_search.
    Optionally pass `source` (a source key from AVAILABLE DATA SOURCES) to search only that source."""
    databases = _select(source)
    if not databases:
        return "No data has been ingested for this source yet.", {}

    k = max(1, min(k, MAX_RESULTS))
    q = model.encode([query]).astype("float32")

    hits = []
    for key, db in databases.items():
        distances, ids = db["index"].search(q, k)
        hits += [(float(d), key, int(i)) for d, i in zip(distances[0], ids[0]) if i >= 0]
    hits.sort()

    return format_results(databases, [(key, i) for _, key, i in hits[:k]])


@tool(response_format="content_and_artifact")
def keyword_search(term: str, document: str = "", limit: int = 6, source: str = ""):
    """Exact, case-insensitive text search over the ingested data. Use it for operator/company names,
    BA codes, facility codes, field, pool or formation names (e.g. "WHITECAP RESOURCES", "A5BE", "MONTNEY").
    `document` optionally restricts results to documents whose title contains it (e.g. "Business Associate",
    "Facility IDs", "Pool"). Returns at most `limit` matching chunks plus the total number of matches."""
    databases = _select(source)
    if not databases:
        return "No data has been ingested for this source yet.", {}

    limit = max(1, min(limit, MAX_RESULTS))
    hits = keyword_hits(databases, term, document)

    if not hits:
        return f'No chunks contain "{term}".', {}

    content, source_map = format_results(databases, hits[:limit])
    summary = (f'"{term}" appears in {len(hits)} chunk(s); showing the first {min(limit, len(hits))}. '
               "Chunk counts are not row counts.")
    return f"{summary}\n\n{content}", source_map
