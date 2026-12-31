# The app's status: the warm-up (the loading screen; the pages' data read at start and after each update),
# /status (data age, the target list, the latest job) and /updates (the update log).
import threading
import time
from fastapi import APIRouter
from .. import jobs
from ...core import alerts
from ...core.run_lock import holder as lock_holder

router = APIRouter()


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
    from ...db import loads, make_engine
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
    if version is None:
        version = _data_version()
    reset_warmup(version)

    def warm():
        from ..pages.incident_log import warm as incidents
        from ..pages.acquisitions import acquisitions
        from ..pages.map_data import layers
        run_warmup({"layers": layers, "incidents": incidents, "acquisitions": acquisitions})
        try:   # then, unseen, every operator's production by facility (~5 s: Snapshot, Areas, Facilities)
            from ..pages.industry import warm as warm_industry
            warm_industry()
            from ..pages.facilities_page import warm as warm_facilities
            warm_facilities()  # and the Facilities page's ranked board (~3 s)
            from ..pages.areas_page import warm as warm_areas
            warm_areas()  # and the Areas page's grouping (~1-2 s)
        except Exception as e:
            print(f"[web] Industry production not prepared: {e}")
        # Compare and Snapshot each on their own: one failing leaves the other warmed
        for name, label in (("compare", "Compare"), ("snapshot_page", "Snapshot")):
            try:
                if name == "compare":
                    from ..pages.compare import _data as warm_compare
                    warm_compare()  # the Compare page's groups (summary, rights: ~1 s)
                else:
                    from ..pages.snapshot_page import snapshot as warm_snapshot
                    warm_snapshot()  # Snapshot's first view: All, avg boe/d, 12 months (activity, new wells: ~7 s)
            except Exception as e:
                print(f"[web] {label} not prepared: {e}")
        try:   # then, unseen, the Home table's spud dates and directions (~12 s), so its first sort doesn't wait
            from ..pages.map_data import _data
            from ..pages.map_well_facts import well_extra
            well_extra(_data())
            # and Transfers' wells view (~9 s), so its Assets filter doesn't wait either
            from ..pages.acquisitions import _well_transfers
            _well_transfers()
            from ..pages.acquisitions import _asset_tables
            _asset_tables()  # and its Facilities and Pipelines tabs (~10 s more)
            from ..pages.sharing_assets import warm as warm_assets
            warm_assets()  # and the Shared page's Assets view (wells' UWIs, pipelines' licences: ~17 s)
        except Exception as e:
            print(f"[web] Map table extras not prepared: {e}")
        try:   # and the Tables page's list (every table counted: ~12 s)
            from ..pages.data_tables import catalog
            catalog()
        except Exception as e:
            print(f"[web] Tables list not prepared: {e}")
    threading.Thread(target=warm, daemon=True).start()


@router.get("/warmup")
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


_provinces_cache = {}


def group_provinces(codes):
    """The provinces a company group (its BA codes) has data in: where its codes report volumes, plus Alberta whenever
    it has an Alberta code (AER data). The map's operator picker and Benchmarks (BC) use them."""
    from sqlalchemy import select
    from ...db import get_engine, volumes
    from ...core.provinces import PROVINCES, code_province
    if not codes:
        return []
    with get_engine().connect() as conn:
        reporting = {p for (p,) in conn.execute(select(volumes.c.province).distinct()
                                                .where(volumes.c.operator_ba_id.in_(sorted(codes))))}
    if any(code_province(c) == "AB" for c in codes):
        reporting.add("AB")
    return [p for p in PROVINCES if p in reporting]


def _target_provinces(targets):
    """The target list, each with the provinces its company group has data in and that group's name (`group`: how the
    site's chosen operator names it, pages/groups.py); kept until the company groups or the volumes load again."""
    from sqlalchemy import select
    from ...db import get_engine, loads
    from ...pipeline.step5_monthly.monthly import target_groups
    with get_engine().connect() as conn:
        key = tuple(conn.execute(select(loads.c.source, loads.c.loaded_at).where(
            loads.c.source.in_(["companies", "petrinex_volumetric", "petrinex_volumetric_sk", "bcer"]))
            .order_by(loads.c.source, loads.c.unit)).all())
    names = tuple(t["name"] for t in targets)
    if _provinces_cache.get("key") != (key, names):
        found, group_of = {}, {}
        try:
            from ..pages.groups import by_code, names_of
            groups = by_code()
            own = {t["name"]: t.get("ba_code", "") for t in targets}
            for name, _, codes in target_groups(targets):
                found[name] = group_provinces(codes)
                # its own BA code's group, else the one group its codes belong to
                group_of[name] = groups.get(own.get(name))
                mine = names_of(codes)
                if not group_of[name] and len(mine) == 1:
                    group_of[name] = mine[0]
        except Exception:  # no data yet (a fresh clone): no provinces known, every list shows every operator
            found, group_of = {}, {}
        _provinces_cache.clear()
        _provinces_cache.update(key=(key, names), found=found, group_of=group_of)
    return [{"name": t["name"], "provinces": _provinces_cache["found"].get(t["name"], []),
             "group": _provinces_cache["group_of"].get(t["name"]) or t["name"]} for t in targets]


@router.get("/status")
def status():
    from ...pipeline import data_status
    from ...core.targets import load_target_operators
    from ...pipeline.step4_summaries.operator_summary import summary_record
    data_note, found = data_status.data_status()
    warnings = [w for w in found if not data_status.is_lag(w)]   # what an update can fix: "Needs an update"
    notes = [w for w in found if data_status.is_lag(w)]          # a regulator publishing later: no update changes it
    return {
        "summary": summary_record(),  # {"built_at", "rows"} of the operator summary; None until an update builds it
        "company_summary": summary_record("company"),  # the same for the one-row-per-company-group table
        "data_note": data_note,
        "warnings": warnings,
        "notes": notes,
        "target_operators": _target_provinces(load_target_operators()),
        "alert_configured": alerts.alert_configured(),  # an error report can be emailed (ALERT_EMAIL in .env)
        "job": jobs.current(),
    }


@router.get("/updates")
def updates(limit: int = 20):
    """The update log: the latest Update data runs (newest first, with their "what's new" lines and each source's
    result) and each source's freshness (last change, last check, usual rhythm, overdue)."""
    from ...pipeline import update_log
    engine = update_log.get_engine()
    fresh = update_log.freshness(engine)
    return {"runs": update_log.history(engine, limit), "sources": fresh,
            "retry": update_log.retry_sources(engine, fresh)}  # the failed and the unchecked, for "Update failed and unchecked"
