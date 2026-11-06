# Chirality Agent — context for Claude

The project lives in `atlas-agent-v1/`: **Atlas by Chirality**, an internal tool for Chirality Research that
turns Alberta's public regulatory data (Petrinex, AER) into source-cited operator prospect reports. It is a
data pipeline + SQLite database with an LLM reporting layer ("structured RAG": evidence comes from exact
database queries, every number computed in Python, one LLM request per report). The METAFOR v2 vector
pipeline (PDF → chunks → `all-MiniLM-L6-v2` → FAISS) is **kept on purpose for company documents** (roadmap 4).
See `atlas-agent-v1/README.md` for setup and menu options, and `business_context/README.md` for how the
company profile and target list work.

## First build: setup tasks to do for a new team member (added 2026-10-05, user asked)
When someone works in a fresh clone, do these for them, in order, without waiting to be asked. A fresh clone has no
`atlas-agent-v1/.env`, no `atlas-agent-v1/.venv` or no `atlas-agent-v1/data/metafor.db`. The root `README.md`
(sections 1–5) is the same procedure for people doing it by hand, with troubleshooting in its section 9. Say in one
line what each step does as you go; these tasks only make setup easier.
1. **Check prerequisites:**
   - Python 3.11–3.13, Node 18+ with npm, and git;
   - about 3 GB of free disk (the first build also downloads ~1.5 GB it doesn't keep);
   - the clone isn't under a temp folder (`python -m venv` fails there on Windows).
   Say what's missing and where to get it. Don't install system software without asking.
2. **Python environment:** create `atlas-agent-v1/.venv` and run
   `pip install -r requirements.txt -r requirements-dev.txt` (~13 min, mostly PyTorch). Add
   `requirements-sqlserver.txt` only if they'll use a company database.
3. **Settings:**
   - If `atlas-agent-v1/.env` doesn't exist, copy `.env.example` to `.env`. **Never overwrite an existing `.env`.**
   - Keep what the example fills in: the shared sender account and `ALERT_EMAIL`.
   - Set `LLM_MODEL` to the model in "Current settings" and uncomment
     `EMAIL_ALLOWED_DOMAINS=chiralityresearch.com`.
   - **Ask** for their `OPENROUTER_KEY` and their own `EMAIL_RECIPIENTS`; never invent them. The key goes only in
     `.env`: never in a committed file, and never echo it back.
   - Leave the database settings commented out (local SQLite).
4. **Business context:** if `business_context/company_profile.md` or `target_operators.csv` is missing, tell them
   to get the current files from the project lead by a secure channel. They're confidential: never commit them or
   copy them elsewhere. Meanwhile, offer to copy the `_example_*` files so they can try Atlas.
5. **Frontend:** `cd atlas-agent-v1/frontend && npm install` (under a minute).
6. **Check the database setting:** run menu 6 (`printf '6\ny\n' | python main.py` from `atlas-agent-v1/`). It
   changes nothing and should report the local SQLite file.
7. **First data build:** menu 3 (`printf '3\ny\n' | python main.py`).
   - It takes ~30 min, downloads ~1.5 GB (+ BCER's ~173 MB, ~1 min) and uses **no LLM requests**. Tell them that, then run it in the background.
   - It's safe to stop and rerun: stored data is skipped.
   - When it ends, report any failures by their error code (the README lists the codes); a failed source keeps
     going on the next run.
8. **Verify:**
   - `python -m pytest tests` from `atlas-agent-v1/`, not during an update. With the real target list all pass and 2
     skip; with only the example list a few fail by design.
   - Menu 7 lists the tables.
9. **Show them around:**
   - `python main.py` → 2 builds the app (first time ~1 min) and opens it at http://localhost:8000 (11 = developer mode on :3000);
   - menu 4 (or the panel) writes a report and uses 1 of the day's 50 free requests;
   - menu 5 exports the dataset.

During setup, never:
- run a report or send email;
- commit or push;
- change code, data sources or `reference/company_review.csv`;
- share the contents of `.env`.

If a step fails, explain it using the README's troubleshooting table and ask before working around it.

## History
This file holds the rules and the current layout only. The full working log until 2026-11-06 (every change with its
date, measurements, proofs and the user's decisions) is **`docs/history.md`**: search it (by feature, table, file or
date) before changing a feature, and when a question is about why something is the way it is. Older entries there
name old file paths in places. Add new changes to "Recent changes" below in a line or two; move them to the history
file when they pile up.

## The brief it is working toward
A dataset of the 30–50 target operators covering: production, well count, producing areas/formations, oil vs. gas
weighting, operated infrastructure, produced-water indicators, acquisition activity, technology initiatives,
emissions initiatives, integrity events and operational priorities, from public sources (Petrinex, AER, company
filings/reports, investor presentations, announcements, job postings, vendor case studies). **LinkedIn is out of
scope** (removed 2026-09-28).
- **Scope:** Alberta; Saskatchewan volumes, wells, facility operator history, GHGRP and official SK amalgamations;
  British Columbia (BCER): volumes, wells, drilling, facility history, flaring/venting, injection, formations, fracs,
  facilities, pipeline incidents, dormant wells, pipelines, land tenure. Not in the data: SK facility list and SK
  regulator releases/inactive wells, BC spills at wells/facilities, BC inactive wells as Alberta defines them, BC fuel
  gas, operational priorities and unfunded initiatives (`NOT_IN_DATA` in `backend/report/prompt.py`).
- **Covered:** production, weighting, infrastructure, water, flared/vented/fuel gas (Petrinex); integrity events and
  inactive wells (AER); wells by status, fields and drilling (Petrinex Well Infrastructure); GHG emissions (ECCC
  GHGRP); federally funded projects (federal grants); acquisitions (Petrinex Facility Operator History; deal terms
  not in the data). Formations are partial: most Alberta producing wells are commingled.
- The dataset is `operator_summary` / `company_summary` (menu 5 CSV); the report doesn't read from them yet.

## Layout
Run everything from `atlas-agent-v1/` (`python main.py`; scripts importing `backend` need `PYTHONPATH=.`).

**Terminal menu (`main.py`)**: 1 update + report · 2 the app (builds `frontend/build` when stale, one uvicorn on
:8000) · 3 update data · 4 report · 5 CSV exports · 6 check the database connection · 7 list tables · 8 monthly
series to the export database · 9 update then 8 · 10 update only failed / unchecked sources · 11 developer mode
(backend :8000 with reload + React dev server :3000) · 12 move volumes to Parquet · 13 copy them back into the
database. Every choice asks `Continue? [y/n]` (pipe the answer: `printf '7\ny\n' | python main.py`). `LOCKED` options
take the shared run lock; every one needs a `RUN_LABELS` entry.

**Backend (`backend/`)**
- `core/` (no heavy imports): `config`, `provinces` (`PROVINCES`, `code_province`), `metrics` (the one home of volume
  and emissions metrics and conversion factors), `geo`, `alerts` (error codes), `progress` (terminal bar), `run_lock`,
  `targets` (target-list reader), `network` (IPv4 by default; `ATLAS_IPV6=1` turns it off).
- `db/`: tables by layer (`tables_downloaded / _sources / _companies / _conformed / _summaries / _housekeeping.py`),
  `connection.py` (picks SQLite / SQL Server / Azure SQL from `.env`), `migrate.py` (added columns, primary keys),
  `rows.py`, `catalog.py` (menu 7), `volume_store.py` + `volume_migration.py` (the Parquet lake). `from backend.db
  import x` re-exports every table.
- `pipeline/run_update.py` runs, in order: `step1_sources/` (one module per source), `step2_companies/`,
  `step3_conformed/`, `step4_summaries/` (transfers, operator/company summaries), `step5_monthly/`, `step6_exports/`,
  then the map cache, link suggestions and `ANALYZE`. `common/` = the medallion contract (bronze, silver, quality,
  runner, shapefile, companies). `update_log.py` = the update history and per-source freshness. The numbered list is
  `pipeline/__init__.py`'s docstring.
- `report/`: `run.py`, `evidence.py` + `sections/` (petrinex, aer, federal, bcer, common), `prompt.py`, `llm.py`,
  `output.py`, `mail.py` (not `email.py`: it would shadow Python's), `quota.py`, `business_context.py`.
- `documents/`: the FAISS vector DB, kept for company documents (today it holds AER in-situ presentation text).
- `app/`: `server.py` (uvicorn `backend.app.server:app`; serves `frontend/build` after every endpoint),
  `routes/` (status, actions, exports, data_pages, map, wells, common), `pages/` (map_data, land_data, survey_grid,
  incident_log, acquisitions, well_3d), `jobs.py`, `launcher.py`.

**Frontend (`frontend/src`, React CRA, no router: the address hash picks the page, `constants/pages.js`)**
- Pages: Home (`#/`, the map with the side navbar), Operator Data (`#/data`), Acquisitions, Incidents, Report,
  Exports, Sources. A new page = an entry in `constants/pages.js` + a file in `pages/` + a line in `App.js`.
- `components/` by feature (home, map, data, report, run, sources, status, updates, layout, common), `hooks/`,
  `api/client.js` (every backend call; `API = ""` in the built app, `http://localhost:8000` in development),
  `constants/`, `utils/`, `demo/` (the guided demo with anonymized names).
- Styling: inline style objects only; tokens and shared styles in `styles/theme.js` (`C` palette, `FONT` IBM Plex
  Sans, `FONT_DISPLAY` Roboto Condensed, `R` radii, `ui`), hover/media rules in `styles/global.css`. No Tailwind or
  component kit. Icons: lucide-react via `components/common/Icon.js`. Toasts: sonner. Map: MapLibre GL 4.7.1. 3D well
  view: three.js, loaded on demand (`utils/lazyWithReload.js`).
- Remembered choices use localStorage `atlas.*` keys, always inside try/catch (`hooks/useRemembered.js`).
- A backend test compares `constants/operatorFields.js` with `prompt.py`, and `constants/sources.js` with the URLs
  the reports cite: update both together.

## How a report works (keep it this way)
1. Menu 3 (`update_all_sources`) downloads and rebuilds the data, one step after another, with **no LLM**:
   sources → company groups → conformed tables → gold summaries → monthly series → exports → map cache → statistics.
2. Menu 4 / 1 (`report/run.py`): one operator (`REPORT_OPERATORS = 1`, the target list's first row or the panel's
   pick), optionally one province. `report/evidence.py` gathers its evidence **from the database only**, through its
   confirmed company group (every code of the group), then the LLM gets everything in **one request**
   (`answer_from_evidence`). No agent loop, no chat. No operators = an error before any request.
3. The answer is a JSON table + Markdown (SUMMARY, OPERATOR PROFILES, RELEVANCE TO OUR BUSINESS, DATA GAPS);
   `mail.py` builds the email; the raw answer goes to `data/logs/`; no table = no email. `split_answer` repairs
   unquoted table values and 【ID】 citations; `##` or `###` section headings both work.
- Citations: `BA-<code>`, `FAC-<code>` (stable), and `<SECTION>-n` (n = the operator's place): FACILITY-COUNT,
  VOLUMES, EMISSIONS, WELLS, WELLINFRA, INCIDENTS, INACTIVE, GHGRP, GRANTS, TRANSFERS, BCER; in-situ passages
  `INSITU-<approval>-<year>-p<page>`.
- Length: `REPORT_WORDS` and `PROFILE_BULLETS` in `prompt.py`. Token budget in `llm.py`: `TOKEN_BUDGET = 30_000`,
  `max_tokens` = budget − prompt chars / `CHARS_PER_TOKEN` (2.75), reasoning = that − `ANSWER_TOKENS` (7,000), sent in
  the body. Timeout 420 s.

## Principles and constraints
- **Requests are the scarce resource.** OpenRouter free models: 50 requests/day per account, shared, reset 00:00 UTC
  (6 PM MDT / 5 PM MST; the user is in Calgary). A report stays at 1 request (max 3 on empty answers). Never retry on
  rate limits (`max_retries=0`). Check quota for free: `GET https://openrouter.ai/api/v1/key` (`report/quota.py`).
  Never rotate accounts.
- **Python computes every number**; the LLM reports them as given and interprets. Business-context notes are "our
  notes", never cited as sources.
- **Keep the prompt lean**: evidence stated once in a preamble, rows with short citation IDs; keep a report prompt
  under ~20–25k tokens (~3–4k per operator).
- **Don't over-engineer.** Simple, incremental changes; propose before large refactors.
- **Updates are manual** (menu 3 or the app), not scheduled; steps run one after another on purpose (never two
  writers). To make updates faster, skip unchanged files.
- **Verify before building on top**: tests, and a real report when quota allows. For changes to where evidence comes
  from, save a baseline of the evidence first and prove the output identical afterwards.
- **Ask before changes that could fundamentally break the app** (removing a pipeline, changing a data source or how
  it loads, anything the user said to keep).
- The vector DB stays FAISS files, not SQLite. Keep heavy imports lazy: no import may load the embedding model
  (`documents/embeddings.get_model()` loads it on first use).
- **Frontend text stays lean**: no explanatory notes or ⓘ boxes; explain features in the conversation.
- Real-world cross-checks cite fetched sources or Atlas queries, never figures from memory.

## Data and safety
- Git-ignored, never commit: `.env` (OpenRouter key, Gmail app password), `data/` (database, lake, caches, logs,
  `data/well_data/` client workbooks), `business_context/*` except README and `_example_*` (company profile and target
  list are confidential: never copy target-list names into committed files). Client well data is confidential. A
  client workbook also sits untracked in `atlas-agent-v1/`: never commit it.
- **Shared sender (user's decision, 2026-10-05):** the committed `.env.example` holds the team report account's
  `SENDER_EMAIL` and `GMAIL_APP_PASSWORD`, and `ALERT_EMAIL` (the developer's address, for error reports). Keep the
  repo private; if it leaks, revoke the app password. The OpenRouter key stays only in `.env`.
- `EMAIL_ALLOWED_DOMAINS=chiralityresearch.com` limits report recipients (`check_recipients`); error-report emails are
  exempt. Never send email or call the LLM in tests.
- **Licences (internal, non-commercial research tool):** Petrinex = Government of Alberta Crown copyright,
  non-commercial use with acknowledgement (commercial use needs consent). AER = internal research with attribution;
  sharing reports or the dataset outside Chirality needs AER's OK; AER sites need a descriptive User-Agent (403
  otherwise). BCER open data = used internally (user's decision 2026-10-19), credited; sharing BC data outside
  Chirality needs the Province's permission. BC pipelines/tenure = Open Government Licence – BC. SK = Standard
  Unrestricted Use Data Licence v2.0. ECCC GHGRP and federal grants = OGL-Canada. Base maps: OpenFreeMap (free,
  commercial OK); EOX Sentinel-2 satellite is CC BY-NC-SA (non-commercial). Never automate SEDAR+, Indeed or LinkedIn.
- **Hosting**: not Vercel. Needs an always-on server with a persistent disk, company sign-in first (the app has no
  login), CORS updated. Not planned yet.

## Current settings
- `LLM_MODEL=minimax/minimax-m3.1-flash:free` in `.env` (since 2026-10-21; not verified with a real report yet).
  Code default `nvidia/nemotron-3.5-lightning:free`. The last verified real report was 2026-10-02.
- Database: local SQLite `data/metafor.db` (WAL mode), the per-well and per-facility volumes in Parquet files under
  `data/lake/` (the real DB was moved with menu 12 on 2026-11-05). SQL Server / Azure SQL connector built but never
  connected (`DB_TYPE` etc. in `.env`; `requirements-sqlserver.txt`).

## Data pipeline rules worth knowing
- **Medallion:** a source = a `PipelineSource` subclass (`fetch`, `to_silver`, `checks`) in `pipeline/step1_sources/`
  + its tables in `backend/db/` + a line in `SOURCES` (BCER first: GHGRP's and grants' name links read BC names). Bronze
  keeps the latest raw file (304 / fingerprint skips); a failed quality check keeps the previous silver; tables +
  links + `loads` record are replaced in one transaction. Bump `rules_version` when cleaning changes (silver rebuilds
  from bronze without downloading). A changed table's columns are recreated inside the load, **except tables several
  sources share by province** (`well_infrastructure`, `facility_operator_history`, `business_associates`, `volumes`):
  those raise "columns changed"; drop by hand and bump every writer's `rules_version`.
- Petrinex volumes: a month × province's rows and its `loads` record are replaced together; the last 12 stored months
  are refreshed; unpublished months (404) skipped. AER snapshots: replaced whole, only when changed.
- **Volume store:** `well_production` and `facility_volumes` go only through `db/volume_store.py` (Parquet + DuckDB on
  SQLite installs, database tables on SQL Server). Never read or write them directly.
- **IDs:** BA codes AB 4 characters, SK 5 digits, BC `BC` + 5 digits; map well ids BC = WA number, AB/SK
  `AB-<licence>` / `SK-<licence>`.
- **Company groups:** parents only from `confirmed` rows in `reference/company_review.csv` (never edit it without the
  user), plus SK amalgamations (automatic) and same-name links across provinces. A child with two confirmed parents
  gets neither. `operator_numbers` (operator ids) are never rebuilt or reused.
- boe = (oil + condensate) m³ × 6.2898 + gas 10³m³ × 35.3147 ÷ 6 everywhere (an energy, not a value, equivalence).
- Keep SQL portable (SQLAlchemy Core, delete-then-insert in one transaction; text keys need a length).
- The map cache (`data/cache/map.pkl` + `.npy` matrices beside it) is built by the update; a DB copy keeps its own
  cache beside the copy. `CACHE_VERSION` is part of the key.

## Testing and checking
- `python -m pytest tests` from `atlas-agent-v1/` (tests by area: report, sources, pipeline, companies, gold, app, bc,
  map, map_provinces, land, exports, update_log, volume_store, volume_migration; fixtures in `conftest.py`, made-up data
  in `helpers.py`). Tests fingerprint `data/` and `business_context/` and fail if either changes: never run them during
  an update, patch every step that would touch the real DB, and create a new table in the real DB before testing.
- Checks run against the **DB copy** (`DATABASE_URL=sqlite:///<copy>/metafor.db`), never the real `data/metafor.db`,
  and on ports **3001 / 8001** (the user's app holds 3000 / 8000). Two tests fail on the copy by design: the
  export-database test (under `DATABASE_URL`) and `test_data_status_staleness`.
- Frontend: `CI=true npx react-scripts build` must compile with no warnings; check pages in Edge with Playwright at
  1400 px and 390–420 px (no overflow, no console errors). Never click a site's terms "Acknowledge" for the user.
- Commit or push only when the user asks.

## Open items (waiting on the user)
- Wells in several formations (an Alberta split by event, SK percentages, Commingled / Oil sands in situ / Not reported
  buckets); AER ST37 production strings or Petrinex commingling fields would be a source change.
- LSD smart search and pinned-well comparison (designed, not built).
- BC latest-month zero gap in Operator Data and More details.
- Advantage BC00727 needs a confirmed review row; BC incidents/dormant wells not in report evidence yet.
- Roadmap steps not done: ERA projects, Alberta offsets, company documents (RAG), announcements, job postings;
  F5 automatic mergers and land roll-up; F6 time slider on the map; AB/SK land rights on the map.
- Deferred minors from the Parquet review (no duplicate-key check on the Parquet path, raw WinError 5, migration checks
  don't hash text columns, ...): see `docs/history.md`.

## Recent changes
- 2026-11-06: code bloat trimmed (unused functions, imports, the old Home layout's CSS); the regulator-link work was
  already gone. **Tailwind and shadcn removed**: `components/ui/`, `lib/utils.js`, `tailwind.config.js`,
  `styles/tailwind.css` and the packages tailwindcss, tailwind-merge, clsx, class-variance-authority and
  @radix-ui/react-popover; the What's new bell (`updates/UpdatesBell.js`, its own portal panel: Esc / outside click
  closes), the Sources update sections (`updates/UpdatesPanel.js`, `WhatsNewLines.js`) and a new
  `components/common/Badge.js` use inline styles; sonner's Toaster is styled in `App.js`. CLAUDE.md shortened, the old
  text moved to `docs/history.md`.

## Working notes
- Windows: the Bash tool is Git Bash (PowerShell too). Heredoc Python in Git Bash mangles backslash escapes: write
  such scripts with Write. The Windows console needs `sys.stdout.reconfigure(encoding="utf-8")` for non-ASCII output.
- Worktrees need their own `npm ci` (a junction to node_modules breaks the dev server).
- A single-page app tab keeps its old code after a rebuild: reload it before judging a change.
- The embedding model prints noisy progress bars; filter them when reading output.
- Delete `__pycache__` after any bulk `sed` over `backend/`.
