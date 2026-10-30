from functools import lru_cache
from ..core.config import EMBEDDING_MODEL

# The embedding model is loaded on first use, not on import: importing sentence-transformers and loading the model
# takes ~8 s and a few hundred MB, and only embedding new documents (an update) or searching them (a report on an
# operator with AER in-situ decks) needs it. The web panel, exports and updates with nothing new to embed never do.


@lru_cache(maxsize=1)
def get_model():
    """The sentence-transformers model (EMBEDDING_MODEL), loaded once per process."""
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(EMBEDDING_MODEL)
