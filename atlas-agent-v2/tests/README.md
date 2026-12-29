# tests/

## Purpose
The backend's automated tests (pytest). They use made-up data only and never touch the real database, `data/` or
`business_context/`: a session-wide guard fingerprints both folders and fails the run if anything changed. Checks on
the real data live in the database health check instead (menu 10).

## Structure
| File | What it covers |
|---|---|
| `conftest.py` | Shared fixtures: the guard above, no email, the run lock and export / cache folders in temp folders, and throwaway databases with made-up companies (`temp_pipeline`, `temp_volumetric`, ...). |
| `helpers.py` | Small helpers for writing rows and fingerprinting folders. |
| `test_app.py` | The menu, start-up, settings, database connections and migrations, the update's order of steps and skipping. |
| `test_pipeline.py`, `test_sources.py`, `test_bc.py`, `test_frac_fluids.py`, `test_well_detail.py`, `test_land_sales.py`, `test_mineral_rights.py` | Downloading, cleaning and checking each source. |
| `test_companies.py`, `test_public_companies.py`, `test_gold.py`, `test_exports.py` | Company groups, summaries, the monthly series, the incident log and the exports. |
| `test_map.py`, `test_map_provinces.py`, `test_well_rankings.py`, `test_industry.py`, `test_snapshot_page.py`, `test_areas_page.py`, `test_facilities_page.py`, `test_compare.py`, `test_outlook.py`, `test_benchmark.py`, `test_bench_dashboard.py`, `test_logos.py` | The pages' computations. |
| `test_sharing.py`, `test_sharing_assets.py`, `test_contracts.py`, `test_dead_letters.py`, `test_auth.py` | Sharing, contracts, the dead-letter queue, the mock sign-in. |
| `test_update_log.py`, `test_data_status.py`, `test_health.py`, `test_volume_store.py`, `test_db_tidy.py`, `test_postgres.py` | The update log, freshness, the health check, the Parquet store, the database tidy-up, PostgreSQL. |
| `test_style.py` | Code style: no ternary operators in Python. |

## Maintenance
- Run from `atlas-agent-v2/`: `python -m pytest tests` (one file: `python -m pytest tests/test_map.py`). All pass; 3 skip
  (a real Petrinex file and a live PostgreSQL are optional: `PETRINEX_SAMPLE_ZIP`, `ATLAS_TEST_POSTGRES_URL`).
- **Never run them during an update:** the guard sees the update's own writes and fails.
- A test that runs pipeline or page code must point it at a throwaway database (patch the module's `get_engine`) and
  patch every step that would touch the real one (map cache, statistics, health check), as the update tests do.
- Tests must pass on a clean checkout with no `data/` and only the `_example_` business-context files (CI runs that way).
- Write the test first and watch it fail; name it after the behaviour it proves.
