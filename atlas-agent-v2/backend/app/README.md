# backend/app/

## Purpose
The web app's backend (FastAPI): it serves the built React app and the JSON every page asks for. Route files only
receive requests and answer; the work behind each page is in `pages/`, so it can be tested without a web server.

## Structure
| Path | What it does |
|---|---|
| `server.py` | The FastAPI app: includes every route file, serves `frontend/build`. |
| `launcher.py` | Starts the server for menu 1 / 2 (building the frontend first when it is stale). |
| `users.py` | The real sign-in's people (`data/users.json` or `ATLAS_USERS_FILE`: email, scrypt password hash, role, end date) and their command line: `add`, `list`, `extend`, `password`, `revoke`. |
| `signin.py` | The real sign-in (`ATLAS_SIGN_IN=passwords`): the signed session cookie and `Gate`, the middleware that lets only the front page and `/auth/*` through without one (401; 403 past the end date). |
| `api_keys.py` | The API's keys (`data/api_keys.json`, hashed, each with an end date) and their command line: `add`, `list`, `revoke`. |
| `jobs.py` | Runs the menu's actions (Update data) from the web panel in a background thread, one at a time, holding the run lock. |
| `routes/` | One file per page or feature: `operators`, `incidents`, `transfers`, `benchmarks`, `snapshot`, `areas`, `facilities`, `land_sales`, `compare`, `well_rankings`, `water`, `tables`, `sharing`, `map`, plus `status`, `actions`, `exports`, `api` (`/api/v1`: the exports with a key and their credit, `core/credits.py`), `auth` (sign-in: the demo's test accounts or passwords; `current_account`), `companies`, `logos`, `dead_letters`, `wells` (prototype). `common.py` holds shared helpers (gzipped JSON, a target's company group). |
| `pages/` | The computation behind each page. The map is `map_data.py` (cache, filters, layers, view, search) plus `map_well_facts`, `map_table`, `map_selection`, `map_compare`, `map_pipelines`, `map_details`. `industry.py` (every operator's production by facility) feeds Snapshot, Areas and Facilities. |

## Maintenance
- **A new page:** a route file in `routes/` (included in `server.py`), its computation in `pages/`, and on the
  frontend an entry in `constants/pages.js`, a file in `pages/` and a line in `App.js`.
- Pages cache what they build until the data changes (keyed on the `loads` table); the warm-up in `routes/status.py`
  builds the slow ones at start and after each update.
- Large tables are served a page at a time (the Tables page: `pages/data_tables.py` turns the table's query into SQL;
  the Incidents page: `pages/incident_log.py` mirrors the frontend's
  `DataTable.js` search, filters and sort).
- `routes/auth.py` is the one place that decides who is signed in (`current_account`) and what an account may see.
  Two modes: the demo (default; every request names a test account in `X-Atlas-Account`: not security) and, with
  `ATLAS_SIGN_IN=passwords` (Docker's default), the real sign-in (`signin.py`, `users.py`), where the header is ignored.
- Client data (`routes/wells.py`, `pages/well_3d.py`) is local use only.
