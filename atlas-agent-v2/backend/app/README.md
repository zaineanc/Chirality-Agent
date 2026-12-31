# backend/app/

## Purpose
The web app's backend (FastAPI): it serves the built React app and the JSON every page asks for. Route files only
receive requests and answer; the work behind each page is in `pages/`, so it can be tested without a web server.

## Structure
| Path | What it does |
|---|---|
| `server.py` | The FastAPI app: includes every route file, serves `frontend/build`. |
| `launcher.py` | Starts the server for menu 1 / 2 (building the frontend first when it is stale). |
| `api_keys.py` | The API's keys (`data/api_keys.json`, hashed, each with an end date) and their command line: `add`, `list`, `revoke`. |
| `jobs.py` | Runs the menu's actions (Update data) from the web panel in a background thread, one at a time, holding the run lock. |
| `routes/` | One file per page or feature: `operators`, `incidents`, `transfers`, `benchmarks`, `snapshot`, `areas`, `facilities`, `land_sales`, `compare`, `well_rankings`, `water`, `tables`, `sharing`, `map`, plus `status`, `actions`, `exports`, `api` (`/api/v1`: the exports with a key and their credit, `core/credits.py`), `auth` (the mock sign-in), `companies`, `logos`, `dead_letters`, `wells` (prototype). `common.py` holds shared helpers (gzipped JSON, a target's company group). |
| `pages/` | The computation behind each page. The map is `map_data.py` (cache, filters, layers, view, search) plus `map_well_facts`, `map_table`, `map_selection`, `map_compare`, `map_pipelines`, `map_details`. `industry.py` (every operator's production by facility) feeds Snapshot, Areas and Facilities. |

## Maintenance
- **A new page:** a route file in `routes/` (included in `server.py`), its computation in `pages/`, and on the
  frontend an entry in `constants/pages.js`, a file in `pages/` and a line in `App.js`.
- Pages cache what they build until the data changes (keyed on the `loads` table); the warm-up in `routes/status.py`
  builds the slow ones at start and after each update.
- Large tables are served a page at a time (the Tables page: `pages/data_tables.py` turns the table's query into SQL;
  the Incidents page: `pages/incident_log.py` mirrors the frontend's
  `DataTable.js` search, filters and sort).
- Every request carries the mock account (`X-Atlas-Account`); `routes/auth.py` is the one place that decides what an
  account may see. It is a demo, not security: real sign-in is not built yet.
- Client data (`routes/wells.py`, `pages/well_3d.py`) is local use only.
