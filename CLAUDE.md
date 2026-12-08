# Chirality Agent — context for Claude

The project lives in `atlas-agent-v1/`: **Atlas by Chirality**, Chirality Research's tool that turns public
regulatory data (Petrinex, AER, BC Energy Regulator, Saskatchewan, federal) into a map, operator data pages and
source-cited operator reports. A data pipeline + SQLite/Parquet store, a FastAPI + React web app, and an LLM report
layer (evidence from exact database queries, every number computed in Python, one LLM request per report). The FAISS
vector pipeline is **kept on purpose for company documents**. Setup and menus: `atlas-agent-v1/README.md`; company
profile and target list: `business_context/README.md`. Full history of every change and decision until 2026-11-06:
**`docs/history.md`** (search it before changing a feature; old paths in places).

## Direction (user, 2026-11-06 → 11-09)
- Atlas becomes a **non-profit data-sharing sandbox**: operators share their data with Chirality Research. First case:
  an informal **Montney joint industry project** (NE BC, NW Alberta); the platform must work for every formation and
  province Atlas covers. Public regulator data stays as context.
- **Anonymous benchmarking**, historical too: an operator sees its own data in full and others only as anonymous
  aggregates, so nobody gains a competitive advantage. Idea: score an operator's completion on a well as a percentile
  of comparable work (the comparison group is not settled; a single licence is too small a group).
- **Uploads:** a file tied to a well licence, organized under its operator and well; Chirality reviews it; the uploader
  picks public or private (private = anonymous benchmarking only) and can remove it; after an operator change it stays as
  the well's history. **Mock built 2026-11-19** (the Shared page, below); since 2026-11-20 a well's files show in Home's Details.
- Not decided: sign-in and access, file types (waits on the user's stakeholder talks), and whether the regulator
  licences allow showing their data outside Chirality (AER and BCER need permission).
- Client data is confidential by default (first example: the well workbook in `data/well_data/`).
- **Project brief (user, 2026-11-13): Canadian Completions Peer Review Platform**,
  `docs/projects/2026-11-13-completions-peer-review-brief.md` (on disk only, git-ignored). A non-profit, operator-only
  completions benchmarking consortium, BC first (pilot: 4–6 Montney operators, one year of wells): give-to-get,
  Competition Act safeguards (raw data seen only by the submitter and a neutral administrator; cost aggregated only,
  thresholds ≥5 wells and ≥3 operators, lagged), one data dictionary, synthetic data only, regulator layouts as
  adapter stubs, Canadian hosting, `DECISIONS.md` and `TODO-VERIFY.md`. **Its process is binding: open questions first,
  then the architecture and a phased plan for approval, before any scaffolding.** Not started. Atlas's public BC
  benchmark (`bc_well_metrics`, the Benchmarks page) is the public-data side it can build on.
- Environmental layer research (sources, licences): `docs/research/2026-11-06-environmental-layers.md`.
- **Transfer to a non-profit (user, 2026-12-02):** "the plan is to transfer this over to a non profit organization that
  unites montney operators to ensure trust". The non-profit becomes the neutral administrator of operators' data.
  Chirality's commercial parts (target list, `business_context/`, reports and their emails, the target-based demo) stay
  behind; organizations become the non-profit's members (not the target list); its own AER / BCER permissions and
  operator agreements; fresh repo or scrubbed history; hosting in its name. Disclosed in the root README's "7. Handover".
  Not started. Keep new sharing code (`backend/sharing/`, planned) free of imports from report / business-context /
  target-list code.

## First build: setup tasks to do for a new team member (added 2026-10-05, user asked)
When someone works in a fresh clone, do these for them, in order, without waiting to be asked. A fresh clone has no
`atlas-agent-v1/.env`, no `atlas-agent-v1/.venv` or no `atlas-agent-v1/data/metafor.db`. The root `README.md`
(sections 1–5) is the same procedure for people doing it by hand, with troubleshooting in its section 6. Say in one
line what each step does as you go; these tasks only make setup easier.
1. **Check prerequisites:**
   - Python 3.11–3.13, Node 18+ with npm, and git;
   - about 5 GB of free disk (`data/` grows to ~3.5 GB: database ~1.3 GB, raw downloads ~1.2 GB, map cache ~0.6 GB,
     measured 2026-11-30; the first build also downloads ~1.5 GB of Petrinex files it doesn't keep);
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
4. **Business context:** if `business_context/company_profile.md`, `target_operators.csv` or `demo_accounts.json`
   (the mock sign-in's accounts) is missing, tell them
   to get the current files from the project lead by a secure channel. They're confidential: never commit them or
   copy them elsewhere. Meanwhile, offer to copy the `_example_*` files so they can try Atlas.
5. **Frontend:** `cd atlas-agent-v1/frontend && npm install` (under a minute).
6. **Check the database setting:** run menu 6 (`printf '6\ny\n' | python main.py` from `atlas-agent-v1/`). It
   changes nothing and should report the local SQLite file.
7. **First data build:** menu 3 (`printf '3\ny\n' | python main.py`).
   - It takes roughly 30+ min (last timed before the frac and land-sale sources were added), downloads ~1.5 GB of
     Petrinex files plus the raw files it keeps (BCER ~170 MB, AER frac ~210 MB, BCER frac ~40 MB, land sales) and uses
     **no LLM requests**. Tell them that, then run it in the background.
   - It's safe to stop and rerun: stored data is skipped.
   - Its log outlines every step first, then prints "[n/N] <step>: started" / "finished in ..." for each; it is done at
     the "==== Update finished ... ====" line. Report any "FAILED [E1xx]" / "finished WITH FAILURES" by error code (the
     README lists the codes); a failed source keeps its previous data and is retried on the next run.
8. **Verify:**
   - `python -m pytest tests` from `atlas-agent-v1/`, not during an update. With the real target list all pass and 2
     skip (`test_data_status_staleness` fails once the data is weeks old); with only the example list a few fail by
     design.
   - Menu 7 lists the tables.
9. **Show them around:**
   - `python main.py` → 2 builds the app (first time ~1 min) and opens it at http://localhost:8000 (11 = developer mode on :3000);
   - menu 4 (or the panel) writes a report and uses 1 of the day's 50 free requests;
   - menu 5 builds the Exports page's files (the update builds them too).

During setup, never:
- run a report or send email;
- commit or push;
- change code, data sources or `reference/company_review.csv`;
- share the contents of `.env`.

If a step fails, explain it using the README's troubleshooting table and ask before working around it.


## Data coverage
- **Alberta:** Petrinex volumes (operator, facility, well), facilities, well infrastructure, operator history; AER
  licences, releases, inactive wells, in-situ decks, ST37/ST102/pipeline/release locations.
- **Saskatchewan:** Petrinex volumes, wells, operator history, amalgamations; well, incident and pipeline locations.
- **British Columbia (BCER):** volumes, wells, drilling, completions/fracs, formations, injection, flaring/venting,
  facilities, pipeline incidents, dormant wells, pipelines. Since 2026-11-13 also `bc_frac_stages` (every frac stage,
  all years) and `bc_well_metrics` (one row per well: drilling days, depth, reach, rig, pad and campaign days per well,
  target formation and top, stages, treated length, first 6/12 producing months from history since 2007). No proppant
  or fluid volumes are in BCER's main files. Design: `docs/research/2026-11-13-bc-drilling-completions-benchmark.md` (on disk only).
- **Frac water and proppant (since 2026-11-23):** `aer_frac_disclosures` (AER SummaryChemical-WaterUse.csv: per
  disclosure water m3 and proppant t as reported) and `bcer_frac_disclosures` (BCER FracFocus export, `200:2::CSV`: water
  m3 and proppant as a mass share; tonnes estimated). Source module `pipeline/step1_sources/frac_fluids.py`. Since
  2026-11-27 also `frac_chemicals` (AB + BC, each source its own province): every ingredient with purpose, product,
  supplier, CAS, % of fluid and an estimated kg.
- **Land sales (since 2026-11-23):** `land_sale_parcels` (AB: Alberta Energy's P&NG offering notices + results since 2024,
  parcels drawn as their ATS sections / quarters / LSDs, the next sales "Offered"; SK: current dispositions with a bonus
  bid, $/ha, issue date as sale date, today's holder; BC: the Ministry's Disposed / Offered shapefiles since Dec 2024, BC
  Albers turned into degrees by `core/geo.py bc_albers_to_lonlat`, internal use: the user, 2026-11-23). Sources
  `ab_land_sales`, `sk_land_sales`, `bc_land_sales` (`land_sales.py`).
- **Federal:** ECCC GHGRP emissions, federal grants.
- Not in the data: SK facility list and regulator releases, BC spills at wells/facilities, BC fuel gas, BC land
  rights (removed 2026-11-09), operational priorities (`NOT_IN_DATA` in `backend/report/prompt.py`). Formations are
  partial: most Alberta producing wells are commingled. LinkedIn is out of scope.
- The dataset is `operator_summary` / `company_summary` (menu 5 CSV); the report doesn't read from them yet.

## Layout
Run everything from `atlas-agent-v1/` (`python main.py`; scripts importing `backend` need `PYTHONPATH=.`).

**Terminal menu (`main.py`)**: 1 update + report · 2 the app (builds `frontend/build` when stale, one uvicorn on
:8000) · 3 update data · 4 report · 5 CSV exports · 6 check the database connection · 7 list tables · 8 monthly
series to the export database · 9 update then 8 · 10 update only failed / unchecked sources · 11 developer mode
(backend :8000 with reload + React dev server :3000) · 12 move volumes to Parquet · 13 copy them back · 14 database health. Every choice
asks `Continue? [y/n]` (pipe it: `printf '7\ny\n' | python main.py`). `LOCKED` options take the shared run lock and
need a `RUN_LABELS` entry.

**Backend (`backend/`)**
- `core/` (no heavy imports): `config`, `provinces`, `metrics` (the one home of volume/emissions metrics and
  conversion factors), `geo`, `alerts` (error codes), `progress`, `run_lock`, `targets`, `network` (IPv4 by default;
  `ATLAS_IPV6=1` turns it off).
- `db/`: tables by layer (`tables_downloaded / _sources / _companies / _conformed / _summaries / _housekeeping.py`),
  `connection.py` (SQLite / SQL Server / Azure SQL from `.env`), `migrate.py`, `rows.py`, `catalog.py` (menu 7),
  `volume_store.py` + `volume_migration.py` (the Parquet lake). `from backend.db import x` re-exports every table.
- `pipeline/run_update.py` runs in order: `step1_sources/` (one module per source), `step2_companies/`,
  `step3_conformed/`, `step4_summaries/`, `step5_monthly/`, `step6_exports/`, then the map cache, link suggestions and
  `ANALYZE`. `common/` = the medallion contract; `update_log.py` = update history and freshness. The numbered list is
  `pipeline/__init__.py`'s docstring.
- `report/`: `run.py`, `evidence.py` + `sections/`, `prompt.py`, `llm.py`, `output.py`, `mail.py` (not `email.py`),
  `quota.py`, `business_context.py`.
- `documents/`: the FAISS vector DB (today: AER in-situ presentation text).
- `app/`: `server.py` (uvicorn `backend.app.server:app`; serves `frontend/build`), `routes/` (status, actions,
  exports, data_pages, map, wells, common), `pages/` (map_data, survey_grid, incident_log, acquisitions, well_3d),
  `jobs.py`, `launcher.py`.

**Frontend (`frontend/src`, React CRA; the address hash picks the page, `constants/pages.js`)**
- Pages: Home (`#/`, the map with the side navbar), Operator Data, Benchmarks (`#/benchmarks`, BC drilling and
  completions vs peers: `pages/BenchmarkPage.js`, `components/benchmark/`, backend `app/pages/bc_benchmark.py`),
  Shared (`#/shared`, the mock data sharing: `pages/SharedPage.js`, backend `app/pages/sharing.py`), Transfers
  (`#/acquisitions`, `pages/AcquisitionsPage.js`: facility operator changes; renamed from Acquisitions 2026-11-20),
  Incidents, Report, Exports, Sources.
  A new page = an entry in `constants/pages.js` + a file in `pages/` + a line in `App.js`.
- `components/` by feature, `hooks/`, `api/client.js` (every backend call; `API = ""` built, `:8000` in development),
  `constants/`, `utils/`, `demo/` (guided demo with anonymized names).
- Styling: inline style objects. Colours are CSS custom properties in `styles/tokens.css` (light `:root`, dark
  `[data-theme="dark"]`); `styles/theme.js` maps them (`C` = `var(--…)`, `tint()` = color-mix), plus `FONT` Barlow,
  `FONT_DISPLAY` Barlow Semi Condensed (bundled: `@fontsource/barlow`, `/barlow-semi-condensed` 5.3.0), `R`, `ui`, `styleIf(base, when, extra)` (a picked / switched-off look: e.g.
  `styleIf(ui.chip, on, ui.chipOn)`). Never write a literal colour in a component: add a token with both values. Hover/media rules in `styles/global.css`. No Tailwind or component kit. Icons lucide-react (`common/Icon.js`),
  toasts sonner, map MapLibre GL 4.7.1, 3D well view three.js on demand (`utils/lazyWithReload.js`; it reads colours with
  `cssColor`). The map's own colours (`constants/map.js`, MapView paint) are the same in both themes.
- **Look since 2026-12-04: the panel dashboard** (user, after app.barreltrace.ca: "lets apply the choices"; this
  overrides the older look notes below where they differ: few boxes, near-square corners, Barlow, slate frames, top-bar
  links). Dark first (`useTheme` default); Inter Variable (`@fontsource-variable/inter`; the ATLAS wordmark keeps Barlow
  Semi Condensed, `BRAND_FONT`); `R` = 10 panels / floating, 6 controls / chips; sections, frames and tiles are bordered
  panels on a darker ground. Navigation: `layout/SideBar.js` (pages in `GROUPS`: Explore, Peers, Analysis, Output,
  Reference; rests as icons and unfolds over the page on hover / focus; `--side-w` = the rail; a drawer on a phone) and
  `layout/CommandPalette.js` (Ctrl K: pages and operators). The top bar and SideBar are dark in both themes (`.nav-chrome`
  in tokens.css takes the dark tokens; the Map's own icon rail stays in the theme). Operators' chart views put the figures in a "Figures" panel
  beside the chart (`StatTiles` `FigureList`); Quarters / Outlook = chart panel + 320 px side panel.
- Older look (user, 2026-11-18: the Atlas Design Kit, "professional" light + dark): neutral surfaces, ink text, the main
  action and a picked chip/segment in ink (`ui.chipOn`), the current page an ink rule under its top-nav link; colour only
  where it means something (subject, quartiles, changes, warnings); gold only in the Atlas mark. Nearly square corners (`R`:
  2 controls/chips/panels, 4 floating; user 2026-11-25 "less rounded squares"), no pills, no left-border accent stripes.
  **Few boxes** (user, 2026-11-25): a section (`Card`, `ui.card`) is a title over a hairline top rule, no box; headline
  figures (`Figures`, `StatTiles`) are divided by hairlines, no tiles; pages' main stage (Operators, Benchmarks, Sources,
  Shared) is unfilled with a hairline against its rail. Only floating things (dialogs, popovers, tips) keep a surface.
  **Side lists** (Operators, Sources, Benchmarks, Shared; 2026-11-25): one frame, a 264 px rail, a 16 px gap, the stage 24 px
  after its hairline, the rail starting level with the stage's first line; items are borderless rows, the picked one a light
  `C.raised` fill; on a phone (860 px) `.rail-stage` swaps the left hairline for a top one. Theme: `hooks/useTheme.js` (localStorage
  `atlas.theme`, else the computer's setting; set before first paint in `index.js`), sun / moon `common/ThemeToggle.js` in
  the top bar and on sign-in. Logo: `common/Logo.js` (`byline="logo"` = "by" + Chirality's logo under ATLAS: the top bar since 2026-11-25, its
  old right-end Chirality logo removed; `Mark` = the "Horizon" mark since 2026-11-19: no tile, a land line with one peak and a
  gold sun to the east, 40 × 32 grid cropped to y 3–28; `size` = height), favicon `public/favicon.svg` (+ PNGs from it).
- Remembered choices: localStorage `atlas.*` keys, always in try/catch (`hooks/useRemembered.js`).
- Backend tests compare `constants/operatorFields.js` with `prompt.py` and `constants/sources.js` with the URLs reports
  cite: change both together.

## How a report works (keep it this way)
1. Menu 3 (`update_all_sources`) downloads and rebuilds the data step by step, with **no LLM**.
2. Menu 4 / 1 (`report/run.py`): one operator (`REPORT_OPERATORS = 1`), optionally one province. `evidence.py` gathers
   evidence **from the database only**, through the operator's confirmed company group; the LLM gets it in **one
   request** (`answer_from_evidence`). No agent loop, no chat.
3. The answer = JSON table + Markdown (SUMMARY, OPERATOR PROFILES, RELEVANCE TO OUR BUSINESS, DATA GAPS); `mail.py`
   builds the email; raw answer in `data/logs/`; no table = no email.
- Citations: `BA-<code>`, `FAC-<code>`, `<SECTION>-n` (FACILITY-COUNT, VOLUMES, EMISSIONS, WELLS, WELLINFRA, INCIDENTS,
  INACTIVE, GHGRP, GRANTS, TRANSFERS, BCER), `INSITU-<approval>-<year>-p<page>`.
- Budget (`llm.py`): `TOKEN_BUDGET = 30_000`, `max_tokens` = budget − prompt chars / 2.75, reasoning = that − 7,000;
  timeout 420 s. Length: `REPORT_WORDS`, `PROFILE_BULLETS` in `prompt.py`.

## Principles and constraints
- **Requests are scarce:** OpenRouter free models, 50/day per account, reset 00:00 UTC (6 PM MDT / 5 PM MST; the user
  is in Calgary). A report = 1 request (max 3 on empty answers); never retry on rate limits; never rotate accounts.
  Check quota for free with `report/quota.py`.
- **Python computes every number**; the LLM only reports and interprets. Business-context notes are never sources.
- **Lean prompt** (under ~20–25k tokens). **Don't over-engineer**; propose before large refactors.
- **Updates are manual** and run one step after another (never two writers).
- **Verify before building on top**: tests, a real report when quota allows, an evidence baseline for changes to where
  evidence comes from.
- **Ask before changes that could fundamentally break the app** (removing a pipeline, changing a source or how it
  loads, anything the user said to keep).
- Keep heavy imports lazy: no import may load the embedding model. The vector DB stays FAISS files.
- **No ternary operators** (user, 2026-11-18: "for the sake of human readability"): never `a ? b : c` or
  `a if c else b`; write if / else, a lookup, a small named helper, or `||` / `??` / `or` when exactly equivalent.
  Readable and maintainable first; comments say why. Enforced: eslint `no-ternary` (frontend `package.json`, fails
  the CI build) and `tests/test_style.py`. Rules in `atlas-agent-v1/README.md` "Code style".
- **Frontend text stays lean**: no explanatory notes or ⓘ boxes; explain in the conversation.
- **No data, no option** (user, 2026-11-16, app-wide): a tab, view, menu option, chip, chart or figure with no data for the
  selected operator (or well, facility, selection) is left out, not shown empty or greyed. Decide on the operator's whole
  history, never the chosen months (tabs must not jump with the range); lists cascade (operator → formations → fields → years).
- **One-word labels** for filters, chips, tabs and pages (Ranking, History, Wells, Years), and **nothing obvious
  to oil and gas operators** (no "higher is better", boe definition, water-cut formula): users are operators (user, 2026-11-16).
- **No obvious statements** (user, 2026-11-16): never restate what the page, tab or control already implies (no
  "X against its peers" title on Benchmarks; titles are the view's name). Labels concise with standard abbreviations (P50,
  Pctl, Q1, boe/d, YoY, MoM, Hz, ops, 12-mo); anything that needs explaining goes in an InfoTip (`common/InfoTip.js`).
- Real-world cross-checks cite fetched sources or Atlas queries, never memory.
- **Navigation never scrolls** (user, 2026-11-25): menus, popups, pickers, filter and column panels, tab and side lists
  must show everything at once, with no scroll bar inside: flow long lists into side-by-side columns, size the popup to
  its content (Columns / Filter: 400 / 640 / 880 px by the table's column count), cap a long value list at what fits
  with "type to narrow" (a filter's values: 10), and scroll an opened popup into view on a phone. Tables (rows) are the
  exception and scroll inside themselves.
- **Every chart titles both axes** (user, 2026-11-18): `TimeSeriesChart` / `ColumnChart` take `xTitle` (default "Month")
  and `yTitle` (measure and unit, e.g. "Prod. (avg boe/d)"; `AxisTitles` draws both axis lines); Benchmarks' charts
  take xTitle / yTitle too. Pies, sparklines and the range brush have no axes.
- **boe/d is always labelled "avg boe/d"** (user, 2026-11-18): every daily rate is an average (a month's volume ÷ its
  days, or a 12-month average). One constant, `BOE_D` in `utils/rate.js` (also `rateUnit` / `unitFor`); a month's
  total stays "boe/mo" (MoreDetails' `atRate` drops "avg"). Report evidence text is unchanged.

## Data and safety
- **Git ignores every new `*.csv` and `*.md` except `README.md`** (user, 2026-11-13): briefs, designs, research notes,
  DECISIONS.md and plans stay on disk only. Files already tracked (this file, `docs/history.md`, `reference/*.csv`, the
  `_example_*` files) stay tracked.
- Never commit: `.env`, `data/` (database, lake, caches, logs, `data/well_data/` client workbooks),
  `business_context/*` except README and `_example_*` (confidential; never copy target-list names into committed
  files). A client workbook also sits untracked in `atlas-agent-v1/`: never commit it.
- **Shared sender (user's decision, 2026-10-05):** the committed `.env.example` holds the team report account's
  `SENDER_EMAIL` / `GMAIL_APP_PASSWORD` and `ALERT_EMAIL`. Keep the repo private; revoke the app password if it leaks.
  The OpenRouter key stays only in `.env`, never echoed.
- `EMAIL_ALLOWED_DOMAINS=chiralityresearch.com` limits report recipients. Never send email or call the LLM in tests.
- **Licences:** Petrinex = Crown copyright, non-commercial with acknowledgement. AER = internal with attribution;
  outside Chirality needs AER's OK; AER sites need a descriptive User-Agent. BCER = internal, credited (user's
  decision 2026-10-19); outside Chirality needs the Province's permission. BC pipelines = OGL-BC. SK = Standard
  Unrestricted Use Data Licence v2.0. GHGRP, grants = OGL-Canada. OpenFreeMap base map free; EOX Sentinel-2 satellite
  CC BY-NC-SA. Never automate SEDAR+, Indeed or LinkedIn.
- **Hosting (user's plan, 2026-11-30):** the React build on **Vercel** (static only, its default `*.vercel.app` address,
  no domain change), sign-in with **Auth0 free**, and a **paid backend service** that holds everything (FastAPI, the
  updates, all of `data/`, `.env`, `business_context/`): most of the budget goes there. The backend needs a persistent
  disk (25-50 GB), ~8 GB RAM, always-on with scheduled updates, HTTPS, ideally a Canadian region (researched: DigitalOcean
  Toronto, AWS Lightsail Montreal, Fly.io Toronto fit; Render and Railway have no Canadian region). Not built: a
  configurable backend URL for the frontend (`api/client.js` uses the same origin), CORS for the vercel.app origin, Auth0
  tokens replacing the mock `X-Atlas-Account` (operator limits from user metadata), a scheduled update. To check: Vercel
  Hobby's terms (may be non-commercial only) and Auth0 free limits. AER / BCER permission still needed before outside users.
  Then (same day) **leaning to Azure, internal first**: a Linux **Azure VM** (8 GB, Canada Central) with a **managed disk**
  holding `data/` (SQLite stays: App Service / Container Apps only offer network file shares, bad for SQLite), the app as
  a systemd service (menu 2's uvicorn), access over **Tailscale** with Microsoft login (or a private network + VPN /
  Bastion), **Azure Backup** snapshots + a nightly SQLite online backup to **Blob Storage in Canada East**, a weekly
  menu 3 timer. Later for the JIP: Entra External ID (instead of Auth0), the built Azure SQL connector (managed identity)
  if several servers, Vercel or Azure Static Web Apps. Prices not checked (Azure pricing calculator).
- **Front page (2026-11-25):** `pages/LandingPage.js` shows first: the lockup and Sign in, a hero over `HorizonBackdrop`
  ("Western Canada's oil and gas data, on one map." + one sentence + Sign in); then laid out like a product page (the
  user's model: S&P's Rushmore Reviews page, which blocks automated fetching): two features with a screenshot each,
  alternating sides (Map, Operator data; `public/landing/{map,operators}-{light,dark}.jpg`, taken from the DB copy with
  no company named: map at province zoom with the pointer off it, controls hidden; Operators' Summary panel only),
  rows for Benchmarks / Transfers / Shared, a closing Sign in, and Chirality Research's footer (Atlas, Company, Legal
  columns; © year and the data credits). Footer pages: About, Contact, Privacy policy, Terms of service are
  PLACEHOLDERS (said on the page); Data sources lists the real credits and licences. Retake screenshots with care: a
  hover tooltip or the rail names companies.
  Then **centred and finished** (user: "incomplete and unpolished"): one centred 1,200 px column; the hero centred with
  Sign in + "See what's inside", the whole app's screenshot (`app-*`: Alberta by production, Layers open) rising out of
  the horizon; four features alternating (Map `map-*` = wells + land sale parcels, Operator data, Benchmarks' Overview,
  Transfers' timeline); "More in Atlas" (Shared, Incidents, Reports) in three columns; a centred closing band; the footer
  centred. Motion (global.css `.landing-*`): on load the horizon rises then headline, line, buttons, screenshot in turn;
  each feature fades up once in view (`useReveal`, IntersectionObserver); none with prefers-reduced-motion. Also fixed:
  the corner pass had turned floating radii 8 → 4 → 2 px in global.css; map tips, menus and phone sheets are 4 px again.
  Then the footer shows Chirality Research's logo GIF (36 px, `--company-logo` filter) and a **Discover more** section
  (before the closing band) links to chiralityresearch.org, /publications/ and /services/ (new tab); the footer's Company
  column links the same three plus Contact (the About placeholder is no longer linked). Sign in → `LoginPage` (an "‹ Atlas" link back) → Home (`#/`, the map);
  signing out returns to the front page (`Gate` in App.js, `signingIn`). Nothing loads from the backend before sign-in.
  Then the four features became one **carousel** (`components/landing/FeatureCarousel.js`, "What's inside"): tabs Map /
  Operators / Benchmarks / Transfers with a time-left bar, the text beside one 16:10 frame (screenshots cross-fade), ‹ › with
  n / 4, ← → keys, swipe; moves on every 7 s, pauses on hover / focus, never with reduced motion; the footer's Atlas links
  open it on a slide (`slide:N`). Phone: the slide stacks, the four tabs stay on one row.
  Then **the hero's and sign-in page's backdrop is a collage of Atlas's screenshots** (user, 2026-11-27):
  `components/common/AppBackdrop.js` (`layout` hero / login): a solid `--bg` with four framed front-page shots
  (benchmarks, operators, transfers, app; never the satellite `map-*` shot, which would need its CC BY-NC-SA credit)
  overlapping off the edges at 55% opacity, the middle cleared by a radial wash (hero: the foot fades into the page);
  its own z-index 0 layer under the text / card; a phone shows only two (`.backdrop-shot-extra`); fades in on load.
  HorizonBackdrop is no longer used (file and `--horizon-*` tokens kept).
  Then **the carousel's look** (user): each screenshot sits in an Atlas window (a 38 px bar: the mark, ATLAS and the
  four pages, the shown one underlined; a phone names only the shown one) over a 16:10 stage on `--bg` where every
  shot is whole and centred; the shown one fades in and lifts into place (global.css `.carousel-shot`). The Map slide
  (`map-*`) was retaken on the plain base map across every province (no satellite imagery, so no credit needed).
  Then **a looping cover flow** (user): every feature is an Atlas window; the shown one in front (58% of the column, 84%
  on a phone), the ones before and after behind it to the left and right (scale 0.8, half opacity; a click brings one
  forward), the rest behind the middle; next / previous wrap without end (`place()` in FeatureCarousel.js, global.css
  `.flow-card[data-pos]`). The words and n / 4 sit centred under it; ‹ › float beside the front window (on its edges on a
  phone) so they stay on screen with it; the click that ends a swipe is ignored (it would land on the window sliding
  away). The front page's wrapper clips sideways overflow (`overflowX: clip`, so the top bar stays sticky).
- **Mock sign-in (2026-11-16, demo only, not security):** `pages/LoginPage.js` comes after the front page (nothing loads until an
  account is picked; not kept across reloads); accounts in `business_context/demo_accounts.json` (git-ignored: it names a
  target operator; example `_example_demo_accounts.json`). Every call sends `X-Atlas-Account`; `routes/auth.py` refuses
  `/data/bc-benchmark` without one (401), keeps a member to its own operator (403) and its peers anonymous; `POST /jobs`
  update / update_report need the admin (403 for members). Members see the whole public target list everywhere except
  Benchmarks (`scopeStatus` in `App.js`, Benchmarks only) and get no update controls (`hooks/useAccount.js`).

## Current settings
- `LLM_MODEL=minimax/minimax-m3.1-flash:free` (since 2026-10-21, not yet verified with a real report; last verified
  report 2026-10-02). Code default `nvidia/nemotron-3.5-lightning:free`.
- Database: SQLite `data/metafor.db` (WAL), per-well and per-facility volumes as Parquet in `data/lake/` (moved
  2026-11-05). SQL Server / Azure SQL connector built, never connected.

## Data pipeline rules
- **Medallion:** a source = a `PipelineSource` subclass (`fetch`, `to_silver`, `checks`) in `pipeline/step1_sources/`
  + its tables in `backend/db/` + a line in `SOURCES` (BCER first). A failed quality check keeps the previous silver;
  tables + links + `loads` are replaced in one transaction. Bump `rules_version` when cleaning changes. Tables several
  sources share by province (`well_infrastructure`, `facility_operator_history`, `business_associates`, `volumes`)
  can't change columns automatically: drop by hand and bump every writer's `rules_version`.
- **Volume store:** `well_production` and `facility_volumes` only through `db/volume_store.py`.
- **IDs:** BA codes AB 4 characters, SK 5 digits, BC `BC` + 5 digits; map wells BC = WA number, AB/SK
  `AB-<licence>` / `SK-<licence>`.
- **Company groups:** parents only from `confirmed` rows in `reference/company_review.csv` (never edit it without the
  user), plus SK amalgamations and same-name links. `operator_numbers` are never rebuilt or reused.
- boe = (oil + condensate) m³ × 6.2898 + gas 10³m³ × 35.3147 ÷ 6 everywhere.
- Keep SQL portable (SQLAlchemy Core, delete-then-insert in one transaction).
- Map cache: `data/cache/map.pkl` + `.npy`, built by the update; a DB copy keeps its own; `CACHE_VERSION` in the key.

## Testing and checking
- `python -m pytest tests` from `atlas-agent-v1/` (one file per area; fixtures `conftest.py`, made-up data
  `helpers.py`). Tests fingerprint `data/` and `business_context/`: never run them during an update, and patch every
  step that would touch the real DB.
- Checks use the **DB copy** (`DATABASE_URL=sqlite:///<copy>/metafor.db`) on ports **3001 / 8001**, never the real
  database or the user's 3000 / 8000. Two tests fail on the copy by design: the export-database test and
  `test_data_status_staleness`.
- Frontend: `CI=true npx react-scripts build` with no warnings; check in Edge with Playwright at 1400 px and
  390–420 px (no overflow, no console errors). Never click a site's terms "Acknowledge" for the user.
- Commit or push only when the user asks.

## Open items (waiting on the user)
- Wells in several formations (proposed buckets; AER ST37 / Petrinex commingling fields would be a source change).
- AER well licence list times out at AER (HTTP 504 after ~121 s); switching to ST37 proposed, not decided.
- Update log: per-step timings, the false "in-situ updated" line, the "missing months" wording (offered, not done).
- LSD smart search and pinned-well comparison (designed, not built). BC latest-month zero gap in Operator Data.
- Advantage BC00727 needs a confirmed review row; BC incidents/dormant wells not in report evidence.
- Not done: ERA projects, Alberta offsets, company documents (RAG), announcements, job postings, automatic Alberta
  mergers (F5), map time slider (F6). Deferred Parquet minors: see `docs/history.md`.
- The real database still holds unused `bc_title*` tables and `bc_tenure` company links (drop with Atlas stopped).

## Recent changes
- 2026-11-06: code bloat trimmed; **Tailwind and shadcn removed** (bell, Sources update sections and `common/Badge.js`
  in inline styles); CLAUDE.md shortened, history moved to `docs/history.md`.
- 2026-11-09: **BC land layer "Land (PNG titles)" removed** with its `bc_tenure` source, `bc_title*` tables,
  `pages/land_data.py`, `/map/land`, title details, selection block, land-grid helpers in `core/geo.py`, the
  `bc_land_holdings` export and `tests/test_land.py`.
- 2026-11-09: Home rail reordered (Layers, Filters, Selection, Details, Report). **Operator Data searches the
  operator's wells and facilities** (`/map/search` with the target): one opens in the same views (`utils/itemRows.js`
  turns `/map/detail`'s months into the page's rows; `ITEM_VIEWS` in `views.js`), and Show on map sends
  `mapRequest.pick` so Home picks it, flies there after framing the operator and opens Details.
- 2026-11-13: **Home Compare panel** (`components/home/ComparePanel.js`), always on the rail (an operator picker
  until two are picked): `/map/compare` (`map_data.compare`) sums each operator's wells **as the map shows them**
  (province, formation, field, status ticks, wells layer), so Compare, Selection and the table agree; it ends at the
  last month either reported. The second operator's wells are **diamonds** (`wells-alt` layer, `markStyle` /
  `OPERATOR_SHAPES` in `constants/map.js` for every key). The report panel follows the map's operators and province.
  Compare's **More details** = `MoreDetails kind="compare"` (`compareView`; `/map/compare` with `details: true` adds
  each operator's wells by status, formations and largest wells).
- 2026-11-13: **BC drilling and completions benchmark.** BCER source `rules_version` 13: `bc_frac_stages`,
  `bc_well_metrics` (pads = wells within 60 m, campaigns split at 120-day gaps; first 6/12 producing months from
  zone_prd 2007 on, read for this only); `/data/bc-benchmark` and the **Benchmarks** page (peer group = formation ×
  field × spud years; operators' medians and middle half, percentile, rank, learning curve, own wells; peers anonymous
  unless Named). Not yet in the real database: the next menu 3 update builds it (~23 s more for BCER).
- 2026-11-16: **Benchmarks reworked**: peer-group line under the bar, an Overview scorecard (every metric: medians,
  percentile among peer wells with ties counted half, ahead / in line / behind at P60 / P40, rank), searchable Formation and
  Field (`components/benchmark/SearchSelect.js`), options cascade from the operator. **No data, no option** applied across
  the app (Operator Data views `has`, chips, provinces; Home pickers, layers, panels, More details; Incidents; Acquisitions).
  Empty tables made from an older definition are rebuilt at start (`db/migrate.py::_recreate_stale_empty_tables`).
  Then **one ranking language: quartiles of the peer wells** (Q1 best, `components/benchmark/quartiles.js`): every operator's
  percentile and quartile per metric, quartile zones on every chart, wells coloured by quartile, yearly peer band, and a
  **Ranking** view (operators with 5+ wells on half the ranked metrics; score = average percentile; quartile = place in the table).
  Then **modelled on Rushmore Reviews** (SPR / DPR brochures): Overview = Rushmore's metrics table (own P50, quartile, rank;
  peer P10-P90 in performance order with P10 = best, min, mean, max, wells); quartiles worded top / 2nd / 3rd / bottom;
  charts Box (P10-P90 by operator), Histogram, Cross-plot (any two metrics), History, Wells, Count; Days/1000 m and Frac
  days added. Cost, NPT, proppant, fluid and time-depth aren't public: the JIP's fields.
  Then **one screen, no scroll** on desktop (App's `fixed` layout; compact rail of name · value · quartile mark; one row of
  figures; the chart fills the stage) and **single-well benchmark**: the Well menu (the operator's wells in the group) puts
  every figure, table and chart on that well against the OTHER operators' wells (`well=` → `_single_well`).
- 2026-11-16: **Concise UI text** across every page but Benchmarks: one-word tabs and labels, the shared abbreviations
  (boe/d, boe/mo, MoM, YoY, Avg, WC, SOR, Prod., Inj., Fac., Op., 12-mo, 5-yr, Lic.), rate units `x/d` / `x/mo`
  (`units.js unitFor`, `utils/rate.js rateUnit`; MoreDetails' per-day test is now `/\/d$/`), top nav "Operators",
  Sources prose in `constants/sources.js` cut (URLs, `fresh`, keys unchanged), demo steps shortened. Caveats moved to
  InfoTips (active wells, the daily rate, how to select). Checked: eslint on every changed file.

- 2026-11-16: **Map ruler** (`components/map/ruler.js`, a MapLibre control above the zoom buttons): click points,
  each shows the great-circle distance so far; double-click ends, Esc or the button clears. MapView skips picks and hover
  while it's on; drawing a selection turns it off.
- 2026-11-16: **Benchmark charts reworked**: every chart has both axes drawn and titled and is exactly its box's height
  (svg `display: block`); a picked well is labelled "Well <value>" on every chart and the operator's own marks turn light
  grey (blue = the subject only). Info tips (`Help` in `BenchmarkPage.js`): each metric's formula (`METRIC_HELP`), how it
  is scored (`scoreHelp`: percentile, quartile, rank), how to read the open chart (`CHART_HELP`); Overview and Ranking
  give the full scoring. Phone: the filter bar is a two-column grid (`.bench-filters`), chart chips scroll sideways.
  Then a **Guide** button (after Peers) opens `components/benchmark/BenchmarkGuide.js`: tabs Peers, Metrics (every
  formula), Scores (percentile, quartile, rank, P-values, Ranking, with worked examples), Views, Well, Data (BCER, pads,
  12-mo, gaps). All help text lives in `components/benchmark/help.js`: keep it in step with `bc_benchmark.py` / `bcer.py`.
- 2026-11-16: **Guided demo from a member's view** (`demo/steps.js`, 28 steps): it runs as the account marked `"demo": true`
  in `business_context/demo_accounts.json` (the admin switches to it; a member runs as itself; Finish switches back).
  That operator keeps its real name and codes (`anonymize.learn({ keep })`), every other company is made up; "{op}" in a
  step's text = its name (never write a target name into steps.js). It follows the operator's BC benchmark well with
  the most metrics (`App.js demoWellOf`) and shows the ruler (`MapView measure`), Compare (own + a BC peer), the new
  table columns, one 3D step on the anonymized AB client well, Benchmarks (Overview, Ranking, Box, History, one well,
  Guide via BenchmarkPage `tour`) and Operators on its own operator. Checked: no other target name on any step.
- 2026-11-18: **Database health check** (`backend/db/health.py`): the update's last step and menu 14 (read only).
  Integrity (quick_check), unused space, WAL size, free disk, missing / empty / leftover tables, tables that shrank since
  the last check (20 %+ and 1,000+ rows = warn, emptied = fail), every Parquet file readable, overdue / failed sources.
  The update stores results and every table's rows in `quality_checks` (source `db_health`); a fail = update failure
  `db_health` (E302). First scan of the real DB (snapshot 2026-11-18): healthy; only warning = the 6 `bc_title*` tables.
- 2026-11-18: **Benchmarks → Map** (after Guide): Home's map with the bar's operator, BC, formation and field (no
  spud-year filter on Home) and the picked well opened. Member: own operator only; admin: a menu adds the peer group
  (every operator). Home's `mapRequest` takes `formation` (resolved by name from the map's list, then the field; the
  fly waits for both).
- 2026-11-18: **New look, light and dark** (the Atlas Design Kit: https://claude.ai/artifact/UscnooNhJm86zBCKJ79Egd).
  Every colour moved to `styles/tokens.css` (old `C` keys header/nav/panel/border/gold/cyan… renamed or mapped; literal
  colours in components replaced); sun / moon toggle; the Landing logo in the top bar, sign-in and loading screen and as
  the favicon; display face IBM Plex Sans Condensed (Roboto Condensed removed). The 3D scene re-colours on a switch;
  Home's light / dark base map follows the theme. Dark series colours re-validated (dataviz checks, both surfaces).
  Checked: build, eslint, every page in both themes at 1400 and 390 px (no overflow, no console errors).
- 2026-11-18: **No ternaries anywhere** (user: readability). ~1,320 in the frontend and ~480 in Python rewritten as
  if / else, lookups and small named helpers, behaviour unchanged, with "why" comments added. Shared helpers:
  `styleIf` (`styles/theme.js`), `pass_or` / `share` (`pipeline/common/quality.py`), `last_fetched`
  (`pipeline/common/bronze.py`); no `rules_version` changed (same data). Enforced by eslint `no-ternary` and
  `tests/test_style.py`; rules in `atlas-agent-v1/README.md` "Code style". Checked: 337 tests pass (only the known
  data-age `test_data_status_staleness` fails), build and eslint clean, every page, the 28-step demo and a click-through
  of every Benchmarks / Operators view in both themes with no console errors.
- 2026-11-19: **Sign-in backdrop** (`components/common/HorizonBackdrop.js`): a horizon across BC, AB and SK, west to
  east (BC ranges, AB foothills easing to the plains with a rig, SK prairie with pumpjacks and a grain elevator),
  faint ground lines for depth; an SVG (1600 × 900, xMidYMax slice) filled with `--horizon-*`
  tokens (light and dark), ridges from a fixed seed; no province labels (user). Replaced a structure-map and then an abstract well-map version.
- 2026-11-19: **Benchmarks cleanup.** Rail (`components/benchmark/BenchmarkRail.js`): groups under a ruled header, each
  metric's value and a 44 px percentile track (quartile zones bottom → top, a dot at the percentile; design metrics a plain
  track; hover = value, unit, Pctl, quartile); Ranking's track = its average-percentile score. Axes
  (`components/benchmark/scale.js`): ticks sized to the axis (labels never collide), tick marks on both axes, minor ticks;
  Wells numbered along its length, History marks every year and fits its y axis to the data (no zero baseline).
  `BenchmarkPage.js` 777 → 633 lines: Chips, MapButton, LegendKey, Help moved to `components/benchmark/BenchmarkControls.js`.
- 2026-11-19: **Well view Stages tab** (`components/map/WellStagesView.js`, after 3D; left out for a well without frac
  stages): figures (stages, treated length, proppant, intensity, fluid, avg pressure / rate, frac days, stages/day);
  Lateral = one bar per stage along MD, as wide as its interval (top to the next top, the last to TD), coloured by
  formation, for Proppant / Intensity / Fluid / Pressure (+ max tick) / Rate / ISIP (only those with data), avg dashed;
  Pace = stages per pumping day; the stage table (DataTable, CSV). Picking a stage is shared with the 3D tab
  (`pickedStage`); Show in 3D opens it there with every filter cleared. Axes use `components/benchmark/scale.js`.
- 2026-11-19: **3D stages easier to click** (`Well3DView.js`): each frame the render loop keeps every stage sphere at
  least `MIN_STAGE_PX` (7 px radius) on screen, times its state size (current ×2.4) and ×1.4 under the pointer
  (`sizeStages`); hover and click pick the visible stage whose centre is nearest the pointer on screen within `PICK_PX`
  (16 px, `stageNear`) instead of a raycast on the 15 m sphere; the cursor turns to a hand over a stage.
- 2026-11-19: **3D stage window and stage camera** (`components/map/WellStageStrip.js`, over the scene's bottom left; not
  while Drilling): every stage heel → toe as cells in the spheres' proppant colours (filtered-out ones faint), click =
  pick + fly to it, ‹ › step along the hole, focus = every stage, foldable; the picked stage's numbers underneath. Stage
  camera in `Well3DView.js`: side-on to the line heel-most → toe-most stage (from the south-east side), `focusStages`
  (the toolbar's Stages button: all of them fitted) and `focusStage(zone)` (`STAGE_VIEW_M` = 420 m away); flights
  `FLY_MS` = 700 ms eased, stopped by a drag.

- 2026-11-19: **New logo, "Horizon"** (picked from two rounds of open, tile-free marks): the land as one line with a
  peak and a gold sun rising east, as on the sign-in screen. `Logo.js` rewritten (the tile's `cut` prop removed from
  TopNav and LoginPage); the lockup puts the mark beside ATLAS with the byline under the word; favicon and its PNGs
  redrawn. Concept pages: https://claude.ai/artifact/She6XsmLiY9dxr7XUeutYf, https://claude.ai/artifact/H3ybVK3VbFzp8nY2t67L5z

- 2026-11-19: **Mock data sharing, the Shared page** (`pages/SharedPage.js`; `app/pages/sharing.py`,
  `routes/sharing.py`, `tests/test_sharing.py`). Views: Showcase (operator profiles with approved public files: files,
  wells, provinces, formations; files grouped by well or formation, each with its licence, LSD, field, province,
  formation; Download, Map, 3D when Atlas has the well's workbook), Uploads (the organization's files, any status or
  access; upload form: one of its wells by search, file, Type, Public / Private, title, description, formation), Review
  (admin: approve / reject with a note; flags a well not under the uploader in Atlas). Stored beside the database
  (`data/shared/index.json` + `files/<id>/`, git-ignored; a DB copy keeps its own). First read seeds TAQA North's Caroline
  workbook (approved, public, read in place from `data/well_data`) and the demo account's `MOCK_completion_summary.csv`
  (synthetic, pending) on its best-producing well. Downloads need the account header (fetched, then saved). Added
  `python-multipart` to requirements. Top-bar links tighten under 1500 px (nine pages). Not done: a Files tab in More
  details, private files feeding the benchmarks, real sign-in and storage.

- 2026-11-19: **Top bar grouped** (`constants/pages.js` `group`, TopNav draws a thin divider between groups): Home,
  Operators | Benchmarks, Acquisitions, Incidents | Shared | Report, Exports | Sources (since 2026-11-23: Home, Operators |
  Benchmarks, Shared | Transfers, Incidents | Report, Exports | Sources). Under 1440 px the Chirality logo
  at the bar's end is hidden so the links fit.
- 2026-11-19: **Shared showcase: search, filters, redesign; mock operators.** Seeds are versioned (`SEED_VERSION` 2,
  `<folder>/seeded.json`; an existing folder gets new seeds once): v2 = MOCK public shares (`mock: true`, "(mock)"
  titles, `MOCK_*.csv`, synthetic contents) on the real wells of the 4 AB (wells with a formation) and 3 BC operators
  with the most wells (not TAQA North or the demo operator), names in capitals so one company is one profile. The
  showcase: summary tiles (operators, files, wells, formations of what is shown), search (operator, title, well, LSD,
  field, formation), Province / Type / Formation selects (only values present) and Clear; operator cards with
  initials; the profile's type chips (a click filters), files grouped by well or formation with a type icon and a
  Mock tag. Profiles are now built in the page from the filtered files (`/sharing/operators` kept, unused there).

- 2026-11-19: **Shared page UI / UX pass** (`SharedPage.js` rewritten): views as tabs on the title's rule (Review's
  count a badge); a one-line summary replaces the tiles; 36 px search and filter selects; operator cards stay in view
  (sticky rail) with full names, a menu on phones; profile header wraps on phones; empty states; Uploads: well search
  results open over the form, drag-and-drop file box, a hint naming what's missing, coloured status pills, Chirality's
  note under its file, an inline Remove? Yes / Cancel; Review: flags as warnings, Reject / Approve. Fixed React's
  border shorthand trap (a lone `borderColor` / `borderBottomColor` override is dropped without restoring the
  shorthand's colour: a tab or card once picked kept a dark border): overrides now set the whole border.

- 2026-11-20: **Shared files in the map's well Details** (`components/map/WellFiles.js`, under Production; left out
  when the account may see none): each file with its type icon, Mock / Pending / Private tags, what its kind of data is
  for (`TYPE_PURPOSE` in `constants/sharing.js`, with `TYPE_ICON`, also used by the Shared page), the uploader's
  description, Download and **Table**: a window with DataTable (search, filters, CSV), a workbook's sheets as chips, the
  first 1,000 rows. Backend `sharing.for_well` / `preview` (CSV skipping `#` lines, xlsx read only), routes
  `GET /sharing/well/{id}`, `GET /sharing/{id}/preview?sheet=`. The Files tab in More details is still not done.

- 2026-11-20: **About panel** (`components/home/AboutPanel.js`): the Home rail's last button (BookOpen, under Demo;
  SideNav items take `bottom: true` to sit after the footer; the last phone tab): the Atlas lockup, "a research and
  benchmarking tool for oil and gas operators, and a platform for sharing their data", anonymous benchmarking in one
  line, links to Benchmarks / Shared / Operators / Report with one line each, and the data credits with a Sources link.
  Phone tabs may shrink below their label (`global.css`), labels 10 px under 430 px, so nine tabs fit.

- 2026-11-20: **Compare picked wells** (design https://claude.ai/artifact/UfaLwFhBQ4Ud22BNZWhi5t). While the Compare
  panel is open its pick tool is on: Click (a well clicked is picked / dropped instead of opening Details) or Area (a
  shape drawn adds the two operators' wells inside it, map filters applied, `/map/compare/area`, max `PICKS_MAX` 2000).
  A well joins its own operator's side; a side turns Picked with its first pick (scope "auto"; All / Picked per side;
  picked wells ignore the map filters). Map rings the picks while Compare is open. Views: **Aligned** (default with
  picks; `components/home/AlignedChart.js`): by producing month, month N = a well's Nth month with production (downtime
  skipped), start known only for wells first producing after the data's first month (2022-01; BC also BCER's
  `first_prod_month`), P10 / P50 / P90 per month, each well's own line under 3 wells, dashed median under 3 wells, y axis
  fitted to the medians; figures: wells, aligned, 3-mo (avg boe/d), 12-mo cum, latest (last month either side reported),
  BC reach and stages (BCER 0 = none), B's Δ from A; a side of one well gets its percentile among the other side
  (`_single_place`, 12-mo else 3-mo, ties half). **Calendar**: Total or Per well (per producing well). More details: a
  Wells page per picked side. Backend `map_data.compare(..., picks, scopes)` + `compare_wells`; tests in
  `tests/test_map.py`. Water everywhere in Compare = produced water (Petrinex PROD WATER, BCER Water_prod_vol), shown
  as the month's m³ ÷ its calendar days (m³/d) or the month's m³ (m³/mo); injection isn't in Compare.
  Then **Compare's More details made compact**: a smaller window (`s.dialogCompact`, 1000 × 640) and three pages,
  Overview, Charts, Wells (one column per operator: statuses in a line, top 4 formations, then its picked wells or top
  wells, paged); on a phone each operator is its own tab (sections marked `split` in `buildPages`).
  Then **the Compare panel kept short**: sides, pick tools, the per-well figures in brief (`figureRows(groups, true)`),
  the single-well place and an "Aligned & calendar" button; the charts moved to the window: pages Overview, **Aligned**
  (`AlignedPage`: AlignedChart at the page's height beside the full figures; stacked when narrow), **Calendar** (the
  charts page, `view.chartsLabel`; `view.pages` go before it), Wells. Shared pieces in `components/home/compareFigures.js`.
  **InfoTip draws its tip in a portal** (fixed, at the icon, 8 px inside the window, above the icon when no room below;
  closes on scroll), so panels that clip overflow no longer cut tips off.
  Then **the picked list opens the window**: a side shows its first 4 picks as chips, then "+n" (or "List"); that
  button or a chip's name opens the Compare window on Wells (`startPage` "Wells:<operator>", that operator's tab on a
  phone); "Aligned & calendar" opens it on Aligned. MoreDetails takes `startPage`.

- 2026-11-23: **Rate and Top well filters** (stakeholder feedback: production ranges, top producers). Home's Filters
  (`components/map/RateFilter.js`, shown with the wells layer): Rate = the 12-mo average (avg boe/d, `boe_day`) as "lo-hi"
  on a two-handle slider (stops 0, 50, 100, 250, 500, 750, 1k, 1.5k, 2k, 3k, 5k+; the ends are open; applied when a
  handle is let go; thumbs styled in `global.css .rate-slider`); it shows the map's Daily / Monthly unit (`perMonth`: boe/mo
  stops 0, 1.5k, 3k, 7.5k, 15k, 22.5k, 30k, 45k, 60k, 90k, 150k+) (an avg boe/d | boe/mo switch in the filter sets it, since 2026-11-23) but always sends avg boe/d (÷ `DAYS_PER_MONTH`)
  with either end open (at least lo, below hi); Top 10 / 25 / 100 =
  the N best wells by that rate among the operator's (Compare: both operators') wells in the province kept by formation,
  field and rate, ignoring the status ticks and the view (`TOP_MAX` 1000; never-produced wells don't count). Both ride
  beside `field` everywhere (`map_data._rate_mask` / `_top_count` / `_wells_mask(..., rate, top, codes, province)`; every
  map route takes `rate` and `top`): counts, points, table and CSV, stepper, selection, Compare and its Area pick. Home's
  state is `rateRange` (`rate` there is the daily / monthly switch). Tests in `tests/test_map.py`.
  Research for the rest of the feedback (fetched 2026-11-23): fracfocus.ca's terms forbid copying, but the regulators
  publish the same data: AER `SummaryChemical-WaterUse.csv` (per-well water m³ and proppant tonnes, monthly, 222 MB) and
  BCER's FracFocus export `reports.bc-er.ca/ogc/f?p=200:2::CSV` (water m³, proppant as % by mass, WA number) plus
  `iris.bcogc.ca/download/hydraulic_fracture_csv.zip` (not opened yet). BCER's drill_csv.zip also holds unread
  casings (liners), abandonment plugs, tests, pay zones, cores and analyses. Land sales: AB results CSV / notice XML
  every ~2 weeks, BC .rpt + shapefile every ~2 months, SK PDFs only; none under an open licence (ask before automating).

- 2026-11-23: **BC drilling and completion facts on the map, and a Liability page** (feedback items we could do with
  data already in Atlas). `bc_benchmark.derive(m)` now works out every bc_well_metrics metric for Benchmarks *and* the map
  (`map_data._bc_facts`, read once per map cache; a reach longer than MD is dropped as a bad coordinate): a BC well's
  `/map/detail` carries `drilling` (spud, RR, drill days, days/well, MD, reach, m/day, days/1000 m, rig, contractor, target
  formation and top, stages, treated, spacing, frac dates and days, stages/day, RR to frac, first prod., 12-mo boe and per
  100 m, water/boe, pad wells); Details shows a short block, More details a **Drilling** page (`utils/wellFacts.js`); the
  map table gains MD, Reach, Drill days, m/day, Stages, Treated ("@<fact>" columns; hidden on pages without BC rows).
  Selection More details gains **Liability** (`_liability`): its inactive (AB, with non-compliant) and dormant (BC) wells,
  median years inactive, 10+ yrs, the holders, the 50 longest inactive. Tests in `tests/test_map.py`.

- 2026-11-23: **Top bar icons** (`constants/pages.js` `icon`, 14 px, `.topnav-icon`): links tighten under 1700 / 1560
  px and the icons go under 1360 px so all nine pages fit (measured: no clipping 1366–1920).
- 2026-11-23: **Frac water and proppant, two new sources** (`frac_fluids.py`: `AERFracSource` key `aer_frac`,
  `BCERFracSource` key `bcer_frac`, last in `SOURCES`, in `update_log.SOURCES` and the "pipeline" group; catalogue
  entries; Sources page entries). fracfocus.ca's own terms forbid copying, so the regulators' files are used (same
  internal, credited footing as their other data). AB: one row per ingredient; water = the carrier's water rows, proppant
  = Proppant components in metric tonnes, each component counted once; proppant over 2,000 t a stage or 100,000 t dropped
  as a unit slip (`rules_version` 2); ~27% of AB disclosures have no water (N2 / CO2 / oil carriers). BC: proppant t =
  water m3 × proppant % ÷ (total % − proppant %) (water filed under varied purposes; some filings add to 200%), only when
  proppant is 0.1–60% of the total (92% of disclosures). DB copy load: AB 36,835 disclosures (median 3,907 m3, 650 t),
  BC 6,820 (median 14,588 m3, ~2,684 t). Map: `map_data._frac_fluids` (water and proppant summed per well, stages the
  largest disclosed: a second filing repeats them) on `/map/detail` (`frac_fluids`) and as table columns Frac water,
  Proppant; Details and More details show them (`utils/wellFacts.js fluidRows`, BC's proppant with "~"). The real
  database gets them on the next update (menu 3, or 10: unchecked sources). Tests `tests/test_frac_fluids.py`, test_map.

- 2026-11-23: **BC casing programs and liners** (feedback: liner type). BCER `rules_version` 14 reads casings.csv
  (already in drill_csv.zip) into `bc_casings`: one row per string (BCER lists a string once per cement entry; collapsed,
  entries kept as "C 50 t; UNC", UNC shown as uncemented: not in BCER's code list), type COND / SURF / INTR / PROD /
  LINE / TUBE, size, grade, shoe, liner top, joints, weight, date; `MIN_CASINGS` 50,000 (66,417 in the 2026-11 file).
  Since 2023 only 6 liner strings vs ~5,400 production rows: most BC horizontals run production casing to TD, so the
  production string is the answer for most wells. Map: `map_data._bc_casings` on `/map/detail` (`casings`), table
  columns Prod. csg (mm) (deepest PROD / LINE) and Liner (mm); Details' "Casing" line (the liner, else the deepest
  production string) and More details' Drilling page "Casing" section (`utils/wellFacts.js casingRows`). The real
  database gets it on the next BCER update (rebuilt from bronze, no download). Test `test_bc.py` (+ helpers' casings).

- 2026-11-23: **Transfers: each move's assets** (well licences, surface locations, pipeline from / to). The moves
  table's first column is a Wells button (`tableOnly`: DataTable leaves it out of the CSV; its value is the move's key)
  opening `components/data/MoveAssets.js`: `/data/acquisitions/assets?month&from_ba&to_ba` (`acquisitions.move_assets`)
  = the move's facilities; the wells reporting to them (AB / SK: `well_infrastructure.linked_facility_id`; BC, no link:
  wells at a facility's surface location, same normalized form) with licence, surface location, name, status, today's
  licensee; the AB pipelines whose from or to is one of those wells' surface locations (licence-line, from, to,
  substance, status, length, OD, licensee); each marked Now = Buyer / Seller / Other by company group (`_side`);
  `ASSET_LIMIT` 20,000 a list, IN queries in chunks of 900. Figures line: facilities, wells and pipelines with how many
  are the buyer's now. Test check on the copy (AB moves since 2023): 92.8% of linked wells and 84.1% of operating
  pipelines at their sites licensed to the buyer. Today's licensee only (no licence-transfer dates). Test in test_gold.
  The window's Download = `/data/acquisitions/assets.zip` (`move_assets_zip`: wells.csv, pipelines.csv, facilities.csv,
  every row, readable headers); `_move_frames` gathers the frames for both. `api/client.js download(path, nameFn)` takes a
  function for the file name, not a string.
  Then **an Assets filter** (All / Wells / Pipelines chips above Moves; options only with data): `/data/acquisitions/wells`
  (`acquisitions.well_transfers`) = one row per well and move: licence, surface location, the AB pipelines at that site
  (since 2026-12-02 only their count, see below), today's licensee and Now;
  plus each move's well and pipeline counts (Moves gains Wells / Pipelines columns; a filter keeps moves with them). Worked
  out once per facility_transfers load (`_well_transfers`, ~9 s, warmed at start); every operator = the newest
  `WELL_ROWS` 20,000 rows on the page, `/data/acquisitions/wells.csv` = every row. Test in test_gold.
  Then **UWI and production per well** (2026-11-25): one row per well event (UWI: AB/SK = Petrinex well id minus
  "ABWI"/"SKWI"; BC = BCER's production UWI per WA number and event, so only BC wells that produced since 2022 have one),
  written by `format_uwi` (DLS "100/01-01-001-15W4/00", BC NTS "200/C-079-J/094-A-11/00"), the **bottom-hole location**
  it encodes (`uwi_location`), and `production_windows`: 12-mo avg boe/d before and after the move month (the move month
  in neither; months a well didn't report = 0; < 3 months inside the data = none) and the latest month, read from
  well_production by UWI with bincount (`_well_transfers` ~20 s, warmed at start; a move's window reuses it). Columns UWI,
  BH location, Before / After / Latest in the wells table, the move window and every CSV. Wells per move = licences.
  Research (2026-11-25, not built): SK "List of Licensed Pipelines" xlsx (AR010: From / To LLD + end types, monthly),
  SK Daily Well Bulletin archive since 2003 (licensee amendments → transfer dates), BCER Pipeline Project/Segment Details
  CSV (from / to NTS or DLS), BCER BIL-291 facility-well linkages (real BC well-to-facility link); no public well licence
  transfer list in BC; AER sells its Licensee Change List.
  Then **transfers by asset type** (2026-11-25, user: the per-move popup was unintuitive): one card with tabs **Moves |
  Wells | Facilities | Pipelines** (Wells / Pipelines only with data); each table across every move with a CSV of every
  row (`/data/acquisitions/wells.csv`, `/data/acquisitions/by-asset/{facilities|pipelines}[.csv]`,
  `acquisitions.asset_transfers` / `_asset_tables`, ~10 s after the wells view, warmed at start). Facilities: name, type,
  location, wells linked in the move, operator now and side; Pipelines: one row per AB line at a moved well's site (from,
  to, site matched, substance, status, length, OD, licensee now, side). The Assets filter chips are gone; the moves' row
  button is now "Assets" (the per-move window stays).
  Then **one screen** (2026-11-25, user): Transfers and Incidents join App's `fixed` pages (no page scroll on a wide
  window; a phone scrolls). Compact header (`PageHeader compact`, `Figures compact`), then Transfers' sub navigation
  (`components/layout/SubNav.js`: Timeline | Moves | Wells | Facilities | Pipelines | Buyers, each only with data; the open
  asset table's CSV at its right end) and the section filling the rest; tables through `components/data/FillTable.js`
  (measures its box, the rows scroll inside). Incidents: header, figures, the releases table filling the page (one
  section, so no sub navigation).
- 2026-11-25: **Tables' Filter and Columns reworked** (user: "very unintuitive"). Both open as a floating popup under the
  toolbar (`DataTable s.pop`, solid surface, closes on Esc / a click outside), so the rows stay put (on one-screen pages
  the table used to vanish). `components/data/ColumnList.js`: the columns in the table's order under their group headings
  (the header band), searchable; Columns = checkboxes (a heading's checkbox shows / hides its group, indeterminate when
  partly); Filter = two steps: pick a column (button columns, `tableOnly`, left out), then its condition with a
  "‹ Columns" link back; editing a chip opens on its condition. The old A–Z PickList with group tags and the Groups chip
  row are gone (PickList stays for a filter's values).
  Then **no scrolling inside**: ColumnList flows into side-by-side columns (min 150 px; groups never split), the popup is
  400 / 640 / 880 px wide by column count (`popWidth`), a filter's value list shows `VALUES_SHOWN` 10 (type to narrow),
  an opened popup scrolls into view (phones). Measured: Incidents' 35 columns 880 × 410, Moves 640 × 381, no scroll.
  Then **examples in every filter** (user), from the column's own values (`columnKinds`): numbers "e.g." the median
  (between: 25th / 75th percentile, two significant figures), text the most common value's first word (the values
  search and "contains"), dates and months a line "e.g. <first> to Today · data <first> – <last>".
  Then **date filters' Today** (the To end = today, local clock; no upper limit on the date input) and month filters'
  **This month** (the latest month in the data up to now).
- 2026-11-25: **Selection More details: chart pages** (user). `/map/selection/details` adds `_mix`: wells by fluid
  (`FLUID_NAMES`, an unknown code as filed), by direction (`_well_extra`), by formation (`well_formations`, a well in each of
  its formations), pipeline km by status group and substance (`_counted` / `_km_by`: top 12 + "Other"). New pages **Mix**
  (wells by formation, fluid, direction) and **Fac./pipelines** (facilities by type, pipelines by type and status, km),
  each a `BarList` (`Bars` in MoreDetails, max 12 bars; BarList's `shareOf` names what a share is of). "Fac./incidents"
  is now "Incidents". Facility / pipeline charts follow the map's layers (off = no data, no page).

- 2026-11-23: **Land sales layer** (feedback). Home's Layers → Land: parcels filled by bonus $/ha (`LAND_SALE_BANDS`,
  violet; no bid grey; offered = dashed outline), periods Next / Month / Year / All (`atlas.map.landPeriod`); offered only
  where a province shown has sales (`/map/land-sales/provinces`), and a **Buyer** search (suggestions = the buyers in the
  data; any part of a name, joint bids match either; feature property `b`). Route
  `/map/land-sales?province=` (gzipped GeoJSON, `app/pages/land_sales.py`, cached per load); `/map/detail` kind `land_sale`
  (id "<province>|<parcel_id>"): Details = status, buyer (SK holder), bonus, $/ha, area, type, rights, lands, and
  **Wells inside** (the outline becomes the selection's areas: Selection shows its wells, production, More details). Checked
  on the copy: AB 3,642 parcels (69 sales, $993 M), SK 10,358 ($1.58 B; bid x ha = the Province's $29 M for 2026-10). AB's
  first load ~2 min (sections fetched once into bronze `sections.json`). Licences: AB non-commercial with credit, ATS OGL-AB,
  SK Standard Unrestricted Use v2.0, BC internal use (Atlas is an internal tool; outside Chirality needs the Province's OK).
  BC on the copy: 24 sold since Dec 2024 ($87.6 M), 13 no bid (2026 notices). Tests `tests/test_land_sales.py`. The real
  database gets it on the next update.

- 2026-11-27: **Shared page rebuilt around the operator's assets** (design `docs/superpowers/specs/2026-11-27-shared-assets-design.md`,
  on disk only). Tabs (SubNav) **Assets | Files | Library | Review** (Files = the organization's uploads, was Uploads; Library =
  approved public files, was Showcase; Review admin; members open on Assets, the admin has no Files). Assets
  (`components/shared/AssetsView.js`): the account operator's wells / facilities / pipelines as the public data has them today
  (licensee through the company group, `routes/common._target_codes`), kinds with counts, a Licence search (digits match
  without leading zeros), cascading selects (wells Province / Field / Formation / Status / Rate; facilities Province / Type /
  Status; pipelines Province / Status / Substance; status = the map's groups), Files All / With files / No files, sortable
  headers, 100 rows a page from `GET /sharing/assets` (`app/pages/sharing_assets.py`: the map cache's frames, each kind's
  frame built once per cache in `d["asset_frames"]`; pipelines' licences from ab/sk_pipelines in `d["asset_licences"]`, BC =
  segment id; BC pipelines with no operator code are nobody's; ~0.05 s a page, the admin's every-operator view ~2 s; the
  admin picks the operator). A row opens `AssetPanel.js`: facts, Map, its files, the upload form (file, Type, Public /
  Private, Title, Description, Formation = the well's). Uploads take `asset_kind` + `asset_id` (`well_id` still works); a
  record keeps `asset` (`sharing.asset_context`, from `/map/detail`) and well records `well` too; `file_counts`,
  `for_asset`, `GET /sharing/asset/{kind}/{id}`. Files / Library / Review = `components/shared/FilesView.js`: one DataTable
  each (search, Filter, CSV), Open shows the file beside it (Download, Map, 3D in Library, Remove in Files, flags + note +
  Reject / Approve in Review). Gone: initials avatars, boxed file cards, icon tiles, tag pills, the standalone upload form,
  the operator rail. Shared joins App's `fixed` pages. **Show on map reveals the asset** (`HomePage revealPick`): Rate and
  Top cleared, its layer on, its status group ticked (`pick.group`, else every status of the layer); pipelines pickable from
  a request. Tests `tests/test_sharing_assets.py`, `test_sharing.py`. Checked on the copy (Vermilion 2,622 wells, 1,422
  facilities, 2,008 pipelines): search, filters, uploads to a well and a facility, review, Map from a suspended well and a
  pipeline, phone and dark; build clean.
  Then **operator picker and location / UWI search** (user): `components/shared/OperatorPicker.js` = the operator in large
  type over a hairline with a chevron, opening a panel with "Type to narrow" and every operator in up to 3 columns (2 under
  600 px; no scroll; Enter picks the first match); the admin's Assets (+ "All operators"; waits for the target list, then
  opens on its first operator, so it never starts on the 661k-well view) and Library / Review (filters by uploader); a
  member sees its operator's name in the same place. The Assets search ("Licence, location or UWI") compares letters and
  digits only against licence, id, location and every UWI (`d["asset_uwis"]`: AB / SK from the map's well events, BC from
  bc_well_production; built at start by `sharing_assets.warm()` in the status warm-up, ~15 s), so "01-01-001-15W4",
  "100/01-01-001-15W4/00" and "100010100115W400" find the same well; wells gain a UWI column (the matched UWI when the
  search hit one) and the panel lists every UWI.
  Then the Assets search's **placeholder follows the kind** ("e.g. <licence>, <location> or <UWI>" from the kind's first
  row with every part, kept per kind and reset with the operator; facilities "Facility ID, name or location": the search
  also reads well and facility names, since Alberta facilities have no location in the map's data but their names carry
  it), and **Files / Library / Review got the Assets filter bar** (`FilesView`): a search over title, description, file,
  operator and the asset's licence, name, location and UWIs (any spelling), and Asset / Type / Status / Access / Province
  / Formation selects (each only with 2+ values among what the others keep); the table's own search and Filter are hidden
  (`DataTable simple`; Columns and CSV stay).

- 2026-11-27: **Every README rewritten concise** (user): root 272 → 102 lines (setup 1–5, troubleshooting 6, handover
  rules), `atlas-agent-v1/README.md` 617 → 179 (menu, app, report, error codes, data and terms, storage, company
  database, tests, layout, code style, adding a source, limits), `backend/pipeline/README.md` 521 → 86 (the update's
  13 steps in `run_update.py` order, the source contract, every source's tables, gold rules; old `pipeline/update.py` /
  `sources/` paths fixed), `business_context/README.md` 121 → 31 (one operator per report, `demo_accounts.json`),
  `reference/README.md` 26 → 24. Outdated claims removed (BC-only map page, two operators per report, the old
  LLM_MODEL). `alerts.py` / `connection.py` still point at its "Error codes" / "Company database" sections.

- 2026-11-27: **Light mode crisper** (user): `--surface-ground` #f4f5f7 -> #ffffff (sections are unfilled, so a grey
  ground made every page grey on grey), `--surface-raised` #e9ecf0 -> #eef1f4 (picked / hovered rows, headers), and a
  new `--surface-input` (light #ffffff, dark = raised) used by `ui.input` (`C.input`): fields white inside their border.
  Dark unchanged. Text tokens still clear 4.5:1 and line-control / peer 3:1 on white.
- 2026-11-27: **Font: Barlow** (user picked it from Barlow / Archivo / Public Sans rendered on Operators): Barlow for the
  interface, Barlow Semi Condensed for titles, figures and the wordmark, bundled in `index.js` (IBM Plex packages
  removed); `theme.js` FONT / FONT_DISPLAY and global.css's fallbacks. The front page's screenshots still show Plex.
- 2026-11-27: **One table style, with column rules** (user): every table carries `className="atlas-table"` (DataTable,
  MapTable, AssetsView, Scorecard's role=table grid, MoreDetails' compare, OperatorTable, CoverageMatrix, KeyFigures,
  compareFigures): a `--surface-raised` header band, a 1 px column rule in the new `--col-rule` token (light #e2e6ea,
  dark #31373d; quieter than row lines) drawn as a right-edge background image (works on sticky cells, adds no width;
  !important over inline background shorthands), tabular figures. The Overview grid's cells touch (padding, no gap)
  so its rules run unbroken. A new table should take the class too (global.css `.atlas-table`).

- 2026-11-27: **Frac chemicals** (user: biocides and the rest, not only water). Both frac files already list every
  ingredient, so no new download: `frac_fluids.py` reads each file once (`aer_tables` / `bcer_tables`) into the
  disclosures and the new `frac_chemicals` (province, licence, job_date, seq; purpose, purpose_filed, trade_name,
  supplier, ingredient, cas, pct_fluid, pct_additive, mass_kg; ~600k AB + ~163k BC rows). `purpose_of` puts both
  regulators' purposes in one list (`PURPOSES`, first match wins; a BC filing naming several = Multiple, "Additive" =
  Other); AB keeps only a job's latest submission; CAS = the number, "Trade secret" (words or an HMIRC registry number)
  or none; mass_kg = water m3 x % fluid / the water rows' % (CAS 7732-18-5 or named water; none under 20 %): 99% of AB
  jobs with water and 95% of BC get one. aer_frac `rules_version` 3, bcer_frac 2, both `provinces` declared. Map:
  `/map/detail` `chemicals` (read per well, `_chemicals_of`), More details' **Chemicals** page
  (`components/map/WellChemicals.js`: figures Products / Additives % of fluid / Additives est., job chips when several,
  purpose chips, the table with CSV). The real database gets it on the next menu 3 update (not menu 10: it only reruns
  failed / unchecked sources, and a rules_version bump doesn't count), then menu 2 rebuilds the app. The AER page
  "Hydraulic Fracture Fluid Data" also offers `WaterSourceData.csv` (where each job's water came from): not read yet.

- 2026-11-27: **Exports: completions, land and transfer wells** (`step6_exports/completions.py`, listed in `exports.py`;
  page groups Completions and Land). New files: `well_transfers` (Registers: the Transfers page's wells, every row),
  `frac_jobs` (a row per AB / BC disclosure with today's licensee, additives % and kg, biocide kg and products),
  `frac_chemicals` (every ingredient), `frac_products` (year × operator × purpose × product: jobs, wells, est. kg; base
  fluid left out), `bc_well_metrics` (with Benchmarks' derived metrics via `bc_benchmark.derive`, imported lazily),
  `bc_frac_stages`, `bc_casings`, `land_sales` (no outline). New exports read through `S.get_engine()` like the rest
  (tests patch it there; a direct `backend.db.get_engine` would read the real database in tests). bcer_frac
  `rules_version` 3 (no mass from a negative share). Real DB: the two frac sources were updated 2026-11-27 (user OK'd)
  and the new files built; first build on the real data: frac_chemicals 760,696 rows (16.6 MB gz), well_transfers 611,125.

- 2026-11-30: **Operators page: Fracs view** (`components/data/fracView.js`, last in `VIEWS`; backend
  `app/pages/operator_fracs.py`, route `/data/fracs?target=`, loaded on its own like Areas; ~3 s warm, ~30 s with a cold map
  cache). Jobs = the frac disclosures on the wells the group holds today (the map's licensee, `map_data._data()["wells"]`),
  each with its map well id and name (well name, else UWI, else the map label); Show Jobs / Water / Proppant (monthly
  columns) or Chemicals (the additive products by est. kg, a Purpose picker); figures jobs + wells, water, proppant, est.
  biocide; table = the jobs, each with **Open** (opens that well on the page: `ctx.openWell`), or the products; months from
  2022 like the other views. Test `test_operator_fracs_are_its_wells_jobs` (test_map).
  **Mass plausibility** (frac_fluids `rules_version` 4 both): a product whose ingredients add up to more than
  `MAX_ADDITIVE_PCT` 2 % of the fluid (acid 25 %; carrier, proppant, energizer and BC "Multiple" uncapped) keeps its share
  as filed but gets no mass (2026-11 files: such filings, e.g. one corrosion inhibitor filed at 4-7 % per ingredient, were
  under 1 % of rows but held 50-93 % of their purposes' estimated mass). **Additives** everywhere (job figures, the
  products view, the `frac_jobs` / `frac_products` exports) = `completions.additives()`: no base fluid, proppant or
  energizer, and no water or sand ingredient wherever filed (`BASE_CAS`, `BASE_NAME`; BC's system listings carry them).
  After the fix one large operator's median job: additives 0.3 % of the fluid. The real database needs a menu 3 update
  for the rules change (the DB copy is reloaded). Test traps found twice: read through the module the tests patch
  (`map_data.get_engine()` / `S.get_engine()`), never `backend.db.get_engine` directly.
- 2026-11-30: **Update log: steps outlined and clearly finished** (user). `pipeline/step_log.py` `StepLog`: the update
  prints its plan first ("Update started <date>, N steps" + a numbered list, from `run_update._plan`, which also gives
  `_step_count`), then per step "[n/N] <label>: started" and "[n/N] <label>: finished in m:ss (m:ss so far)" or
  "finished WITH FAILURES (<keys>)", then "==== Update finished at HH:MM after m:ss: n of N steps finished, k with failures
  ====" and the failed keys or "No failures". Inside the multi-source steps each line is "[key] i/n <name>: finished,
  <updated | unchanged (nothing new) | loaded for the first time> (s)" or "FAILED [code]" (`runner.RESULT_WORDS`,
  `aer.update_aer`). ASCII only in these lines (a cp1252 log or pipe). The pipeline step is now labelled "Regulator and
  federal sources (BCER, frac, land sales, GHGRP, grants...)", the map step "Map cache". Same steps and order as before.

- 2026-11-30: **Chemicals tab pie** (user): `WellChemicals.js` draws `PieChart` beside the table: the job's additives
  (the frontend's `isAdditive` = backend `completions.additives()`: keep in step) by purpose, as shares of their summed %
  of fluid; colours = `PIE_COLOURS` / `PIE_OTHER` (exported from `views.js`), each purpose's colour fixed by its rank
  over all the well's jobs (switching jobs never repaints), the rest one "Other" slice; a slice click narrows the table.
  The figures use the same additives rule now. Phone: pie above the table.
- 2026-11-30: **Pie slice labels** (user: every pie): `PieChart.js` writes each slice's share inside it from 5 % of the
  pie, and its name too from 12 % when it fits the chord at 60 % of the radius (cut with "…"); text in `C.text` with a
  `C.surface` halo (readable on any slice, both themes), no pointer events. Pies: Operators' Areas, the Chemicals tab.
- 2026-11-30: **Whose frac is it? (checked on the DB copy, not built)**: the AER file's `Licensee` matches today's
  licensee ~98 % for jobs of every year (2012 included), so it is the current licensee, not the operator at the time;
  BCER's `Operator` (often a ticker: OVV, CNRL, ARCRES) likewise tracks today's operator once abbreviations are allowed,
  and BCER's completion and production records carry today's operator on every month. So every job, past operators'
  included, sits under today's holder. The way to tell a previous operator's job: a transfer of the well (Transfers' wells:
  the well's reporting facility moving seller → buyer, dated) after the job's month = done before the current holder
  (by the seller, or earlier). Offered as a "Before transfer" flag; not built.
- 2026-11-30: **Frac job dates everywhere; Chemicals tab reorganized** (user). `/map/detail` adds `frac_jobs`
  (`map_data._frac_jobs_of`: [{date, end, days, stages, water_m3, proppant_t, estimated}], newest first; BC end = its one
  frac date; `map_data.frac_days` counts start and end). Details / Drilling: "Frac dates" ("2 jobs · first – last");
  Fracs table: Start, End, Days (`operator_fracs` JOB_FIELDS end, days); exports: `frac_jobs.days`, `frac_chemicals`
  end_date + days (`completions._days`). `WellChemicals.js` rebuilt: Jobs chips ("All jobs" + each job's date range)
  when several; one Figures row (job date, days, stages, water, proppant, additives % of fluid (one job only: shares
  don't add across jobs), additives est.); sections "Additives by purpose" (the pie) and "Ingredients" (purpose chips +
  table with Job date and Days first). **The tab is always there for a well** (user's decision: an exception to "no data,
  no option"): without frac data it says "No frac data is available for this well: no frac job has been disclosed to
  the regulator." **Pie: every slice drawn** (`PieChart.drawnParts`: a slice gets at least `MIN_PART` 1.5 % of the
  circle, taken from the larger ones in proportion; labels, legend and readout keep the true share; it used to skip
  slices under 0.5 %).
- 2026-11-30: **Docker for a web deployment** (user; NOT test-built: Docker isn't installed on the dev machine).
  `atlas-agent-v1/Dockerfile` (Node 22 stage builds the pages with CI=true; Python 3.13 slim, PyTorch 2.10.0 CPU wheel
  first, requirements, main.py + backend + reference + the build; user uid 1000; `ATLAS_PROGRESS=0`; `HF_HOME` on the
  data volume; healthcheck on `/`; `uvicorn backend.app.server:app` on 8000), `.dockerignore` (no data/, .env,
  business_context/, *.xlsx client workbooks, node_modules, tests), `docker-compose.yml` (atlas with `./data` and
  `./business_context:ro` volumes + **Caddy** for HTTPS on `ATLAS_DOMAIN`), `deploy/Caddyfile` (**basic_auth always on**:
  `ATLAS_USER` / `ATLAS_PASSWORD_HASH`, because the in-app sign-in is a demo picker and AER / BCER data + the target list
  are internal only), `deploy/update.sh` (weekly menu 3 via `docker compose exec`, log in data/logs), `deploy/backup.sh`
  (SQLite online backup + lake / shared / bronze in a dated archive in `backups/`, last 7; copy off the server),
  `deploy/README.md` (the steps). Backend: `server.cors_origins` adds `ATLAS_CORS_ORIGINS` (comma-separated, e.g. a
  Vercel address) to localhost:3000 (test in test_app). `.env.example` gained the web block; `/backups/` git-ignored;
  root `.gitattributes` keeps *.sh / Dockerfile / *.yml / Caddyfile LF.
- 2026-11-30: **Setup and handover docs refreshed** (user): root `README.md` (5 GB disk with the measured `data/` sizes,
  `demo_accounts.json` among the confidential files, the update log's shape and its "==== Update finished" end line,
  menu 3 after a rules change, new troubleshooting rows, a "Where things stand" handover with built / mock / waiting and
  upkeep), this file's first-build tasks (same facts), `atlas-agent-v1/README.md` (menu 3 / 5 / 10, pages incl. the
  Fracs view and Exports groups, frac chemicals in the data table), `backend/pipeline/README.md` (the log, completions.py).

- 2026-12-02: **Light mode darker** (user): stronger light tokens (lines, column rules, header bands, grid, axes, muted
  and secondary text, control borders, peer marks); the top bar takes the dark colours in both themes (`.dark-chrome` in
  tokens.css, on TopNav's header; Home's side rail had it too, then went back to light at the user's request).
  Operators' "prelim." badge removed. The top bar's Home link is labelled **Map** (page key and `#/` unchanged).
- 2026-12-02: **Benchmarks Dashboard** (user; spec `docs/superpowers/specs/2026-12-02-benchmark-dashboard-design.md`,
  on disk only): the rail's first view; up to 6 tiles (`components/benchmark/Dashboard.js`, 3 x 2 on one screen,
  stacked on a phone), each a metric + chart (or Ranking) following the bar; a tile's name opens its full view; Add
  (metric, then chart), Clear, Reset (= the built-in `DEFAULT_TILES`; no organization defaults, user's decision). Saved
  per account at every change: `/data/bench-dashboard` GET / PUT / DELETE (`app/pages/dashboards.py`,
  `dashboards.json` beside the SQLite file). Charts drawn by `components/benchmark/benchChart.js` (shared with the
  full view). Tests `tests/test_bench_dashboard.py`.
  Then (user): tiles move by their grip (drag on a desktop, arrow keys; ↑ ↓ buttons on a phone; hidden tiles keep their
  place); the Benchmarks views list is a **"Views" button** (ink when open) beside the title opening the list as a
  floating panel over the charts (they keep their size; Esc closes; remembered `atlas.bench.rail`, closed by default);
  the stage takes the page's whole width on a desktop (an exception to the 264 px side-list layout).
  Then **the next chart's place** (user): while under 6 tiles the grid ends in a dashed box with "+ Add" (`.dash-slot`;
  the whole stage when empty) opening the same picker as the Add button (`AddPicker`, centred on the box, kept inside
  the window).
- 2026-12-02: **Operators: Views overlay and Summary cards** (user). The views list is a "Views" button before the title
  (remembered `atlas.data.rail`, closed by default) opening it as a floating panel over the stage (Esc closes; the
  contents keep their size), then ‹ › buttons step to the previous / next view (wrapping round; `stepView`); the page takes the window's whole width (no 1,480 px cap). Summary = `KpiCards`
  (`KeyFigures.js`): one bordered card per product (value, MoM / YoY / Avg strip; the trend line was removed at the
  user's request), then Active wells and Mix as their own bordered segments, then a Production segment (Total / Oil /
  Condensate / Gas over the range, `FillHeight` in views.js) filling the rest of the screen (260 px on a phone);
  Benchmarks' Overview and Ranking take the stage's height (`height` prop: rows share it, a Ranking row up to 64 px)
  and the Box chart's rows grow to 72 px (box, whiskers and median scale with the row, `BH`); Shared, Transfers and
  Incidents lost their 1,480 px cap (the window's whole width), and Transfers' Timeline charts share the section's
  height (`DealTimeline fill`: a target's production about 3 : 2 over its bought / sold columns);
- 2026-12-02: **Light mode "Slate frames"** (user picked option B of https://claude.ai/artifact/M7jHHrKhao6tVgQFRmoZyk):
  light only, in `tokens.css` (`--band` #38414b, `--on-band`, `--plot` #f5f7fa under `:root:not([data-theme="dark"])`).
  Side lists in the top bar's slate (`dark-chrome` on Operators' and Benchmarks' Views panels; `slate-rail dark-chrome`
  on Sources' list); each view a `.frame` (slate edge, `--plot` inside) whose title row is a `.frame-band dark-chrome`
  (Operators' and Benchmarks' stage, Dashboard tiles: `.frame frame-tile`); every `.atlas-table` header a slate band
  with white text. The Map's side rail stays white (the user's earlier ask).
  Then **reusable frames, nothing moves on a theme switch** (user): `components/layout/Frame.js` = `ViewFrame` (`full` a
  page's stage, `tile` a dashboard tile; forwards its ref), `FrameBand` (the title row), `SlateRail` (`floating` for a
  panel over the page). Geometry (edge, insets, band padding) is theme-independent CSS in global.css (`.frame*`,
  `.slate-rail`); only colours change per theme: tokens.css `--band` / `--on-band` / `--plot` / `--frame-edge` on `:root`
  and `:root[data-theme="dark"]` (kept outside the `.dark-chrome` block). Dark now shows a quiet band and edge. Use these
  components for new views (no inline padding / border on a frame); checked: 0 elements move on Operators, Benchmarks, Sources.
  Then **Shared, Transfers and Incidents take the same band** (user): each page is a `<ViewFrame full>` and its header
  `<PageHeader band>` (title, its muted line beside it, controls at the right, in a `FrameBand`); their operator picker is
  `OperatorSelect inline` (no label above, shorter select) so every band is 48 px tall on a desktop.
  Then **Exports and Sources too** (user): both a `<ViewFrame full>` + `<PageHeader band>` (Sources' "Last update" in the
  band), then a 264 px `SlateRail` (ViewList) beside the stage, 24 px apart, no width cap. Exports joined App's `fixed`
  pages and became a side list: its groups in the rail (files, total size; remembered `atlas.exports.group`), the picked
  group's exports in the stage, scrolling inside (`ExportRow`); a phone shows the groups as a row of tabs.
- 2026-12-02: **Operators' Areas view cleaned up** (user: "visuals and numbers drifting in space"): every part in a
  bordered segment like the Summary's: the figures strip (the view's `kpis` are now drawn inside it, `kpis: []`), then
  **Share** (the pie with its legend beside it, `PieChart beside`) and **Ranking** (`BarList labelWidth={220}` on a wide
  screen, so the bars start near the names); sizes from `AREA_FIGURES_H` / `AREA_SEGMENT_CHROME` / `AREA_ROW_H`.
  **Pie slice labels have no halo** (every pie): plain text in the new `--on-series` token (white on light mode's
  slices, #15191e on dark mode's lighter ones; `C.onSeries`).
  Then **Top 5 over time** (user picked it from four offered: movers, concentration, by province not built): under
  Share, a segment with one line per top-5 area (the pie's areas and colours) month by month over the range shown
  (`areaMonthly` in views.js from the raw areas, passed as `ctx.areaRows`; avg boe/d = the month's boe ÷ its days), in a
  `FillHeight` so it takes what the pie leaves (pie ~40 % of the column). PieChart's slice names now also stop short of
  the circle's edge (a large slice's name used to run out of the pie).
  Then **no jitter on hover** (user): the pie's readout line (hovered slice's name, value, share) had the pie column's
  width follow its text, pushing the legend; now the pie column is exactly `size` wide and the readout is a fixed-width
  line (cut with "…"), under the pie and legend together when `beside`. Checked: 12 hovers, 0 layout changes.
  Then **the filters inside the window** (user): on a wide screen Operators' and Benchmarks' filter bar (`filterBar`,
  `inStage`) sits inside the view's frame under its title band; above the page on a phone, while loading, or with no
  view to show (so the operator can always be changed). Then **edge to edge** (user: "do not leave gaps"): the body has
  no padding and the stage is `.frame frame-full` (light: no outer border, 24 px insets; dark: 24 px side padding). one card per row on a phone. The old KeyFigures
  table is gone.
- 2026-12-02: **Well files as a tab; every well page always there; a Data filter** (user).
  - The map's well Details panel puts its shared files on a **Files (n)** tab beside Details (`SubNav`, only when the well
    has files). `WellFiles.js` exports `useWellFiles(id)` and draws one compact row per file: icon, a 2-line title, tags +
    "type · org · date", and Table / Download icon buttons; type chips appear when the files are of 2+ types.
  - **The well More details window always shows every page** (user: consistency; an exception to "no data, no option"):
    sections take an `empty` text, which `withData` keeps and `Sections` shows when `size` is 0 (Drilling, Casing,
    Completion & results, Site facilities, Incidents ≤1 km). Charts are always there (`chartsEmpty`), and there is a new
    **Files** page (`FilesSection`). The well view's Stages tab is always there too ("No frac stages for this well.").
  - **Data filter** in Home's Filters (`components/map/DataFilter.js`, under Rate, shown with the wells layer): the chips
    Files / Drilling / Frac / Casing keep wells that have **every** kind ticked. Drilling and Casing are BC only and are
    hidden for an AB / SK map.
    - Backend: `map_data.HAS_KINDS`, `Has(kinds, files)`, `has_filter`, `_has_mask` (cached per kind) in `_wells_mask`,
      passed as `has` beside `top` through every map function and route (GET `has=frac,files`; POST `has: [...]`).
    - Drilling = a bc_well_metrics row with a spud, rig release, drill days or TD (`DRILLING_FACTS`; the table has a row
      for every BC well). Casing = bc_casings. Frac = a disclosure (AB / BC) or BC frac stages.
    - Files = the wells with shared files the account may see (`routes/map._has` reads `sharing.file_counts`; 401
      without an account, and only when Files is ticked).
    - Reset with the other filters and by `revealPick`. Test `test_data_filter_keeps_wells_with_every_kind_asked`.
    - DB copy: BC 39,817 wells, of which drilling 29,186, frac 13,703, casing 28,808, files 9; AB frac 28,889.
- 2026-12-02: **Benchmarks ‹ › view steppers** (user): beside the Views button, as on Operators (`stepView` in
  `BenchmarkPage.js`): the previous / next view in the rail's order (Dashboard, Overview, Ranking, then each metric),
  wrapping round; desktop and phone.
- 2026-12-02: **Operators Activity: spud and rig release** (user). `/data/drilling?target=` (`app/pages/operator_drilling.py`):
  the wells the group holds today spudded since 2022-01 (`FIRST_SPUD`), spud from `map_data._well_extra`, BC's rig
  release, drill days and MD from `_bc_facts` (only BCER publishes rig release). Activity's Spuds: an orange "Rig rel."
  series per month beside the spuds, figures Rig rel. and Drill days (P50), labelled "(BC)" unless BC is picked (spuds
  from every province beside BC-only releases would mislead); the table lists the wells (Open = that well on the page)
  instead of the months. Loaded on its own like Fracs (`DataPage` `drilling`). Test `test_operator_drilling_is_its_wells_spudded_since_2022`.
  DB copy, Canadian Natural: 2,824 wells, 120 BC, all with RR, P50 17 drill days.
- 2026-12-02: **Transfers' wells in first normal form** (user: "apply 1nf to transfers and wells data for the pipeline
  from column"). The wells rows (page, CSV, `well_transfers` export) no longer carry Pipeline from / to / licence-lines
  joined with "; " (`PIPES_PER_SITE` removed); they keep the count (`pipe_count`). The lines are the Pipelines table's
  rows, now one per move × well site × licence-line (was one per move × line, which dropped a line's second site), so a
  well joins to its lines by move + site = surface location. `_site_pipelines` returns (count per site, site-line
  pairs). DB copy, Canadian Natural: 70,969 well rows, 73,548 pipeline rows, no list cells; every AB well's count equals
  its joined pipeline rows (48,935 checked). Tests in test_gold.
  Then **stored by the update** (user: "both"): step 4 (`build_gold`) runs `step4_summaries/transfer_assets.py`
  `build_transfer_assets()` after `build_transfers()`, writing gold tables `well_transfers` (move × well event; the
  page's fields + `prod_id`, `STORED_WELL_FIELDS`) and `transfer_pipelines` (move × site × licence-line; PK) in one
  transaction, `loads` source `transfer_assets`. The rows come from the page's own code (`_compute_well_transfers`,
  `_compute_transfer_pipelines`; facilities stay worked out, `_compute_transfer_facilities`). `acquisitions._well_transfers()`
  reads the tables when `transfer_assets` is at least as new as `facility_transfers` (`_stored_is_current`), else works
  them out as before. New export **Pipelines in transfers** (`transfer_pipelines`, Registers, beside Wells in transfers;
  joins by month, from_ba, to_ba, site = surface_location); both exports read the stored tables (else the page's
  worked-out rows, for a database not updated since). DB copy: 611,088 well
  rows, 904,587 pipeline rows, stored in 53 s; the app reads them in 18 s (was 36 s worked out); identical to the
  computed rows cell for cell. **The real database gets them on the next menu 3 update** (until then the app and the
  exports work them out). Test `test_the_update_stores_transfer_wells_and_pipelines`.

- 2026-12-02: **Operators' figures segmented** (user: "KPIs ... have contrast and lines to segment them"): `StatTiles segmented`
  = one strip on the panel colour, a hairline round it and between every figure (the strip's `C.line` showing through a
  1 px gap, so wrapped rows are ruled too; the last row stretches), labels `C.textSoft` 600. Used on every Operators
  view (DataPage's `current.kpis`, a single well's figures, Summary's Active wells, the Areas strip); MoreDetails keeps
  the plain look. Checked: 7 views, light / dark 1500 px, light 400 px, no overflow or errors.
- 2026-12-02: **Benchmarks' Box chart: the x axis pinned** (user). `OperatorRanges` draws the plot without its x axis
  and adds `PinnedXAxis` (BenchmarkCharts.js): line, ticks, numbers and title as a strip with `position: sticky;
  bottom: 0` on the frame's `C.plot` (new theme key for `--plot`), so with many operators (rows at their 18 px floor)
  the scale stays at the bottom of the scrolling stage or Dashboard tile while the rows scroll under it; when the chart
  fits it looks as before. Checked at 1500 x 420 (13 operators scroll): the axis stays on the stage's bottom edge.

- 2026-12-02: **Views panel as a side drawer** (user: "aligned with the side of the application"). `ViewsPanel`
  (`components/layout/Frame.js`; `SlateRail` now forwards its ref) is a direct child of the page's `<ViewFrame full>`
  (`.frame-full` is `position: relative`): flush with the window's left edge, from right under the frame's band (it
  measures the band, which can wrap) to the bottom, 288 px, square, a right hairline and the float shadow. Operators and
  Benchmarks use it (their `s.rail` / `s.railFloat` keep only padding). Checked: left 0, top = band bottom, bottom =
  window bottom on both pages, light and dark.
- 2026-12-02: **Front page refreshed** (user: "update the home page screenshots, make it sound less AI"). All ten
  `public/landing/*` images retaken from the DB copy with the current look (app = Map with Layers; map = Alberta wells +
  land sales, controls and Table button hidden; operators = Summary; benchmarks = Overview; transfers = every operator's
  Timeline), with the filter bars and the Transfers operator picker hidden so no company is named; checked by eye. Copy
  rewritten plainer and more specific (`FEATURES`, `MORE`, hero: "Western Canada's public oil and gas data, in one
  place."; "What's in Atlas" replaces "See what's inside" / "What's inside"; "From Chirality Research" replaces
  "Discover more"). Checked at 1400 (light, dark) and 400 px: no overflow, no broken images, no console errors.

- 2026-12-04: **Operators: Quarters and Outlook views** (user: "an outlook and quarter tracker"; style reference
  app.barreltrace.ca: headline figures over the chart, a 320 px column of figure rows at the right; Atlas tokens, not its
  look). `components/data/outlookView.js` (after Production in `VIEWS`). **Quarters**: the page's own months by calendar
  quarter (agrees with Summary), avg rate per quarter stacked by product (or Total), the latest marked Part while under
  3 months; QoQ / YoY, mix, recent quarters; table + CSV. **Outlook**: `/data/outlook?target=`
  (`app/pages/operator_outlook.py`): the wells the group holds today; each producing well (output in the last 3 months)
  gets an exponential decline fitted to its last 12 months of boe/d (months with none left out; clamped 0.2-15 %/mo) and
  declines from its last-3-month average (the fitted line's end ran ~15 % high); under 6 months: the median decline of
  the group's young fitted wells. P90 / P10 = every well at its slope ∓ 1.28 standard errors, at least ±1.5 % of P50 a
  month ahead (`MIN_SPREAD`, set from a backtest on the DB copy: fits 12 / 18 months back, P50 within ±5 % for large
  portfolios, -19 % to +25 % for some small ones; P90-P10 held the actual months ~71 % of the time). Each province from
  its own last reported month; All adds them. New wells: the group's average new-well curve (wells first producing in
  the last 3 years, by calendar month on production, 5+ wells a month, extended at its last 6 months' decline), pace =
  wells first producing in the last 12 months; the view's slider (`opts.outlookWells`, default the pace; Pace / Flat
  buttons) adds them, "to hold flat" = the wells a month that keep the horizon's rate at today's; 1Y / 2Y horizon.
  TimeSeriesChart gained `bands` (a shaded range) and `dashed` series. Tests `tests/test_outlook.py` (7).

- 2026-12-04: **Panel dashboard look** (see Look above): new tokens (dark and light), Inter, SideBar + Ctrl K search
  replacing the top bar's links, panels everywhere, the Operators figures panel, Summary cards' Avg shortened (1.2M).
  Checked on the DB copy: every page and every Operators view, dark / light 1500 px and 400 px, no overflow or console
  errors; eslint and build clean; 370 tests pass (only the known data-age test fails). Front-page screenshots still
  show the old look.
- 2026-12-04: **More BarrelTrace** (user picked all four): the top bar and SideBar dark in both themes (`.nav-chrome`).
  `TimeSeriesChart` `kind` = line / area (soft fill to zero) / stack (filled layers, top = their sum; hover and end labels
  keep each series' value). A chart view's panel head (DataPage `PanelHead`): legend, the range presets (moved there from
  the range row), the view's `kinds` as icons (Production line / area / stack, stack only for several products' values,
  without Total; Water volumes line / area; Flaring volumes all three; `opts.chart`) and Expand (the panel over the
  window; Esc / scrim / another view closes it). Figures panel (300 px): a view's `figures` rows (Production: every
  product's latest, sparkline, MoM / YoY) over `figureTiles || kpis`; a tile with `trend` gets a sparkline.
  DataTable columns take `bar` (a bar behind the value, its share of the column's largest kept) and `change` (green /
  red); rows denser (5 px). Bars on Production / Water / Flaring volumes and the Ranking table's scores.
- 2026-12-04: **Sidebar like BarrelTrace's** (user): `SideBar.js` is the window's whole height with the Atlas mark at
  its top (TopNav keeps only a spacer; the phone's top bar still shows the mark); groups Explore / Peers / Analysis /
  Output; **Pinned** (folds, `atlas.nav.pinsOpen`): operators pinned with the Operators page's Pin button
  (`hooks/usePins.js`, `atlas.pins`, max 5, shared by a window event), each with its latest all-province avg boe/d
  (`/data/production`, once per session), a click opens it; the foot: **About the data** (the Sources page, which left
  the list), "Data through <month>" (the latest "YYYY-MM to YYYY-MM" in status `data_note`), "Updated <date, time>",
  Collapse. **Operators' Areas view rebuilt** (`components/data/AreasBoard.js`, `areaStats`): areas ranked by the
  latest month shown (# / area + province / sparkline over up to 24 months / avg boe/d / MoM / YoY / share bar / fac.;
  sortable; a row opens it on the map) and a **What moved** panel (5 largest YoY gains and declines in boe/d and %;
  "new" when the area had none a year earlier), then the top 5 stacked over the months shown when the panel has room
  (always on a phone). Figures: areas in the latest month, top area, top 3 share, reporting fac. The pie and bar list
  are gone; the table view has the same columns plus YoY in boe/d. Wells per area aren't in the area data (facility
  volumes), so no well columns.

- 2026-12-06: **Data contracts, dead-letter queue, review roles** (user: "implement"; design
  `docs/superpowers/specs/2026-12-06-data-contracts-dlq-design.md`, plan `docs/superpowers/plans/2026-12-06-data-contracts-dlq.md`,
  on disk only). `backend/sharing/` (imports nothing from report / business context / targets): `contracts.py` (draft
  contracts completion_stages / production_monthly / drilling_summary, fields, aliases, limits, `version`, templates),
  `validate.py` (file checks fail the file; row checks = dead letters; flags never reject), `roles.py` (admin everything;
  intermediary every submission incl. private; reviewer other operators' public ones + pipeline letters; member its own,
  read only). Tables `dead_letters` (id = sha1 of origin, key, check, column, row: identical rows collapse with
  `occurrences`, `DEAD_PER_CHECK` 5000 + a summary), `dead_letter_decisions` (never replaced), `shared_rows` (a contract
  file's valid rows); health skips them (`VARYING`). Pipeline: `source.dead` collected by `pipeline/common/dead.py`
  (`drop` / `blank` / `note`), repeated keys from `silver.replace`, written in the load's transaction; a failed load adds
  a `load` letter. Only frac_fluids reports its cleaning so far (both sources `rules_version` 5). Shared: Format on upload
  (Auto / Document / a contract, Template link); an operator's file over several wells (asset `operator`, `wells`; shows
  on each well); duplicate = same sha256 + organization + asset + access; `POST /sharing/{id}/version` (rows and letters
  replaced, decisions kept); routes `/sharing/contracts`, `/dead-letters` (+ counts, decision). UI: Files' Upload, Check
  column and filter, the file panel's check + rows sent to review + New version, Review > Files | Dropped
  (`components/shared/DeadLettersView.js`), Review for intermediaries and reviewers. Seeds v3: three MOCK contract files
  on the BC operator with the most wells (the stages one with 2 bad rows). Mock accounts `intermediary` and `reviewer`
  added. Not done: recheck when a contract's version is bumped, dead.drop in the other sources, counts on Sources.
  Then **contracts as ODCS YAML** (user: "implement the yaml format"): `backend/sharing/odcs/<table>.odcs.yaml`, Open
  Data Contract Standard v3.2.0 (the latest Bitol release, 2026-09-08), with the standard's JSON Schema beside them
  (Apache-2.0); `contracts.py` only loads them (types = logicalType, limits = logicalTypeOptions, values = enum,
  header spellings = synonyms, key = primaryKey; customProperties unit / notAfter / atlasLabel / atlasCategory, a
  quality rule's notLessThan beside its SQL). Same rules as before (checked field by field), versions now "1.0.0".
  `GET /sharing/contracts/{name}/contract.yaml`; the upload form's Contract link. PyYAML (requirements), jsonschema
  (dev). The datacontract CLI is not used (it judges whole datasets; Atlas needs each bad row with its reason).

## Working notes
- Windows: Bash = Git Bash (PowerShell too). Heredoc Python mangles backslashes: write scripts with Write. Use
  `sys.stdout.reconfigure(encoding="utf-8")` for non-ASCII output.
- Worktrees need their own `npm ci`. A single-page-app tab keeps old code after a rebuild: reload first.
- Filter the embedding model's progress bars. Delete `__pycache__` after bulk `sed` over `backend/`.
- 2026-12-04: **BarrelTrace items, phase 1 (part)** (user: "Lets implement that all"). Figures: Summary and Production
  gain **Prod. wells** (wells producing in the last month, from Outlook's `new_wells.producing`) with avg boe/d per
  well, **From new wells** (share of the latest rate from wells in their first 12 months) and **Cond. yield** (bbl/MMcf)
  (`views.js wellFigures`). Charts label up to 3 deals ("From seller" / "To buyer", `deals.js`, TimeSeriesChart Marks).
  **Areas view By: Areas | Facilities** (the operator's largest assets): `compute_breakdowns(targets, kinds=...)` takes
  a new kind "facility" (its name in title case, else its ID; a shared name gets the ID after it, `_facility_labels`);
  `/data/assets` (same compact shape as `/data/areas`, both through `data_pages._breakdown`, cached per target, kind
  and build), fetched only when Facilities is picked (`opts.areaBy`); AreasBoard `noun` drops the Fac. column.
  Then **Summary rebuilt as BarrelTrace's company overview** (user, with a screenshot): `components/data/SummaryBoard.js`
  for an operator (one well or facility keeps the old cards): **History** (Product / Type / Area split, line / area /
  stack, the 6 largest deal flags) beside **This month** (each product's latest, sparkline, MoM, YoY; cond. yield, prod.
  wells, per well, new wells; the latest month's transfers), then **Top assets** (facilities, asset-type chips, filter,
  wells linked), **By area**, **By location** (township and range, BC NTS facilities by area). One request,
  `/data/breakdowns` (`app/pages/operator_breakdowns.py`: area, facility + types + wells, asset_type, location from one
  `compute_breakdowns` read; `/data/areas` and `/data/assets` slice it). Asset types = `monthly.asset_class` (Thermal,
  Bitumen, Heavy, Crude, Gas, Other). First load ~20+ s for the largest operator on a cold server, then cached.
  No Play split: production by formation isn't in the data (facility volumes).
  Still to do from the list: By Play, Compare / Print, then Well Rankings, Type Curves, Pads, Overlap, Screener, Plays,
  Charts builder, Monthly Brief, data-month picker, Sources calendar; new sources need the user's OK.
- 2026-12-04: **Research pages, phase A** (user: BarrelTrace's sidebar; design `docs/superpowers/specs/2026-12-04-research-pages-design.md`,
  on disk only; phases B Well Rankings / Type Curves / Pads, C Plays / Overlap / Screener, D Quarter Tracker / Outlook /
  Charts not built). Sidebar groups (`constants/pages.js` `group`): **Research** Map, Operators, Snapshot, Areas, Facilities
  (user: Map first, then Operators); **Analysis** Transfers, Incidents; **Peers** Benchmarks, Shared; the foot Exports, About
  the data. Groups fold (`atlas.nav.folded`; a folded group still shows the open page). Shared data:
  `app/pages/industry.py` (`production()` every operator's facility x month with company group names, `facilities()` facts:
  label, asset type, area, township, wells; `targets_by_code()` = which operators link to the Operators page; cached per
  build, warmed at start ~20 s with the Facilities / Areas boards). Pages (App's `fixed` list, ViewFrame + PageHeader band):
  **Snapshot** (`/industry/snapshot`: province figures, 24-mo production by province, top 10, Movers, latest transfers,
  next land sales), **Areas** (`/industry/areas`, `/industry/area`: every area ranked across operators; a row opens its
  operators, chart and facilities, Map), **Facilities** (`/industry/facilities`, `/industry/facility`: ranked, asset-type
  chips, search, 300 rows shown + CSV; a row opens figures, product chart, facts, Show on map). Operators' Summary links
  "All ›" to Facilities and Areas. Also: Areas view's side panel = "Movers" (Top 5 chart on top, 380 px), `signedPct`
  shows ">+999%" past 999, `asset_class` puts OIL SANDS under Thermal. Tests `test_industry.py`, `test_snapshot_page.py`,
  `test_areas_page.py`, `test_facilities_page.py`. Checked on the DB copy: 387 pass (only the data-age test fails), every
  page dark / light 1500 px and 400 px, no overflow or console errors.
- 2026-12-04: **Land Sales page, the first Activity page** (plan for the group: the research pages design doc, "Activity").
  Sidebar group **Activity** (between Research and Analysis; Drilling, Flaring, Water, Inactive Wells, Gas Flows, Pipelines
  join it when built). `#/land-sales` (`pages/LandSalesPage.js`, `components/landsales/`; backend
  `app/pages/land_sales_page.py`, routes `/industry/land-sales?province`, `/industry/land-sale?province&key`): a sale =
  a province's parcels with one sale date (AB, BC) or one month (SK: dispositions' issue dates), from 2024-01; figures =
  the 12 months to the latest sale held (sold parcels, bonus, avg $/ha, ha) + the next sale; By month (Bonus / ha / $/ha,
  columns per province); Buyers (12 mo, a joint bid split by its shares, `buyer_shares`; a row = Home's land layer
  filtered to the buyer, Layers open); Sales (offered first, then newest; a row = its parcels, Map = Home's land layer on
  the sale's period with its largest parcel picked). Home's `mapRequest.land = { period, buyer }` turns the layer on;
  a `land_sale` pick skips `revealPick`. Snapshot's Land sales link now "All ›" to this page; AreaDetail exports `Fill`.
  Tests in `test_land_sales.py` (2). Checked on the DB copy: 109 sales, 174 buyers in 12 mo, API ~0.4 s; 1500 / 1280 /
  400 px both themes, no overflow or console errors.
- 2026-12-04: **Operator logos** (user: "add the company logos"; picked a logo service for the top operators, shown
  beside names everywhere). `reference/operator_logos.json` = 61 company group names → their website domain (each
  checked by fetching the site; Suncor, Imperial, CNOOC, TAQA, Teine, Headwater and others blocked the check, so not
  listed). `backend/app/pages/logos.py`: `python -m backend.app.pages.logos [--force]` (by hand, not in the update)
  fetches each site's icon (apple-touch-icon / largest `icon` link, else Google's s2 favicon at 128 px), trims
  transparent padding to a square (`_trim`), skips icons showing on under 3 % of it (`MIN_VISIBLE`), into `logos/`
  beside the SQLite file with `index.json` (matching key → file; `key()` = capitals, & → AND, suffixes dropped). Routes
  `GET /logos`, `GET /logos/file/{name}` (plain names only, cached a day). Frontend `utils/logos.js` (`logoKey` = the
  backend's `key()`: keep in step; `useLogos` loads once; `logoFor` = exact key, else the longest key starting the other
  at a word break when the shorter has 2+ words) and `components/common/OperatorLogo.js` (the logo on a `--logo-tile`
  tile, else initials; initials only in the guided demo). Shown in RankedTable / Snapshot names, Facilities' operator
  cell, Pinned operators, the Ctrl K palette and beside the picked operator in `OperatorSelect` (Operators, Incidents,
  Transfers, Shared). DB copy: 56 logos; no logo for Ovintiv, Orlen, PetroChina, Rockpoint (none found). Logos are the
  companies' trademarks: internal use. Test `tests/test_logos.py`. The real data folder needs the fetch run once.
- 2026-12-04: **Front page's top bar always dark** (`nav-chrome` on LandingPage's header) and **the sidebar overlays**
  (user): on a desktop SideBar rests as the 60 px icon rail and the page always starts after it (`--side-w` 60 px);
  Expand / Ctrl B opens the 216 px list over the page with the float shadow (z 32, over the top bar's corner), folded
  back by a page or pinned-operator pick, Esc or a click outside. Not remembered (`atlas.nav.collapsed` no longer read).
- 2026-12-04: **Front page rebuilt around screen recordings** (user; rhythm after barreltrace.ca, inspiration only).
  `pages/LandingPage.js`: a two-beat headline ("Western Canada's oil and gas data. Sorted by operator.") + Sign in /
  What's in Atlas, then the **tour** video in an app window (Map, Operators Summary, Snapshot, Areas, Benchmarks,
  Shared), a one-line "Data from" sources row, two video sections side by side with words (**wells**: Filters →
  Canadian Natural, Montney, Top 10 → table → WA 42708 → Details → More details; **shared**: Shared → Assets → licence
  42708 → its file → Map → Files tab → Table), four pages as stills in a 2 × 2 grid (Operators, Snapshot, Benchmarks,
  Transfers), then More / Chirality Research / Sign in / footer as before (footer Atlas links scroll to the sections).
  Under the tour and the shared clip, one line: "Demo footage. The shared file shown is sample data, not a file shared
  by Canadian Natural Resources." `components/landing/DemoVideo.js`: muted, looping, inline, poster = first frame, plays
  only while on screen, poster `<img>` alone with reduced motion. FeatureCarousel.js and its global.css rules removed
  (with a duplicated copy of the old landing / carousel rules). Files in `public/landing/`: `clip-{tour,wells,shared}`
  .webm (VP8: no ffmpeg on the machine, so Playwright's bundled one; 34 / 25 / 21 s, 2.1 / 1.9 / 1.9 MB) + .jpg
  posters (dark theme), stills `{app,operators,snapshot,benchmarks,transfers}-{light,dark}.jpg` retaken 1600 × 1000
  (app / AppBackdrop on the sign-in page still use app, operators, benchmarks, transfers); `map-*` removed. The
  **mock file** lives only in the DB copy's shared store: "Completion summary (sample)",
  `SAMPLE_completion_summary_WA42708.csv` (47 synthetic stages, a "# SYNTHETIC SAMPLE DATA" first line), approved,
  public, on WA 42708 (CNRL HZ FIREWEED), organization set to Canadian Natural (mock: true). Recording rules used:
  sign-in behind a cover and trimmed off, the operator picker's list hidden until a name is typed, target-only operator
  links (Snapshot, Areas, Facilities colour target-list names as links) drawn as plain text while recording, waits for
  data cut out; scripts in the session scratchpad (`lp_rec.py`, `lp_encode.py`, `lp_stills.py`). Footage predates the
  60 px icon-rail sidebar and the new logo: retake after the logo is picked. Checked: eslint, `CI=true` build, Edge at
  1400 light / dark and 400 px (no overflow, no console errors, videos play and pause off screen, posters only with
  reduced motion, sign-in backdrop images load), stills of every clip looked at.
- 2026-12-04: **Sidebar edge arrow** (user): a round 24 px button on SideBar's right edge, halfway down
  (`s.edge`, global.css `.side-bar-edge`): › expands, ‹ collapses (same as the foot's Expand / Collapse, Ctrl B).
- 2026-12-04: **Sidebar name popups** (user): while SideBar is icons only, hovering or focusing an icon (pages, the mark,
  Expand) shows its name in a small floating box beside it (`tip` state, `s.tip`, `position: fixed` because the list's
  scroll box clips overflow; role tooltip); the edge arrow always shows "Expand / Collapse (Ctrl B)". Replaces the
  native `title` tips there.
- 2026-12-04: **Areas page: By Areas | Operators** (user: "a leaderboard of operators by areas they operate across all
  provinces"; the existing Areas page took it rather than a second "Areas" tab). `components/areas/OperatorBoard.js`
  from the same `/industry/areas` answer (no new route): `rankOperators` = each operator's areas producing in their
  province's latest month, Leads (areas where it is the largest producer), provinces, production summed (each province
  at its own latest month), share, top area; ranked by areas then production (headers sort). A row opens
  `OperatorAreas` (its areas: own rate, share of the operator, share of the area, place "n of m", the area's total; a
  row opens the area, whose Back returns there). Remembered `atlas.areas.by`. DB copy: 478 operators, 51 in 2+
  provinces; Canadian Natural first (361 areas, leads 200).
- 2026-12-04: **Map page always dark** (user): HomePage's wrapper carries `nav-chrome` (tokens.css's dark colours) and
  provides `DarkZone` (`components/map/darkZone.js`); MoreDetails, WellFiles' table window, Well3DView and InfoTip put
  `nav-chrome` on their portal root inside it (`useDarkClass`), so they follow the theme elsewhere (Shared). No Light
  base map (LayerRail; a remembered "light" becomes "dark"). `cssColor(value, scope)` reads a token where it is drawn
  (the 3D scene's background).
- 2026-12-04: **Sidebar unfolds on hover** (user, replacing the edge arrow, the foot's Expand / Collapse, Ctrl B and the
  name popups): pointer over the rail (120 ms) or keyboard focus in it unfolds the list over the page; leaving (250 ms)
  or Esc / a click outside folds it (`OPEN_MS`, `CLOSE_MS`).
- 2026-12-04: **Well Rankings page** (user; Research, after Facilities, icon Trophy, `#/well-rankings`):
  `app/pages/well_rankings.py` on the map cache: producing wells (boe_day > 0, status not "injection": the producing
  injection wells are gas storage, Aitken Creek / Carrot Creek / Wayne-Rosedale, which topped the list) ranked by the
  12-mo average rate (the map's Rate), in the province / formation / field picked (options cascade, with counts; a well
  in several formations counts in each); figures wells, total, P50, top 10 share; the top `LIMIT` 1000 rows (or the
  search's matches over well, name, licence, operator, keeping their rank) with operator (+ target link), formation
  (picked, else own, else first listed: BC / SK), field, status, 12-mo and latest-month rate (each province's last
  reported month), liquids % of the 12 months' boe, 12-mo boe. Route `GET /industry/well-rankings`; page
  `pages/WellRankingsPage.js` (Province chips, Formation / Field SearchSelect, Daily / Monthly, search; a row = the
  well on the map). Tests `tests/test_well_rankings.py`. DB copy: 190,550 wells, ~0.7 s (search ~1.6 s); top Cenovus
  Hardy / Fisher thermal and Ovintiv Heritage Montney wells.
- 2026-12-04: **Subtle motion** (user: "smooth out some animations ... the side navbar ... sliding out, not popping out
  immediately"). SideBar's width eases open / shut (`transition` on `s.bar` with `--motion-slide` 200 ms, overflow hidden
  so labels are revealed as it widens); pages fade up 6 px on a switch (App.js wraps the non-home page in
  `<div className="page-enter">`, `display: contents`, so layouts are untouched); dialogs, listboxes and menus pop in
  (140 ms); the map's side panel slides in from the left, the phone sheet up. All in global.css (end of file), using the
  `translate` property so `transform` positions stay put; none with prefers-reduced-motion (`--motion-slide` 0 ms).
- 2026-12-04: **Chemicals page like the Operators page; a bigger More details window** (user). The well window is
  1560 × 960 (was 1180 × 760; Compare's stays compact). `WellChemicals.js`: job chips, a segmented `StatTiles` strip
  (figures with no value left out; the date tile `wide`, a new StatTiles tile option), then an **Ingredients** panel
  (PanelHead + row count, purpose chips, the table) beside a 320 px **Additives** panel (the pie, then Products /
  Suppliers / Ingredients / Trade secret rows, `FigureList`); the section is `bare` (MoreDetails' `Sections` draws no box
  round it). Fixed: tokens made from other tokens (`--band`, `--on-band`, `--plot`, `--frame-edge`) are declared on
  `.nav-chrome` too, else the always-dark map kept light mode's white table headers. Found, not fixed (a source change,
  offered): 295 of 6,821 BC frac jobs list every ingredient twice in `frac_chemicals`, doubling their % of fluid.
- 2026-12-05: **Code clean-up** (user: "remove all bloated code, unused code and unnecessary code"). Removed: unimported
  `HorizonBackdrop.js` (+ the `--horizon-*` tokens) and `SectionNav.js`; routes the app no longer calls (`/data/areas`,
  `/data/assets` (the Summary reads `/data/breakdowns`), `/sharing/operators` + `sharing.operators()`) and their client
  calls; `views.areaMonthly`, `format.toHeader` / `shortDateTime`, the report's unused `.markdown-content` CSS; Python
  `metrics.by_label`, `provinces.province_name`, `petrinex_reference.report_url`, `petrinex_volumes.CITATION_URL`,
  `conformed.incident_rows`, and unused imports / variables (pyflakes); ~20 exports used only in their own file are plain
  module code now. global.css held a whole block twice and two Frames blocks (the older, later one overriding the panel
  look's): merged into one block holding the values that applied, so nothing moved (computed styles of every element
  compared before / after on 9 pages, 2 themes, desktop and phone). test_gold now tests `/data/breakdowns`. Checked:
  395 tests pass (only the data-age test fails), eslint and build clean. Kept on purpose: pytest fixture imports,
  `update_log`'s `get_engine` (noqa), the `pyodbc` probe, test-only helpers in the sources.
