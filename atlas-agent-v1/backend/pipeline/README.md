# What an update does

`update_all_sources()` in `run_update.py` (menu 3, 10, the app's Update) runs every step below **in order, in one
process**, so the database only ever has one writer. **A failing step never stops the update**: it is recorded with
an error code (`core/alerts.py`), keeps its previous data (its write is one transaction that never committed), and the
next step runs. The run ends with every failure listed. Paths are under `backend/`.

**The log** (`step_log.py`): the plan first ("Update started ..., N steps" and every step numbered), then each step's
"[n/N] <step>: started" and "finished in m:ss (m:ss so far)" or "finished WITH FAILURES (<keys>)"; inside steps 4 and 5
each source prints "i/n <name>: finished, updated | unchanged (nothing new) | loaded for the first time" or
"FAILED [code]". The run is over at "==== Update finished at HH:MM after m:ss: ... ====". The plan, the step lines and
the terminal's progress bar share one list (`run_update._plan`).

## The order

| # | Step | Code | Writes |
|---|---|---|---|
| 1 | Petrinex reference lists (the BA and Facility ID PDFs, read into rows) | `step1_sources/petrinex_reference.py` | `petrinex_ba`, `petrinex_facilities` |
| 2 | (removed 2026-11-30: the AER in-situ decks, which only fed the LLM report) | | |
| 3 | Petrinex monthly volumes, AB then SK (missing months + the last 12, since Petrinex revises them) | `step1_sources/petrinex_volumes.py` | `volumes`, `facility_volumes`, `volume_facilities`, `well_production` |
| 4 | AER snapshots (licences, releases, inactive wells; skipped when unchanged) | `step1_sources/aer.py` | `well_licences`, `incidents`, `inactive_wells` |
| 5 | Pipeline sources, in `SOURCES` order (below) | `step1_sources/*`, `common/runner.py` | their silver tables |
| 6 | Company groups | `step2_companies/company_ids.py` | `companies`, `company_identifiers` |
| 7 | Conformed tables: every province in one shape | `step3_conformed/conformed.py`, `conformed_map.py` | `incident_events`, `well_locations`, `facility_locations`, `pipeline_segments`, `inactive_well_events` |
| 8 | Facility transfers, then operator and company summaries | `step4_summaries/` | `facility_transfers`, `well_transfers`, `transfer_pipelines` (the Transfers page's wells and pipelines), `operator_summary`, `company_summary`, `operator_numbers` |
| 9 | Each target's monthly series | `step5_monthly/monthly.py` | `target_monthly` |
| 10 | The Exports page's files (gzipped CSVs + `manifest.json`; completions, land and transfer wells in `completions.py`) | `step6_exports/exports.py` | `data/exports/latest/` |
| 11 | Map cache | `app/pages/map_data.py prepare()` | `data/cache/map.pkl` + `.npy` |
| 12 | Company link suggestions (never applied) | `step2_companies/company_candidates.py` | `data/company_candidates.csv` |
| 13 | SQLite statistics, then the health check (a fail = E302) | `db/`, `db/health.py` | `quality_checks` (`db_health`) |

Steps 1–4 are older loaders that download and store in one go (no bronze copy). Volumes go to Parquet through
`db/volume_store.py`; every other write is SQLAlchemy Core, delete-then-insert in one transaction.

## The pipeline source contract (step 5)

A source is a `PipelineSource` (`common/base.py`) with `fetch`, `to_silver` and `checks`. `common/runner.py` runs each:

1. **Fetch** (`common/bronze.py`): GET / POST, 2 attempts, Atlas's User-Agent, `If-Modified-Since` where the site
   supports it (a 304 = unchanged).
2. **Bronze**: the file saved as `data/bronze/<source>/<file>` with its SHA-256 in `bronze_files` (latest copy only).
3. **Skip** when no file changed and the fingerprint (file hashes + `rules_version`) matches the last load. Bump
   `rules_version` when the cleaning changes: it rebuilds from bronze without downloading.
4. **Clean** (`to_silver`): the silver tables plus company name links.
5. **Check** (`common/quality.py`, saved to `quality_checks`): a `fail` stops the source (E201), keeping the old silver
   and the new bronze; a `warn` is only recorded.
6. **Replace** (`common/silver.py`), one transaction: each table's rows (only the source's provinces when it declares
   `provinces`), its `company_links` and its `loads` row. Tables several sources share by province
   (`well_infrastructure`, `facility_operator_history`, `business_associates`, `volumes`) can't change columns
   automatically: drop them by hand and bump every writer's `rules_version`.

**Name links** (`common/companies.py`): a published name joins a BA code **only on an exact cleaned name** (upper case,
"&" → AND, punctuation and legal words removed), from AB, then SK, then BC volume names, then ACTIVE BA-list names. A
name two codes share is left out; nothing is guessed.

| Source (key) | Downloads | Silver tables |
|---|---|---|
| `bcer` (BC) | BCER `prod_csv.zip`, `drill_csv.zip`, `facindex.csv` | BC rows of `volumes`, `well_infrastructure`, `facility_operator_history`, `business_associates`, `facility_volumes`; `bc_well_production`, `bc_well_injection`, `bc_completions`, `bc_frac_stages`, `bc_well_metrics`, `bc_casings`, `bc_codes`, `bc_well_locations`, `bc_facilities` |
| `bcer_registers` | Pipeline incidents, dormant wells, pipeline segments | `bc_incidents`, `bc_dormant_wells`, `bc_pipelines` |
| `aer_spatial` | ST37 wells, ST102 facilities, release points, pipelines | `ab_well_locations`, `ab_facility_locations`, `ab_release_locations`, `ab_pipelines` |
| `sk_energy` | Saskatchewan's ArcGIS layers | `sk_well_locations`, `sk_incidents`, `sk_pipelines` |
| `ghgrp` | ECCC Data Mart CSVs | `ghgrp_emissions`, `ghgrp_sources` |
| `federal_grants` | open.canada.ca datastore (one query for every operator name) | `federal_grants` |
| `petrinex_operator_history` (AB, SK) | Facility Operator History zips | `facility_operator_history` |
| `petrinex_business_associates` (AB, SK) | Business Associate zips | `business_associates` |
| `petrinex_well_infrastructure` (AB, SK) | Well Infrastructure zips | `well_infrastructure` |
| `aer_frac`, `bcer_frac` | AER SummaryChemical-WaterUse.csv; BCER FracFocus export | `aer_frac_disclosures`, `bcer_frac_disclosures`, `frac_chemicals` (by province) |
| `bcer_well_detail` | BCER drill_csv.zip (own copy) + IRIS hydraulic_fracture_csv.zip | 16 as-filed `bc_*` tables (`db/tables_well_detail.py` FILED): frac treatments, perforations, completion / workover events, status histories, tests, pay zones, cores, plugs, fluid analyses, logs |
| `aer_frac_water` | AER WaterSourceData.csv | `aer_frac_water_sources` (licence by UWI from the AER disclosures) |
| `ab_land_sales`, `sk_land_sales`, `bc_land_sales` | Alberta Energy notices + results; SK dispositions; BC shapefiles | `land_sale_parcels` |
| `ab_rights`, `sk_rights`, `bc_rights` | AB P&NG agreement layer; every SK disposition; BC tenure registry extract (drawn on the NTS / DLS grid, after `bcer`) | `mineral_rights` (by province) |

## Gold rules worth knowing

- **Company groups** (step 6): confirmed rows of `reference/company_review.csv` first (subsidiary, successor, alias);
  then Saskatchewan's official amalgamations; then an SK or BC code whose cleaned name equals exactly one Alberta
  reporter's. A child confirmed under two parents gets neither; a parent cycle fails the step.
- **Transfers** (step 8): an operator change between consecutive months is a move, grouped by month × seller × buyer:
  `merger` (successor in the buyer's group, or AMALGAMATED within 6 months with at least half its moves to that buyer),
  `internal` (same group; left out of the counts) or `asset transfer`. 10+ facilities at once = a deal.
- **Summaries** (step 8): each source totalled **per BA code first, then joined on the code** (never row to row, which
  would multiply totals); group sums recompute ratios. `operator_numbers` are assigned once, never reused.

## The update log

`update_log.py` records each run around the steps (even a failed one): every source in `update_log.SOURCES` is
changed (rows before / after, new months), unchanged or failed, kept in `update_runs` / `update_log` and never
overwritten. A source past 1.5 × its usual rhythm is overdue. `GET /updates` feeds the bell's "What's new" and the
Sources page's history; menu 10 retries failed and unchecked sources.

## Order to keep

- BCER first among the pipeline sources: later name links use BC volume names.
- Petrinex volumes before the pipeline sources: name links and the grants query use their names.
- Company groups after every source, before gold.
