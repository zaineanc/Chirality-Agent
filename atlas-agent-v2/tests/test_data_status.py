"""How old the stored data is (backend/pipeline/data_status.py: the app's data line, "Needs an update" and the notes),
and how a target-list name is searched (backend/core/targets.py)."""
from datetime import date
import pytest


@pytest.mark.parametrize("name, term", [
    ("Ovintiv Inc. (Canadian operations)", "OVINTIV"),
    ("Cenovus Energy Inc.", "CENOVUS ENERGY"),
    ("CNOOC Petroleum North America ULC", "CNOOC PETROLEUM NORTH AMERICA"),
    ("Peyto Exploration & Development Corp.", "PEYTO EXPLORATION & DEVELOPMENT"),
    ("Tourmaline Oil Corp", "TOURMALINE OIL"),
])
def test_search_term(name, term):
    from backend.core.targets import search_term
    assert search_term(name) == term


def test_data_status_staleness():
    from backend.pipeline.data_status import data_status, AER_DATASETS, PIPELINE_SOURCES
    note, warnings = data_status(today=date(2026, 9, 27))
    assert note.startswith("Data: ") and "2022-01 to 2026-08" in note and not warnings
    _, warnings = data_status(today=date(2027, 6, 1))
    # reference lists, volumes, each AER dataset and each medallion pipeline source (one not yet loaded warns too)
    assert len(warnings) == 2 + len(AER_DATASETS) + len(PIPELINE_SOURCES)
