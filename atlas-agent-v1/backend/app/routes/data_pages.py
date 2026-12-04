# The data pages: Operator Data (production, areas), Incidents and Acquisitions.
import calendar
from fastapi import APIRouter, Body, HTTPException, Request, Response
from .common import _json, _target_codes

router = APIRouter()


@router.get("/data/production")
def production_series(target: str):
    """One target's monthly production for the Data page's chart: its company group's volumes per month and province
    (the same series as the monthly export, computed from the stored data, read-only)."""
    from ...pipeline.step5_monthly.monthly import compute_monthly
    from ...core.targets import load_target_operators
    chosen = [t for t in load_target_operators() if t["name"] == target]
    if not chosen:
        raise HTTPException(status_code=404, detail=f"{target!r} isn't on the target list.")
    df = compute_monthly(chosen)
    if df.empty:
        return {"target": target, "group_name": None, "ba_codes": [], "provinces": [], "rows": []}
    columns = ["month", "province", "days", "oil_m3", "condensate_m3", "gas_e3m3", "water_produced_m3", "boe_per_day",
               "liquids_share", "water_injected_m3", "steam_injected_m3", "source_water_m3", "flared_e3m3", "vented_e3m3",
               "fuel_e3m3", "wells_spudded", "facilities_acquired", "facilities_divested", "releases"]
    rows = df[columns].astype(object).where(df[columns].notna(), None).to_dict("records")
    return {"target": target, "group_name": df.group_name.iloc[0], "ba_codes": df.ba_codes.iloc[0].split("; "),
            "provinces": sorted(p for p in df.province.unique() if p != "All"), "rows": rows}


@router.get("/data/incidents")
def incident_log_rows(request: Request, target: str | None = None):
    """The Incidents page's log: every AER release, or (target = a target-list name) those of its company group's
    codes, with each licensee's company group. Compact: field names once, then one list per release, oldest first.
    The whole log (~33 MB of JSON) is sent gzipped (~3.5 MB), built once until the next update."""
    from ..pages.incident_log import incident_log, full_log_json
    if not target:
        extra = {"target": None, "group_name": None, "ba_codes": None}
        if "gzip" in request.headers.get("accept-encoding", ""):
            return Response(full_log_json(extra), media_type="application/json", headers={"Content-Encoding": "gzip"})
        return {**incident_log(), **extra}
    group_name, codes = _target_codes(target)
    return {**incident_log(codes), "target": target, "group_name": group_name, "ba_codes": codes}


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


@router.get("/data/bc-benchmark")
def bc_benchmark(request: Request, target: str, formation: str | None = None, field: str | None = None,
                 first_year: int | None = None, last_year: int | None = None, names: bool = False, well: str | None = None):
    """The Benchmarks page: a target-list operator's (whole company group's) BC horizontal wells against a peer group
    (target formation x field x spud years) on drilling, completion and first-year production metrics
    (pages/bc_benchmark.py); peers anonymized unless `names`; `well` (WA number) adds one of its wells against the other
    operators' wells."""
    from ..pages import bc_benchmark
    from .auth import require_account, member_limits
    names = member_limits(require_account(request), target, names)   # mock sign-in: members see their own, anonymously
    group_name, codes = _target_codes(target)
    return _json(request, {"target": target, **bc_benchmark.benchmark(codes, group_name, formation or None, field or None, first_year,
                                                         last_year, names, well or None)})


@router.get("/data/bench-dashboard")
def bench_dashboard(request: Request):
    """The signed-in account's Benchmarks dashboard tiles (pages/dashboards.py); null = the built-in default."""
    from ..pages import dashboards
    from .auth import require_account
    return {"tiles": dashboards.get(require_account(request)["id"])}


@router.put("/data/bench-dashboard")
def save_bench_dashboard(request: Request, body: dict = Body(...)):
    """Save the account's tiles (at most 6, known charts and metrics; 422 otherwise)."""
    from ..pages import dashboards
    from .auth import require_account
    account = require_account(request)
    try:
        return {"tiles": dashboards.put(account["id"], body.get("tiles"))}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.delete("/data/bench-dashboard")
def reset_bench_dashboard(request: Request):
    """Forget the account's tiles: it sees the built-in default again."""
    from ..pages import dashboards
    from .auth import require_account
    dashboards.reset(require_account(request)["id"])
    return {"tiles": None}


@router.get("/data/fracs")
def operator_frac_jobs(request: Request, target: str):
    """The Operators page's Fracs view: the frac jobs on the wells the target's company group holds (AER and BCER
    disclosures, each with its map well), and the products pumped per month (pages/operator_fracs.py)."""
    from ..pages.operator_fracs import operator_fracs
    group_name, codes = _target_codes(target)
    return _json(request, {"target": target, "group_name": group_name, **operator_fracs(codes)})


@router.get("/data/drilling")
def operator_drilling_wells(request: Request, target: str):
    """The Operators page's Activity view, Spuds: the wells the target's company group holds that were spudded since
    2022, with spud date and (BC) rig release, drill days and depth (pages/operator_drilling.py)."""
    from ..pages.operator_drilling import operator_drilling
    group_name, codes = _target_codes(target)
    return _json(request, {"target": target, "group_name": group_name, **operator_drilling(codes)})



@router.get("/data/outlook")
def operator_outlook_view(request: Request, target: str):
    """The Operators page's Outlook view: the target's company group's wells held today, each with an exponential
    decline fitted to its last 12 months, summed per province with a P90-P10 range (pages/operator_outlook.py)."""
    from ..pages.operator_outlook import operator_outlook
    group_name, codes = _target_codes(target)
    return _json(request, {"target": target, "group_name": group_name, **operator_outlook(codes)})

_area_cache = {}


@router.get("/data/areas")
def production_areas(target: str):
    """One target's production by area for the Data overview (Alberta: Petrinex field; Saskatchewan: pool; else
    township-range), per month and province, from the stored facility volumes. Compact: area names once, then rows
    [month, province, area index, boe in the month, facilities]. ~5 s for the largest target, so kept until the next
    data build (keyed on the operator summary's build time)."""
    from ...pipeline.step5_monthly.monthly import compute_breakdowns
    from ...pipeline.step4_summaries.operator_summary import summary_record
    from ...core.targets import load_target_operators
    chosen = [t for t in load_target_operators() if t["name"] == target]
    if not chosen:
        raise HTTPException(status_code=404, detail=f"{target!r} isn't on the target list.")
    built = (summary_record() or {}).get("built_at")
    key = (target, built)
    if key not in _area_cache:
        by_area = compute_breakdowns(chosen)[1]
        areas, rows = [], []
        if len(by_area):
            areas = sorted(by_area.area.unique())
            index = {a: i for i, a in enumerate(areas)}
            days = [calendar.monthrange(int(m[:4]), int(m[5:7]))[1] for m in by_area.month]
            # [month, province, area index, boe in the month (boe/day x its days), facilities]
            rows = [[m, p, index[a], round(float(b) * d, 1), int(f)]
                    for m, p, a, b, d, f in zip(by_area.month, by_area.province, by_area.area, by_area.boe_per_day,
                                                days, by_area.facilities)]
        _area_cache.clear()  # one target at a time is enough; a new build changes the key anyway
        _area_cache[key] = {"target": target, "areas": areas, "rows": rows}
    return _area_cache[key]
