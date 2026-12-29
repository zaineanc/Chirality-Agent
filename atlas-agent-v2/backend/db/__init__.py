from functools import lru_cache
from .connection import make_engine

# The structured data store: every table, one file per layer (tables_*.py), re-exported here so code imports
# them from backend.db. Only portable SQL is used, so the same code runs on SQLite locally or on PostgreSQL, SQL
# Server or Azure SQL (connection.py). get_engine() creates missing tables and brings old ones up to date (migrate.py).
from .metadata import metadata
from .tables_downloaded import (volumes, petrinex_ba, petrinex_facilities, well_licences, incidents, inactive_wells,
                                well_production, facility_volumes, volume_facilities, water_movements)
from .tables_sources import (ghgrp_emissions, ghgrp_sources, well_infrastructure, bc_well_production, bc_well_injection,
                             bc_completions, bc_frac_stages, bc_well_metrics, bc_casings, bc_codes, bc_well_locations, bc_facilities, bc_incidents, bc_pipelines,
                             bc_dormant_wells, ab_well_locations, ab_facility_locations,
                             ab_release_locations, ab_pipelines, sk_well_locations, sk_incidents, sk_pipelines,
                             facility_operator_history, business_associates, federal_grants, aer_frac_disclosures,
                             bcer_frac_disclosures, frac_chemicals, land_sale_parcels,
                             mineral_rights, ab_disposal_wells, bc_water_permits, road_nodes, road_edges, water_bodies)
from .tables_well_detail import (bc_frac_treatments, bc_perforations, bc_completion_events, bc_well_status_history,
                                 bc_zone_status_history, bc_aof_tests, bc_aof_rates, bc_pressure_surveys, bc_dsts,
                                 bc_pay_zones, bc_cores, bc_abandonment_plugs, bc_water_analyses, bc_gas_analyses,
                                 bc_oil_analyses, bc_logs_run, aer_frac_water_sources)
from .tables_companies import (company_links, companies, company_identifiers)
from .tables_conformed import (incident_events, well_locations, facility_locations, pipeline_segments,
                               inactive_well_events, frac_water)
from .tables_summaries import (facility_transfers, well_transfers, transfer_pipelines, operator_summary, operator_numbers, company_summary, target_monthly,
                               water_routes)
from .tables_housekeeping import (bronze_files, loads, quality_checks, update_runs, update_log, dead_letters,
                                  dead_letter_decisions, shared_rows)
from .rows import data_columns, unique_rows
from .migrate import (ADDED_COLUMNS, _add_missing_columns, _add_missing_keys, _fix_text_columns,
                      _recreate_stale_empty_tables, _drop_retired_tables)


def optimize(engine=None):
    """Refresh the query planner's statistics, so queries choose the right index: SQLite's sampled ANALYZE (~7 s for
    the whole 2 GB database, measured on a copy), or PostgreSQL's ANALYZE (autovacuum does it too, but only after
    enough rows change; an update replaces whole tables at once). SQL Server keeps its own statistics: nothing to do.
    The update's last step. Returns the seconds it took."""
    import time
    engine = engine or get_engine()
    if engine.dialect.name not in ("sqlite", "postgresql"):
        return 0.0
    started = time.monotonic()
    with engine.connect() as conn:
        if engine.dialect.name == "sqlite":
            conn.exec_driver_sql("PRAGMA analysis_limit = 1000")
        conn.exec_driver_sql("ANALYZE")
        conn.commit()
    return time.monotonic() - started


COMPACT_SHARE = 0.10  # compact the SQLite file when at least this share of it is unused pages


def tidy(engine=None):
    """SQLite's housekeeping after an update: compact the file (VACUUM) when at least COMPACT_SHARE of it is unused
    pages left by replaced tables, then write the WAL's pages into the database and empty it (it grows by the size of
    every table an update rewrites). VACUUM needs the database to itself: while the app is reading, it is skipped with
    a note and tried again next update. Other databases look after themselves. Returns {"compacted", "freed_mb",
    "wal_mb" (the WAL's size before), "note"}."""
    import os
    from sqlalchemy.exc import OperationalError
    engine = engine or get_engine()
    done = {"compacted": False, "freed_mb": 0.0, "wal_mb": 0.0, "note": None}
    if engine.dialect.name != "sqlite":
        return done
    path = engine.url.database
    wal = f"{path}-wal"
    if path and os.path.isfile(wal):
        done["wal_mb"] = round(os.path.getsize(wal) / 1e6, 1)
    with engine.connect() as conn:
        page = conn.exec_driver_sql("PRAGMA page_size").scalar()
        free = conn.exec_driver_sql("PRAGMA freelist_count").scalar() * page
        size = conn.exec_driver_sql("PRAGMA page_count").scalar() * page
    if size and free >= COMPACT_SHARE * size:
        try:
            with engine.connect() as conn:
                conn.exec_driver_sql("VACUUM")
            done["compacted"], done["freed_mb"] = True, round(free / 1e6, 1)
        except OperationalError as e:  # another connection is reading: next time
            done["note"] = f"not compacted ({e.orig})"
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    return done


@lru_cache(maxsize=None)
def get_engine(url=None):
    """The database connection, with any missing tables created on first use: the database chosen in .env
    (backend/db/connection.py: local SQLite by default, or PostgreSQL, SQL Server or Azure SQL), or `url` if given.
    The per-well and per-facility volumes are created here only when the database keeps them (volume_store.py); with
    the Parquet store they live in files."""
    from .volume_store import LAKE_TABLES, store_kind
    engine = make_engine(url)
    parquet = store_kind(engine) == "parquet"
    metadata.create_all(engine, tables=[t for t in metadata.sorted_tables if not (parquet and t.name in LAKE_TABLES)])
    _add_missing_columns(engine)
    _recreate_stale_empty_tables(engine)
    _add_missing_keys(engine)
    _fix_text_columns(engine)
    _drop_retired_tables(engine)
    return engine
