"""Update data (menu 3, the panel's Update data): runs the steps in backend/pipeline/__init__.py's order.
update_all_sources() is the entry point."""
from .common.runner import run_pipeline_sources
from .step4_summaries import build_gold
from .step5_monthly.monthly import build_target_monthly
from .step6_exports.exports import build_exports
from .step2_companies.company_ids import build_companies
from .step3_conformed.conformed import build_conformed_safely
from .step2_companies.company_candidates import write_candidates
from ..app.pages.map_data import prepare as prepare_map
from ..db import optimize as optimize_database
from ..db.health import check_database as check_health, summary_lines as health_lines
from .step1_sources import petrinex_reference
from .step1_sources.petrinex_volumes import update_volumetric
from .step1_sources.aer import update_aer
from ..core import alerts
from ..core.progress import progress
from .step_log import StepLog

PETRINEX = "petrinex"  # the reference lists' key in an update (the update log calls them petrinex_reference)


def update_petrinex_reference():
    """Petrinex's Business Associate and Facility ID lists into petrinex_ba and petrinex_facilities."""
    petrinex_reference.update()


def update_all_sources(keys=None):
    """The Petrinex reference lists, then the volumetric and AER data, then the pipeline sources (BCER, frac, land
    sales, GHGRP, grants...), then the gold tables. `keys` limits it to some: a group ("volumetric", "aer", "pipeline") or a
    source by the update log's name (e.g. "aer_incidents", "sk_energy", "petrinex_volumetric_sk"). The steps after
    the sources (company groups, summaries...) always run. One failing source doesn't stop the others."""
    from . import update_log
    from ..db import get_engine
    if keys:  # the update log's names, as this update names its steps
        keys = [update_log.UPDATE_NAMES.get(k, k) for k in keys]
    if keys:
        run = update_log.start(get_engine(), sources=keys)
    else:
        run = update_log.start(get_engine())
    try:
        with progress("Updating data", total=_step_count(keys)) as steps:
            return _update_all(keys, steps)
    finally:
        update_log.finish(get_engine(), run, alerts.failures())


def _picked(keys):
    """What an update of `keys` runs: (the Petrinex reference lists: True / False, volume provinces, AER datasets,
    pipeline sources); a None list = every one of that kind, an empty one = none."""
    from .step1_sources import SOURCES as PIPELINE
    from .step1_sources.aer import DATASETS
    if not keys:
        return True, ["AB", "SK"], None, None
    keys = set(keys)
    provinces = [p for p, k in (("AB", "volumetric_ab"), ("SK", "volumetric_sk")) if "volumetric" in keys or k in keys]
    aer = None  # "aer" picks every AER dataset
    if "aer" not in keys:
        aer = [k for k in DATASETS if k in keys]
    pipeline = None  # "pipeline" picks every pipeline source
    if "pipeline" not in keys:
        pipeline = [s.key for s in PIPELINE if s.key in keys]
    return PETRINEX in keys, provinces, aer, pipeline


def _plan(keys):
    """Every step an update of `keys` runs, in order: their labels (the outline, the step lines, the progress bar)."""
    petrinex, provinces, aer, pipeline = _picked(keys)
    plan = []
    if petrinex:
        plan.append(petrinex_reference.NAME)
    plan += [f"Petrinex volumes ({PROVINCE_NAMES[p]})" for p in provinces]
    if aer is None or aer:
        plan.append("AER datasets")
    if pipeline is None or pipeline:
        plan.append("Regulator and federal sources (BCER, frac, land sales, GHGRP, grants...)")
    return plan + AFTER_SOURCES


PROVINCE_NAMES = {"AB": "Alberta", "SK": "Saskatchewan"}
# the steps every update runs after its sources, in order
AFTER_SOURCES = ["Company groups", "Conformed tables", "Summary tables", "Monthly series", "Exports", "Map cache",
                 "Company link suggestions", "Database statistics", "Database health"]


def _step_count(keys):
    """How many steps update_all_sources will take (for the progress display)."""
    return len(_plan(keys))


def _update_all(keys, steps):
    failed = []
    petrinex, provinces, aer, pipeline = _picked(keys)
    log = StepLog(_plan(keys), steps)
    log.outline()
    if petrinex:
        with log.step(petrinex_reference.NAME, failed):
            try:
                update_petrinex_reference()
            except Exception as e:
                print(f"[{PETRINEX}] Update failed [{alerts.record(PETRINEX, e).code}], keeping the previous tables: {e}")
                failed.append(PETRINEX)

    for province in provinces:  # Petrinex volumes, one province after the other
        key = "volumetric"
        if province == "SK":
            key = "volumetric_sk"
        with log.step(f"Petrinex volumes ({PROVINCE_NAMES[province]})", failed):
            try:
                if update_volumetric(province=province):
                    failed.append(key)
            except Exception as e:
                print(f"[petrinex volumetric {province}] Update failed [{alerts.record(key, e).code}], keeping the "
                      f"previous data: {e}")
                failed.append(key)

    if aer is None or aer:
        with log.step("AER datasets", failed):
            # each AER dataset fails on its own
            if aer:
                failed += update_aer(aer)
            else:
                failed += update_aer()

    # Medallion pipeline sources (bronze → silver): after Petrinex, whose names they are linked to
    if pipeline is None or pipeline:
        with log.step("Regulator and federal sources (BCER, frac, land sales, GHGRP, grants...)", failed):
            if pipeline:
                failed += run_pipeline_sources(pipeline)
            else:
                failed += run_pipeline_sources()

    # Company IDs from all the names and codes now stored, plus the confirmed rows of reference/company_review.csv
    with log.step("Company groups", failed):
        try:
            build_companies()
        except Exception as e:
            code = alerts.record('companies', e).code
            print(f"[companies] Rebuild failed [{code}], keeping the previous tables: {e}")
            failed.append("companies")

    # Conformed tables (one per kind of data, e.g. every source's incidents) from the sources' own tables, before gold
    with log.step("Conformed tables", failed):
        if not build_conformed_safely():
            failed.append("conformed")

    # Then gold from whatever is now stored (a failed source keeps its previous data, so it is still summarized)
    with log.step("Summary tables", failed):
        try:
            build_gold()
        except Exception as e:
            print(f"[operator summary] Rebuild failed [{alerts.record('operator_summary', e).code}], keeping the "
                  f"previous table: {e}")
            failed.append("operator_summary")
    with log.step("Monthly series", failed):
        try:
            build_target_monthly()  # each target's monthly series, for the target list at this time (menu 8 copies it)
        except Exception as e:
            code = alerts.record('target_monthly', e).code
            print(f"[monthly] Rebuild failed [{code}], keeping the previous table: {e}")
            failed.append("target_monthly")
    # The Exports page's files, ready to download (data/exports/latest): a download then only streams a file
    with log.step("Exports", failed):
        try:
            build_exports()
        except Exception as e:
            print(f"[exports] Build failed [{alerts.record('exports', e).code}], keeping the previous files: {e}")
            failed.append("exports")
    # The map's cache from the final data (it reads ~11 million production rows, ~1 minute): ready before the map opens
    with log.step("Map cache", failed):
        try:
            built, seconds = prepare_map()
            outcome = "Already up to date"
            if built:
                outcome = "Built"
            print(f"[map] {outcome} ({seconds:.0f} s)")
        except Exception as e:
            code = alerts.record('map_cache', e).code
            print(f"[map] Not prepared [{code}]: it is built on the first visit instead: {e}")
            failed.append("map_cache")

    # Company links for a person to check (suggestions only; never applied without "confirmed")
    with log.step("Company link suggestions", failed):
        try:
            path, count = write_candidates()
            print(f"[companies] {count} company link candidates to review in {path}")
        except Exception as e:
            print(f"[companies] Could not suggest company links [{alerts.record('company_candidates', e).code}]: {e}")
    # The database's query-planner statistics for the data now stored (SQLite; seconds)
    with log.step("Database statistics", failed):
        try:
            print(f"[database] Statistics refreshed ({optimize_database():.0f} s)")
        except Exception as e:
            print(f"[database] Statistics not refreshed [{alerts.record('db_statistics', e).code}]: {e}")
    # Last, the database's health check on what is now stored (db/health.py; kept in quality_checks): a failure (a
    # broken file, a table emptied, unreadable volume files, too little disk) is a failure of the update; warnings are
    # printed
    with log.step("Database health", failed):
        try:
            report = check_health()
            for line in health_lines(report):
                print(line)
            if report["status"] == "fail":
                bad = "; ".join(f"{c['check']}: {c['detail'] or c['value']}" for c in report["checks"]
                                if c["status"] == "fail")
                alerts.record("db_health", alerts.AtlasError("E302", bad or "a health check failed"))
                failed.append("db_health")
        except Exception as e:
            print(f"[health] Not checked [{alerts.record('db_health', e).code}]: {e}")
            failed.append("db_health")
    log.summary(failed)
    return failed
