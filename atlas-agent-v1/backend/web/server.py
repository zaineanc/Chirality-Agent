import calendar
import gzip
import json
import os
import re
import threading
import time
import traceback
import requests
from collections import OrderedDict
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from . import jobs
from ..core import alerts
from ..core.run_lock import holder as lock_holder
from ..core.config import PROJECT_ROOT
from ..core.config import EMAIL_RECIPIENTS, SENDER_EMAIL, GMAIL_APP_PASSWORD, EMAIL_ALLOWED_DOMAINS
from ..report.mail import check_recipients
from ..report.quota import free_requests_left
from ..report.output import split_answer, link_sources

# The web app's control panel: the same actions as the menu in main.py (update data, email the report, or
# both), run one at a time in the background, plus the data's status and the operator summary's CSV (menu 5). There is no chat endpoint, so the
# web app only uses LLM requests when someone generates a report.

@asynccontextmanager
async def _lifespan(app):
    _warm_pages()
    yield


app = FastAPI(lifespan=_lifespan)


class ErrorsAsJson:
    """An error inside a request answered as JSON (500, {"detail": ...}) inside the CORS middleware, so the browser
    can read it and the page shows what went wrong (an error that escapes reaches the browser without CORS headers,
    which it reports only as "Failed to fetch"). The traceback is printed in the backend's console."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def sending(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)
        try:
            await self.app(scope, receive, sending)
        except Exception as e:
            if started:  # the answer had begun: nothing more can be sent
                raise
            traceback.print_exc()
            await JSONResponse({"detail": f"{type(e).__name__}: {e}"}, status_code=500)(scope, receive, send)


app.add_middleware(ErrorsAsJson)  # added before CORS, so CORS wraps it and adds its headers to the error too
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],  # the monthly export's file name
)


# The pages' data read when the backend starts, in this order (Home's map first: it is the page the app opens on), so
# a first visit doesn't wait; a request meanwhile waits for the same computation. The frontend's loading screen shows
# their progress (GET /warmup) and opens the app once every step has finished (or failed: e.g. no data yet).
# After an update (here or in the terminal) the data version (the latest `loads` time) changes: the next /warmup
# prepares the pages again, once the update has released the run lock, and the frontend reloads its pages when done.
WARMUP_STEPS = [("layers", "Map"), ("incidents", "Incident log"), ("acquisitions", "Acquisitions")]
_warmup = {}
_rewarm_lock = threading.Lock()
_version_engine = {}


def _data_version():
    """The data's version: the latest time any source or table was loaded (None before the first update)."""
    from sqlalchemy import func, select
    from ..db import loads, make_engine
    try:
        if "engine" not in _version_engine:  # polled: one engine, and no table creation (get_engine's)
            _version_engine["engine"] = make_engine()
        with _version_engine["engine"].connect() as conn:
            return conn.execute(select(func.max(loads.c.loaded_at))).scalar()
    except Exception:  # no database yet, or busy: try again on the next poll
        return None


def reset_warmup(version=None):
    _warmup.clear()
    _warmup.update(started=time.monotonic(), finished=None, version=version,
                   steps={k: {"key": k, "label": label, "state": "waiting", "seconds": None} for k, label in WARMUP_STEPS})


def run_warmup(readers):
    """Reads each step's data ({key: function}), recording its state (running, done, error) and time; prints each."""
    for key, label in WARMUP_STEPS:
        step = _warmup["steps"][key]
        step["state"], started = "running", time.monotonic()
        try:
            readers[key]()
            step["state"] = "done"
            print(f"[web] {label} ready in {time.monotonic() - started:.1f} s")
        except Exception as e:  # no data yet (a fresh clone): the page says so when visited
            step["state"] = "error"
            print(f"[web] {label} not prepared: {e}")
        step["seconds"] = round(time.monotonic() - started, 1)
    _warmup["finished"] = time.monotonic()


def _warm_pages(version=None):
    reset_warmup(version if version is not None else _data_version())

    def warm():
        from ..incident_log import incident_log
        from ..acquisitions import acquisitions
        from ..map_data import layers
        run_warmup({"layers": layers, "incidents": incident_log, "acquisitions": acquisitions})
    threading.Thread(target=warm, daemon=True).start()


@app.get("/warmup")
def warmup():
    """The warm-up's progress (the loading screen; after an update the frontend's refresh): done, seconds since the
    start, each step's state, and the data version it prepares. Starts a new warm-up when the data changed."""
    if not _warmup:
        reset_warmup()
    with _rewarm_lock:
        if _warmup["finished"] is not None:
            version = _data_version()
            if version and version != _warmup["version"] and lock_holder() is None:
                _warm_pages(version)
    end = _warmup["finished"] or time.monotonic()
    return {"done": _warmup["finished"] is not None, "elapsed": round(end - _warmup["started"], 1),
            "version": _warmup["version"], "steps": [dict(_warmup["steps"][k]) for k, _ in WARMUP_STEPS]}


def _json(request, data):
    """`data` as JSON, gzipped when the browser accepts it (the pages' tables are megabytes of JSON)."""
    body = json.dumps(data, separators=(",", ":")).encode()
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(gzip.compress(body, compresslevel=6), media_type="application/json",
                        headers={"Content-Encoding": "gzip"})
    return Response(body, media_type="application/json")


def _target_codes(target):
    """(group name, BA codes) of a target-list name: its whole company group; 404 if it isn't on the list."""
    from ..pipeline.step5_monthly.monthly import target_groups
    from ..core.targets import load_target_operators
    chosen = [t for t in load_target_operators() if t["name"] == target]
    if not chosen:
        raise HTTPException(status_code=404, detail=f"{target!r} isn't on the target list.")
    _, group_name, codes = target_groups(chosen)[0]
    return group_name, codes


_provinces_cache = {}


def _target_provinces(targets):
    """The target list for the panel, each with the provinces its group has data in (a province report can be written
    for those only); kept until the company groups or the volumes load again."""
    from sqlalchemy import select
    from ..db import get_engine, loads
    from ..report.evidence import operator_provinces
    with get_engine().connect() as conn:
        key = tuple(conn.execute(select(loads.c.source, loads.c.loaded_at).where(
            loads.c.source.in_(["companies", "petrinex_volumetric", "petrinex_volumetric_sk", "bcer"]))
            .order_by(loads.c.source, loads.c.unit)).all())
    names = tuple(t["name"] for t in targets)
    if _provinces_cache.get("key") != (key, names):
        found = {}
        for t in targets:
            try:
                found[t["name"]] = operator_provinces(t)
            except Exception:  # no data yet (a fresh clone): no province choice, every report covers all
                found[t["name"]] = []
        _provinces_cache.clear()
        _provinces_cache.update(key=(key, names), found=found)
    return [{"name": t["name"], "provinces": _provinces_cache["found"].get(t["name"], [])} for t in targets]


def _update_data(sources=None):
    """Menu 3, or only `sources` (the update log's names, e.g. the failed and unchecked ones)."""
    from ..pipeline.run_update import update_all_sources
    return {"failed": update_all_sources(sources or None), "sources": sources}


def _report(update_data, send, operators, recipients, province=None):
    from ..report.run import run_email_report
    from ..report.mail import split_summary
    result = run_email_report(update_data=update_data, send=send, operator_names=operators, recipients=recipients,
                              province=province)
    table, report = split_answer(result["body"])
    summary, report = split_summary(report)
    sources = result["sources"]
    return {"table": table.get("operators", []), "summary": link_sources(summary, sources),
            "report": link_sources(report, sources), "sources": sources,
            "data_note": result["data_note"], "emailed": result["emailed"], "recipients": result["recipients"],
            "province": result.get("province")}


ACTIONS = {
    "update": lambda req: _update_data(req.sources),                                                 # menu 3
    "report": lambda req: _report(False, req.email, req.operators, req.recipients, req.province),       # menu 4
    "update_report": lambda req: _report(True, req.email, req.operators, req.recipients, req.province), # menu 1
}
MAX_RECIPIENTS = 20
_email = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")


class JobRequest(BaseModel):
    kind: str
    email: bool = True
    operators: list[str] | None = None   # target-list names; None = the first rows of the list
    province: str | None = None          # "AB", "SK" or "BC": a report on that province only; None = every province
    recipients: list[str] | None = None  # this run only; None = EMAIL_RECIPIENTS from .env
    sources: list[str] | None = None     # an update of these sources only (update log names); None = every one


@app.get("/status")
def status():
    from ..report import run
    from ..report.evidence import load_report_operators, load_target_operators
    from ..pipeline.step4_summaries.operator_summary import summary_record
    data_note, found = run.data_status()
    warnings = [w for w in found if not run.is_lag(w)]   # what an update can fix: "Needs an update"
    notes = [w for w in found if run.is_lag(w)]          # a regulator publishing later: no update changes it
    return {
        "summary": summary_record(),  # {"built_at", "rows"} of the operator summary; None until an update builds it
        "company_summary": summary_record("company"),  # the same for the one-row-per-company-group table
        "data_note": data_note,
        "warnings": warnings,
        "notes": notes,
        "requests": free_requests_left(),
        "target_operators": _target_provinces(load_target_operators()),
        "report_operators": [op["name"] for op in load_report_operators(run.REPORT_OPERATORS)],  # the default choice
        "max_operators": run.REPORT_OPERATORS,
        "email_configured": bool(SENDER_EMAIL and GMAIL_APP_PASSWORD),
        "recipients": EMAIL_RECIPIENTS,
        "allowed_domains": EMAIL_ALLOWED_DOMAINS,
        "alert_configured": alerts.alert_configured(),  # an error report can be emailed (ALERT_EMAIL in .env)
        "job": jobs.current(),
    }


@app.post("/jobs/alert")
def email_error_report():
    """Email the last job's failures (codes and messages only) to ALERT_EMAIL."""
    job = jobs.current()
    if not job or job["status"] == "running":
        raise HTTPException(status_code=409, detail="No finished job to report on yet")
    if not job.get("failures"):
        raise HTTPException(status_code=404, detail="The last job had no failures")
    if not alerts.alert_configured():
        raise HTTPException(status_code=400, detail="Set ALERT_EMAIL (and the email settings) in .env first")
    items = [alerts.Failure(**f) for f in job["failures"]]
    try:
        alerts.send_alert(items, f"{job['kind']} (web panel, started {job['started_at']})")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"[{alerts.classify(e)}] The error report could not be sent: {e}")
    return {"sent_to": alerts.ALERT_EMAIL, "failures": len(items)}


@app.post("/jobs", status_code=202)
def start_job(req: JobRequest):
    from ..report.run import REPORT_OPERATORS
    from ..report.evidence import pick_operators
    if req.kind not in ACTIONS:
        raise HTTPException(status_code=400, detail=f"Unknown action '{req.kind}'")
    # Check the choices before starting, so a mistake is reported at once instead of after an update
    if req.operators or req.province:
        from ..report.evidence import load_report_operators
        from ..report.run import check_province
        try:
            chosen = (pick_operators(req.operators, REPORT_OPERATORS) if req.operators
                      else load_report_operators(REPORT_OPERATORS))
            if req.province:
                check_province(chosen, req.province)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    if req.sources is not None:
        from ..pipeline import update_log
        unknown = [k for k in req.sources if k not in update_log.LABELS]
        if req.kind != "update" or unknown or not req.sources:
            raise HTTPException(status_code=400, detail=f"Unknown sources: {', '.join(unknown)}" if unknown
                                else "Pick at least one source" if not req.sources else "Sources apply to an update only")
    if req.email and req.kind != "update":
        recipients = req.recipients if req.recipients is not None else EMAIL_RECIPIENTS
        bad = [r for r in recipients if not _email.match(r)]
        if bad or not recipients or len(recipients) > MAX_RECIPIENTS:
            detail = (f"Not valid email addresses: {', '.join(bad)}" if bad else
                      "Add at least one recipient" if not recipients else f"At most {MAX_RECIPIENTS} recipients")
            raise HTTPException(status_code=400, detail=detail)
        try:
            check_recipients(recipients)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    try:
        return jobs.start(req.kind, lambda: ACTIONS[req.kind](req))
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.get("/jobs/current")
def current_job():
    return jobs.current()


def _export(kind, targets_only=False):
    """A summary table as a CSV download, exactly as the last update built it (never rebuilt here, so it can't
    clash with a running update; the update replaces the tables in one transaction). `targets_only`: just the
    rows for the target list."""
    from ..pipeline.step4_summaries.operator_summary import summary_record, stored_summary, summary_csv, target_summaries
    from ..core.targets import load_target_operators
    record = summary_record(kind)
    if not record:
        raise HTTPException(status_code=404, detail="The operator summary hasn't been built yet: run 'Update data' first.")
    if targets_only:
        targets = load_target_operators()
        if not targets:
            raise HTTPException(status_code=404, detail="No target list: add business_context/target_operators.csv.")
        df = target_summaries(targets)[0 if kind == "operator" else 1]
        kind = f"target_{kind}"
    else:
        df = stored_summary(kind)
    filename = f"{kind}_summary_{record['built_at'][:10].replace('-', '')}.csv"
    return Response(summary_csv(df), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/export/operator_summary")
def export_operator_summary():
    """One row per BA code."""
    return _export("operator")


@app.get("/export/company_summary")
def export_company_summary():
    """One row per company group (confirmed links in reference/company_review.csv)."""
    return _export("company")


@app.get("/export/target_operator_summary")
def export_target_operator_summary():
    """The operator summary's rows for the target list, in its order."""
    return _export("operator", targets_only=True)


@app.get("/export/target_company_summary")
def export_target_company_summary():
    """The company groups holding the target list's operators."""
    return _export("company", targets_only=True)


@app.get("/updates")
def updates(limit: int = 20):
    """The update log: the latest Update data runs (newest first, with their "what's new" lines and each source's
    result) and each source's freshness (last change, last check, usual rhythm, overdue)."""
    from ..pipeline import update_log
    engine = update_log.get_engine()
    fresh = update_log.freshness(engine)
    return {"runs": update_log.history(engine, limit), "sources": fresh,
            "retry": update_log.retry_sources(engine, fresh)}  # the failed and the unchecked, for "Update failed and unchecked"


@app.get("/exports")
def exports_index():
    """The Exports page's list: every export built at the last update, with its rows, size, build time and columns."""
    from ..pipeline.step6_exports.exports import read_manifest
    index = read_manifest()
    if not index:
        raise HTTPException(status_code=404, detail="No exports yet: run 'Update data' (or menu 5) to build them.")
    return index


@app.get("/exports/{key}")
def exports_file(key: str):
    """One export's file as built at the last update, streamed as stored (gzipped; the browser saves a plain .csv)."""
    from fastapi.responses import FileResponse
    from ..pipeline.step6_exports.exports import export_file, read_manifest
    path = export_file(key)
    if not path:
        raise HTTPException(status_code=404, detail=f"No {key!r} export: run 'Update data' (or menu 5) to build it.")
    built = (read_manifest() or {}).get("exports", {}).get(key, {}).get("built_at", "")[:10].replace("-", "")
    return FileResponse(path, media_type="text/csv; charset=utf-8",
                        headers={"Content-Encoding": "gzip",
                                 "Content-Disposition": f'attachment; filename="{key}_{built}.csv"'})


@app.get("/export/operator_monthly")
def export_operator_monthly():
    """Every operator's monthly series as one CSV (one row per BA code × month, with the keys that join it to the other
    data), computed from the stored data, read-only."""
    from datetime import date
    from ..pipeline.step5_monthly.monthly import compute_operator_monthly
    from ..pipeline.step4_summaries.operator_summary import summary_csv
    return Response(summary_csv(compute_operator_monthly()), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="operators_monthly_{date.today():%Y%m%d}.csv"'})


@app.get("/export/target_monthly")
def export_target_monthly(target: str | None = None):
    """Monthly series for time-series analysis (computed from the stored data, read-only), as a zip: one target's
    monthly.csv, by_facility_type.csv and by_area.csv, or without `target` a folder per target plus all_targets_*.csv."""
    from datetime import date
    from ..pipeline.step5_monthly.monthly import monthly_zip, _slug
    from ..core.targets import load_target_operators
    targets = load_target_operators()
    if not targets:
        raise HTTPException(status_code=404, detail="No target list: add business_context/target_operators.csv.")
    stamp = f"{date.today():%Y%m%d}"
    if target is None:
        return Response(monthly_zip(targets), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="target_monthly_{stamp}.zip"'})
    chosen = [t for t in targets if t["name"] == target]
    if not chosen:
        raise HTTPException(status_code=404, detail=f"{target!r} isn't on the target list.")
    return Response(monthly_zip(chosen, single=True), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="monthly_{_slug(target)}_{stamp}.zip"'})


@app.get("/data/production")
def production_series(target: str):
    """One target's monthly production for the Data page's chart: its company group's volumes per month and province
    (the same series as the monthly export, computed from the stored data, read-only)."""
    from ..pipeline.step5_monthly.monthly import compute_monthly
    from ..core.targets import load_target_operators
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


@app.get("/data/incidents")
def incident_log_rows(request: Request, target: str | None = None):
    """The Incidents page's log: every AER release, or (target = a target-list name) those of its company group's
    codes, with each licensee's company group. Compact: field names once, then one list per release, oldest first.
    The whole log (~33 MB of JSON) is sent gzipped (~3.5 MB), built once until the next update."""
    from ..incident_log import incident_log, full_log_json
    if not target:
        extra = {"target": None, "group_name": None, "ba_codes": None}
        if "gzip" in request.headers.get("accept-encoding", ""):
            return Response(full_log_json(extra), media_type="application/json", headers={"Content-Encoding": "gzip"})
        return {**incident_log(), **extra}
    group_name, codes = _target_codes(target)
    return {**incident_log(codes), "target": target, "group_name": group_name, "ba_codes": codes}


@app.get("/data/acquisitions")
def acquisition_moves(request: Request, target: str | None = None):
    """The Acquisitions page: every operator move (month × seller × buyer, Petrinex Facility Operator History) with,
    inside the volume data, the moved facilities' production before and after against typical, plus a table per buyer;
    or (target = a target-list name) the moves its company group bought or sold."""
    from ..acquisitions import acquisitions
    if not target:
        return _json(request, {**acquisitions(), "target": None, "group_name": None, "ba_codes": None})
    group_name, codes = _target_codes(target)
    return _json(request, {**acquisitions(codes), "target": target, "group_name": group_name, "ba_codes": codes})


_area_cache = {}


@app.get("/data/areas")
def production_areas(target: str):
    """One target's production by area for the Data overview (Alberta: Petrinex field; Saskatchewan: pool; else
    township-range), per month and province, from the stored facility volumes. Compact: area names once, then rows
    [month, province, area index, boe in the month, facilities]. ~5 s for the largest target, so kept until the next
    data build (keyed on the operator summary's build time)."""
    from ..pipeline.step5_monthly.monthly import compute_breakdowns
    from ..pipeline.step4_summaries.operator_summary import summary_record
    from ..core.targets import load_target_operators
    chosen = [t for t in load_target_operators() if t["name"] == target]
    if not chosen:
        raise HTTPException(status_code=404, detail=f"{target!r} isn't on the target list.")
    built = (summary_record() or {}).get("built_at")
    key = (target, built)
    if key not in _area_cache:
        by_area = compute_breakdowns(chosen)[1]
        areas = sorted(by_area.area.unique()) if len(by_area) else []
        index = {a: i for i, a in enumerate(areas)}
        days = [calendar.monthrange(int(m[:4]), int(m[5:7]))[1] for m in by_area.month]
        rows = [[m, p, index[a], round(float(b) * d, 1), int(f)]
                for m, p, a, b, d, f in zip(by_area.month, by_area.province, by_area.area, by_area.boe_per_day, days,
                                            by_area.facilities)] if len(by_area) else []
        _area_cache.clear()  # one target at a time is enough; a new build changes the key anyway
        _area_cache[key] = {"target": target, "areas": areas, "rows": rows}
    return _area_cache[key]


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


MAP_TARGETS = 2  # operators the map shows at once


def _targets(target):
    """The target names asked for (one name, a list of them, or none), at most MAP_TARGETS; 400 beyond."""
    names = [t for t in ([target] if isinstance(target, str) else (target or [])) if t]
    if len(names) > MAP_TARGETS:
        raise HTTPException(status_code=400, detail=f"at most {MAP_TARGETS} operators at once")
    return names


def _map_codes(target):
    """The BA codes of the company groups of the targets asked for (None = every operator)."""
    names = _targets(target)
    return set().union(*(_target_codes(t)[1] for t in names)) if names else None


def _bbox(text):
    """"west,south,east,north" as four floats; 400 when it isn't one."""
    try:
        w, s, e, n = (float(v) for v in str(text).split(","))
    except ValueError:
        raise HTTPException(status_code=400, detail="bbox = west,south,east,north in degrees")
    if not (-180 <= w <= e <= 180 and -90 <= s <= n <= 90):
        raise HTTPException(status_code=400, detail="bbox = west,south,east,north in degrees")
    return [w, s, e, n]


def _list(text):
    return [v for v in str(text).split(",") if v] if text is not None else None


def _province(province):
    """BC, AB or SK (None = every province); 400 for anything else."""
    if province in (None, ""):
        return None
    if province not in ("BC", "AB", "SK"):
        raise HTTPException(status_code=400, detail="province = BC, AB or SK")
    return province


@app.get("/map/layers")
def map_layers(request: Request, target: list[str] | None = Query(None), province: str | None = None,
               formation: str | None = None, field: str | None = None):
    """The Map page's summary (BC, Alberta and Saskatchewan): operator names, the latest month, where the data is and
    each layer's counts, for every operator or a target's company group; gzipped, built once until the next update.
    The points come per view (/map/view)."""
    from ..map_data import layers
    names = _targets(target)
    groups = [{"name": t, "codes": sorted(_target_codes(t)[1])} for t in names]  # "colour by operator": a colour each
    return _json(request, {**layers(_map_codes(names), _province(province), formation or None, field or None), "target": names,
                           "targets": groups, "province": province})


@app.get("/map/view")
def map_view(request: Request, bbox: str, target: list[str] | None = Query(None), statuses: str | None = None,
             layers: str | None = None, province: str | None = None, formation: str | None = None,
             field: str | None = None):
    """The points in a view (bbox = west,south,east,north): wells, facilities, incidents, inactive / dormant wells and
    operator changes, each as compact rows, or a grid of counts when too many are in the view; gzipped."""
    from ..map_data import view
    return _json(request, view(_bbox(bbox), _map_codes(target), _list(statuses), _list(layers), _province(province),
                               formation or None, field or None))


@app.get("/map/search")
def map_search(q: str, target: list[str] | None = Query(None), province: str | None = None):
    """Wells and facilities matching a name, id, licence or location (at most 20)."""
    from ..map_data import search
    return search(q, _map_codes(target), province=_province(province))


def _table_args(target, statuses, province, formation, field, bbox):
    return dict(codes=_map_codes(target), statuses=_list(statuses), province=_province(province),
                formation=formation or None, field=field or None, bbox=_bbox(bbox) if bbox else None)


@app.get("/map/table")
def map_table(request: Request, kind: str = "wells", page: int = 0, sort: str | None = None, desc: bool = False,
              target: list[str] | None = Query(None), statuses: str | None = None, province: str | None = None,
              formation: str | None = None, field: str | None = None, bbox: str | None = None):
    """Home's table: one page (100 rows) of the wells or facilities the map's filters keep, in the stepper's order or
    sorted by a column; `bbox` keeps only the view."""
    from ..map_data import table
    try:
        return _json(request, table(kind, page, sort=sort, desc=desc,
                                    **_table_args(target, statuses, province, formation, field, bbox)))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/map/table.csv")
def map_table_csv(kind: str = "wells", sort: str | None = None, desc: bool = False, target: list[str] | None = Query(None),
                  statuses: str | None = None, province: str | None = None, formation: str | None = None,
                  field: str | None = None, bbox: str | None = None):
    """Every row of Home's table (the filters' wells or facilities, in the table's order) as a CSV file."""
    from datetime import date
    from ..map_data import table_csv
    try:
        text = table_csv(kind, sort=sort, desc=desc, **_table_args(target, statuses, province, formation, field, bbox))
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


def _table_selection_args(body):
    return dict(sort=body.sort, desc=body.desc, codes=_map_codes(body.target), statuses=body.statuses,
                province=_province(body.province), formation=body.formation or None, field=body.field or None,
                selection={"wells": body.wells, "facilities": body.facilities, "shapes": body.shapes})


@app.post("/map/table")
def map_table_selection(request: Request, body: TableSelection):
    """Home's table of a selection (the points picked and those inside the drawn areas), one page at a time."""
    from ..map_data import table
    try:
        return _json(request, table(body.kind, body.page, **_table_selection_args(body)))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/map/table.csv")
def map_table_selection_csv(body: TableSelection):
    """Every row of Home's table of a selection as a CSV file."""
    from datetime import date
    from ..map_data import table_csv
    try:
        text = table_csv(body.kind, **_table_selection_args(body))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(text, media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="map_selection_{body.kind}_{date.today().isoformat()}.csv"'})


@app.get("/map/step")
def map_step(index: int | None = None, target: list[str] | None = Query(None), statuses: str | None = None,
             layers: str | None = None, province: str | None = None, formation: str | None = None,
             field: str | None = None):
    """The wells (best producers first) and facilities the map's filters keep, one at a time: the `index`-th (wrapping;
    none = the counts only), for the map's ‹ › buttons."""
    from ..map_data import step
    return step(index, _map_codes(target), _list(statuses), _list(layers), _province(province), formation or None,
                field or None)


@app.get("/map/pipelines")
def map_pipelines(request: Request, target: list[str] | None = Query(None), bbox: str | None = None, limit: int = 10_000,
                  province: str | None = None, zoom: int | None = None):
    """The Map page's pipeline routes as GeoJSON (asked for when the layer is switched on): in a view (bbox) or
    everywhere, at most `limit`, the longest first when there are too many, thinned for `zoom`; gzipped. The last
    answers are kept (panning back to a view costs nothing) until the map's data changes."""
    from .. import map_data
    zoom = None if zoom is None else max(0, min(22, zoom))
    key = (map_data._data().get("key"), tuple(_targets(target)), bbox, limit, province, zoom,
           "gzip" in request.headers.get("accept-encoding", ""))
    with _pipelines_lock:
        body = _pipelines_answers.get(key)
        if body is not None:
            _pipelines_answers.move_to_end(key)
    if body is None:
        body = _json(request, map_data.pipelines(_map_codes(target), _bbox(bbox) if bbox else None, max(1, limit),
                                                 _province(province), zoom)).body
        with _pipelines_lock:
            _pipelines_answers[key] = body
            while len(_pipelines_answers) > PIPELINE_ANSWERS:
                _pipelines_answers.popitem(last=False)
    return Response(body, media_type="application/json", headers={"Content-Encoding": "gzip"} if key[-1] else None)


PIPELINE_ANSWERS = 40  # pipeline answers kept (their bytes, gzipped: ~1 MB each at most)
_pipelines_answers, _pipelines_lock = OrderedDict(), threading.Lock()


@app.get("/map/land")
def map_land(request: Request, target: list[str] | None = Query(None)):
    """The Map page's BC land (active petroleum and natural gas titles: filled boxes and outlines) as GeoJSON, asked for
    when the layer is switched on, gzipped; every holder or the targets' company groups."""
    from ..land_data import land
    return _json(request, land(_map_codes(target)))


@app.get("/map/grid")
def map_grid(request: Request):
    """The township grid (every Dominion Land Survey township's outline and label, from Alberta's and Canada's grids) as
    GeoJSON, asked for when the layer is switched on; fetched from the governments' map services the first time."""
    from ..survey_grid import grid_gzip
    try:
        body = grid_gzip()
    except (requests.RequestException, RuntimeError) as e:
        raise HTTPException(status_code=502, detail=f"Couldn't download the township grid: {e}")
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(body, media_type="application/json", headers={"Content-Encoding": "gzip"})
    return Response(gzip.decompress(body), media_type="application/json")


@app.get("/map/detail")
def map_detail(kind: str, id: str):
    """One map point's details and history (kind: well, facility, incident or pipeline)."""
    from ..map_data import detail
    found = detail(kind, id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"No {kind} {id!r} on the map.")
    return found


@app.post("/map/selection")
def map_selection(body: MapSelection):
    """Combined numbers for selected points and drawn shapes (400 for a shape that isn't one)."""
    from ..map_data import selection
    try:
        return selection(body.wells, body.facilities, body.shapes, _map_codes(body.target), body.statuses, body.layers,
                         _province(body.province), body.formation or None, body.field or None)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/map/selection/details")
def map_selection_details(body: MapSelection):
    """The selection's "More details": volumes per product by month, operators, formations, wells, facilities,
    incidents and operator changes (400 for a shape that isn't one)."""
    from ..map_data import selection_details
    try:
        return selection_details(body.wells, body.facilities, body.shapes, _map_codes(body.target), body.statuses,
                                 body.layers, _province(body.province), body.formation or None, body.field or None)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/map/export")
def map_export(body: MapSelection):
    """The selection as a zip of two CSVs (its wells, and its monthly totals)."""
    from datetime import date
    from ..map_data import export_zip
    try:
        data = export_zip(body.wells, body.facilities, body.shapes, _map_codes(body.target), body.statuses, body.layers,
                          _province(body.province), body.formation or None, body.field or None)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="map_selection_{date.today().isoformat()}.zip"'})


# ---------- the built app (menu 2) ----------

def mount_frontend(app, build_dir):
    """Serve the built frontend (npm run build) at / next to the endpoints above, which are matched first: one address
    for the pages and the backend. False (nothing mounted) when there is no build."""
    if not os.path.isfile(os.path.join(build_dir, "index.html")):
        return False
    app.mount("/", StaticFiles(directory=build_dir, html=True), name="app")
    return True


mount_frontend(app, os.path.join(PROJECT_ROOT, "frontend", "build"))
