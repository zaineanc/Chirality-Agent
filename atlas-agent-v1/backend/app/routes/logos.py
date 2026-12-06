"""Operator logos (pages/logos.py): the list of fetched logos and each logo file."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()


@router.get("/logos")
def logo_list():
    """{matching key: the logo's address} for every operator with a fetched logo."""
    from ..pages.logos import index
    return {k: f"/logos/file/{file}" for k, file in index().items()}


@router.get("/logos/file/{name}")
def logo_file(name: str):
    """One logo file; cached by the browser for a day (logos change rarely)."""
    from ..pages.logos import file_path
    path = file_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail="No such logo.")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})
