# British Columbia (BCER) Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add British Columbia to Atlas from the BC Energy Regulator (BCER) public downloads, as the equivalent of the
Alberta/Saskatchewan Petrinex data: operators, wells, production, facility operator history (acquisitions) and GHGRP,
flowing into the summaries, the report, the monthly series and the web pages like Saskatchewan does today.

**Architecture:** One new medallion source, `BCERSource` (key `bcer`), downloads three BCER files into bronze and
writes BC rows into the *shared* silver tables Atlas already reads (`business_associates`, `well_infrastructure`,
`facility_operator_history`, `volumes`) plus one BC-only silver table (`bc_well_production`). Shared tables become
**province-scoped**: a source replaces only its own provinces' rows. BC codes get a `BC` prefix so they never collide
with Saskatchewan's 5-digit codes. Every downstream "AB/SK" hard-code moves to one province registry.

**Tech Stack:** Python 3.11–3.13, pandas, SQLAlchemy Core (SQLite; SQL Server-portable), FastAPI, React 18
(Create React App), pytest.

**Spec:** this document's "Decisions and findings" section (measured 2026-10-19 on the real BCER files; there is no
separate spec). Read it before any task.

## Decisions and findings

**Licence (user's decision, 2026-10-19):** BCER's Terms of Use say the material "may not be reproduced or redistributed
without the prior written permission of the Province of British Columbia"; no internal-use exception is stated. The user
decided to proceed because Atlas is an internal company tool. Record that in CLAUDE.md (Data and safety) with the
attribution Atlas shows ("Contains information from the BC Energy Regulator") and the note that sharing BC data
outside the company needs BCER permission (Copyright Permission Request Form).

**Files (BCER Data Centre, all non-confidential; sizes/dates measured 2026-10-19):**

| Bronze file | URL | Size | Members used |
|---|---|---|---|
| `prod_csv.zip` [BCOGC-42126] | https://iris.bcogc.ca/download/prod_csv.zip | 124 MB, monthly (Last-Modified 2026-10-01) | `zone_prd_2016_to_2024.csv`, `zone_prd_2025_to_present.csv` (skip `zone_prd.csv` = all years, 371 MB, and the older files) |
| `drill_csv.zip` [BCOGC-41984] | https://iris.bcogc.ca/download/drill_csv.zip | 46 MB, ~weekly | `clients.csv`, `wells.csv`, `w_status.csv`, `drill_ev.csv`, `f_operator.csv`, `facilities.csv`, `area.csv` |
| `facindex.csv` [BCOGC-42044] | https://iris.bcogc.ca/download/facindex.csv | 3.8 MB, daily | the whole file |

Every member CSV has **one title line before the header** (e.g. `"WELLS FILE"`; `facindex.csv`: `"Print Date": …`),
so read with `skiprows=1`. Encoding is **cp1252/latin-1** (UTF-8 fails on byte 0x96). Column names carry stray
spaces (`'Prod_days '`): strip them. Dates are `YYYYMMDD`, periods `YYYYMM`. All servers answer `Last-Modified`, so
`bronze.fetch(url, since=…)` skips unchanged files.

**Measured facts the tasks rely on:**
- Production (`zone_prd_*`), from 2022-01: 505,579 rows (completion event × month), 12,105 completion events, last
  period 2026-08 (~9,000 rows a month). Columns: `Wa_num, Compltn_event_seq, Prod_period, UWI, Area_code,
  Formtn_code, Pool_seq, Gas_prod_vol (e3m3), Oil_prod_vol (m3), Water_prod_vol (m3), Cond_prod_vol (m3), Prod_days,
  …cum…, Project_code`. Yearly gas (e3m3): 2022 72,147,877 · 2023 75,775,362 · 2024 80,394,787 · 2025 83,791,016.
- **Production has no operator.** `wells.csv` gives each well (`WA Num`) its **current** `Oper Id` (39,907 wells, all
  with an operator; 39,817 with NAD83 lat/long). There is no well operator history. **Decision: BC volumes are
  credited to the well's current operator** (pro forma, like Atlas's company groups); evidence, summaries and the
  Data sources page say so.
- Operators: `clients.csv` 749 (`Client Id` 5 digits, `Client Name`, `Client Abbrev`, `Client Eff Period`); the
  Active Energy Operators report lists 387. Atlas code = `"BC" + Client Id` (e.g. Ovintiv `BC00010`; Saskatchewan's
  Ovintiv is `00026`, so the prefix is required). 161 of 387 active BC operators' cleaned names equal an Alberta
  BA-list name; **99.2% of 2025 BC gas** comes from them (Ovintiv, Tourmaline, PETRONAS, CNRL, ARC, Shell, Pacific
  Canbriam, Murphy, ConocoPhillips). Match through `companies.ba_code_index()` (volumetric names first): a plain
  BA-list match put CNRL on `0P49`, not its reporting code `0HE9`.
- Wells: current status = `w_status.csv` row with empty `Status Term Date` (exactly one per well). Current
  (mode, ops type): `ACT/PROD` 10,798 · `ABAN/UND` 6,943 · `CANC/UND` 5,849 · `WAG/UND` 4,815 · `ABAN/PROD` 4,415 ·
  `SUSP/PROD` 3,285 · `ABNZ/PROD` 779 · `ACT/INJ` 253. **BC rules:** producing = `ACT` + `PROD`; injection = `ACT` +
  `INJ`; suspended = `SUSP`; abandoned = `ABAN` or `ABNZ`. Spud date = `drill_ev.csv` `Spud Date` (drilling events
  spudded 2022 354 · 2023 592 · 2024 650 · 2025 402 · 2026 271). `wells.csv` has a `Directional Flag` (Y/N) but no
  horizontal flag: horizontal = well name contains the token `HZ` (stated as a name-based rule wherever shown).
  Producing area = `area.csv` `Area Desc` of the well's area code (no Petrinex fields in BC).
- Facility operator history: `f_operator.csv` 46,367 periods for 24,146 facilities (`Fac Id Code` 8 digits,
  `Oper Id`, `Fac Oper Eff Period`, `Fac Oper Term Period` as `YYYYMM`; term empty = current); 2,748 operator changes
  since 2022-01. Atlas facility id = `"BC" + Fac Id Code`.
- Not available in bulk (stay gaps, listed in `NOT_IN_DATA` and the Data sources page): spills/incidents, inactive
  wells (login required), facility-level flare/vent/fuel (`f_receipt.csv` covers only ~5,000 facility-months a year:
  gas plants), facility-level production (so no BC "where it's produced" by facility and no before/after
  comparison on the Acquisitions page for BC moves; BC moves still list).
- GHGRP: the file Atlas already downloads includes BC facilities; only the province map changes.

## Global Constraints

- One LLM request per report; nothing here calls the LLM. Python computes every number.
- Menu 3 stays sequential; the BCER source runs after the Petrinex/AER sources, before `build_companies` and gold.
- SQL stays portable (SQLAlchemy Core, delete-then-insert in one transaction); every new text key has a length.
- No module imported by gold, `report.evidence`, `web.server` or `pipeline.update` loads the embedding model.
- Alberta- and Saskatchewan-only results must not change: prove each task with an evidence + summary baseline
  (scratch script `evidence_baseline.py` from 2026-10-19: all 39 targets, fixed date, operator and company summaries);
  allowed differences are named in the task.
- Never send email or call the LLM in tests; tests use temp databases and tiny made-up files with the real BC headers.
- A new table in `db.py` must be created in the real DB (build it) before running the test suite (the suite
  fingerprints `data/`).
- Commit only when the user asks.

## Review Focus

- A BCER file that downloads but lost its title line or renamed a column: the source must fail its quality check and
  keep the previous BC rows (never write a partial province).
- A Petrinex update after BC is loaded: AB/SK replaces must leave every `province = 'BC'` row in the shared tables
  untouched (Task 2's test pins it; Task 5 re-checks on real data).
- A BC operator with no Alberta twin (SK-style "own group"): it must appear in summaries and pickers as its own
  company, not vanish or link by a partial name.
- A completion event whose well has no `wells.csv` row: its volumes must not be dropped silently; count them in a
  quality check and credit them to `BC00000` ("No Operator or Non-Active Operator" in `clients.csv`).
- A target whose group spans AB, SK and BC: the Data overview's province chips, "By province" evidence and the
  monthly export must show three provinces and an "All" that equals their sum.

---

## File structure

| File | Change | Responsibility |
|---|---|---|
| `atlas-agent-v1/backend/provinces.py` | create | The province registry: `PROVINCES = {"AB": "Alberta", "SK": "Saskatchewan", "BC": "British Columbia"}`, `code_province(code)` |
| `atlas-agent-v1/backend/pipeline/base.py` | modify | `PipelineSource.provinces` (shared-table scope) |
| `atlas-agent-v1/backend/pipeline/silver.py`, `runner.py` | modify | Province-scoped replace |
| `atlas-agent-v1/backend/pipeline/sources/bcer.py` | create | `BCERSource`: fetch, `to_silver`, checks |
| `atlas-agent-v1/backend/pipeline/sources/__init__.py` | modify | add `BCERSource()` to `SOURCES` (last) |
| `atlas-agent-v1/backend/db.py` | modify | `bc_well_production` table; `company_summary.boe_per_day_bc`; comments on BC codes |
| `atlas-agent-v1/backend/pipeline/company_ids.py`, `companies.py` | modify | BC same-company links; BC names in `ba_code_index` |
| `atlas-agent-v1/backend/pipeline/gold/operator_summary.py`, `monthly.py` | modify | BC well rules, BC province columns/rows |
| `atlas-agent-v1/backend/pipeline/sources/ghgrp.py` | modify | BC in the province map |
| `atlas-agent-v1/backend/report/sections/*.py`, `report/prompt.py`, `report/run.py` | modify | BC in evidence, scope text, data line, `NOT_IN_DATA` |
| `atlas-agent-v1/frontend/src/...` | modify | Province chips, names, Data sources entry |
| `atlas-agent-v1/tests/test_bc.py` + `tests/helpers.py` | create / modify | BC tests and tiny BC files |

---

### Task 1: One province registry (no behaviour change)

**Files:**
- Create: `atlas-agent-v1/backend/provinces.py`
- Modify: `backend/pipeline/sources/petrinex_files.py:14-19` (re-export from `provinces`), `backend/acquisitions.py:118`,
  `backend/report/sections/common.py:72`, `backend/pipeline/gold/operator_summary.py:458-462`,
  `backend/pipeline/gold/monthly.py:49-76`, `backend/report/sections/federal.py:33`
- Test: `atlas-agent-v1/tests/test_bc.py` (new; docstring "British Columbia (BCER): the province registry, the BCER
  source and BC downstream")

**Interfaces:**
- Produces: `backend.provinces.PROVINCES: dict[str, str]` (ordered AB, SK, BC), `code_province(code: str) -> str`
  ("BC" when the code starts with `BC`, "SK" for 5 digits, else "AB"), `province_name(code: str) -> str`.
  `petrinex_files.PROVINCES` stays `("AB", "SK")` (Petrinex's jurisdictions, a different thing).

- [ ] **Step 1: Write the failing test**

```python
def test_code_province_tells_the_three_apart():
    from backend.provinces import code_province, PROVINCES
    assert [code_province(c) for c in ("0HE9", "00026", "BC00010", "A5D4")] == ["AB", "SK", "BC", "AB"]
    assert list(PROVINCES) == ["AB", "SK", "BC"]
```

- [ ] **Step 2: Run it:** `python -m pytest tests/test_bc.py -q` → FAIL (no module `backend.provinces`).
- [ ] **Step 3: Create `backend/provinces.py`** (no imports beyond the standard library) and make every listed module
  iterate `PROVINCES` / call `code_province` instead of its own `("AB", "SK")` or `isdigit()` test. Loops that are
  about *volumes by province* (company summary columns, monthly rows) iterate `PROVINCES`; Alberta-only data (AER
  releases) keeps its explicit `"AB"` check.
- [ ] **Step 4: Run** `python -m pytest tests -q` → all pass; run the evidence baseline → identical to before.
- [ ] **Step 5: Commit** (when the user asks): `refactor: one province registry`

### Task 2: Province-scoped silver replace

**Files:**
- Modify: `backend/pipeline/base.py` (attribute), `backend/pipeline/silver.py` (`replace`), `backend/pipeline/runner.py:25`,
  the four Petrinex `PipelineSource`s (`petrinex_well_infrastructure.py`, `petrinex_operator_history.py`,
  `petrinex_business_associates.py`) and `ghgrp.py` (declare `provinces = ("AB", "SK")`)
- Test: `tests/test_bc.py`

**Interfaces:**
- Consumes: Task 1's `PROVINCES`.
- Produces: `PipelineSource.provinces: tuple[str, ...] | None` (None = the source owns its tables whole, today's
  behaviour); `silver.replace(source, tables, links, fingerprint, provinces=None)`: for a table with a `province`
  column and `provinces` set, `DELETE … WHERE province IN provinces` instead of the whole table. A scoped replace on a
  table whose columns changed raises `ValueError("… columns changed: rebuild every source that writes it")`
  (never drop other provinces' rows).

- [ ] **Step 1: Write the failing tests**

```python
def test_scoped_replace_keeps_other_provinces(temp_pipeline):
    # AB row stored by the Petrinex source; a BC-scoped replace writes BC rows only
    ...
    assert rows_by_province == {"AB": 1, "BC": 2}
    # and the Petrinex-scoped replace afterwards keeps the BC rows
    assert rows_by_province_after == {"AB": 1, "BC": 2}

def test_scoped_replace_refuses_a_changed_table(temp_pipeline):
    with pytest.raises(ValueError, match="rebuild every source"):
        ...
```

- [ ] **Step 2: Run** → FAIL (`replace()` got an unexpected keyword `provinces`).
- [ ] **Step 3: Implement** the scoped delete in `silver.replace`; `runner.run_source` passes `source.provinces`.
  `company_links` rows stay keyed by `source` (unchanged).
- [ ] **Step 4: Run** `python -m pytest tests -q` → pass; run menu 3's pipeline sources on the real DB (or the next
  update) → row counts per province unchanged.
- [ ] **Step 5: Commit** (when the user asks): `feat: province-scoped silver tables`

### Task 3: BCER source: download and operators

**Files:**
- Create: `backend/pipeline/sources/bcer.py`
- Modify: `backend/pipeline/sources/__init__.py` (append `BCERSource()`), `tests/helpers.py` (`_bcer_drill_zip`,
  `_bcer_prod_zip`, `_bcer_facindex`: tiny files with the real title line + header + cp1252 bytes)
- Test: `tests/test_bc.py`

**Interfaces:**
- Consumes: Task 2's `provinces` scope; `bronze.fetch`; `petrinex_files.read_zipped_csv` is **not** reused (BC zips
  are flat, not zip-in-zip).
- Produces: `BCERSource(key="bcer", name="BC Energy Regulator", rules_version=1, provinces=("BC",))` with
  `FILES = {"prod_csv.zip": URL, "drill_csv.zip": URL, "facindex.csv": URL}`; `read_member(zip_bytes, name) ->
  DataFrame` (skiprows=1, cp1252, stripped column names, dtype str); `bc_code(client_id: str) -> str` (`"BC" +
  zfill(5)`). `to_silver` returns `{business_associates: …}` in this task (later tasks add tables).
  `business_associates` BC rows: `ba_code=bc_code(Client Id)`, `province="BC"`, `legal_name=Client Name`, other
  columns None.

- [ ] **Step 1: Write the failing tests**

```python
def test_bcer_operators_become_business_associates(temp_pipeline, monkeypatch):
    # fake fetch serves the three tiny files
    ...
    assert ba[ba.province == "BC"].set_index("ba_code").legal_name.to_dict() == {
        "BC00010": "Northwind Resources Ltd.", "BC00000": "No Operator or Non-Active Operator"}
    assert ab_rows_before == ab_rows_after

def test_bcer_member_without_title_line_fails_quality_and_keeps_old_rows(temp_pipeline, monkeypatch):
    ...
    assert result == "failed" and old_bc_rows == new_bc_rows
```

- [ ] **Step 2: Run** → FAIL (no module `bcer`).
- [ ] **Step 3: Implement** `fetch` (three files via `bronze.fetch`, If-Modified-Since), `to_silver` for operators,
  `checks`: `quality.min_rows(bc business associates, 500)` and a header check (the expected columns of each member,
  else fail).
- [ ] **Step 4: Run** → pass. Real run: `update_all_sources()` only for `bcer` (or the next menu 3) → 749 BC rows.
- [ ] **Step 5: Commit** (when the user asks): `feat: BCER source with BC operators`

### Task 4: BC wells into Well Infrastructure

**Files:**
- Modify: `backend/pipeline/sources/bcer.py`, `backend/pipeline/gold/operator_summary.py:270-290` (well rules)
- Test: `tests/test_bc.py`

**Interfaces:**
- Consumes: Task 3's `read_member`, `bc_code`.
- Produces: `well_infrastructure` BC rows, one per well × drilling event: `well_id = "BCWI" + WA Num (5) + Drilling
  Event (2) + "0"` (11 characters; Atlas's wellbore rule `well_id[:-1]` then gives WA + drilling event, so spud
  counting needs no change), `licence_number=WA Num`,
  `licensee_ba=bc_code(Oper Id)`, `field_name=Area Desc`, `status_mode=Mode Code`, `status_fluid=Fluid Type`,
  `status_type=Ops Type`, `status_date=Status Eff Date` (ISO), `spud_date=Spud Date` (ISO, first drilling event),
  `drill_direction="HORIZONTAL"` when the well name has the token `HZ`, else None.
  In `operator_summary.py`: `BC_ACTIVE = "ACT"`, `BC_PRODUCING_TYPES = ("PROD",)`, `BC_INJECTION_TYPES = ("INJ",)`,
  `producing_wells` / `injection_wells` gain the BC branch; suspended counts `SUSP`, abandoned counts `ABAN`/`ABNZ`.

- [ ] **Step 1: Write the failing test**

```python
def test_bc_wells_counted_like_alberta(temp_pipeline, monkeypatch):
    # tiny files: one ACT/PROD gas well (HZ in its name, spud 2025-03-04), one SUSP/PROD, one ABAN/UND
    ...
    assert (s.wells_producing, s.wells_suspended, s.wells_abandoned) == (1, 1, 1)
    assert s.wells_spudded_12m == 1 and s.wells_horizontal_spudded_12m == 1
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the wells table in `to_silver` and the BC rule branch; quality check: `min_rows(BC wells,
  30_000)`, every BC well has a licensee.
- [ ] **Step 4: Run** → pass. Real: BC wells whose rule says producing = 10,798 (± the file's change since 2026-10-19).
- [ ] **Step 5: Commit** (when the user asks): `feat: BC wells`

### Task 5: BC production into `volumes` (current operator)

**Files:**
- Modify: `backend/db.py` (new silver table), `backend/pipeline/sources/bcer.py`
- Test: `tests/test_bc.py`

**Interfaces:**
- Consumes: Task 3/4 (`wells.csv` → current `Oper Id`; `clients.csv` names).
- Produces: silver `bc_well_production` (`wa_num String(10)`, `event String(4)`, `month String(7)`, `uwi String(20)`,
  `area_code String(10)`, `formation_code String(10)`, `pool_seq String(20)`, `gas_e3m3 Float`, `oil_m3 Float`,
  `cond_m3 Float`, `water_m3 Float`, `days Float`, `operator_ba String(10)`; key wa_num × event × month), from
  2022-01 only. `volumes` BC rows: month × `operator_ba_id` × `activity_id="PROD"` × `product_id` in `OIL`, `GAS`,
  `COND`, `WATER` (the ids `backend/metrics.py VOLUMES` reads for oil, gas, condensate and produced water) with
  `province="BC"`, `operator_name` = the client name. A completion event whose well has no operator → `BC00000`.

- [ ] **Step 1: Write the failing tests**

```python
def test_bc_production_sums_to_volumes_by_current_operator(temp_pipeline, monkeypatch):
    ...
    assert v.query("operator_ba_id == 'BC00010' and product_id == 'GAS'").volume.sum() == 300.0
    assert bc_total_gas_in_volumes == bc_total_gas_in_file  # nothing dropped
    assert orphan_event_volume_under == "BC00000"

def test_bc_production_before_2022_is_left_out(temp_pipeline, monkeypatch):
    assert prod.month.min() == "2022-01"
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Read only `zone_prd_2016_to_2024.csv` and `zone_prd_2025_to_present.csv`, keep
  `Prod_period >= 202201`, month `YYYY-MM`. Quality checks: rows ≥ 400,000; the last month is within 3 months of today;
  `Σ gas in volumes == Σ gas in bc_well_production` (to 0.01%).
- [ ] **Step 4: Run** → pass. Real: `volumes` BC gas for 2025 = 83,791,016 e3m3 (the file's 2025 total measured
  2026-10-19; a newer file may differ slightly); AB/SK rows and totals identical to before.
- [ ] **Step 5: Commit** (when the user asks): `feat: BC production`

### Task 6: BC facility operator history (acquisitions)

**Files:**
- Modify: `backend/pipeline/sources/bcer.py`
- Test: `tests/test_bc.py`

**Interfaces:**
- Produces: `facility_operator_history` BC rows: `facility_id = "BC" + Fac Id Code`, `province="BC"`,
  `facility_type`/`facility_subtype_desc` from `facindex.csv` `Facility Type` (e.g. "Battery Site"),
  `facility_name` from `facindex.csv`, `operator_ba=bc_code(Oper Id)`, `operator_name` from `clients.csv`,
  `start_month`/`end_month` from the periods (`YYYYMM` → `YYYY-MM`; empty term → None). `gold/transfers.py` needs no
  change (it reads the table by facility); `acquisitions.py` shows BC moves with no production comparison
  (`facility_volumes` has no BC rows).

- [ ] **Step 1: Write the failing test**

```python
def test_bc_facility_moves_reach_transfers(temp_pipeline, monkeypatch):
    # facility 00000001: BC00056 until 2011-01, then BC00802
    ...
    assert transfers.query("from_ba == 'BC00056' and to_ba == 'BC00802'").facilities.iloc[0] == 1
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** Quality: BC periods ≥ 40,000; one current period per facility.
- [ ] **Step 4: Run** → pass. Real: BC operator changes since 2022-01 = 2,748 (measured).
- [ ] **Step 5: Commit** (when the user asks): `feat: BC facility operator history`

### Task 7: BC codes join company groups

**Files:**
- Modify: `backend/pipeline/company_ids.py:61-72` (`same_company_links`), `backend/pipeline/companies.py:14-45`
  (`ba_code_index` adds BC volume names after SK)
- Test: `tests/test_bc.py`

**Interfaces:**
- Produces: `same_company_links(reported, provinces) -> dict[str, str]` now maps both SK and BC codes to the one
  Alberta code with the same `match_key`; relation `same company` as for SK. Confirmed review rows still win.

- [ ] **Step 1: Write the failing test**

```python
def test_bc_code_joins_the_alberta_group_by_name(temp_companies):
    # BC00237 "Canadian Natural Resources Limited" reports BC volumes; AB 0HE9 reports AB volumes under the same name
    ...
    assert group_of("BC00237") == group_of("0HE9")
    assert group_of("BC09999") == "BC09999"  # no Alberta twin: its own group
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.**
- [ ] **Step 4: Run** → pass. Real: CNRL's BC code is in `0HE9`'s group (not `0P49`'s); ≥ 99% of 2025 BC gas sits in
  groups that also have an Alberta code; list the top BC operators with no Alberta twin in the session notes.
- [ ] **Step 5: Commit** (when the user asks): `feat: BC codes in company groups`

### Task 8: Summaries and the monthly series with BC

**Files:**
- Modify: `backend/db.py` (`company_summary.boe_per_day_bc Float`; `target_monthly` comment), `gold/operator_summary.py`
  (the province loop, `provinces` text), `gold/monthly.py` (province rows; releases Alberta only)
- Test: `tests/test_bc.py`

**Interfaces:**
- Produces: `company_summary.boe_per_day_bc`; `provinces` like `"AB; BC"`; `compute_monthly` rows for province `BC`
  with volumes, wells spudded and facility moves; `releases` blank on SK and BC rows.

- [ ] **Step 1: Write the failing test**

```python
def test_group_with_three_provinces(temp_companies):
    ...
    assert company.provinces == "AB; SK; BC"
    assert abs(all_row.gas_e3m3 - (ab.gas_e3m3 + sk.gas_e3m3 + bc.gas_e3m3)) < 1e-6
    assert pd_isna(bc_row.releases)
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (columns change: bump nothing; `company_summary` is rebuilt every
  update and recreated when its columns change).
- [ ] **Step 4: Run** → pass; baseline: AB/SK-only operators identical except the new column.
- [ ] **Step 5: Commit** (when the user asks): `feat: BC in summaries and monthly series`

### Task 9: GHGRP keeps BC facilities

**Files:**
- Modify: `backend/pipeline/sources/ghgrp.py:35` (`"British Columbia": "BC"`, `rules_version` +1; `provinces` gains
  `"BC"` from Task 2)
- Test: `tests/test_pipeline.py` (extend the GHGRP test's made-up file with one BC facility)

- [ ] **Step 1: Test:** the BC facility is kept with `province == "BC"` and links to the operator's code by name.
- [ ] **Step 2–4:** FAIL → implement → pass; real: BC facility-years > 0, AB/SK rows unchanged.
- [ ] **Step 5: Commit** (when the user asks): `feat: GHGRP British Columbia facilities`

### Task 10: The report says BC

**Files:**
- Modify: `backend/report/sections/petrinex.py` (`_volume_evidence` "By province"; `_well_evidence` BC wells: top
  areas instead of fields), `report/sections/federal.py` (where-text), `report/evidence.py` (`_company_group` line),
  `report/prompt.py` (SCOPE: volumes AB + SK + BC, wells AB + SK + BC, AER Alberta only; `NOT_IN_DATA` += "BC spills
  and inactive wells (BCER publishes no bulk file)"), `report/run.py` (data line "BC volumes and wells (BCER)")
- Test: `tests/test_report.py` (evidence for a made-up three-province group)

**Interfaces:**
- Produces: evidence text `By province, last 12 months: Alberta …, Saskatchewan …, British Columbia …` and the
  sentence "British Columbia volumes are credited to each well's current operator (BCER publishes no operator
  history per well)." once in the preamble. Citation id for BC rows: `BCER-n` (source = "BC Energy Regulator
  production data [BCOGC-42126], wells [BCOGC-41984]", url = the Data Centre page).

- [ ] **Step 1–4:** test the three-province evidence lines and the `BCER-n` citation → FAIL → implement → pass;
  evidence baseline: targets without BC codes identical except the SCOPE text; the 2-operator prompt size is noted
  (CLAUDE.md budget: keep under ~20–25k tokens).
- [ ] **Step 5: Commit** (when the user asks): `feat: BC in the report evidence`

### Task 11: The web pages show BC

**Files:**
- Modify: `frontend/src/pages/DataPage.js` (`PROVINCES` adds `BC: "British Columbia"`; chips All / AB / SK / BC),
  `components/data/OverviewPanels.js`, `pages/AcquisitionsPage.js` (province names), `constants/sources.js` (a BCER
  source: files, citation ids, "volumes by current well operator", attribution line, terms note; `BRIEF` statuses),
  `components/layout/Footer.js` ("BC Energy Regulator" in the data line)
- Test: `tests/test_app.py` (`sources.js` links every URL the reports cite: add the BCER URLs)

- [ ] **Step 1–4:** extend the sources test → FAIL → implement → pass; `CI=true npx react-scripts build` clean; browser
  check (Edge, 1400/420 px): a group with BC volumes shows the BC chip, the All line = AB + SK + BC, no errors.
- [ ] **Step 5: Commit** (when the user asks): `feat: BC on the web pages`

### Task 12: Real build, proof and docs

**Files:**
- Modify: `CLAUDE.md` (scope line, BC decisions, licence note, measured counts), `atlas-agent-v1/README.md` (sources,
  BC files, update time), `tests/README` table (test_bc.py)

- [ ] **Step 1:** Run menu 3 once (BC first load ~170 MB download).
- [ ] **Step 2:** Verify and record: BC volumes 2025 gas = the file's 2025 total; BC wells, operators, facility moves as
  measured above; 39 targets: evidence identical for targets with no BC codes (except SCOPE), changed as expected for
  the BC producers (list them); tests pass (`python -m pytest tests -q`); update time measured.
- [ ] **Step 3:** One real report (1 request) for a BC-heavy target (e.g. Tourmaline + ARC): all sections present,
  `BCER-n` citations valid, BC numbers found in the evidence.
- [ ] **Step 4: Commit** (when the user asks): `docs: British Columbia in Atlas`
