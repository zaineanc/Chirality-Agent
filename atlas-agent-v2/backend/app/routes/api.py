"""Atlas's API, version 1: the exports for scripts and other tools, with a key (backend/app/api_keys.py). Internal for
now: every key is a Chirality staff key. Each download carries its credit (X-Atlas-Credit, from core/credits.py), is
logged (data/api_usage.jsonl) and counts toward the key's daily allowance (one per export a day unless set);
/api/v1/licences lists every publisher's credit and terms. The target-list exports are never served (confidential).

    curl -H "Authorization: Bearer atl_..." http://localhost:8000/api/v1/exports
    curl -H "Authorization: Bearer atl_..." --compressed -o wells.csv http://localhost:8000/api/v1/exports/wells
"""
from fastapi import APIRouter, Depends, HTTPException, Request

from ...core import credits

router = APIRouter(prefix="/api/v1", tags=["API"])
SCHEME = "bearer "


def api_key(request: Request):
    """The key's entry from `Authorization: Bearer <key>`: 401 without a key in force, 403 once past its end date."""
    from .. import api_keys
    header = request.headers.get("authorization", "")
    key = ""
    if header.lower().startswith(SCHEME):
        key = header[len(SCHEME):].strip()
    entry, problem = api_keys.check(key)
    if problem == "expired":
        raise HTTPException(status_code=403, detail="This key has expired. Ask the Atlas team for a new one.")
    if problem:
        raise HTTPException(status_code=401, detail="Send a key in force: Authorization: Bearer <key>.",
                            headers={"WWW-Authenticate": "Bearer"})
    return entry


def _seconds_to_midnight(now=None):
    """Seconds until the next local midnight, when a key's daily allowance starts again."""
    import datetime
    now = now or datetime.datetime.now()
    tomorrow = datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time())
    return int((tomorrow - now).total_seconds())


def _served(key):
    """True for an export the API serves: a known one, not on the target list."""
    return key in credits.EXPORT_SOURCES and key not in credits.NOT_SERVED


@router.get("/exports")
def api_exports(entry=Depends(api_key)):
    """Every export built at the last update that the API serves: rows, size, build time, columns (name, about) and its
    publishers with their credit and terms."""
    from ...pipeline.step6_exports.exports import read_manifest
    index = read_manifest()
    if not index:
        raise HTTPException(status_code=404, detail="No exports yet: the next data update builds them.")
    exports = {}
    for key, item in index.get("exports", {}).items():
        if _served(key):
            exports[key] = {**item, "sources": credits.sources_of(key), "credit": credits.credit_line(key)}
    return {"built_at": index.get("built_at"), "data_through": index.get("data_through"), "exports": exports}


@router.get("/exports/{key}")
def api_export(key: str, format: str = "csv", entry=Depends(api_key)):
    """One export as built at the last update: format=csv (gzip-encoded; curl --compressed saves plain CSV) or
    format=parquet (the large exports only). The credit rides in X-Atlas-Credit. Each key may download an export its
    daily allowance of times a day (api_keys.DAILY_DOWNLOADS = 1 unless set): past it, 429 with Retry-After."""
    from fastapi.responses import FileResponse
    from .. import api_keys
    from ...pipeline.step6_exports.exports import export_file, read_manifest
    if format not in ("csv", "parquet"):
        raise HTTPException(status_code=400, detail="format = csv or parquet")
    if not _served(key):
        raise HTTPException(status_code=404, detail=f"No export {key!r}.")
    path = export_file(key, fmt=format)
    if not path:
        raise HTTPException(status_code=404, detail=f"No {format} file for {key!r} at the last update.")
    if not api_keys.take_download(entry, key, format):
        raise HTTPException(status_code=429, headers={"Retry-After": str(_seconds_to_midnight())},
                            detail=f"{key!r} was already downloaded with this key today. Try again tomorrow.")
    built = (read_manifest() or {}).get("exports", {}).get(key, {}).get("built_at", "")[:10].replace("-", "")
    headers = {"Content-Disposition": f'attachment; filename="{key}_{built}.{format}"',
               "X-Atlas-Credit": credits.credit_line(key)}
    media = "application/vnd.apache.parquet"
    if format == "csv":
        media = "text/csv; charset=utf-8"
        headers["Content-Encoding"] = "gzip"
    return FileResponse(path, media_type=media, headers=headers)


@router.get("/licences")
def api_licences(entry=Depends(api_key)):
    """Every publisher's name, credit line and terms, and whether its data may go outside Chirality."""
    return [{"key": key, **source} for key, source in credits.SOURCES.items()]
