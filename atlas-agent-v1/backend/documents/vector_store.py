import os
import json
import faiss
from ..core.config import VECTOR_DB_DIR

# One FAISS index + one chunks file per source. Row i of the index is chunk i.
# The chunks file also records which embedding model built the index.


def db_paths(key):
    return (
        os.path.join(VECTOR_DB_DIR, f"{key}_index.faiss"),
        os.path.join(VECTOR_DB_DIR, f"{key}_chunks.json"),
    )


def save_db(key, index, chunks, embedding_model):
    if index.ntotal != len(chunks):
        raise ValueError(f"{key}: index has {index.ntotal} vectors but there are {len(chunks)} chunks")

    os.makedirs(VECTOR_DB_DIR, exist_ok=True)
    index_file, chunks_file = db_paths(key)

    # Write both files fully before replacing either, so an interrupted run
    # never leaves the index and chunks out of step.
    faiss.write_index(index, index_file + ".tmp")
    with open(chunks_file + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"embedding_model": embedding_model, "chunks": chunks}, f)

    os.replace(index_file + ".tmp", index_file)
    os.replace(chunks_file + ".tmp", chunks_file)


def remove_db(key):
    """Delete a source's vector DB files. Returns True if there were any."""
    removed = False
    for path in db_paths(key):
        if os.path.exists(path):
            os.remove(path)
            removed = True
    return removed


def load_db(key):
    """Return (index, chunks, embedding_model) for a source, or None if it hasn't been ingested yet."""
    index_file, chunks_file = db_paths(key)
    if not (os.path.exists(index_file) and os.path.exists(chunks_file)):
        return None

    index = faiss.read_index(index_file)
    with open(chunks_file, encoding="utf-8") as f:
        data = json.load(f)
    # Older DBs stored a bare list of chunks, without the model name
    if isinstance(data, list):
        chunks, embedding_model = data, None
    else:
        chunks, embedding_model = data["chunks"], data["embedding_model"]

    if index.ntotal != len(chunks):
        raise ValueError(f"{key}: vector DB is out of sync ({index.ntotal} vectors, {len(chunks)} chunks) — re-run the update (menu 3)")

    return index, chunks, embedding_model
