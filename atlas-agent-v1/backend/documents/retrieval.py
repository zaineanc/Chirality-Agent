import numpy as np
from .registry import EMBEDDED
from .vector_store import load_db

# Searches the vector DBs built by the update (menu 3) by meaning. The report uses it for narrative documents (today
# the AER in-situ performance presentations): Python picks a few passages per operator and topic, and the LLM gets
# only those, cited by page. Structured facts never come from here: they come from SQLite (report/evidence.py).

_databases = None


def get_databases():
    """Each embedded source's DB, loaded once on first use: {key: {"chunks", "vectors"}} (vectors unit length)."""
    global _databases
    if _databases is None:
        _databases = {}
        for key in EMBEDDED:
            db = load_db(key)
            if db is None:
                continue  # not downloaded yet: the report says the source isn't loaded
            index, chunks, _ = db
            if index.ntotal:
                vectors = index.reconstruct_n(0, index.ntotal)
            else:
                vectors = np.zeros((0, index.d), "float32")  # an empty index: no rows to reconstruct
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            _databases[key] = {"chunks": chunks, "vectors": vectors / np.where(norms == 0, 1, norms)}
    return _databases


def reload_databases():
    """Forget the loaded DBs (after an update rebuilt them)."""
    global _databases
    _databases = None


def _encode(texts):
    from .embeddings import get_model  # loaded on first search only
    vectors = get_model().encode(texts, convert_to_numpy=True)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def search(key, queries, where=lambda chunk: True, per_query=3):
    """For each query, the `per_query` chunks most similar in meaning among those `where` accepts:
    [[(similarity, chunk), ...] per query]. Empty lists when the source isn't loaded or nothing matches."""
    db = get_databases().get(key)
    rows = []
    if db:
        rows = [i for i, chunk in enumerate(db["chunks"]) if where(chunk)]
    if not rows:
        return [[] for _ in queries]
    similarity = db["vectors"][rows] @ _encode(list(queries)).T  # one column per query
    results = []
    for column in similarity.T:
        best = np.argsort(-column)[:per_query]
        results.append([(float(column[i]), db["chunks"][rows[i]]) for i in best])
    return results
