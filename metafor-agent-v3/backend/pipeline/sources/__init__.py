from .ghgrp import GHGRPSource
from .grants import FederalGrantsSource

# Pipeline sources, run in this order (grants queries the names GHGRP links, so GHGRP comes first).
# To add a source: a module here with a PipelineSource subclass, its silver tables in backend/db.py, a line below.
SOURCES = [
    GHGRPSource(),
    FederalGrantsSource(),
]
SOURCES_BY_KEY = {source.key: source for source in SOURCES}
