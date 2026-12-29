"""The Water page route (pages/water.py)."""
from fastapi import APIRouter, Request

from .common import _json

router = APIRouter()


@router.get("/industry/water")
def industry_water(request: Request, province: str | None = None):
    """Frac water by source, haul, reuse, efficiency, operators completing near each other, produced water near new
    completions and water moved between facilities; one province when given; gzipped."""
    from ..pages.water import water
    return _json(request, water(province or None))
