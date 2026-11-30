"""Update data (menu 3, the panel's Update data): runs the steps in backend/pipeline/__init__.py's order, 1 to 9.
update_all_sources() is the entry point."""
import time
import hashlib
import faiss
import numpy as np
from ..core.config import EMBEDDING_MODEL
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
from ..documents.embeddings import get_model
from ..documents.registry import SOURCES
from ..documents.vector_store import save_db, load_db, remove_db
from .step1_sources.petrinex_volumes import update_volumetric
from .step1_sources.aer import update_aer
from ..core import alerts
from ..core.progress import progress
from .step_log import StepLog


def _embedding_text(chunk):
    # The title is embedded with each chunk so searches like "gas plant facilities" land on the right report
    return f"{chunk['title']}\n{chunk['text']}"


def _text_key(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _previous_embeddings(key):
    """{text hash: vector} from the source's current DB, if it was built with the same embedding model."""
    db = load_db(key)
    if db is None:
        return {}
    index, chunks, embedding_model = db
    if embedding_model != EMBEDDING_MODEL:
        return {}
    vectors = index.reconstruct_n(0, index.ntotal)
    return {_text_key(_embedding_text(c)): v for c, v in zip(chunks, vectors)}


def update_source(source):
    """Download a source and rebuild its vector DB. Chunks whose text is unchanged since the
    last update reuse their embeddings; only new or changed chunks are embedded.
    The old DB is only replaced once the new one is complete."""
    started = time.time()
    print(f"[{source.key}] Fetching documents...")
    documents = source.fetch_documents()
    if not documents:
        raise ValueError(f"{source.key}: no documents fetched")

    chunks = []
    for piece in source.split_documents(documents):
        meta = piece.metadata
        chunks.append({
            "text": piece.page_content,
            "title": meta["title"],
            "url": meta["url"],
            "page": meta.get("page"),
            "columns": meta.get("columns"),
            "retrieved_at": meta.get("retrieved_at"),
            **{k: v for k, v in meta.items() if k not in ("title", "url", "page", "columns", "retrieved_at")},
        })

    if hasattr(source, "save_tables"):  # e.g. Petrinex: the report reads its rows from the database
        source.save_tables(chunks)
    if not source.embed:  # structured rows only: nothing to search by meaning
        if remove_db(source.key):
            print(f"[{source.key}] Removed its old vector DB (its rows are in the database)")
        print(f"[{source.key}] Saved to the database in {(time.time() - started) / 60:.1f} min (not embedded)")
        return

    texts = [_embedding_text(c) for c in chunks]
    keys = [_text_key(t) for t in texts]
    cache = _previous_embeddings(source.key)
    missing = [i for i, k in enumerate(keys) if k not in cache]
    print(f"[{source.key}] {len(chunks)} chunks: {len(chunks) - len(missing)} unchanged, {len(missing)} to embed")

    # The model loads only when something is new: with every chunk cached, its size comes from the cache
    if cache and not missing:
        size = len(next(iter(cache.values())))
    else:
        size = get_model().get_sentence_embedding_dimension()
    embeddings = np.zeros((len(chunks), size), dtype="float32")
    for i, k in enumerate(keys):
        if k in cache:
            embeddings[i] = cache[k]
    if missing:
        chunk = 512
        with progress(f"Embedding {source.key}", total=len(missing)) as bar:
            for start in range(0, len(missing), chunk):
                part = missing[start:start + chunk]
                embeddings[part] = get_model().encode(
                    [texts[i] for i in part], batch_size=64, convert_to_numpy=True, show_progress_bar=False,
                ).astype("float32")
                bar.advance(len(part))

    index = faiss.IndexFlatL2(embeddings.shape[1])
    index.add(embeddings)
    save_db(source.key, index, chunks, EMBEDDING_MODEL)
    print(f"[{source.key}] Saved {index.ntotal} vectors in {(time.time() - started) / 60:.1f} min")


def update_all_sources(keys=None):
    """Rebuild every registered source, then the volumetric and AER data, then the pipeline sources (GHGRP,
    federal grants), then the gold tables. `keys` limits it to some: a group ("volumetric", "aer", "pipeline") or a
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
    """What an update of `keys` runs: (document sources, volume provinces, AER datasets, pipeline sources); a None
    list = every one of that kind, an empty one = none."""
    from .step1_sources import SOURCES as PIPELINE
    from .step1_sources.aer import DATASETS
    if not keys:
        return list(SOURCES), ["AB", "SK"], None, None
    keys = set(keys)
    provinces = [p for p, k in (("AB", "volumetric_ab"), ("SK", "volumetric_sk")) if "volumetric" in keys or k in keys]
    aer = None  # "aer" picks every AER dataset
    if "aer" not in keys:
        aer = [k for k in DATASETS if k in keys]
    pipeline = None  # "pipeline" picks every pipeline source
    if "pipeline" not in keys:
        pipeline = [s.key for s in PIPELINE if s.key in keys]
    return [k for k in SOURCES if k in keys], provinces, aer, pipeline


def _plan(keys):
    """Every step an update of `keys` runs, in order: their labels (the outline, the step lines, the progress bar)."""
    documents, provinces, aer, pipeline = _picked(keys)
    plan = [SOURCES[key].name for key in documents]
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
    documents, provinces, aer, pipeline = _picked(keys)
    log = StepLog(_plan(keys), steps)
    log.outline()
    for key in documents:
        source = SOURCES[key]
        with log.step(source.name, failed):
            try:
                update_source(source)
            except Exception as e:
                print(f"[{key}] Update failed [{alerts.record(key, e).code}], keeping the previous DB: {e}")
                failed.append(key)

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
