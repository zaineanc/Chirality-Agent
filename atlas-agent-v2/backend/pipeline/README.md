# What an update does

`update_all_sources()` in `run_update.py` (menu 3, 4, the app's Update) runs every step below **in order, in one
process**, so the database only ever has one writer. **A failing step never stops the update**: it is recorded with
an error code (`core/alerts.py`), keeps its previous data (its write is one transaction that never committed), and the
next step runs. The run ends with every failure listed. Paths are under `backend/`.

**The log** (`step_log.py`): one layout for every step and source. The plan first ("==== Update started ...: N steps
====" and every step numbered); each step opens with "---- [n/N] <step> ----"; **every line inside a step starts with
the name of the source or step it is about**, the name the update log, the error report and menu 4 use
(`petrinex_volumetric_sk`, `aer_incidents`, `bcer`, `operator_summary`...):

    ---- [5/18] Alberta (AER) ----
      aer_well_licences: unchanged, 512,345 rows, 3 s
      aer_spatial: checks 9 passed, 1 warned, 0 failed
      aer_spatial:   warn  wells without coordinates = 12 (...)
      aer_spatial: updated, 1,234,567 rows, 41 s
      aer_frac: FAILED [E104], kept the previous data: ...
    [5/18] Alberta (AER): done with failures (aer_frac) in 1:02, 4:10 so far

A source's result is new, updated or unchanged (then its rows and seconds); a step after the sources says what it
built. The run is over at "==== Update finished HH:MM after m:ss: ... ====", followed by the failures with their codes
and what to do. The plan, the step headings and the terminal's progress bar share one list (`run_update._plan`).

## The order

The sources follow the data: Petrinex first (its lists name every Alberta and Saskatchewan operator), then each
province's regulator (Alberta, Saskatchewan, British Columbia), then the federal sources and land; everything built
from them follows. The source steps are `step1_sources.SOURCE_STEPS`; what has to come before what is noted there.

| # | Step | Code | Writes |
|---|---|---|---|
| 1 | Petrinex reference lists (the BA and Facility ID PDFs, read into rows) | `step1_sources/petrinex_reference.py` | `petrinex_ba`, `petrinex_facilities` |
| 2-3 | Petrinex monthly volumes, Alberta then Saskatchewan (missing months + the last 12, since Petrinex revises them) | `step1_sources/petrinex_volumes.py` | `volumes`, `facility_volumes`, `volume_facilities`, `well_production`, `water_movements` (water REC / DISP rows with From/To, lake; own `loads` manifest, so a stored month without it is downloaded again once) |
| 4 | Petrinex lists: business associates, facility operator history, well infrastructure | pipeline sources | see below |
| 5 | Alberta (AER): the AER snapshots (licences, releases, inactive wells; skipped when unchanged), then locations, frac, frac water | `step1_sources/aer.py`, pipeline sources | `well_licences`, `incidents`, `inactive_wells`; see below |
| 6 | Saskatchewan: well, incident and pipeline locations | pipeline source | see below |
| 7 | British Columbia (BCER): volumes, wells, drilling, completions, registers, frac, well detail | pipeline sources | see below |
| 8 | Federal: GHGRP, grants (both link names through BC volume names, so after BCER) | pipeline sources | see below |
| 9 | Land: land sales and mineral rights, AB, SK, BC; then roads (NRN) and lakes / rivers (CanVec), downloaded once a year (~700 MB) | pipeline sources | see below |
| 10 | Company groups | `step2_companies/company_ids.py` | `companies`, `company_identifiers` |
| 11 | Company link suggestions (never applied) | `step2_companies/company_candidates.py` | `data/company_candidates.csv` |
| 12 | Conformed tables: every province in one shape | `step3_conformed/conformed.py`, `conformed_map.py` | `incident_events`, `well_locations`, `facility_locations`, `pipeline_segments`, `inactive_well_events`, `frac_water` (`conformed_water.py`: AB water sources + BC frac treatments in one kind vocabulary, AB haul km) |
| 13 | Facility transfers, then operator and company summaries, then water routes (each frac well's haul by road and its nearest known source, ~4 min) | `step4_summaries/` | `facility_transfers`, `well_transfers`, `transfer_pipelines` (the Transfers page's wells and pipelines), `operator_summary`, `company_summary`, `operator_numbers`, `water_routes` |
| 14 | Each target's monthly series | `step5_monthly/monthly.py` | `target_monthly` |
| 15 | SQLite statistics, once every table is written; then `tidy()`: the WAL file emptied, the file compacted when 10%+ is unused | `db/` | |
| 16 | The Exports page's files (gzipped CSVs + `manifest.json`; completions, land and transfer wells in `completions.py`) | `step6_exports/exports.py` | `data/exports/latest/` |
| 17 | Map cache | `app/pages/map_data.py prepare()` | `data/cache/map.pkl` + `.npy` |
| 18 | The health check (a fail = E302) | `db/health.py` | `quality_checks` (`db_health`) |

The Petrinex lists and volumes and the AER snapshots are older loaders that download and store in one go (no bronze
copy). Petrinex months download 3 at a time (`DOWNLOAD_WORKERS`, up to 4 ahead) and are saved one at a time in order.
Volumes go to Parquet through `db/volume_store.py`; every other write is SQLAlchemy Core, delete-then-insert in
one transaction.

**Skipping the rebuild.** Steps 10-17 build from what is stored. When everything they read is the same as for the last
update that built them all (every source's `loads` records, `reference/*.csv`, the target list and the `backend/` code;
`run_update._inputs`), they are skipped and only the health check runs. A failed build is never the reference.
**Timings:** each step's seconds are kept with the run (`update_runs.steps`); the log ends with the three slowest.

## The pipeline source contract (steps 4-9)

A source is a `PipelineSource` (`common/base.py`) with `fetch`, `to_silver` and `checks`. `common/runner.py` runs each:

1. **Fetch** (`common/bronze.py`): GET / POST, 2 attempts, Atlas's User-Agent, `If-Modified-Since` where the site
   supports it (a 304 = unchanged).
2. **Bronze**: the file saved as `data/bronze/<source>/<file>` with its SHA-256 in `bronze_files` (latest copy only);
   text files (CSV, JSON, XML...) gzipped as `<file>.gz`, `bronze.read()` gives back the bytes as downloaded.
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
| `petrinex_business_associates` (AB, SK) | Business Associate zips | `business_associates` |
| `petrinex_operator_history` (AB, SK) | Facility Operator History zips | `facility_operator_history` |
| `petrinex_well_infrastructure` (AB, SK) | Well Infrastructure zips | `well_infrastructure` |
| `aer_spatial` | ST37 wells, ST102 facilities, release points, pipelines | `ab_well_locations`, `ab_facility_locations`, `ab_release_locations`, `ab_pipelines` |
| `aer_frac` | AER SummaryChemical-WaterUse.csv | `aer_frac_disclosures`, `frac_chemicals` (AB) |
| `aer_frac_water` | AER WaterSourceData.csv | `aer_frac_water_sources` (licence by UWI from the AER disclosures, so after `aer_frac`) |
| `aer_disposal_wells` | AER ActiveDisposalWellList.xlsx | `ab_disposal_wells` (as filed) |
| `sk_energy` | Saskatchewan's ArcGIS layers | `sk_well_locations`, `sk_incidents`, `sk_pipelines` |
| `bcer` (BC) | BCER `prod_csv.zip`, `drill_csv.zip`, `facindex.csv` | BC rows of `volumes`, `well_infrastructure`, `facility_operator_history`, `business_associates`, `facility_volumes`; `bc_well_production`, `bc_well_injection`, `bc_completions`, `bc_frac_stages`, `bc_well_metrics`, `bc_casings`, `bc_codes`, `bc_well_locations`, `bc_facilities` |
| `bcer_registers` | Pipeline incidents, dormant wells, pipeline segments | `bc_incidents`, `bc_dormant_wells`, `bc_pipelines` |
| `bcer_frac` | BCER FracFocus export | `bcer_frac_disclosures`, `frac_chemicals` (BC) |
| `bcer_well_detail` | BCER drill_csv.zip (own copy) + IRIS hydraulic_fracture_csv.zip | 16 as-filed `bc_*` tables (`db/tables_well_detail.py` FILED): frac treatments, perforations, completion / workover events, status histories, tests, pay zones, cores, plugs, fluid analyses, logs |
| `bc_water_permits` | BCGW layer OG_WATER_SOURCE_PERMIT_SP (map service) | `bc_water_permits` (internal: Access Only) |
| `nrn_roads` | Statistics Canada NRN GeoPackage per province (yearly) | `road_nodes`, `road_edges` (a graph: junctions and the km between) |
| `canvec_hydro` | NRCan CanVec 1:250,000 Hydro shapefiles per province (yearly) | `water_bodies` (permanent lakes 0.01 km²+ and rivers, simplified paths; no names in the files) |
| `ghgrp` | ECCC Data Mart CSVs | `ghgrp_emissions`, `ghgrp_sources` |
| `federal_grants` | open.canada.ca datastore (one query for every operator name) | `federal_grants` |
| `ab_land_sales`, `sk_land_sales`, `bc_land_sales` | Alberta Energy notices + results; SK dispositions; BC shapefiles | `land_sale_parcels` |
| `ab_rights`, `sk_rights`, `bc_rights` | AB P&NG agreement layer; every SK disposition; BC tenure registry extract (drawn on the NTS / DLS grid, after `bcer`) | `mineral_rights` (by province) |

## Gold rules worth knowing

- **Company groups** (step 10): confirmed rows of `reference/company_review.csv` first (subsidiary, successor, alias);
  then Saskatchewan's official amalgamations; then an SK or BC code whose cleaned name equals exactly one Alberta
  reporter's. A child confirmed under two parents gets neither; a parent cycle fails the step.
- **Transfers** (step 13): an operator change between consecutive months is a move, grouped by month × seller × buyer:
  `merger` (successor in the buyer's group, or AMALGAMATED within 6 months with at least half its moves to that buyer),
  `internal` (same group; left out of the counts) or `asset transfer`. 10+ facilities at once = a deal.
- **Water routes** (step 13, `water_routes.py`): road km = shortest NRN path (scipy) + the straight walk from each end
  to its nearest road node; a place over 25 km from any road gets none; searches stop at 300 km. "Nearest known source"
  = the closest by road of every AB filed source point of the last 5 years (recycled water left out) or BC water use
  permit in force then; not necessarily open to the operator.
- **Summaries** (step 13): each source totalled **per BA code first, then joined on the code** (never row to row, which
  would multiply totals); group sums recompute ratios. `operator_numbers` are assigned once, never reused.

## The update log

`update_log.py` records each run around the steps (even a failed one): every source in `update_log.SOURCES` is
changed (rows before / after, new months), unchanged or failed, kept in `update_runs` / `update_log` and never
overwritten. A source past 1.5 × its usual rhythm is overdue. `GET /updates` feeds the bell's "What's new" and the
Sources page's history; menu 4 retries failed and unchecked sources.

## Order to keep

- BCER first among the pipeline sources: later name links use BC volume names.
- Petrinex volumes before the pipeline sources: name links and the grants query use their names.
- Company groups after every source, before gold.
