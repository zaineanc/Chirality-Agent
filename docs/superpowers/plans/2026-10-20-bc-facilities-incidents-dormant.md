# BC Facilities, Facility Production, Incidents and Dormant Wells Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add British Columbia's facility list, production per facility, pipeline incidents and dormant wells to Atlas,
shown in the same places as Alberta's (report evidence, summaries, Incidents page, Data overview, Acquisitions).

**Architecture:** Incidents and inactive wells get **conformed tables** (the user approved "one shared table per kind of
data", 2026-10-20): `incident_events` and `inactive_well_events`, rebuilt by `build_conformed()` (new
`backend/pipeline/conformed.py`) after the sources and company groups and before gold, from each source's own table:
AER's `incidents` / `inactive_wells` (unchanged: they stay AER's detail tables, written exactly as today) and BC's new
`bc_incidents` / `bc_dormant_wells`. Every reader of incidents or inactive wells (report evidence, operator summary,
monthly series, the Incidents page) switches to the conformed tables, so no reader branches by province; extras only one
source has stay in its detail table (the Incidents page joins AER's). The facility list (`facindex.csv`) and facility
production (`f_receipt.csv`) come from files `BCERSource` already downloads: silver `bc_facilities`, and BC rows in the
shared `facility_volumes` / `volume_facilities` (province-scoped; Petrinex replaces only its own month × province and
facility IDs). Incidents and dormant wells are two new downloads in a new source `BCERRegistersSource` (`bcer_registers`,
right after `bcer`); their operator names are linked to BA codes through `company_links`.

**Tech Stack:** Python, pandas, requests, SQLAlchemy Core, SQLite (SQL Server portable), React (CRA), pytest.

**Spec:** none: the user asked for "the incident report for BC, a facility list and production per facility and inactive
wells", "mixed into the same places" as Alberta, and skipped the remaining questions (2026-10-20). The source research
(fetched 2026-10-20) is in this plan's Decisions.

## Decisions (from the research, 2026-10-20)

| Request | Source used | Rows | Not used, and why |
|---|---|---|---|
| Facility list | `facindex.csv` (already downloaded): Facility Code (8 digits), Name, Type (text), Operator Code (= clients.csv Client Id), Location, Class Code, Compressor Power, Date Status, Operations Effective / Termination Date | 24,150 | Facility Inventory APEX export (6,148, names only), PASR layer (names only), plant capacities (135 plants; later) |
| Production per facility | `f_receipt.csv` (already downloaded): per facility × month Gas / Oil / Water Prod Vol, Flared, Vented | 193,000 (3,359 facilities) | — facility gas = 98.9–99.8% of well gas, oil equal (checked 2024-12, 2025-08, 2026-08); no condensate column; lease fuel unreliable (not loaded, as before) |
| Incidents | BCER "Incidents in BC" feature service `https://geoweb-ags.bc-er.ca/arcgis/rest/services/OPERATIONAL/INCIDENT_LOCATION_PT/FeatureServer/0/query` (JSON, ≤ 2,000 a call): INCIDENT_ID, SITE_TYPE, PERMIT_HOLDER (name), INCIDENT_DATE (epoch ms), SPILL_FLAG, SPILL_PRODUCT, SPILL_VOLUME_M3, SPILL_VOLUME_STATUS, CAUSE, CAUSE_DESCRIPTION, point | 484 (2009-02 → 2026-06), **pipelines only**, nightly | BC Dangerous Goods Incident Reports (no operator column; "Access Only" licence); CER pipeline incidents (federally regulated lines, mostly midstream; can be added later) |
| Inactive wells | BCER Dormant Well Population CSV `https://reports.bc-er.ca/ogc/f?p=200:81::CSV`: WA Number, Operator Name, Well Name, Current Status, Ops/Fluid Type, Field, Last Active Production Year, Site Dormancy Status/Year/Type/Date, Well Dormancy Date, the three stage gates (decommissioning, assessment, restoration), COR flag, Priority Site Designation Date | 10,523 | "Inactive Wells" report (login required); Alberta's Directive 013 has no BC twin: **dormant** (BC Dormancy and Shutdown Regulation, 5 years without activity) is labelled as such, never called "inactive" |

- Conformed tables (Tasks 1–2) come first and must reproduce Alberta exactly; BC rows enter them in Task 5. Moving AER's
  loader onto the pipeline contract is NOT needed and stays a separate cleanup.
- Incident and dormant operators are names only: linked to BA codes by `companies.ba_code_index()` exact names into
  `company_links` (source `bcer_registers`, method as GHGRP's), read back with `_published_names`-style lookups.
- BC facility production is credited to the facility's operator of that month (the flaring rule: start ≤ month < end);
  BC totals in `volumes` stay by each well's current operator, so BC facility panels needn't sum exactly to BC totals.
- Licences: the feature service and Hub datasets are under the BCER Open Data Licence; the APEX report and iris files
  under the Data Centre terms. Internal use (the user's decision for BCER, 2026-10-19).

## Global Constraints

- Work in the worktree `.claude/worktrees/bc-registers` (branch `bc-registers`); never touch the main checkout. Tests and
  real checks run with `DATABASE_URL=sqlite:///C:/Users/ZaineAncheta/AppData/Local/Temp/claude/c--Users-ZaineAncheta-Documents-VSCode-Chirality-Agent/74196641-cbcf-4e98-8ee2-064eac65ba5a/scratchpad/bc_db2/metafor_copy.db`;
  new db.py tables are created in that copy only.
- No column change to an existing silver/downloaded table (`incidents`, `inactive_wells`, `petrinex_facilities`,
  `facility_volumes`, `volume_facilities`, `volumes` keep their columns); new tables only. Gold tables may gain columns.
- AB/SK results unchanged: evidence + summary baseline (`evidence_baseline.py`, fixed date) after each task; allowed
  differences named per task. One LLM request per report; no LLM or email in tests. SQL portable.
- `bcer.rules_version` 9 → 10 (facility list + facility volumes); `bcer_registers.rules_version` starts at 1.
- Lean UI: no explanatory text added.

## Review Focus

1. A Petrinex month refresh must leave BC rows in `facility_volumes` / `volume_facilities` (scoped by province and by
   facility ID) — Task 2 test `test_bc_facility_volumes_survive_a_petrinex_month`.
2. An incident or dormant operator name with no exact BA-code match stays in the table with no link (counted by a warn
   check), never dropped — Task 3 test `test_bc_registers_keep_unlinked_names`.
3. The dormant CSV's dates (`31-DEC-2018`) and the feature service's epoch-ms dates parse to ISO; empty → None —
   Task 3 test `test_bc_registers_dates`.
4. The feature service pages (exceededTransferLimit) — Task 3 test `test_bc_incidents_follow_pages`.
5. A group with no BC code reads exactly as before (baselines; Task 4/5 tests `..._empty_without_bc_codes`).

---

### Task 1: Conformed incidents (Alberta only first, proven identical)

**Files:** create `backend/pipeline/conformed.py` (`build_conformed()`; `incident_events`: key `source String(20)` +
`incident_id String(30)`, `province String(2)`, `date String(10)`, `operator_ba String(10)` (nullable: an unlinked BC
name), `operator_name String(200)`, `site_type String(60)` (AER `source`, BC `SITE_TYPE`), `cause_category String(60)`,
`cause String(400)`, `failure_type String(60)`, `substance String(60)`, `volume_released Float`, `volume_unit String(20)`,
`latitude Float`, `longitude Float`, `location String(30)`; AER rows = a projection of `incidents`, same values),
`backend/db.py`, `backend/db_tables.py`, `backend/pipeline/update.py` (call after `build_companies`, own try/except +
`alerts.record`, before gold), readers switched to `incident_events`: `backend/incident_log.py` (AER detail columns joined
from `incidents` by incident number), `backend/report/sections/aer.py` (releases), `backend/pipeline/gold/operator_summary.py`
(incident columns, `_release_counts`, `_group_top_values`), `backend/pipeline/gold/monthly.py` (releases), tests' fixtures.

- [x] Tests first: `test_conformed_incidents_project_aer_rows` (every AER row, same values), `test_readers_use_conformed_incidents`
  (a row only in `incident_events` reaches the log, the evidence and the summary).
- [x] Implement; full suite; real: `incident_events` = 79,110 AER rows; evidence + summaries + Incidents page (79,110) identical to
  the pre-branch baseline; monthly series identical.
- [x] Commit `feat: conformed incidents table`

### Task 2: Conformed inactive wells (Alberta only first, proven identical)

**Files:** `backend/pipeline/conformed.py` (`inactive_well_events`: key `source` + `well_id String(30)` (AER licence
number, BC WA number), `province`, `operator_ba`, `operator_name`, `definition String(40)` ("AER Directive 013 inactive" /
"BCER dormant"), `status String(40)`, `inactive_date String(10)`, `risk_class String(20)`, `compliance_status String(30)`,
`stage String(40)`), readers switched: `report/sections/aer.py` (inactive section), `operator_summary.py` (inactive
columns count only `definition` = AER's; new gold column `dormant_wells` counts BCER's), tests.

- [ ] Tests first: `test_conformed_inactive_projects_aer_rows`, `test_inactive_readers_use_conformed_table`.
- [ ] Implement; full suite; real: 77,047 AER rows; evidence + summaries identical to the pre-branch baseline.
- [ ] Commit `feat: conformed inactive wells table`

### Task 3: BC facility list

**Files:** `backend/db.py` (silver `bc_facilities`: `facility_id String(12)` key "BC"+8, `facility_name String(150)`,
`facility_type String(60)` (text), `class_code String(4)`, `operator_ba String(10)`, `status String(20)`,
`location String(30)`, `ops_effective String(10)`, `ops_terminated String(10)`, `compressor_kw Float`),
`backend/db_tables.py`, `backend/pipeline/sources/bcer.py` (`_facilities(facindex)`, `MEMBERS` facindex columns, rules 10),
`backend/report/sections/petrinex.py` (`_facility_evidence`: BC facilities counted too; the counts line names BC;
water handling for BC = types in `BC_WATER_TYPES = ("Disposal Station", "Water Hub")` — check the real type list first),
`backend/pipeline/gold/operator_summary.py` (facility count columns include BC facilities of BC codes),
tests in `tests/test_bc.py`, `tests/test_report.py`.

- [ ] Tests first: `test_bc_facility_list_loaded` (codes, operator BC00010, ISO dates, status), `test_bc_facilities_in_facility_evidence`
  (a BC code's facilities counted by type/status, cited BCER-n, AB-only group unchanged), `test_bc_facilities_in_summary`.
- [ ] Implement; full suite; real: 24,150 BC facilities, operators all `BC…`; baseline: AB/SK-only targets identical.
- [ ] Commit `feat: BC facility list`

### Task 4: BC production per facility

**Files:** `backend/pipeline/sources/bcer.py` (`_facility_volumes(drill, facindex, operators)` → `facility_volumes` rows from
2022-01: PROD GAS / OIL / WATER, FLARE GAS, VENT GAS, zeros dropped, capped at production's latest month, operator of the
month; `volume_facilities` rows for BC facilities with rows: `facility_type` None, `subtype_desc` = facindex type,
`facility_name`, `location`, `township`/`range_number`/`meridian` parsed from a DLS location ("DLS 16-12-084-14" →
township 084, range 14, meridian W6), else None; `last_month`), tests.

- [ ] Tests first: `test_bc_facility_volumes_by_operator_of_the_month`, `test_bc_facility_volumes_survive_a_petrinex_month`
  (save an AB month with `petrinex_volumes.save_month` after the BC load: BC rows unchanged).
- [ ] Implement; full suite; real: BC facility gas 2025-08 = 6,643,571 (vs well gas 6,664,364); the Data overview's
  by-facility-type and by-area breakdowns return BC rows for a BC-heavy target; the Acquisitions page compares BC moves
  (record the count of BC moves compared). Baseline: evidence unchanged for all targets (facility_volumes isn't read by
  the report).
- [ ] Commit `feat: BC production per facility`

### Task 5: BCER registers source (incidents, dormant wells) into the conformed tables

**Files:** create `backend/pipeline/sources/bcer_registers.py` (`BCERRegistersSource`, key `bcer_registers`, name "BC
Energy Regulator incidents and dormant wells", `provinces = None`, `fetch` = the feature service (paged, epoch-ms) + the
APEX CSV (fingerprint; send the descriptive User-Agent), `to_silver` → `bc_incidents` (`incident_id String(20)` key,
`date String(10)`, `site_type String(20)`, `permit_holder String(150)`, `spill String(3)`, `product String(60)`,
`volume_m3 Float`, `volume_status String(40)`, `cause String(60)`, `cause_description String(400)`, `latitude Float`,
`longitude Float`) and `bc_dormant_wells` (`wa_num String(10)` key, `operator_name String(150)`, `well_name String(100)`,
`status String(8)`, `ops_type String(8)`, `fluid_type String(8)`, `field String(60)`, `last_production_year String(4)`,
`dormancy_status String(20)`, `dormancy_type String(4)`, `dormancy_date String(10)`, `well_dormancy_date String(10)`,
`decommissioned String(1)`, `assessed String(1)`, `restored String(1)`, `priority_site_date String(10)`); links = both
name columns via `companies.ba_code_index()`), `backend/pipeline/sources/__init__.py` (after `BCERSource()`),
`backend/db.py`, `backend/db_tables.py`, checks (min rows 400 / 9,000; unique keys; share linked warn), tests.

- [ ] Tests first: `test_bc_incidents_follow_pages`, `test_bc_registers_dates`, `test_bc_registers_keep_unlinked_names`,
  `test_bc_registers_link_names_to_bc_codes`.
- [ ] (Amended 2026-10-20 by `2026-10-20-bc-map.md`: run before Task 2, so the `inactive_well_events` part below waits for
  Task 2; the feature service query uses `outSR=4326`.) `build_conformed()` adds BC rows: `incident_events` (source `bcer`, province BC, operator_ba = the name's linked
  code, else None; site type, CAUSE as category, CAUSE_DESCRIPTION as cause, product, m³, lat/long) and
  `inactive_well_events` (source `bcer`, definition "BCER dormant", status = Current Status, inactive date = Well Dormancy
  Date, stage = the furthest completed stage gate). Test `test_conformed_tables_include_bc_rows`.
- [ ] Implement; full suite; real: 484 incidents, 10,523 dormant wells; share of each linked to a BA code recorded.
- [ ] Commit `feat: BC incidents and dormant wells source`

### Task 6: BC incidents and dormant wells where Alberta's appear

The readers already read the conformed tables (Tasks 1–2); this task makes BC rows read correctly there.
**Files:** `backend/incident_log.py` (BC rows: jurisdiction "British Columbia", AER-only columns blank, the target filter
uses the group's codes), `backend/report/sections/aer.py` (releases: a group's BC pipeline incidents get their own line
and citation `BCER-INCIDENTS-n` (feature service URL), never added to AER's counts; inactive: a "British Columbia
dormant wells (BCER Dormancy and Shutdown Regulation, not Alberta's inactive list)" line cited `BCER-DORMANT-n`),
`backend/pipeline/gold/operator_summary.py` + `db.py` gold columns `bc_pipeline_incidents_5y` and `dormant_wells`
(per code, summed per group; AER incident and inactive columns keep counting AER rows only), tests.

- [ ] Tests first: `test_incident_log_includes_bc_pipeline_incidents`, `test_bc_incidents_in_release_evidence`,
  `test_bc_dormant_wells_in_inactive_evidence`, `test_bc_evidence_empty_without_bc_codes`.
- [ ] Implement; full suite; build clean; real: the Incidents page's All operators count = 79,110 + 484; a BC-heavy
  target lists its BC incidents and dormant wells. Baseline: only groups with linked BC rows change, only by the new
  lines/columns.
- [ ] Commit `feat: BC incidents and dormant wells in the log, report and summaries`

### Task 7: Sources page, docs, proof

- [ ] `frontend/src/constants/sources.js` (BCER entry: facility list, facility production, incidents (pipelines only),
  dormant wells; files list gains the two new URLs; `NOT_COVERED`/`BRIEF` updated: BC well/facility spills still missing;
  integrity partial for BC), `backend/report/prompt.py` `NOT_IN_DATA` (BC spills at wells and facilities; BC inactive wells
  as Alberta defines them), CLAUDE.md (BC entry, scope line, licence note), README (BCER section + tests table).
- [ ] Full suite on the copy, `CI=true` build, whole-branch baseline vs the pre-branch baseline, dev-server check of the
  Incidents page and Data overview for a BC-heavy target (Edge, 1400/420 px).
- [ ] Commit `docs: BC facilities, incidents and dormant wells`
