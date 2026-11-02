# PROTOTYPE: wells with client data (data/well_data/): which have a 3D view, and one well's view (backend/app/pages/
# well_3d.py). Client data: local use only until Atlas has sign-in.
from fastapi import APIRouter, HTTPException, Request
from .common import _json

router = APIRouter()


@router.get("/wells/3d")
def wells_with_3d():
    """The map well ids that have a 3D well view."""
    from ..pages.well_3d import available
    return {"wells": available()}


@router.get("/wells/3d/{well_id}")
def well_3d_view(request: Request, well_id: str):
    """One well's 3D view: the survey path, formations along it, frac stages, logs and drilling losses; gzipped."""
    from ..pages.well_3d import well_3d
    data = well_3d(well_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"No 3D well data for {well_id!r}.")
    return _json(request, data)


@router.get("/wells/3d/{well_id}/sheet/{name}")
def well_sheet(request: Request, well_id: str, name: str):
    """One of the well's workbook sheets as it is, for the Data tab; gzipped."""
    from ..pages.well_3d import sheet
    data = sheet(well_id, name)
    if data is None:
        raise HTTPException(status_code=404, detail=f"No sheet {name!r} for {well_id!r}.")
    return _json(request, data)


@router.get("/wells/3d/{well_id}/logs")
def well_logs_view(request: Request, well_id: str):
    """The well's composite log: every log sample, the lithology intervals, formations and stages; gzipped."""
    from ..pages.well_3d import well_logs
    data = well_logs(well_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"No log data for {well_id!r}.")
    return _json(request, data)
