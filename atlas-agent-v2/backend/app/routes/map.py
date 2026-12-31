# Home's map: the summary, the points per view, search, the table, the stepper, pipelines, the township
# grid, a point's details and selections.
import gzip
import threading
import requests
from collections import OrderedDict
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel
from .auth import require_account
from .common import _json, _target_codes

router = APIRouter()


class MapSelection(BaseModel):
    wells: list[str] = []
    facilities: list[str] = []
    shapes: list[list[list[float]]] = []   # each [[lon, lat], ...]
    target: str | list[str] | None = None  # one target-list operator or up to MAP_TARGETS (their company groups)
    statuses: list[str] | None = None     # the well statuses the map shows (None = all)
    layers: list[str] | None = None       # the layers switched on (None = all)
    province: str | None = None           # BC, AB or SK (None = every province)
    formation: str | None = None          # wells with this formation only (None = every well)
    field: str | None = None              # wells in this field only (None = every well)
    rate: str | None = None               # wells whose 12-mo avg boe/d is in "lo-hi" (None = every well)
    top: int | None = None                # only the N best wells by 12-mo rate among those kept (None = all)
    has: list[str] | None = None          # wells with every kind of data named (map_data.HAS_KINDS; None = all)
    facility_statuses: list[str] | None = None  # the facility status groups shown (None = all)
    pipeline_statuses: list[str] | None = None  # the pipeline status groups shown (None = all)
    details: bool = False                 # /map/compare: each operator's statuses, formations and largest wells too
    picks: list[str] = []                 # /map/compare: the well IDs picked for Compare (either operator's)
    scopes: list[str] | None = None       # /map/compare: each operator's "all" (the map's wells) or "picked"


MAP_TARGETS = 2  # operators the map shows at once


def _targets(target):
    """The target names asked for (one name, a list of them, or none), at most MAP_TARGETS; 400 beyond."""
    if isinstance(target, str):
        asked = [target]
    else:
        asked = target or []
    names = [t for t in asked if t]
    if len(names) > MAP_TARGETS:
        raise HTTPException(status_code=400, detail=f"at most {MAP_TARGETS} operators at once")
    return names


def _map_codes(target):
    """The BA codes of the company groups of the targets asked for (None = every operator)."""
    names = _targets(target)
    if not names:
        return None
    return set().union(*(_target_codes(t)[1] for t in names))


def _bbox(text):
    """"west,south,east,north" as four floats; 400 when it isn't one."""
    try:
        w, s, e, n = (float(v) for v in str(text).split(","))
    except ValueError:
        raise HTTPException(status_code=400, detail="bbox = west,south,east,north in degrees")
    if not (-180 <= w <= e <= 180 and -90 <= s <= n <= 90):
        raise HTTPException(status_code=400, detail="bbox = west,south,east,north in degrees")
    return [w, s, e, n]


def _optional_bbox(text):
    """_bbox of the text, or None when no bbox was given."""
    if not text:
        return None
    return _bbox(text)


def _list(text):
    if text is None:
        return None
    return [v for v in str(text).split(",") if v]


def _has(request, kinds):
    """The Data filter (map_data.Has) from "frac,files" (a GET) or a list (a POST); None when nothing is asked. Files =
    the wells with shared files the signed-in account may see (401 without an account, only when Files is asked)."""
    from ..pages.map_data import has_filter
    if isinstance(kinds, str):
        kinds = _list(kinds)
    kinds = kinds or []
    file_wells = ()
    if "files" in kinds:
        from ..pages.sharing import file_counts
        counts = file_counts(require_account(request))
        file_wells = [asset_id for (kind, asset_id), n in counts.items() if kind == "well" and n]
    return has_filter(kinds, file_wells)


def _province(province):
    """BC, AB or SK (None = every province); 400 for anything else."""
    if province in (None, ""):
        return None
    if province not in ("BC", "AB", "SK"):
        raise HTTPException(status_code=400, detail="province = BC, AB or SK")
    return province


# MapTiler's satellite imagery (1-2 m a pixel; free plan non-commercial, as Atlas is; user, 2026-12-31): its tiles
# with the key from .env (ATLAS_MAPTILER_KEY). The key reaches every signed-in browser, so restrict it to Atlas's
# address in MapTiler's dashboard. None without a key: the maps keep EOX's Sentinel-2 (frontend/src/utils/satellite.js).
MAPTILER_TILES = "https://api.maptiler.com/tiles/satellite-v2/{{z}}/{{x}}/{{y}}?key={key}"
MAPTILER_CREDIT = ('<a href="https://www.maptiler.com/copyright/" target="_blank">&copy; MapTiler</a> '
                   '<a href="https://www.openstreetmap.org/copyright" target="_blank">&copy; OpenStreetMap contributors</a>')


@router.get("/map/satellite")
def map_satellite():
    """The satellite source the maps draw: {tiles, tileSize, maxzoom, attribution}, or None for the default imagery."""
    import os
    key = os.getenv("ATLAS_MAPTILER_KEY", "").strip()
    if not key:
        return None
    return {"tiles": [MAPTILER_TILES.format(key=key)], "tileSize": 512, "maxzoom": 22, "attribution": MAPTILER_CREDIT}


@router.get("/map/layers")
def map_layers(request: Request, target: list[str] | None = Query(None), province: str | None = None,
               formation: str | None = None, field: str | None = None, rate: str | None = None, top: int | None = None, has: str | None = None):
    """The Map page's summary (BC, Alberta and Saskatchewan): operator names, the latest month, where the data is and
    each layer's counts, for every operator or a target's company group; gzipped, built once until the next update.
    The points come per view (/map/view)."""
    from ..pages.map_data import layers
    names = _targets(target)
    groups = [{"name": t, "codes": sorted(_target_codes(t)[1])} for t in names]  # "colour by operator": a colour each
    return _json(request, {**layers(_map_codes(names), _province(province), formation or None, field or None, rate or None, top or None, _has(request, has)), "target": names,
                           "targets": groups, "province": province})


@router.get("/map/view")
def map_view(request: Request, bbox: str, target: list[str] | None = Query(None), statuses: str | None = None,
             layers: str | None = None, province: str | None = None, formation: str | None = None,
             field: str | None = None, rate: str | None = None, top: int | None = None, has: str | None = None, facility_statuses: str | None = None):
    """The points in a view (bbox = west,south,east,north): wells, facilities, incidents, inactive / dormant wells and
    operator changes, each as compact rows, or a grid of counts when too many are in the view; gzipped."""
    from ..pages.map_data import view
    return _json(request, view(_bbox(bbox), _map_codes(target), _list(statuses), _list(layers), _province(province),
                               formation or None, field or None, rate or None, top or None, _has(request, has), facility_statuses=_list(facility_statuses)))


def _group_codes(name):
    """The BA codes of the company group named `name` (the Snapshot page's operators); an empty set if none."""
    from ..pages import map_data
    from ..pages.groups import codes_of
    return codes_of(name, map_data.get_engine())


@router.get("/map/search")
def map_search(q: str, target: list[str] | None = Query(None), province: str | None = None, operator: str | None = None):
    """Wells and facilities matching a name, id, licence or location (at most 20); target (target-list names) or
    operator (a company group's name) keeps one operator's."""
    from ..pages.map_data import search
    codes = _map_codes(target)
    if operator:
        codes = _group_codes(operator)
    return search(q, codes, province=_province(province))


def _table_args(target, statuses, province, formation, field, rate, top, bbox, facility_statuses=None, has=None):
    return dict(codes=_map_codes(target), statuses=_list(statuses), province=_province(province),
                formation=formation or None, field=field or None, rate=rate or None, top=top or None, has=has, bbox=_optional_bbox(bbox),
                facility_statuses=_list(facility_statuses))


@router.get("/map/table")
def map_table(request: Request, kind: str = "wells", page: int = 0, sort: str | None = None, desc: bool = False,
              target: list[str] | None = Query(None), statuses: str | None = None, province: str | None = None,
              formation: str | None = None, field: str | None = None, rate: str | None = None, top: int | None = None, has: str | None = None, bbox: str | None = None,
              facility_statuses: str | None = None):
    """Home's table: one page (100 rows) of the wells or facilities the map's filters keep, in the stepper's order or
    sorted by a column; `bbox` keeps only the view."""
    from ..pages.map_table import table
    try:
        return _json(request, table(kind, page, sort=sort, desc=desc,
                                    **_table_args(target, statuses, province, formation, field, rate, top, bbox, facility_statuses,
                                                _has(request, has))))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/map/table.csv")
def map_table_csv(request: Request, kind: str = "wells", sort: str | None = None, desc: bool = False, target: list[str] | None = Query(None),
                  statuses: str | None = None, province: str | None = None, formation: str | None = None,
                  field: str | None = None, rate: str | None = None, top: int | None = None, has: str | None = None, bbox: str | None = None, facility_statuses: str | None = None):
    """Every row of Home's table (the filters' wells or facilities, in the table's order) as a CSV file."""
    from datetime import date
    from ..pages.map_table import table_csv
    try:
        text = table_csv(kind, sort=sort, desc=desc, **_table_args(target, statuses, province, formation, field, rate, top, bbox,
                                                                   facility_statuses, _has(request, has)))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(text, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="map_{kind}_{date.today().isoformat()}.csv"'})


class TableSelection(MapSelection):
    """Home's table of a selection: the selection and the map's filters (MapSelection), plus the table's own picks."""
    kind: str = "wells"
    page: int = 0
    sort: str | None = None
    desc: bool = False


def _table_selection_args(request, body):
    return dict(sort=body.sort, desc=body.desc, codes=_map_codes(body.target), statuses=body.statuses,
                province=_province(body.province), formation=body.formation or None, field=body.field or None, rate=body.rate or None, top=body.top or None, has=_has(request, body.has),
                selection={"wells": body.wells, "facilities": body.facilities, "shapes": body.shapes},
                facility_statuses=body.facility_statuses)


@router.post("/map/table")
def map_table_selection(request: Request, body: TableSelection):
    """Home's table of a selection (the points picked and those inside the drawn areas), one page at a time."""
    from ..pages.map_table import table
    try:
        return _json(request, table(body.kind, body.page, **_table_selection_args(request, body)))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/map/table.csv")
def map_table_selection_csv(request: Request, body: TableSelection):
    """Every row of Home's table of a selection as a CSV file."""
    from datetime import date
    from ..pages.map_table import table_csv
    try:
        text = table_csv(body.kind, **_table_selection_args(request, body))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(text, media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="map_selection_{body.kind}_{date.today().isoformat()}.csv"'})


@router.get("/map/step")
def map_step(request: Request, index: int | None = None, target: list[str] | None = Query(None), statuses: str | None = None,
             layers: str | None = None, province: str | None = None, formation: str | None = None,
             field: str | None = None, rate: str | None = None, top: int | None = None, has: str | None = None, facility_statuses: str | None = None):
    """The wells (best producers first) and facilities the map's filters keep, one at a time: the `index`-th (wrapping;
    none = the counts only), for the map's ‹ › buttons."""
    from ..pages.map_table import step
    return step(index, _map_codes(target), _list(statuses), _list(layers), _province(province), formation or None,
                field or None, rate or None, top or None, _has(request, has), facility_statuses=_list(facility_statuses))


@router.get("/map/pipelines")
def map_pipelines(request: Request, target: list[str] | None = Query(None), bbox: str | None = None, limit: int = 10_000,
                  province: str | None = None, zoom: int | None = None, pipeline_statuses: str | None = None):
    """The Map page's pipeline routes as GeoJSON (asked for when the layer is switched on): in a view (bbox) or
    everywhere, at most `limit`, the longest first when there are too many, thinned for `zoom`; gzipped. The last
    answers are kept (panning back to a view costs nothing) until the map's data changes."""
    from ..pages import map_data
    from ..pages.map_pipelines import pipelines
    if zoom is not None:
        zoom = max(0, min(22, zoom))
    key = (map_data._data().get("key"), tuple(_targets(target)), bbox, limit, province, zoom, pipeline_statuses,
           "gzip" in request.headers.get("accept-encoding", ""))
    with _pipelines_lock:
        body = _pipelines_answers.get(key)
        if body is not None:
            _pipelines_answers.move_to_end(key)
    if body is None:
        body = _json(request, pipelines(_map_codes(target), _optional_bbox(bbox), max(1, limit),
                                                 _province(province), zoom, _list(pipeline_statuses))).body
        with _pipelines_lock:
            _pipelines_answers[key] = body
            while len(_pipelines_answers) > PIPELINE_ANSWERS:
                _pipelines_answers.popitem(last=False)
    headers = None
    if key[-1]:  # the client accepts gzip (the key's last part), so the body is gzipped
        headers = {"Content-Encoding": "gzip"}
    return Response(body, media_type="application/json", headers=headers)


PIPELINE_ANSWERS = 40  # pipeline answers kept (their bytes, gzipped: ~1 MB each at most)


_pipelines_answers, _pipelines_lock = OrderedDict(), threading.Lock()


@router.get("/map/grid")
def map_grid(request: Request):
    """The township grid (every Dominion Land Survey township's outline and label, from Alberta's and Canada's grids) as
    GeoJSON, asked for when the layer is switched on; fetched from the governments' map services the first time."""
    from ..pages.survey_grid import grid_gzip
    try:
        body = grid_gzip()
    except (requests.RequestException, RuntimeError) as e:
        raise HTTPException(status_code=502, detail=f"Couldn't download the township grid: {e}")
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(body, media_type="application/json", headers={"Content-Encoding": "gzip"})
    return Response(gzip.decompress(body), media_type="application/json")


@router.get("/map/land-sales/provinces")
def map_land_sale_provinces():
    """{province: parcels} for the provinces with Crown land sales (the layer is offered only there)."""
    from ..pages.land_sales import provinces
    return provinces()


@router.get("/map/land-sales")
def map_land_sales(request: Request, province: str):
    """A province's Crown land sale parcels as GeoJSON (status, sale date, $/ha), with its sale dates."""
    from ..pages.land_sales import geojson_gzip
    try:
        body = geojson_gzip(province)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(body, media_type="application/json", headers={"Content-Encoding": "gzip"})
    return Response(gzip.decompress(body), media_type="application/json")


@router.get("/map/rights/provinces")
def map_right_provinces():
    """{province: rights} for the provinces with Crown mineral rights (the layer is offered only there)."""
    from ..pages.mineral_rights import provinces
    return provinces()


@router.get("/map/rights")
def map_rights(request: Request, province: str):
    """A province's Crown mineral rights held today as GeoJSON (each right's id and expiry)."""
    from ..pages.mineral_rights import geojson_gzip
    try:
        body = geojson_gzip(province)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(body, media_type="application/json", headers={"Content-Encoding": "gzip"})
    return Response(gzip.decompress(body), media_type="application/json")


@router.get("/map/detail")
def map_detail(kind: str, id: str):
    """One map point's details and history (kind: well, facility, incident, pipeline, land_sale or right)."""
    from ..pages.map_details import detail
    found = detail(kind, id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"No {kind} {id!r} on the map.")
    return found


@router.post("/map/selection")
def map_selection(request: Request, body: MapSelection):
    """Combined numbers for selected points and drawn shapes (400 for a shape that isn't one)."""
    from ..pages.map_selection import selection
    try:
        return selection(body.wells, body.facilities, body.shapes, _map_codes(body.target), body.statuses, body.layers,
                         _province(body.province), body.formation or None, body.field or None, body.rate or None, body.top or None, _has(request, body.has), body.facility_statuses,
                         body.pipeline_statuses)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/map/compare")
def map_compare(request: Request, body: MapSelection):
    """Home's Compare panel: each target's (company group's) wells as the map shows them, and their production per
    month (the selection's filters; its points and shapes aren't used)."""
    from ..pages.map_selection import compare
    groups = [_target_codes(t)[1] for t in _targets(body.target)]
    return compare(groups, body.statuses, body.layers, _province(body.province), body.formation or None,
                   body.field or None, body.rate or None, body.top or None, _has(request, body.has), body.details, body.picks, body.scopes)


@router.post("/map/compare/area")
def map_compare_area(request: Request, body: MapSelection):
    """Compare's Area pick: the IDs of the two operators' wells inside the shapes drawn (400 for a shape that isn't one)."""
    from ..pages.map_selection import wells_in
    codes = _map_codes(body.target)
    if not codes:
        raise HTTPException(status_code=400, detail="pick two operators first")
    try:
        return {"wells": wells_in(body.shapes, codes, body.statuses, body.layers, _province(body.province),
                                  body.formation or None, body.field or None, body.rate or None, body.top or None, _has(request, body.has))}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/map/selection/details")
def map_selection_details(request: Request, body: MapSelection):
    """The selection's "More details": volumes per product by month, operators, formations, wells, facilities,
    incidents and operator changes (400 for a shape that isn't one)."""
    from ..pages.map_selection import selection_details
    try:
        return selection_details(body.wells, body.facilities, body.shapes, _map_codes(body.target), body.statuses,
                                 body.layers, _province(body.province), body.formation or None, body.field or None, body.rate or None, body.top or None, _has(request, body.has),
                                 body.facility_statuses, body.pipeline_statuses)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/map/export")
def map_export(request: Request, body: MapSelection):
    """The selection as a zip of two CSVs (its wells, and its monthly totals)."""
    from datetime import date
    from ..pages.map_selection import export_zip
    try:
        data = export_zip(body.wells, body.facilities, body.shapes, _map_codes(body.target), body.statuses, body.layers,
                          _province(body.province), body.formation or None, body.field or None, body.rate or None, body.top or None, _has(request, body.has), body.facility_statuses,
                          body.pipeline_statuses)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="map_selection_{date.today().isoformat()}.zip"'})
