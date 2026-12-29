"""The Tables page (pages/data_tables.py): the silver, conformed and gold tables, a page at a time, and their export."""
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .common import _json

router = APIRouter()


class TableQuery(BaseModel):
    """The table's state (frontend DataTable.js): its search, filters, sort, page and shown columns."""
    search: str = ""
    filters: list[dict] = []
    sort: dict | None = None
    page: int = 0
    columns: list[str] = []   # the columns shown: the search looks in these, the export writes these


def _missing(name):
    return HTTPException(404, f"No table {name!r} on the Tables page")


@router.get("/tables")
def tables_list(request: Request):
    """Every table offered: name, layer, purpose, rows, last loaded."""
    from ..pages.data_tables import catalog
    return _json(request, catalog())


@router.get("/tables/{name}")
def table_summary(request: Request, name: str):
    """One table's columns and each column's filter choices; the rows come from /tables/{name}/rows."""
    from ..pages.data_tables import summary
    try:
        return _json(request, summary(name))
    except KeyError:
        raise _missing(name)


@router.post("/tables/{name}/rows")
def table_rows(request: Request, name: str, query: TableQuery):
    """One page of the table for the query: {"fields", "rows", "page", "matched", "total"}."""
    from ..pages.data_tables import rows
    try:
        return _json(request, rows(name, query.model_dump()))
    except KeyError:
        raise _missing(name)


@router.post("/tables/{name}/export")
def table_export(name: str, query: TableQuery, format: str = "csv"):
    """Every row the query keeps (all pages), the columns shown, as CSV (streamed) or Parquet."""
    from ..pages.data_tables import export_csv, export_parquet
    headers = {"Content-Disposition": f'attachment; filename="{name}.{format}"'}
    try:
        if format == "parquet":
            body = export_parquet(name, query.model_dump(), query.columns)
            return Response(body, media_type="application/vnd.apache.parquet", headers=headers)
        if format != "csv":
            raise HTTPException(400, "format is csv or parquet")
        chunks = export_csv(name, query.model_dump(), query.columns)
        return StreamingResponse(chunks, media_type="text/csv; charset=utf-8", headers=headers)
    except KeyError:
        raise _missing(name)
