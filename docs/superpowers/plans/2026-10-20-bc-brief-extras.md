# BC Brief Extras Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fill four brief variables for British Columbia from BCER files Atlas already downloads (`drill_csv.zip`,
`prod_csv.zip`): flaring and venting, produced-water injection and disposal (with injection schemes), producing
formations, and completion/frac activity.

**Architecture:** Everything is read by the existing `BCERSource` (`backend/pipeline/sources/bcer.py`, scope `("BC",)`),
so no new download and no new pipeline source. Flaring, venting and water injection become BC rows in `volumes` (the
metrics in `backend/metrics.py` already read FLARE/VENT/INJ), so the summaries, monthly series, Data overview panels and
the existing report sections pick them up unchanged. Formations, schemes and fracs, which Alberta's data doesn't have
in this form, go in three new silver tables and one new report section, `backend/report/sections/bcer.py`, cited with
the existing `BCER-n` source.

**Tech Stack:** Python, pandas, SQLAlchemy Core, SQLite (SQL Server portable), pytest.

**Spec:** none: the user skipped the design questions ("lets just start", 2026-10-20). The decisions are in this plan,
from a profile of the real files (`bc_raw/drill_csv.zip`, data to 2026-10-10) made the same day.

## Global Constraints

- Branch `bc-brief-extras` in the worktree `.claude/worktrees/bc-integration`; never touch the main checkout or the real
  `data/metafor.db`. Tests and "Real:" checks run with `DATABASE_URL=<the DB copy>` (see the ledger's project-context.md).
- One LLM request per report; nothing here calls the LLM or sends email. Python computes every number.
- SQL portable (SQLAlchemy Core, delete-then-insert in one transaction); every text key has a length.
- No change to an existing table's columns (no `volumes`, `well_infrastructure`, `operator_summary` column changes):
  scoped tables raise on a column change, and the user's real DB must load this with one menu 3. New tables only.
- `bcer.rules_version` +1 per task that changes `to_silver` (5 → 6 → 7 → 8).
- Alberta and Saskatchewan results must not change: evidence + summary baseline (`evidence_baseline.py`, fixed date)
  before and after each task; allowed differences are named in the task.
- BC fuel gas is **not** loaded: `f_receipt.csv` `Lease Fuel` is unreliable (e.g. facility 00007834, a Pacific Canbriam
  gas plant, reported fuel equal to its whole throughput, 4,506,031.8 10³m³ in 2025, until 2026-02; then ~1,300 a month).
- Lean UI: no new explanatory text in the frontend.
- Report prompt budget: the new BC section adds at most ~6 lines per operator.

## Review Focus

1. A facility receipt month that no `f_operator.csv` period covers → credited to `BC00000` and counted by a warn check,
   never dropped (Task 1 test `test_bc_flaring_without_an_operator_period_goes_to_no_operator`).
2. The existing "BC production gas equals volumes" check must compare PROD gas only, or flared gas (product GAS) breaks
   it (Task 1 test `test_bc_flaring_rows_keep_the_gas_check_passing`).
3. `compl_wo.csv` contains a byte cp1252 can't decode (0x9d): `read_member` must not crash on it (Task 4 test
   `test_bcer_member_with_an_undecodable_byte_still_reads`).
4. A group with no BC code reads exactly as before (baseline in every task; Task 3 test
   `test_bc_section_is_empty_without_bc_codes`).
5. A disposal well that also injects (4 such wells since 2022) is counted in both streams, once each: injection and
   disposal are different records, so they add (Task 2 test `test_bc_injection_and_disposal_both_count`).

---

### Task 1: BC flaring and venting into `volumes`

**Files:**
- Modify: `atlas-agent-v1/backend/pipeline/sources/bcer.py` (`MEMBERS` gains `f_receipt.csv`; new `_flaring`; `to_silver`
  adds its rows to `volumes`; `production_checks` gas check on PROD only; new flaring checks; `rules_version = 6`)
- Modify: `atlas-agent-v1/backend/report/sections/petrinex.py` (`_emissions_evidence` source text names BCER when any BC
  code; one sentence when BC rows are present), `atlas-agent-v1/backend/report/evidence.py` (preamble: BC flaring/venting
  are facility receipts, mostly gas plants and compressor stations; BC fuel gas not included),
  `atlas-agent-v1/backend/report/prompt.py` (`NOT_IN_DATA` += "BC fuel gas (BCER's lease-fuel figures are unreliable)")
- Test: `atlas-agent-v1/tests/test_bc.py`, `atlas-agent-v1/tests/helpers.py` (`f_receipt.csv` member in `_bcer_drill_zip`
  with the real header)

**Interfaces:**
- Produces: `_flaring(drill) -> pd.DataFrame` with `volumes` columns (`production_month` YYYY-MM, `operator_ba_id`,
  `operator_name`, `activity_id` in {"FLARE","VENT"}, `product_id`="GAS", `volume` 10³m³, `province`="BC"), months from
  `FIRST_PERIOD`, zero volumes dropped, summed per month × operator × activity.
- Real header (`f_receipt.csv`, after the title line): `"Fac Id Code","Gas Prod Vol","Lease Fuel","Flared Gas","Vented
  Gas","Metrng Diffrnc Water","Metrng Diffrnc Gas","Oil Prod Vol","Water Prod Vol",...,"Recpt Date","Prod Period"`.
- Operator = the facility's `f_operator.csv` period covering the month (`Fac Oper Eff Period` ≤ month ≤ `Fac Oper Term
  Period`, empty term = current), else `NO_OPERATOR`. Names from clients (as `_production_volumes`).

- [ ] **Step 1: Write the failing tests** in `tests/test_bc.py`:
  - `test_bc_flaring_goes_to_the_facility_operator_of_the_month`: a facility with operator periods A (202201–202206) and B
    (202207–current) and receipts 202203 (flared 5, vented 1, fuel 9) and 202208 (flared 7) → `volumes` rows
    (2022-03, BC0000A, FLARE, 5), (2022-03, A, VENT, 1), (2022-08, B, FLARE, 7); no FUEL row; no row before 2022-01.
  - `test_bc_flaring_without_an_operator_period_goes_to_no_operator`: a receipt with no covering period → `BC00000`, and
    the check "BC flaring without an operator" is `warn`.
  - `test_bc_flaring_rows_keep_the_gas_check_passing`: with flaring rows present, "BC production gas equals volumes" passes.
- [ ] **Step 2: Run** `DATABASE_URL=<copy> python -m pytest tests/test_bc.py -q -k flaring` → FAIL.
- [ ] **Step 3: Implement** `_flaring`, the check changes and the evidence/preamble/NOT_IN_DATA text.
- [ ] **Step 4: Run** the focused tests → PASS; then the full suite (known R7 failure only).
- [ ] **Step 5: Real** (copy, R11/R13: stubbed fetch serving `bc_raw`, real runner, then `build_companies` + `build_gold`):
  BC FLARE in `volumes` by year equals `f_receipt` `Flared Gas` since 2022 (2022 165,037; 2023 196,518; 2024 253,206;
  2025 572,894; 2026 to Aug 269,428, rounded), VENT likewise (2025 9,644); no BC FUEL rows. Baseline: AB/SK-only targets
  identical except the preamble sentence; BC groups change only in flaring lines, `flared_e3m3`/`vented_e3m3`/
  `flared_vented_share` and the summaries' row count (BC codes that only flare, e.g. LNG Canada, become operator rows).
- [ ] **Step 6: Commit** `feat: BC flaring and venting`

### Task 2: BC water injection, disposal and injection schemes

**Files:**
- Modify: `atlas-agent-v1/backend/db.py` (new silver table `bc_well_injection`), `atlas-agent-v1/backend/pipeline/sources/bcer.py`
  (`MEMBERS` gains `wtr_inj.csv`, `gas_inj.csv`, `water_gas_disposal.csv`, `projects.csv`, `codes.csv`; `_injection`;
  INJ WATER rows in `volumes`; new silver table `bc_codes`; checks; `rules_version = 7`)
- Test: `atlas-agent-v1/tests/test_bc.py`, `tests/helpers.py` (the five members with real headers)

**Interfaces:**
- Produces silver `bc_codes` (`table_id String(8)`, `code String(10)`, `description String(80)`; key table_id × code):
  every `codes.csv` row (1,057). Later tasks read formation names (`FORT`) and project types (`PROJ`) from it.
- Produces silver `bc_well_injection` (`wa_num String(10)`, `event String(4)`, `month String(7)`, `kind String(16)` in
  {"water_injection","water_disposal","gas_injection","gas_disposal"}, `volume Float` (m³ for water, 10³m³ for gas),
  `formation_code String(8)`, `project_code String(4)`, `project_type String(8)`, `operator_ba String(10)`; key wa_num ×
  event × month × kind), from 2022-01, zero/empty volumes dropped. `project_type` = `projects.csv` `Project Type` for the
  same (`Area Code`, `Formtn Code`, `Pool Seq`, `Project Code`), none for disposal rows. Operator = the well's current
  `Oper Id` (as production), else `NO_OPERATOR`.
- Real headers: `wtr_inj.csv` `"Wa num","Compltn event seq","Serv period","Uwi","Area code","Formtn code","Pool seq","Water
  inj vol","Water inj days","Wellhd Press (kPa)","Water inj cum","Project Code"`; `gas_inj.csv` the same with `Gas inj …`;
  `water_gas_disposal.csv` `"Wa Num","CE","Serv Year","Serv Month","Water Dispsl Vol (m3)","Wellhd Press (kPa)","Water
  Dispsl Hours","Gas Dispsl Vol (e3m3)","Gas Dispsl Hours","Wellhd Temp"`; `projects.csv` `"Area Code","Formtn Code","Pool
  Seq","Project Code","Project Name","Project Type",…`; `codes.csv` `"Table ID","Code","Description"`.
- `volumes` gains BC rows `activity_id`="INJ", `product_id`="WATER" = water_injection + water_disposal per month × operator
  (Alberta's `water_injected_m3` also includes disposal facilities). Gas injection/disposal stay in `bc_well_injection` only.

- [ ] **Step 1: Write the failing tests:** `test_bc_injection_and_disposal_both_count` (a well with 100 m³ injected and
  40 m³ disposed in 2025-01 → `bc_well_injection` two rows; `volumes` INJ WATER 140 for its operator);
  `test_bc_injection_scheme_type_from_projects` (an injection row whose area/formation/pool/project matches a PMWF project
  → `project_type` "PMWF"); `test_bc_codes_loaded` (a FORT row 5000 MONTNEY is in `bc_codes`).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** Create both new tables in the COPY first
  (`DATABASE_URL=<copy> PYTHONPATH=. python -c "from backend import db; db.get_engine()"`).
- [ ] **Step 4: Run** focused → PASS; full suite.
- [ ] **Step 5: Real** (copy): 2022-01 → 2026-08 water injected 44,052,823 m³ (257 wells), water disposed 21,472,213 m³
  (112 wells), gas injected 7,035,455 10³m³, gas disposed 319,542 10³m³ (profile 2026-10-20, rounded); BC INJ WATER in
  `volumes` = injected + disposed. Baseline: AB/SK unchanged; BC groups change only in `water_injected_m3` and the
  production section's "Water injected m³" column.
- [ ] **Step 6: Commit** `feat: BC water injection and disposal`

### Task 3: BC report section: formations and injection schemes

**Files:**
- Create: `atlas-agent-v1/backend/report/sections/bcer.py`
- Modify: `atlas-agent-v1/backend/report/evidence.py` (call it right after `_well_evidence`; import), `report/prompt.py`
  (SCOPE line: BC formations and schemes from BCER)
- Test: `atlas-agent-v1/tests/test_report.py` (BC section tests use the `temp_pipeline` fixture)

**Interfaces:**
- Consumes: `bc_well_production` (has `formation_code`), `bc_well_injection`, `bc_codes` (Task 2).
- Produces: `bc_evidence(ba_codes: set[str], number: int, today: date) -> tuple[str, dict]`: `("", {})` when no BC code;
  else text cited `[BCER-{number}]` and the same `BCER-{number}` source entry `_volume_evidence` builds (reuse its
  constants `BCER_PRODUCTION_SOURCE` / `BCER_SITE`; identical id, so the merge is harmless).
- Text (one line each, omitted when empty):
  1. "British Columbia production by formation, last 12 months (<first>–<last>, boe): Montney 93.1%, …" — top 5 formations
     by boe (oil + condensate m³ × `BBL_PER_M3` + gas × `BOE_PER_10E3M3_GAS`) with shares; formation names from `bc_codes`
     FORT, title case; unknown codes shown as the code.
  2. "British Columbia injection and disposal, last 12 months: water injected <m³> (<n> wells; schemes: pressure
     maintenance – water injection <n>, …), water disposed <m³> (<n> wells), gas injected <10³m³>, gas disposed <10³m³>."
     Scheme names from `bc_codes` PROJ, lower-cased as given.
  "Last 12 months" = the 12 latest months in `bc_well_production` (same window rule as `_window`).

- [ ] **Step 1: Write the failing tests:** `test_bc_section_names_formations_by_boe_share`,
  `test_bc_section_lists_injection_schemes`, `test_bc_section_is_empty_without_bc_codes`.
- [ ] **Step 2–4:** FAIL → implement → PASS; full suite.
- [ ] **Step 5: Real** (copy): the CNRL and Tourmaline targets' sections; 2025 BC gas by formation from
  `bc_well_production` puts Montney first (77,922,105.6 10³m³ of 2025 gas); prompt size for the 2 BC-heavy targets
  (Tourmaline + ARC) recorded (was ~39.2k chars). Baseline: only groups with BC codes change, only by the new lines.
- [ ] **Step 6: Commit** `feat: BC formations and schemes in the report`

### Task 4: BC completions and fracs

**Files:**
- Modify: `atlas-agent-v1/backend/pipeline/sources/bcer.py` (`read_member` gains `encoding_errors="replace"`; `MEMBERS`
  gains `compl_wo.csv`; `_completions`; new silver table; `rules_version = 8`), `backend/db.py` (`bc_completions`),
  `backend/report/sections/bcer.py` (a third line)
- Test: `atlas-agent-v1/tests/test_bc.py`, `tests/test_report.py`, `tests/helpers.py`

**Interfaces:**
- Produces silver `bc_completions` (`wa_num String(10)`, `event String(4)`, `work_key String(12)` =
  `Compltn_workover_key`, `date String(10)` ISO, `activity String(8)` = `Compltn_sub_act` (FRAC, PERF, ACID, …),
  `formation_code String(8)`, `operator_ba String(10)`; key work_key), dates from 2022-01-01.
- Real header (`compl_wo.csv`): `"UWI","Area_code","Formtn_code","Pool_seq","Wa_num","Compltn_event_seq","Compltn_date",
  "Compltn_sub_act","Compltn_top_depth (m)","Compltn_base_depth (m)","Openhole_diam (mm)","Compltn_type","Stimltn_type",
  "Flowng_press (kPa)","Flow_rate (e3m3/d)","Flow_rate_date","Flow_fluid_type","Stimltn_vol (m3)","Stimltn_press (kPa)",
  "Flow_summry","Compltn_summry","Project_code","Compltn_workover_key"`.
- Report line 3: "British Columbia completions (BCER completion and workover records): wells fractured by year 2023 n,
  2024 n, 2025 n, 2026 n (to date); fracture operations recorded <n> in the last 12 months; main formations fractured:
  Montney n, …" (wells = distinct wa_num with a FRAC row that year; years = the last 4, as `_well_evidence`).

- [ ] **Step 1: Write the failing tests:** `test_bcer_member_with_an_undecodable_byte_still_reads` (a member containing
  byte 0x9d reads, the byte replaced); `test_bc_completions_loaded_from_2022`; `test_bc_section_counts_fractured_wells`.
- [ ] **Step 2–4:** FAIL → implement → PASS; full suite.
- [ ] **Step 5: Real** (copy): rows since 2022 with `Compltn_sub_act` FRAC = 71,662 (profile); wells fractured per year
  recorded. Baseline: only BC groups change, only by the new line.
- [ ] **Step 6: Commit** `feat: BC completions and fracs`

### Task 5: Sources page, docs and proof

**Files:**
- Modify: `atlas-agent-v1/frontend/src/constants/sources.js` (BCER entry: feeds gain flaring, produced water, formations,
  technology; contains/used-for text; `BRIEF` statuses/notes where BC changes them, consistent with `NOT_IN_DATA`),
  `CLAUDE.md` (the BC entry: what was added, the fuel decision, measured counts; the brief status line),
  `atlas-agent-v1/README.md` (BCER section: members read, new tables), tests README table if it lists tables
- Test: `tests/test_report.py` sources test still passes; `CI=true npx react-scripts build` clean

- [ ] **Step 1:** Update sources.js and docs; numbers only from the tasks' recorded measurements.
- [ ] **Step 2:** Full suite on the copy; build clean; evidence baseline vs. the pre-branch baseline (list the changed
  groups and why); BCER silver load time on the copy (stubbed fetch) recorded.
- [ ] **Step 3: Commit** `docs: BC flaring, water, formations and fracs`
