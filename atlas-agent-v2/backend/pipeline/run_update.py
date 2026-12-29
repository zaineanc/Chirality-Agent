"""Update data (menu 3, the panel's Update data): every source, then everything built from them, in the order of
_plan. update_all_sources() is the entry point."""
import hashlib
import os
from sqlalchemy import select
from ..core.config import PROJECT_ROOT, BUSINESS_CONTEXT_DIR
from .common.runner import run_pipeline_sources
from .step4_summaries import build_gold
from .step4_summaries.water_routes import build_water_routes
from .step5_monthly.monthly import build_target_monthly
from .step6_exports.exports import build_exports
from .step2_companies.company_ids import build_companies
from .step3_conformed.conformed import build_conformed_safely
from .step2_companies.company_candidates import write_candidates
from ..app.pages.map_data import prepare as prepare_map
from ..db import get_engine, loads, optimize as optimize_database, tidy as tidy_database
from ..db.health import check_database as check_health, summary_lines as health_lines
from .step1_sources import petrinex_reference, SOURCE_STEPS, ALBERTA
from .step1_sources.petrinex_volumes import update_volumetric, source_key as volumes_key
from .step1_sources.aer import update_aer, DATASETS as AER_DATASETS
from ..core import alerts
from ..core.progress import progress
from .step_log import StepLog, say, result, failure

REFERENCE = "petrinex_reference"
PROVINCE_NAMES = {"AB": "Alberta", "SK": "Saskatchewan"}

# The steps every update runs after its sources, in order (_after_sources runs them). Companies first (everything below
# names operators through them), with the links a person should check; then the conformed tables, the summaries and the
# monthly series from them; the planner's statistics once every table is written; then what is read from the final
# data (the Exports page's files, the map's cache); the health check last.
AFTER_SOURCES = ["Company groups", "Company link suggestions", "Conformed tables", "Summary tables", "Water routes",
                 "Monthly series",
                 "Database statistics", "Exports", "Map cache", "Database health"]


def update_petrinex_reference():
    """Petrinex's Business Associate and Facility ID lists into petrinex_ba and petrinex_facilities."""
    petrinex_reference.update()


def update_all_sources(keys=None):
    """Every source in the order of _plan, then the steps after them. `keys` limits the sources to some, by the update
    log's names (e.g. "aer_incidents", "sk_energy", "petrinex_volumetric_sk"); the steps after the sources always run.
    One failing source doesn't stop the others. Returns the names that failed."""
    from . import update_log
    run = update_log.start(get_engine(), sources=keys or None)
    log = None
    try:
        with progress("Updating data", total=len(_plan(keys))) as bar:
            log = StepLog(_plan(keys), bar)
            return _update_all(keys, log, run)
    finally:
        timings = []
        if log:
            timings = log.timings()
        update_log.finish(get_engine(), run, alerts.failures(), steps=timings)


def _wanted(keys, key):
    return not keys or key in keys


def _source_steps(keys):
    """The source steps an update of `keys` runs, in order: (label, AER datasets, pipeline source keys)."""
    steps = []
    if _wanted(keys, REFERENCE):
        steps.append((petrinex_reference.NAME, [], []))
    for province, name in PROVINCE_NAMES.items():
        if _wanted(keys, volumes_key(province)):
            steps.append((f"Petrinex volumes ({name})", [], [province]))
    for label, sources in SOURCE_STEPS:
        datasets = []
        if label == ALBERTA:
            datasets = [k for k in AER_DATASETS if _wanted(keys, k)]
        picked = [s.key for s in sources if _wanted(keys, s.key)]
        if datasets or picked:
            steps.append((label, datasets, picked))
    return steps


def _plan(keys):
    """Every step's label, in order (the outline, the step lines, the progress bar)."""
    return [label for label, _, _ in _source_steps(keys)] + AFTER_SOURCES


def _update_all(keys, log, run=None):
    failed = []
    log.outline()
    for label, datasets, picked in _source_steps(keys):
        with log.step(label, failed):
            if label == petrinex_reference.NAME:
                _reference(failed)
            elif label.startswith("Petrinex volumes"):
                _volumes(picked[0], failed)
            else:
                if datasets:
                    failed += update_aer(datasets)
                if picked:
                    failed += run_pipeline_sources(picked, label)
    _after_sources(log, failed, run)
    log.summary(failed)
    return failed


def _reference(failed):
    try:
        update_petrinex_reference()
    except Exception as e:
        failure(REFERENCE, e, "kept the previous lists")
        failed.append(REFERENCE)


def _volumes(province, failed):
    key = volumes_key(province)
    try:
        if update_volumetric(province=province):  # the months that failed (each already logged)
            failed.append(key)
    except Exception as e:
        failure(key, e)
        failed.append(key)


def _guard(key, build, failed, kept="kept the previous tables", counts=True):
    """Runs `build()` (it prints its own lines); a failure is logged and, when `counts`, is a failure of the update (a
    step that only helps, like the link suggestions, never fails it)."""
    try:
        build()
    except Exception as e:
        failure(key, e, kept)
        if counts:
            failed.append(key)


def _after_sources(log, failed, run=None):
    """The steps after the sources, as AFTER_SOURCES lists them. A failed source keeps its previous data, so everything
    below still builds from what is stored. When what they build from (_inputs) is the same as for the last update
    that built them all, they are skipped; the health check always runs. Without an update log (`run` None) they
    always run."""
    inputs = None
    if run is not None:
        from . import update_log
        inputs = _inputs(get_engine())
        if inputs == update_log.last_inputs(get_engine()):
            for label in AFTER_SOURCES[:-1]:
                with log.step(label, failed):
                    say("update", "skipped: nothing changed since the last full build")
            run["inputs"] = inputs
            with log.step("Database health", failed):
                _health(failed)
            return
    before = len(failed)
    _build_after_sources(log, failed)
    if run is not None and not failed[before:]:  # every later step built: the reference for the next update
        run["inputs"] = inputs
    with log.step("Database health", failed):
        _health(failed)


# The `loads` names the later steps write themselves (left out of _inputs, or every update would differ). A name
# missed here only means the steps are never skipped.
BUILT_LOADS = {"companies", "company_summary", "conformed", "facility_transfers", "operator_summary", "target_monthly",
               "transfer_assets", "water_routes"}
# The files the later steps read besides the database: the reviewed company links and other reference lists, the
# target list, and the code that builds them
INPUT_FOLDERS = [(os.path.join(PROJECT_ROOT, "reference"), ".csv"), (os.path.join(PROJECT_ROOT, "backend"), ".py"),
                 (BUSINESS_CONTEXT_DIR, ".csv"), (BUSINESS_CONTEXT_DIR, ".xlsx")]


def _inputs(engine):
    """A fingerprint of everything the later steps build from: every source's stored data (its `loads` records) and
    the files in INPUT_FOLDERS."""
    digest = hashlib.sha256()
    with engine.connect() as conn:
        records = conn.execute(select(loads.c.source, loads.c.unit, loads.c.loaded_at, loads.c.rows)
                               .order_by(loads.c.source, loads.c.unit)).all()
    for source, unit, at, rows in records:
        if source not in BUILT_LOADS:
            digest.update(f"{source}|{unit}|{at}|{rows}\n".encode())
    for folder, ending in INPUT_FOLDERS:
        for root, dirs, names in os.walk(folder):
            dirs.sort()
            for name in sorted(names):
                if name.endswith(ending):
                    path = os.path.join(root, name)
                    digest.update(os.path.relpath(path, folder).encode())
                    with open(path, "rb") as f:
                        digest.update(f.read())
    return digest.hexdigest()


def _build_after_sources(log, failed):
    with log.step("Company groups", failed):
        _guard("companies", build_companies, failed)
    with log.step("Company link suggestions", failed):  # suggestions only: never applied without "confirmed"
        _guard("company_candidates", _candidates, failed, "no suggestions this time", counts=False)
    with log.step("Conformed tables", failed):
        if not build_conformed_safely():  # it logs its own failure and keeps the previous tables
            failed.append("conformed")
    with log.step("Summary tables", failed):
        _guard("operator_summary", build_gold, failed)
    with log.step("Water routes", failed):  # each frac well's haul by road and its nearest known source (~2 min)
        _guard("water_routes", build_water_routes, failed)
    with log.step("Monthly series", failed):  # each target's monthly series (menu 6 copies it to the export database)
        _guard("target_monthly", build_target_monthly, failed)
    with log.step("Database statistics", failed):
        _guard("db_statistics", _statistics, failed, "not refreshed", counts=False)
    with log.step("Exports", failed):  # the Exports page's files (data/exports/latest): a download only streams a file
        _guard("exports", build_exports, failed, "kept the previous files")
    with log.step("Map cache", failed):  # ready before the map opens (it reads ~11 million production rows)
        _map(failed)


def _candidates():
    path, count = write_candidates()
    say("company_candidates", f"{count} company links to review in {path}")


def _statistics():
    say("db_statistics", f"refreshed in {optimize_database():.0f} s")
    done = tidy_database()  # SQLite: compact when much is unused, then empty the WAL file
    if done["compacted"]:
        say("db_statistics", f"compacted, {done['freed_mb']:,.0f} MB given back")
    if done["note"]:
        say("db_statistics", done["note"])
    if done["wal_mb"]:
        say("db_statistics", f"write-ahead log emptied ({done['wal_mb']:,.0f} MB)")


def _map(failed):
    try:
        built, seconds = prepare_map()
    except Exception as e:
        failure("map_cache", e, "it is built on the first visit instead")
        failed.append("map_cache")
        return
    outcome = "unchanged"
    if built:
        outcome = "built"
    result("map_cache", outcome, seconds=seconds)


def _health(failed):
    """The health check on what is now stored (db/health.py; kept in quality_checks): a failure (a broken file, a table
    emptied, stored months that don't match, unreadable volume files, too little disk) fails the update."""
    try:
        report = check_health()
    except Exception as e:
        failure("db_health", e, "not checked")
        failed.append("db_health")
        return
    for line in health_lines(report):
        say("db_health", line)
    if report["status"] == "fail":
        bad = "; ".join(f"{c['check']}: {c['detail'] or c['value']}" for c in report["checks"] if c["status"] == "fail")
        alerts.record("db_health", alerts.AtlasError("E302", bad or "a health check failed"))
        failed.append("db_health")
