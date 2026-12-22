# The Operators page: an operator's production series, frac jobs, drilling, outlook and breakdowns.
from fastapi import APIRouter, HTTPException, Request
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


_breakdown_cache = {}


def _breakdowns(target):
    """One target's production splits (pages/operator_breakdowns.py: by area, facility, asset type and location). Up to
    ~10 s for the largest target, so kept until the next data build (keyed on the operator summary's build time); one
    target at a time."""
    from ..pages.operator_breakdowns import breakdowns
    from ...pipeline.step4_summaries.operator_summary import summary_record
    from ...core.targets import load_target_operators
    chosen = [t for t in load_target_operators() if t["name"] == target]
    if not chosen:
        raise HTTPException(status_code=404, detail=f"{target!r} isn't on the target list.")
    key = (target, (summary_record() or {}).get("built_at"))
    if key not in _breakdown_cache:
        _breakdown_cache.clear()
        _breakdown_cache[key] = breakdowns(chosen)
    return _breakdown_cache[key]


@router.get("/data/breakdowns")
def production_breakdowns(target: str):
    """Every split at once for the Operators page's Summary: {target, area, facility, asset_type, location}, each
    {areas: names, rows: [month, province, name index, boe in the month, facilities]}; facility adds types and wells."""
    return {"target": target, **_breakdowns(target)}
