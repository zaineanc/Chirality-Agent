"""Public or private companies (backend/core/public_companies.py) for the pages' ticker tags and Type filters."""
from fastapi import APIRouter

router = APIRouter()


@router.get("/companies/public")
def public_companies_by_group():
    """{name: {"ticker", "exchange", "listed_name"}} for the confirmed listed companies, keyed by the company group's
    name and by the main company's own filed name (the pages that list single companies, e.g. Well Rankings, show it)."""
    from sqlalchemy import select
    from ...core import public_companies
    from ...db import business_associates, company_summary
    from ..pages import map_data
    listed = public_companies.load()
    if not listed:
        return {}
    c = company_summary.c
    with map_data.get_engine().connect() as conn:
        groups = conn.execute(select(c.main_ba_code, c.group_name).where(c.main_ba_code.in_(list(listed)))).all()
        b = business_associates.c
        own = conn.execute(select(b.ba_code, b.legal_name).where(b.ba_code.in_(list(listed)))).all()
    out = {name: listed[code] for code, name in own if name}
    out.update({name: listed[code] for code, name in groups})
    return out
