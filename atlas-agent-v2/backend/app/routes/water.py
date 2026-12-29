"""The Water page route (pages/water.py)."""
from fastapi import APIRouter, Request

from .common import _json

router = APIRouter()


@router.get("/industry/water")
def industry_water(request: Request, province: str | None = None, operator: str | None = None, years: int = 3,
                   formation: str | None = None, source: str | None = None, kind: str | None = None):
    """Frac water by source, haul, reuse, efficiency, operators completing near each other, produced water near new
    completions and water moved between facilities, the operator and well rankings; one province and one company group
    when given; gzipped."""
    from ..pages.water import water
    return _json(request, water(province or None, operator or None, years, formation or None, source or None,
                                kind or None))


@router.get("/industry/water/route")
def industry_water_route(request: Request, province: str, licence: str):
    """One well's roads to its filed water sources and to the nearest known source, and the lakes and rivers near."""
    from fastapi import HTTPException
    from ..pages.water_wells import route
    out = route(province, licence)
    if out is None:
        raise HTTPException(404, "No water route for that well")
    return _json(request, out)


@router.get("/industry/water/disclosure")
def industry_water_disclosure(request: Request, province: str, licence: str):
    """One well's frac jobs and water sources as disclosed to the regulator."""
    from ..pages.water_wells import disclosure
    return _json(request, disclosure(province, licence))
