# MOCK data sharing (backend/app/pages/sharing.py): uploads tied to a well, Chirality's review, the public showcase and
# downloads. Every call needs a signed-in account (the mock sign-in's header, routes/auth.py).
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel
from .auth import require_account
from .common import _target_codes

router = APIRouter()


@router.get("/sharing/files")
def sharing_files(request: Request, scope: str = "public"):
    """Shared files: scope public (the showcase), mine (the account's organization's) or review (pending, admin)."""
    from ..pages.sharing import listing
    rows = listing(scope, require_account(request))
    if rows is None:
        raise HTTPException(status_code=403, detail="Only reviewers review shared files")
    return rows


@router.get("/sharing/categories")
def sharing_categories():
    from ..pages.sharing import CATEGORIES
    return CATEGORIES


@router.post("/sharing/upload")
def sharing_upload(request: Request, file: UploadFile = File(...), category: str = Form(...), access: str = Form(...),
                   asset_kind: str = Form("well"), asset_id: str = Form(""), well_id: str = Form(""),
                   title: str = Form(""), description: str = Form(""), formation: str = Form(""),
                   format: str = Form("")):
    """Upload a file tied to an asset (a well, facility or pipeline; `well_id` = the older form), or, with a contract
    format and no asset, an operator's file covering several wells; pending until a reviewer reviews it. `format`:
    "" (guessed from the header), "document" or a contract's name."""
    from ..pages.sharing import upload
    account = require_account(request)
    chosen = asset_id or well_id
    try:
        return upload(account, chosen, category, access, title, description, formation, file.filename, file.file,
                      asset_kind, format)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sharing/contracts")
def sharing_contracts():
    """The data contracts a shared table can follow: fields, units, limits."""
    from ...sharing.contracts import summary
    return summary()


@router.get("/sharing/contracts/{name}/template.csv")
def sharing_contract_template(name: str):
    """A contract as a CSV to fill in."""
    from ...sharing.contracts import CONTRACTS, template_csv
    if name not in CONTRACTS:
        raise HTTPException(status_code=404, detail="No such contract")
    return PlainTextResponse(template_csv(name), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}_template.csv"'})


@router.get("/sharing/contracts/{name}/contract.yaml")
def sharing_contract_file(name: str):
    """A contract's Open Data Contract Standard file, as it is (the agreement itself)."""
    from ...sharing.contracts import CONTRACTS, contract_path
    if name not in CONTRACTS:
        raise HTTPException(status_code=404, detail="No such contract")
    return FileResponse(contract_path(name), media_type="application/yaml", filename=CONTRACTS[name]["file"])


@router.post("/sharing/{record_id}/version")
def sharing_new_version(request: Request, record_id: str, file: UploadFile = File(...)):
    """The uploading organization sends a fixed file for a record: version + 1, pending and checked again."""
    from ..pages.sharing import new_version
    try:
        found = new_version(require_account(request), record_id, file.filename, file.file)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if found is None:
        raise HTTPException(status_code=404, detail="No such file")
    return found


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


@router.get("/sharing/assets")
def sharing_assets(request: Request, kind: str = "wells", q: str | None = None, province: str | None = None,
                   field: str | None = None, formation: str | None = None, rate: str | None = None,
                   files: str | None = None, type: str | None = None, status: str | None = None,
                   substance: str | None = None, sort: str | None = None, desc: bool | None = None, page: int = 0,
                   operator: str | None = None):
    """One page of an operator's assets (the account's own; the admin names any `operator`, none = every one)."""
    from ..pages.sharing import file_counts
    from ..pages.sharing_assets import assets, empty
    account = require_account(request)
    admin = account.get("role") == "admin"
    if operator and not admin and operator != account.get("operator"):
        raise HTTPException(status_code=403, detail="Not your organization's assets")
    name = operator or account.get("operator")
    codes = None
    if name:
        try:
            codes = set(_target_codes(name)[1])
        except HTTPException:  # not on the target list: nothing of its own in Atlas
            return empty(kind)
    elif not admin:
        return empty(kind)
    try:
        return assets(codes, kind, q, province, field, formation, rate, files, type, status, substance, sort, desc, page,
                      file_counts=file_counts(account))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sharing/asset/{kind}/{asset_id}")
def sharing_for_asset(request: Request, kind: str, asset_id: str):
    """The files on one asset that the account may see (the Assets view's panel)."""
    from ..pages.sharing import for_asset
    return for_asset(require_account(request), kind, asset_id)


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
