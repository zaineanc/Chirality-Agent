# backend/

## Purpose
Everything in Python: downloading and cleaning the regulators' data, storing it, and serving the web app. Every number
the app shows is computed here from exact queries; the frontend only displays it.

## Structure
| Folder | What it holds | README |
|---|---|---|
| `core/` | Settings, provinces, month arithmetic, volume metrics, error codes, the progress display, the run lock, the target list. No heavy imports: everything else may use it. | [core/README.md](core/README.md) |
| `db/` | Every table, the database connection (SQLite, PostgreSQL, SQL Server, Azure SQL), migrations, the Parquet volume store, the health check. | [db/README.md](db/README.md) |
| `pipeline/` | Update data (menu 3): each source downloaded, cleaned and checked, then companies, conformed tables, summaries, monthly series, exports and the map cache. | [pipeline/README.md](pipeline/README.md) |
| `app/` | The FastAPI web app: one route file per page and the computation behind each page. | [app/README.md](app/README.md) |
| `sharing/` | Data sharing for the non-profit: contracts for shared files, their checks, review roles. Self-contained. | [sharing/README.md](sharing/README.md) |

How they depend on each other: `core` ← `db` ← `pipeline` ← `app`. The app uses pipeline helpers (company links,
the update log) and starts updates through `pipeline/run_update.py`; the one way back is the update building the map
cache through `app/pages/map_data.py`. `sharing` stands alone.

## Maintenance
- Run everything from `atlas-agent-v2/` (`python main.py`; scripts that import `backend` need `PYTHONPATH=.`).
- No ternary operators (`x if c else y`): `tests/test_style.py` fails on one.
- Keep heavy imports (pandas, pyarrow, geopandas) inside the functions that need them where a module is imported at
  start-up (`core/`, route files).
- Keep SQL portable: SQLAlchemy Core, delete-then-insert in one transaction.
- `sharing/` must not import business-context or target-list code (it is handed to the non-profit).
- Tests: `python -m pytest tests` (see [../tests/README.md](../tests/README.md)).
