# MOCK data sharing (backend/app/pages/sharing.py): uploads tied to a well, Chirality's review, the public showcase and
# downloads. Every call needs a signed-in account (the mock sign-in's header, routes/auth.py).
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from .auth import require_account

router = APIRouter()


@router.get("/sharing/files")
def sharing_files(request: Request, scope: str = "public"):
    """Shared files: scope public (the showcase), mine (the account's organization's) or review (pending, admin)."""
    from ..pages.sharing import listing
    rows = listing(scope, require_account(request))
    if rows is None:
        raise HTTPException(status_code=403, detail="Only Chirality reviews shared files")
    return rows


@router.get("/sharing/operators")
def sharing_operators(request: Request):
    """The showcase's operator profiles (operators with approved public files)."""
    from ..pages.sharing import operators
    require_account(request)
    return operators()


@router.get("/sharing/categories")
def sharing_categories():
    from ..pages.sharing import CATEGORIES
    return CATEGORIES


@router.post("/sharing/upload")
def sharing_upload(request: Request, file: UploadFile = File(...), well_id: str = Form(...), category: str = Form(...),
                   access: str = Form(...), title: str = Form(""), description: str = Form(""),
                   formation: str = Form("")):
    """Upload a file tied to a well (pending until Chirality reviews it)."""
    from ..pages.sharing import upload
    account = require_account(request)
    try:
        return upload(account, well_id, category, access, title, description, formation, file.filename, file.file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class Review(BaseModel):
    approve: bool
    note: str = ""


@router.post("/sharing/{record_id}/review")
def sharing_review(request: Request, record_id: str, body: Review):
    """Approve or reject a pending file (the admin)."""
    from ..pages.sharing import review
    try:
        found = review(require_account(request), record_id, body.approve, body.note)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if found is None:
        raise HTTPException(status_code=404, detail="No such file")
    return found


@router.delete("/sharing/{record_id}")
def sharing_remove(request: Request, record_id: str):
    """Take a file down (its operator, or the admin)."""
    from ..pages.sharing import remove
    try:
        found = remove(require_account(request), record_id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if found is None:
        raise HTTPException(status_code=404, detail="No such file")
    return {"removed": record_id}


@router.get("/sharing/{record_id}/download")
def sharing_download(request: Request, record_id: str):
    """The file itself, for an account allowed to have it."""
    from ..pages.sharing import file_for
    try:
        found = file_for(require_account(request), record_id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if found is None:
        raise HTTPException(status_code=404, detail="No such file")
    path, name = found
    return FileResponse(path, filename=name)


@router.get("/sharing/well/{well_id}")
def sharing_for_well(request: Request, well_id: str):
    """The files shared on one well that the account may see (the map's Details panel)."""
    from ..pages.sharing import for_well
    return for_well(require_account(request), well_id)


@router.get("/sharing/{record_id}/preview")
def sharing_preview(request: Request, record_id: str, sheet: str | None = None):
    """A shared file as a table (a CSV, or one sheet of a workbook), for an account allowed to have it."""
    from ..pages.sharing import preview
    try:
        found = preview(require_account(request), record_id, sheet)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if found is None:
        raise HTTPException(status_code=404, detail="No such file")
    return found
