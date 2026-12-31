"""The Land Sales page routes (pages/land_sales_page.py)."""
from fastapi import APIRouter, HTTPException, Request

from .common import _json

router = APIRouter()


@router.get("/industry/land-sales")
def industry_land_sales(request: Request, province: str | None = None, operator: str | None = None):
    """Every sale since 2024 (offered first), the bonus and hectares sold per month, the last 12 months' figures and
    buyers, every buyer's name; one province when given; one buyer's parcels when `operator` names one; gzipped."""
    from ..pages.land_sales_page import land_sales
    return _json(request, land_sales(province or None, operator or None))


@router.get("/industry/land-sale")
def industry_land_sale(province: str, key: str):
    """One sale's parcels (`key` = its date, or its month in Saskatchewan); 404 when there is no such sale."""
    from ..pages.land_sales_page import land_sale
    data = land_sale(province, key)
    if data is None:
        raise HTTPException(status_code=404, detail=f"No land sale {key!r} in {province}.")
    return data
