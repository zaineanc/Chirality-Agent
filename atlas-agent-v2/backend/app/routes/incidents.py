# The Incidents page: the incident log, a page at a time (the search, filters, sorting and CSV run here).
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from .common import _json, _target_codes

router = APIRouter()


class TableQuery(BaseModel):
    """The table's state (frontend DataTable.js): its search, filters, sort, page and shown columns."""
    target: str | None = None
    search: str = ""
    filters: list[dict] = []
    sort: dict | None = None
    page: int = 0
    columns: list[str] = []      # the columns shown: the search looks in these
    export: list[dict] = []      # the CSV's columns: [{"key", "label", "digits"}]


def _scope(target):
    """(target, group name, BA codes) for a target-list name; every operator when none (404 for a name not listed)."""
    if not target:
        return {"target": None, "group_name": None, "ba_codes": None}
    group_name, codes = _target_codes(target)
    return {"target": target, "group_name": group_name, "ba_codes": codes}


@router.get("/data/incidents")
def incident_summary(request: Request, target: str | None = None):
    """The page's opening answer for every AER release, or (target = a target-list name) its company group's: the
    columns, the figures and each column's filter choices; the rows come from /data/incidents/rows."""
    from ..pages.incident_log import incident_summary as summary
    scope = _scope(target)
    return _json(request, {**summary(scope["ba_codes"]), **scope})


@router.post("/data/incidents/rows")
def incident_rows(request: Request, query: TableQuery):
    """One page of the table for the query: {"fields", "rows", "page", "matched", "total"}."""
    from ..pages.incident_log import incident_rows as rows
    scope = _scope(query.target)
    return _json(request, rows(scope["ba_codes"], query.model_dump()))


@router.post("/data/incidents/csv")
def incident_csv(query: TableQuery):
    """Every row the query keeps (all pages) as CSV, with the columns shown."""
    from ..pages.incident_log import incident_csv as csv_text
    scope = _scope(query.target)
    body = csv_text(scope["ba_codes"], query.model_dump(), query.export)
    return Response(body.encode("utf-8"), media_type="text/csv; charset=utf-8")
