# backend/db/

## Purpose
The structured data store: every table's definition, the connection to whichever database `.env` names, the steps that
bring an older database up to date without losing rows, the Parquet "lake" for the two largest tables, and the health
check. Code elsewhere imports tables from `backend.db` (this package re-exports all of them).

## Structure
| File | What it does |
|---|---|
| `__init__.py` | `get_engine()` (connects, creates missing tables, runs the migrations), `optimize()` (ANALYZE) and `tidy()` (empties SQLite's WAL file, compacts the file when 10%+ is unused). Re-exports every table. |
| `connection.py` | Which database: SQLite `data/atlas.db` (default), PostgreSQL, SQL Server or Azure SQL (`DB_TYPE` in `.env`). |
| `metadata.py` | The one SQLAlchemy `MetaData` every table registers with. |
| `tables_downloaded.py` | Petrinex and AER as published (volumes, lists, AER snapshots). |
| `tables_sources.py` | Cleaned per-source ("silver") tables. |
| `tables_well_detail.py` | BC well detail and AER frac water, kept as filed. |
| `tables_companies.py` | Company groups, identifiers, published names linked to BA codes. |
| `tables_conformed.py` | One table per kind of thing across provinces (incidents, wells, facilities, pipelines, frac water). |
| `tables_summaries.py` | Transfers, operator and company summaries, operator numbers, monthly series, water routes. |
| `tables_housekeeping.py` | Raw-download records, load times, quality checks, update history, dead letters. |
| `migrate.py` | Up-dating an existing database: added columns, later primary keys, text columns once made numbers, retired tables dropped. |
| `volume_store.py` | The only code that reads or writes `well_production` (~11.5M rows) and `facility_volumes` (~5M), kept as Parquet in `data/lake/`. |
| `copy_database.py` | `python -m backend.db.copy_database`: copy every table from SQLite to PostgreSQL (or another database). |
| `health.py` | The health check (menu 10 and the update's last step). |
| `catalog.py` | Menu 9: every table with its rows and last update. |
| `rows.py` | Helpers for what a load writes. |
| `dead_queue.py` | The dead-letter queue: rows a source dropped or blanked, and why. |

## Maintenance
- **A new table:** define it in the right `tables_*.py`, export it in `__init__.py`, and add it to `catalog.py`.
  `get_engine()` creates it on next start.
- **A new column on an existing table:** add it to the definition **and** to `migrate.ADDED_COLUMNS`, which adds it on
  start (create_all never changes a table that exists). The
  tables several sources share by province (`well_infrastructure`, `facility_operator_history`, `business_associates`,
  `volumes`) can't change columns automatically (see `pipeline/README.md`).
- **Removing a feature's table:** add it to `migrate.RETIRED_TABLES` so existing databases drop it.
- `well_production` and `facility_volumes` only through `volume_store.py`.
- Pages read through `app/pages/map_data.get_engine()` and exports through their own `S.get_engine()` (the modules tests
  patch), not `backend.db.get_engine` directly.
