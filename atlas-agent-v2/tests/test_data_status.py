"""How a target-list name is searched (backend/core/targets.py). How old the stored data is: the health check's
"sources" (backend/db/health.py)."""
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


