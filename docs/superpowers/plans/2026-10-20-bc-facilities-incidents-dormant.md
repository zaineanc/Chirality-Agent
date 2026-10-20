# BC Facilities, Facility Production, Incidents and Dormant Wells Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add British Columbia's facility list, production per facility, pipeline incidents and dormant wells to Atlas,
shown in the same places as Alberta's (report evidence, summaries, Incidents page, Data overview, Acquisitions).

**Architecture:** The facility list (`facindex.csv`) and facility production (`f_receipt.csv`) come from files the
existing `BCERSource` already downloads: a new silver table `bc_facilities`, and BC rows in the shared
`facility_volumes` / `volume_facilities` tables (province-scoped; Petrinex replaces only its own month × province and
facility IDs). Incidents and dormant wells are two new downloads in a new pipeline source `BCERRegistersSource` (key
`bcer_registers`, runs right after `bcer`), stored in new silver tables `bc_incidents` and `bc_dormant_wells`, with their
operator names linked to BA codes through `company_links` (the GHGRP/grants mechanism). Readers union BC with Alberta.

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

### Task 1: BC facility list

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

### Task 2: BC production per facility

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

### Task 3: BCER registers source (incidents, dormant wells)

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
- [ ] Implement; full suite; real: 484 incidents, 10,523 dormant wells; share of each linked to a BA code recorded.
- [ ] Commit `feat: BC incidents and dormant wells source`

### Task 4: BC incidents in the Incidents page, report and summaries

**Files:** `backend/incident_log.py` (BC rows mixed in: date, incident id, licensee = permit holder, BA code + group from
the link, source = site type, cause category = CAUSE, cause = CAUSE_DESCRIPTION, substance = product, released m³,
jurisdiction "British Columbia"; other columns blank; the target filter uses the group's codes), `backend/report/sections/aer.py`
(the releases section adds one BC line for groups with linked BC incidents: count over 5 years, spills, m³ released, top
causes; cited `BCER-INCIDENTS-n` with the feature service URL), `backend/pipeline/gold/operator_summary.py` + `db.py`
gold columns `bc_pipeline_incidents_5y` (per code and summed per group), the frontend Incidents page only if its columns
need a value it lacks, tests.

- [ ] Tests first: `test_incident_log_includes_bc_pipeline_incidents`, `test_bc_incidents_in_release_evidence`,
  `test_bc_incident_evidence_empty_without_bc_codes`.
- [ ] Implement; full suite; build clean; real: the Incidents page's All operators count = 79,110 + 484; a BC-heavy
  target lists its BC incidents. Baseline: only groups with linked BC incidents change, only by the new line/column.
- [ ] Commit `feat: BC incidents in the log, report and summaries`

### Task 5: BC dormant wells in the report and summaries

**Files:** `backend/report/sections/aer.py` (the inactive-wells section adds one BC line: "British Columbia dormant wells
(BCER Dormancy and Shutdown Regulation, not Alberta's inactive list): N; by current status …; decommissioned / assessed /
restored …; priority sites n", cited `BCER-DORMANT-n`), gold column `dormant_wells_bc`, tests.

- [ ] Tests first: `test_bc_dormant_wells_in_inactive_evidence`, `test_bc_dormant_evidence_empty_without_bc_codes`.
- [ ] Implement; full suite; real counts for 2 BC-heavy groups. Baseline: only groups with linked dormant wells change.
- [ ] Commit `feat: BC dormant wells in the report and summaries`

### Task 6: Sources page, docs, proof

- [ ] `frontend/src/constants/sources.js` (BCER entry: facility list, facility production, incidents (pipelines only),
  dormant wells; files list gains the two new URLs; `NOT_COVERED`/`BRIEF` updated: BC well/facility spills still missing;
  integrity partial for BC), `backend/report/prompt.py` `NOT_IN_DATA` (BC spills at wells and facilities; BC inactive wells
  as Alberta defines them), CLAUDE.md (BC entry, scope line, licence note), README (BCER section + tests table).
- [ ] Full suite on the copy, `CI=true` build, whole-branch baseline vs the pre-branch baseline, dev-server check of the
  Incidents page and Data overview for a BC-heavy target (Edge, 1400/420 px).
- [ ] Commit `docs: BC facilities, incidents and dormant wells`
