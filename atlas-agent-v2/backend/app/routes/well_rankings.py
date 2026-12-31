"""The Well Rankings page route (pages/well_rankings.py), built on the map cache."""
from fastapi import APIRouter, Request

from .common import _json

router = APIRouter()


@router.get("/industry/well-rankings")
def industry_well_rankings(request: Request, province: str | None = None, formation: str | None = None,
                           field: str | None = None, q: str | None = None, operator: str | None = None):
    """The producing wells ranked by their 12-month average rate, with the figures and the next filters' options;
    operator = a company group's wells only; gzipped."""
    from ..pages.well_rankings import rankings
    return _json(request, rankings(province or None, formation or None, field or None, q or None,
                                   operator=operator or None))
