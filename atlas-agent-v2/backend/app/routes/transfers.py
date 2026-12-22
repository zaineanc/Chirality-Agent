# The Transfers page (#/acquisitions): operator changes, the assets that moved, their wells and exports.
from fastapi import APIRouter, HTTPException, Request, Response
from .common import _json, _target_codes

router = APIRouter()


@router.get("/data/acquisitions")
def acquisition_moves(request: Request, target: str | None = None):
    """The Acquisitions page: every operator move (month × seller × buyer, Petrinex Facility Operator History) with,
    inside the volume data, the moved facilities' production before and after against typical, plus a table per buyer;
    or (target = a target-list name) the moves its company group bought or sold."""
    from ..pages.acquisitions import acquisitions
    if not target:
        return _json(request, {**acquisitions(), "target": None, "group_name": None, "ba_codes": None})
    group_name, codes = _target_codes(target)
    return _json(request, {**acquisitions(codes), "target": target, "group_name": group_name, "ba_codes": codes})


@router.get("/data/acquisitions/assets")
def acquisition_assets(request: Request, month: str, from_ba: str, to_ba: str):
    """One move's assets (Transfers' Assets window): its facilities, the wells reporting to them (BC: at their surface
    location) with licence, surface location and today's licensee, and the Alberta pipelines from or to those wells'
    locations, each marked as now the buyer's, the seller's or another company's."""
    from ..pages.acquisitions import move_assets
    found = move_assets(month, from_ba, to_ba)
    if found is None:
        raise HTTPException(status_code=404, detail="No such move")
    return _json(request, found)


@router.get("/data/acquisitions/wells")
def acquisition_wells(request: Request, target: str | None = None):
    """Transfers' wells view: every move's wells (or the target group's moves'), with licence, surface location, the
    pipelines at the site (from, to) and today's licensee; plus each move's well and pipeline counts."""
    from ..pages.acquisitions import well_transfers
    codes = None
    if target:
        codes = _target_codes(target)[1]
    return _json(request, well_transfers(codes))


@router.get("/data/acquisitions/wells.csv")
def acquisition_wells_csv(target: str | None = None):
    """The wells view as CSV, every row."""
    from ..pages.acquisitions import well_transfers_csv
    codes, name = None, "all_operators"
    if target:
        codes, name = _target_codes(target)[1], target.replace(" ", "_")
    return Response(well_transfers_csv(codes), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="transferred_wells_{name}.csv"'})


@router.get("/data/acquisitions/by-asset/{kind}.csv")
def acquisition_by_asset_csv(kind: str, target: str | None = None):
    """Transfers' facilities or pipelines table as CSV, every row."""
    from ..pages.acquisitions import ASSET_KINDS, asset_transfers_csv
    if kind not in ASSET_KINDS:
        raise HTTPException(status_code=404, detail=f"No asset table {kind!r}")
    codes, name = None, "all_operators"
    if target:
        codes, name = _target_codes(target)[1], target.replace(" ", "_")
    return Response(asset_transfers_csv(kind, codes), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="transferred_{kind}_{name}.csv"'})


@router.get("/data/acquisitions/by-asset/{kind}")
def acquisition_by_asset(request: Request, kind: str, target: str | None = None):
    """Transfers' facilities or pipelines table (every move's), for every operator or the target's moves."""
    from ..pages.acquisitions import ASSET_KINDS, asset_transfers
    if kind not in ASSET_KINDS:
        raise HTTPException(status_code=404, detail=f"No asset table {kind!r}")
    codes = None
    if target:
        codes = _target_codes(target)[1]
    return _json(request, asset_transfers(kind, codes))


@router.get("/data/acquisitions/assets.zip")
def acquisition_assets_zip(month: str, from_ba: str, to_ba: str):
    """One move's assets as a zip of CSVs: wells, pipelines and facilities, every row."""
    from ..pages.acquisitions import move_assets_zip
    found = move_assets_zip(month, from_ba, to_ba)
    if found is None:
        raise HTTPException(status_code=404, detail="No such move")
    name = f"transfer_{month}_{from_ba}_{to_ba}.zip"
    return Response(found, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})
