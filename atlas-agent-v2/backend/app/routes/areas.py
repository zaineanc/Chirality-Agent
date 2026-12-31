"""The Areas page routes (pages/areas_page.py). Built on pages/industry.py (every operator's production by facility)."""
from fastapi import APIRouter, HTTPException, Request

from .common import _json

router = APIRouter()


@router.get("/industry/areas")
def industry_areas(request: Request, province: str | None = None):
    """Every area ranked by its province's latest month, compactly (operator names once, rows as arrays, each name's
    company groups); one province when given; gzipped."""
    from ..pages.areas_page import area_list
    return _json(request, area_list(province or None))


@router.get("/industry/area")
def industry_area(name: str, province: str):
    """One area: its months, each operator's boe per month and its largest facilities; 404 when there is no such area."""
    from ..pages.areas_page import area_detail
    data = area_detail(name, province)
    if data is None:
        raise HTTPException(status_code=404, detail=f"No area {name!r} in {province}.")
    return data
