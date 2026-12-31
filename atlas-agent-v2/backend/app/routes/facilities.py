"""The Facilities page routes (pages/facilities_page.py). Built on pages/industry.py (every operator's production by facility)."""
from fastapi import APIRouter, HTTPException

from ..pages import facilities_page as F

router = APIRouter()


def _rate(rate):
    """"month" = boe/mo; anything else = avg boe/d."""
    if rate == "month":
        return "month"
    return "day"


@router.get("/industry/facilities")
def industry_facilities(province: str = "All", type: str = "", q: str = "", rate: str = "day", limit: int = F.LIMIT,
                        operator: str = ""):
    """Every facility that produced, ranked by its latest month; the first `limit` that match the province, operator
    (a company group), asset type and search (name, facility ID, operator, area)."""
    return F.ranked(province=province, asset_type=type, q=q, rate=_rate(rate), limit=limit, operator=operator)


@router.get("/industry/facility")
def industry_facility(id: str, rate: str = "day"):
    """One facility: its facts, production by product over the months, figures and operators."""
    out = F.facility(id, rate=_rate(rate))
    if out is None:
        raise HTTPException(404, f"No production for facility {id}")
    return out
