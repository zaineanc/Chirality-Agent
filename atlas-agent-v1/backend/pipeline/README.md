# How Update data processes the data

This is the order in which **Update data** (menu 3, or the web panel's button) downloads, cleans and stores every
source, from the first download to the last gold table. Each step names the file and function that does it, what is
downloaded, every change made to the data, the tables written, and what happens when it fails.

Entry point: `update_all_sources()` → `_update_all()` in `pipeline/update.py`. Everything runs one step after another
in one process (never in parallel), so the database only ever has one writer. The shared run lock
(`backend/run_lock.py`) stops the terminal and the web panel from starting two updates at once.

**When a step fails, nothing stops.** Each step has its own `try/except`: the failure is printed, given an error code
(`alerts.record`, codes in `backend/alerts.py`), and the step keeps its previous data, because its write happens in one
transaction that never committed. The next step still runs, so the summaries are rebuilt from whatever is stored. At
the end the run lists every failure with its code.

All paths below are under `atlas-agent-v1/backend/`.

## The three layers

- **Bronze**: each downloaded file exactly as received, in `data/bronze/<source>/<file>`, with one row per file in
  the `bronze_files` table (URL, SHA-256 fingerprint, size, when fetched, when last checked). Only the latest copy is
  kept. Bronze is never changed.
- **Silver**: one cleaned, typed set of tables per source, built from its bronze files. Published values that
  reports cite are kept as published; cleaned or derived values go in added columns.
- **Gold**: tables built from silver for use: company groups, conformed tables, facility transfers, the operator and
  company summaries, and the monthly series.

Steps 5–15 (the "pipeline sources") follow the full bronze → silver contract. Steps 1–4 are older loaders that
download and store in one go: they keep no bronze copy and write their tables directly. They will move onto the
contract later.

---

## Part A: documents and the older loaders

### 1. Petrinex reference lists (`pipeline/sources/petrinex_reference.py`, run by `update.update_source`)

1.1 **Download.** Four PDFs from `https://www.petrinex.gov.ab.ca/bbreports/`: the Business Associate list
(`PRABAIdentifiers.pdf`), the Facility ID list (`PRAFacilityIds.pdf`), and the field and pool code lists. They are read
straight from the URL by LangChain's `PyPDFLoader` (`documents/loaders.py`). No conditional request, no fingerprint,
no raw copy on disk. Each page is tagged with its title, URL, page number, columns and today's date.

1.2 **Split into rows** (`split_documents`, `documents/chunking.py`). The repeated column header is removed and each
page is cut at its "PETRINEX" footer. Lines are grouped into rows by each report's row-start pattern; wrapped lines and
lines carried over a page break join their row. Rows are packed into 250–500-character chunks (chunk ends set by a hash
of the row text, so unchanged rows stay in the same chunk).

1.3 **Parse the rows** (`reference_rows`):
- Text is whitespace-collapsed and upper-cased.
- Business Associate rows: position, BA code (the first token), the row text and its page.
- Facility rows are keyed by facility code (the first 11 characters). A row repeated across a page break keeps its
  first position and its last copy.
- Facility type = characters 3–4 of the code. Status = the word before the status date, with spaces removed (so
  "RECCERTIFI ED" becomes "RECCERTIFIED"); "UNKNOWN" when there is none.
- **Operator code repair** (`_operator_code`): a facility's `operator_ba` must be a real code on the BA list. Atlas
  tries, in order: the trailing code; the first standalone code after the status date; a code glued to the end of
  its own BA name ("PARTNERSHIPA5D1"). Otherwise it is left blank.
- The field and pool code PDFs are downloaded and split but **not stored**.

1.4 **Store** (`save_reference_tables`), one transaction: delete and insert `petrinex_ba` and `petrinex_facilities`,
and replace the `loads` row (`petrinex_reference`, unit `snapshot`). An empty BA or facility list raises before
anything is written.

1.5 **No embedding.** This source has `embed = False`, so its rows are not put in the vector database; any old
Petrinex vectors are deleted (`vector_store.remove_db`).

### 2. AER in-situ presentations (`pipeline/sources/aer_insitu.py`, run by `update.update_source`)

2.1 **Download** (through `bronze.fetch`, but without saving to bronze):
- AER's in-situ presentations page; every PDF link containing "insitu-presentations" (duplicates dropped).
- AER's Active In-Situ Scheme Approval Well List (XLSX), read into memory only.
- Each PDF **only if its cached text is missing**. The cache is `data/documents/aer_insitu/<name>.json` (URL, date,
  page texts). The PDFs themselves are not kept.

2.2 **Changes:**
- Page text extracted with pypdf; copyright footer lines removed; pages under 80 characters dropped.
- Approval list: header on row 3; the approval number is its leading digits (the amendment letter is dropped); the most
  common holder, name and scheme per number.
- Year, approval number and presenter are read from the file name. The BA code comes from the approval list, else from
  `FILE_NAME_HOLDERS` (newer schemes and one typo), with `linked_by` recording which.
- Each page becomes a document tagged with title, URL, page, year, approval, scheme and holder BA code, then split into
  1,200-character chunks with 100 characters of overlap.

2.3 **Store** (`save_tables`), one transaction: delete and insert `insitu_presentations`; replace the `loads` row
(`aer_insitu`, unit `snapshot`).

2.4 **Embed** (`update.update_source`): each chunk's "title + text" is embedded with `all-MiniLM-L6-v2`. Chunks whose
text is unchanged reuse their stored vectors; only new chunks are encoded. A new FAISS index and chunk file are
written to `data/vector_db/aer_insitu_*` through temporary files, then swapped in.

> Note: the table is committed before embedding. If embedding fails, `insitu_presentations` is already new while the
> vector files stay old.

### 3. Petrinex monthly volumes (`pipeline/sources/petrinex_volumes.py`, `update_volumetric`), Alberta then Saskatchewan

3.1 **Choose the months.** From the stored `loads` rows (`petrinex_volumetric` / `petrinex_volumetric_sk`):
- months from 2022-01 to the current month that aren't stored yet;
- stored months without facility or per-well totals (one-off backfills, 2026-10-05 and 2026-10-26);
- the last 12 stored months (refreshed every time, because Petrinex revises recent months).

3.2 **Download** each month from `.../publicdata/API/Files/{AB|SK}/Vol/{YYYY-MM}/CSV` (plain `requests`, 2 attempts,
300 s). A 404 means "not published yet": the month is skipped. If the file's SHA-256 equals the stored fingerprint and
the month already has facility totals, the month is skipped. The file is kept in memory only.

3.3 **Changes:**
- The zip inside the zip is opened; only the needed columns are read, as text.
- The file must contain exactly the requested production month, otherwise the month fails.
- Volume is converted to a number; masked values ("***") become blank.
- **Operator totals** → `volumes`: summed per month × operator code × operator name × activity × product. Every
  activity and product is kept, zeros too.
- **Facility totals** → `facility_volumes`: only activities PROD, INJ, FLARE, VENT and FUEL, rows with a facility ID,
  summed per month × facility × operator × activity × product; zero totals dropped.
- **Facility details** → `volume_facilities`: the first row per facility (subtype, location, township/range).
- **Per-well volumes** → `well_production` (for the map): rows whose From/To is a well (`FromToIDType` WI), the products
  the operator metrics use (PROD oil, condensate, gas, water; INJ water, gas, steam) pivoted into columns per well
  event × month; zeros blank, wells with none of these dropped. A month's wells add up to its operator totals.
- A `province` column is added. Volumes stay in the file's units (m³, 10³m³); months stay "YYYY-MM".

3.4 **Store**: one transaction per month and province. Delete that month's `volumes` and `facility_volumes` rows, then
insert; the same for `well_production`; refresh `volume_facilities` for facilities whose last month is this one or
older; replace the month's `loads` rows (`petrinex_volumetric`, `petrinex_facility_volumes`, `petrinex_well_volumes`;
`_sk` for Saskatchewan; unit = the month, fingerprint = the file's SHA-256).

3.5 **Failure**: a failing month is recorded on its own and keeps its previous rows; the other months still load.

### 4. AER datasets (`pipeline/sources/aer.py`, `update_aer`), one after another

4.1 **Download** each through `bronze.fetch` (descriptive User-Agent, 2 attempts), with `If-Modified-Since` = the last
load. A 304 or an identical SHA-256 means unchanged: skipped. A table whose stored columns differ from `db.py` is
always re-downloaded and rebuilt. No bronze copy is kept.

| Order | Dataset | Table | Minimum rows | Changes (`parse_*`) |
|---|---|---|---|---|
| 4.2 | Well Licence List (all Alberta, CSV) | `well_licences` | 400,000 | licence number and status trimmed; BA code = the 4 characters in brackets at the end of the company name; status date "DD Mon YYYY" → YYYY-MM-DD |
| 4.3 | FIS Incident Release Report (CSV) | `incidents` | 50,000 | 30 columns; text trimmed; released / recovered volumes as numbers (units kept as given, never added together); injuries and fatalities as whole numbers; 4 dates converted; substances 2–4 joined into `other_substances` |
| 4.4 | Inactive Well Licence List (XLSX) | `inactive_wells` | 30,000 | header on row 3; 7 columns trimmed; inactive date → YYYY-MM-DD |

4.5 **In all three**, rows without a BA code are dropped (about 7,000 old releases).

4.6 **Store** (`save_snapshot`), one transaction per dataset: delete the whole table (dropped and recreated if its
columns changed), insert, and replace the `loads` row (the dataset key, unit `snapshot`). Too few rows raises before
the write, so the previous table stays. Each dataset fails on its own.

---

## Part B: the pipeline sources (bronze → silver)

### 5. How every pipeline source is processed (`pipeline/runner.py`, `run_source`)

Steps 6–15 each go through these sub-steps, in this order. The sources run in the order of `SOURCES` in
`pipeline/sources/__init__.py`.

5.1 **Fetch** (`source.fetch`, using `bronze.fetch`): GET (or POST with JSON), 2 attempts, the Atlas User-Agent, and
`If-Modified-Since` when the source sends the previous fetch time. A 304 returns "not changed". After two failures it
raises "download failed".

5.2 **Save to bronze** (`bronze.save`): the file's SHA-256 is compared with its `bronze_files` row. Same hash and the
file exists: only `checked_at` is updated. Otherwise the file is written to `data/bronze/<source>/<name>` (via a
temporary `.part` file) and its `bronze_files` row replaced.

5.3 **Fingerprint** (`bronze.fingerprint`): one SHA-256 over every file's hash plus the source's `rules_version`.

5.4 **Skip if unchanged**: no file changed and the fingerprint equals the one stored in the source's silver `loads`
row → "unchanged", nothing more is done. Bumping `rules_version` (because the cleaning changed) forces a rebuild from
bronze without a new download.

5.5 **Clean** (`source.to_silver`): reads the bronze files and returns the silver tables plus the company name links.
The changes for each source are listed in steps 6–15.

5.6 **Check** (`quality.record(source.checks(...))`): every check result is saved to `quality_checks` and printed.
**A `fail` stops the source here** (it raises `QualityError`): silver is not written, the previous silver stays, and
the new bronze file is kept, so the next update tries again. A `warn` is only recorded.

5.7 **Replace silver** (`silver.replace`), **one transaction** for all of it:
- for each table: delete its rows first (only the source's provinces when the source is province-scoped and the table
  has a `province` column; otherwise the whole table), then insert. If the table's columns changed in `db.py` it is
  dropped and recreated in the same transaction; for a province-scoped table that raises instead ("rebuild every source
  that writes it");
- replace the source's rows in `company_links` (published name → BA code);
- replace the source's `loads` row (unit `silver`, rows, fingerprint, time).

**Shared cleaning helpers** (`pipeline/silver.py`): `text` (trim, collapse spaces, empty → blank), `number` (remove
thousands separators), `iso_date`, `business_number` (the first 9 digits, else blank), `column` (find a bilingual
header by its English start), `match_key` (upper case, "&" → AND, punctuation and legal words such as INC, LTD, CORP,
ULC, LP, PARTNERSHIP removed).

**Name linking** (`pipeline/companies.py`): `link(names, ba_code_index())` matches a published name to a BA code **by
exact `match_key` only**. The index is built in this order, a key taken by an earlier step never replaced: Alberta
volume names, then Saskatchewan's, then BC's (each the name in the latest month, only when one code has it), then
ACTIVE names on the Petrinex BA list (only when one code has the name). A name two codes share is left out. Nothing is
matched by guessing.

### 6. BC Energy Regulator (`sources/bcer.py`, `BCERSource`; key `bcer`, scoped to BC)

6.1 **Download**: `prod_csv.zip`, `drill_csv.zip` and `facindex.csv` from `https://iris.bcogc.ca/download/`, each with
`If-Modified-Since`.

6.2 **Header check**: every member file the source uses must have its expected columns, else it fails.

6.3 **Changes, in order** (every member read as cp1252 text, title line skipped):
1. **Operators** (`clients.csv`) → `business_associates` (BC rows): code = `BC` + 5 digits.
2. **Production** (`_production`) → `bc_well_production`: the zone production files from 2022-01; months as YYYY-MM;
   each well's volumes are credited to its **current** operator (from `wells.csv`; BCER publishes no operator per
   month), else `BC00000`.
3. **Latest month**: injection and facility receipts are cut to production's latest month (the drilling zip is
   weekly, production monthly).
4. **Injection and disposal** (`_injection`) → `bc_well_injection`: water and gas injection joined to `projects.csv`
   for the scheme type; disposal from `water_gas_disposal.csv`; from 2022-01, zero and blank volumes dropped; credited to
   the well's current operator.
5. **Facility receipts** (`_receipts`): from 2022-01; each receipt credited to the facility's operator in that month
   (the `f_operator.csv` period with start ≤ month < end), else `BC00000`. **Lease fuel is never read** (some
   facilities report their whole throughput as fuel).
6. **Flaring and venting** (`_flaring`): flared and vented gas per month × operator, zeros dropped.
7. **Well locations** (`_well_locations`) → `bc_well_locations`: surface location normalised; latitude/longitude
   from packed DDMMSSss values, west negative.
8. **Facilities** (`_facilities`) → `bc_facilities`: `facility_id` = `BC` + 8 digits; dates DD-MON-YY. Coordinates,
   first that applies: wells at the same surface location ("well site"), the NTS quarter unit's centre ("NTS unit"),
   wells in the same DLS section ("section"), then township ("township"). Cancelled facilities are kept here and left
   out later (summaries, map).
9. **Facility volumes** (`_facility_volumes`) → `facility_volumes` (BC rows): receipts per month × facility ×
   operator × activity × product (PROD gas/oil/water, FLARE, VENT), zeros dropped.
10. **Codes** (`codes.csv`) → `bc_codes`: table × code × description (formation names, scheme types...).
11. **Wells** (`_wells`) → `well_infrastructure` (BC rows): one row per well × drilling event,
    `well_id` = `BCWI` + WA number + event + `0`; the current status only on the latest event; area from the first
    completion; "horizontal" when the well name contains "HZ".
12. **Completions** (`_completions`) → `bc_completions`: workovers from 2022-01-01, one per workover key, credited to
    the well's current operator.
13. **Volumes** → `volumes` (BC rows): PROD per month × operator × product, plus FLARE/VENT gas, plus INJ WATER =
    water injected + disposed.
14. **Facility details** (`_volume_facilities`) → `volume_facilities` (BC rows).
15. **Facility operator history** (`_facility_history`) → `facility_operator_history` (BC rows): operator periods
    as YYYY-MM, an empty end = current; names from `clients.csv`, else from `facindex.csv`.

6.4 **Checks**: fails on too few operators, wells, production rows, facility periods or locations; duplicate keys; a
non-BC row in a province table; production older than 3 months; PROD gas in `volumes` differing from the well
production by more than 0.01%; **any FUEL row in `volumes`**; under 99% of wells with coordinates, or inside BC's box.
Warns on volumes credited to `BC00000`, facility periods without a name, under 95% of built facilities placed.

### 7. BC incidents, dormant wells and pipelines (`sources/bcer_registers.py`; key `bcer_registers`)

7.1 **Download** (no `If-Modified-Since`; unchanged files are caught by their fingerprint):
- pipeline incidents from BCER's "Incidents in BC" map service, 2,000 per page, coordinates in WGS 84;
- the Dormant Well Population CSV from `https://reports.bc-er.ca/ogc/f?p=200:81::CSV`;
- permitted pipeline segments from the `PASR_PL_SEGMENT_LN` map service, simplified to about 5 m.
Map-service features are sorted and written with sorted keys, so unchanged data gives identical bytes.

7.2 **Changes**:
- **Incidents** → `bc_incidents`: dates from epoch milliseconds; volume as a number; latitude/longitude; one row per
  incident ID.
- **Dormant wells** → `bc_dormant_wells`: WA number zero-padded to 5; DD-MON-YYYY dates; one row per well. These follow
  BC's dormancy rule, not Alberta's inactive list.
- **Pipelines** → `bc_pipelines`: `segment_id` = project-segment; approval and cancel dates; the operator name; the route
  as JSON rounded to 5 decimals.
- **Links**: incident permit holders, dormant-well operators and pipeline operators linked by exact name.

7.3 **Checks**: fails on too few incidents (400), dormant wells (9,000) or segments (5,000), or duplicate IDs; warns if
under 80% of incident and dormant-well names link.

### 8. BC petroleum and natural gas titles (`sources/bc_tenure.py`; key `bc_tenure`)

8.1 **Download**: `ips_extract.zip` (the Provincial Oil and Gas Tenure Registry Extract) from the BC Data Catalogue,
with `If-Modified-Since`.

8.2 **Changes** (pipe-separated latin-1 files inside a folder named after the month):
- **Titles** → `bc_titles`: dates cut to YYYY-MM-DD; area, bonus and $/ha as numbers.
- **Holders** → `bc_title_owners`: title × client code × share (%), client name from `Clients.csv`.
- **Tracts** → `bc_title_tracts`, **rights** → `bc_title_rights` (by formation zone), **wells** → `bc_title_wells`.
- **Land shapes** → `bc_title_shapes`, active titles only (`_shapes`). The registry's own polygons are "Access Only",
  so Atlas draws the land from each tract's grid references:
  - each reference is read with `geo.tract_cells`: a number, an optional `F` (fractional: only part of the cell, which
    part not given) and an optional half (N/S/E/W) or quarter (NE/NW/SE/SW);
  - NTS units become exact boxes (`geo.nts_unit_box`);
  - DLS sections are drawn **as quarters** (`geo.dls_quarter_box`), so a half or quarter section is just that part,
    using a grid fitted to BC's surveyed well locations (`geo.fit_dls`, which reads `bc_well_locations` from step 6:
    this source must run after BCER);
  - fractional cells are drawn whole and counted (`fractional`); cells that can't be placed are counted (`missing`);
  - a title's boxes are merged and its outline traced (`geo.land_shape`); its centre is the mean of its boxes.
- **Links**: holder names linked by exact name.

8.3 **Checks**: fails on under 30,000 titles or 8,000 active, or duplicate title or title × holder; warns if under 97%
of cells are placed or under 50% of active area (hectares × share) is held by linked companies.

### 9. AER spatial files (`sources/aer_spatial.py`; key `aer_spatial`)

9.1 **Download**, with `If-Modified-Since`: ST37 List of Wells in Alberta (`ST_37_Excel.zip`, ~184 MB), ST102 Facility
List (`ST102-SHP.zip`), the FIS release points (`FIS_EDD_SHP.zip`) and the Enhanced Pipeline file (`Pipelines_SHP.zip`,
~168 MB), all from static.aer.ca.

9.2 **Changes** (shapefiles read by `pipeline/shapefile.py`: the attribute table and the points / lines, no GIS library;
the NAD83 degree copies, `*_GCS_NAD83`, are read):
- **Wells** → `ab_well_locations`: ST37's surface-hole sheet, one row per licence (as Petrinex writes it: "0000007"),
  surface latitude/longitude and location; points outside Alberta's box left unplaced.
- **Facilities** → `ab_facility_locations`: one point per Petrinex facility ID, with its operator code, subtype and status.
- **Releases** → `ab_release_locations`: one point per incident number (joined to AER's `incidents` in step 17).
- **Pipelines** → `ab_pipelines`: one row per segment (AER's `PLLICSEGID`), licence-line, status, substance, length (km
  × 1000), diameter, material, ends, approval date, licensee code; the route as JSON, rounded to 5 decimals with
  repeated points dropped (`aer_spatial.route`).

9.3 **Checks**: fails on under 500,000 wells, 100,000 facilities, 70,000 releases or 280,000 segments; warns if under
95% of wells are placed.

### 10. Saskatchewan map services (`sources/sk_energy.py`; key `sk_energy`)

10.1 **Download**: five layers of the Ministry of Energy and Resources' ArcGIS services (`gis.saskatchewan.ca`), paged
2,000 at a time in degrees (`outSR` 4326), only the fields used: vertical and non-vertical wells (attributes only),
incidents, pipelines and flowlines (routes simplified to ~5 m). No Last-Modified: an unchanged layer is found by its
fingerprint.

10.2 **Changes**:
- **Wells** → `sk_well_locations`: one row per completion; its UWI without dashes is Petrinex's SK well ID (SKWI...);
  surface latitude/longitude, location, status, formation and pool.
- **Incidents** → `sk_incidents`: one per reference (an incident in several versions: Current, then Legacy2025, then
  Legacy); the reporting company's code, the substance with the largest released volume, volumes (no unit given),
  land location, the point.
- **Pipelines** → `sk_pipelines`: pipelines and flowlines, one row per segment, the owner's code; routes as step 9.

10.3 **Checks**: fails on under 150,000 completions, 40,000 incidents or 80,000 segments; warns if under 95% of
completions are placed.

### 11. GHGRP facility emissions (`sources/ghgrp.py`; key `ghgrp`)

11.1 **Download**: two CSVs from ECCC's Data Mart (emissions by gas, 2004 on; emissions by source, 2022 on), with
`If-Modified-Since`.

11.2 **Changes** (read as UTF-8 with its BOM removed; bilingual headers found by their English start):
- **`ghgrp_emissions`**: province names → AB / SK / BC, other provinces dropped; facility, location, industry (NAICS),
  company names, Business Number (9 digits) and emissions by gas.
- **`ghgrp_sources`**: emission source codes → labels (flaring, venting, fugitive…); rows with no source dropped.
- **Links**: company legal names linked by exact name.

11.3 **Checks**: fails on too few rows per province or duplicates; warns if totals or Business Numbers are under 95%
filled, a total is negative, the latest year is over 3 years old, or under 40% of the latest year's oil and gas CO2e
is linked.

### 12. Federal grants and contributions (`sources/grants.py`; key `federal_grants`)

12.1 **Download**: one query (paged 10,000 rows) to open.canada.ca's datastore for every operator name in `volumes`
plus GHGRP names linked to an operator, each in its own spelling, upper case and title case. Saved as one JSON file.

12.2 **Changes** → `federal_grants`:
- **Amendments**: only each agreement's latest amendment is kept. Its value is the amended total, so values are never
  summed.
- department, program, title (500 characters), description (1,000), names, Business Number, value, ISO dates;
- `relevant` = 0 for employment programs (e.g. Canada Summer Jobs): flagged, not removed;
- **Links**: by exact name (GHGRP's own name links win on a clash), then by Business Number.

12.3 **Checks**: fails on duplicate agreements; warns on missing or negative values or under 90% of recipients linked.

### 13. Petrinex facility operator history (`sources/petrinex_operator_history.py`; scoped to AB and SK)

13.1 **Download**: `Facility Operator History` zips for AB and SK from Petrinex's public data API (no
`If-Modified-Since`; fingerprint only).

13.2 **Changes** → `facility_operator_history` (AB and SK rows): 9 columns; operator code upper-cased; an end month of
**"9999-12" becomes blank** (= the current operator).

13.3 **Checks**: fails on too few rows (AB 300,000, SK 50,000), duplicate facility × start month, under 99% with an
operator, or bad months; warns on a facility with two open periods or a BA code of the wrong length.

### 14. Petrinex business associates (`sources/petrinex_business_associates.py`; scoped to AB and SK)

14.1 **Download**: `Business Associate` zips for AB and SK.

14.2 **Changes** → `business_associates` (AB and SK rows): columns renamed (code, legal name, corporate status and
date, amalgamated into); codes upper-cased; dates cut to YYYY-MM-DD. Nothing is applied here; amalgamations are used
in step 16.

14.3 **Checks**: fails on too few rows, duplicate codes, or a company amalgamated into itself; warns on an amalgamation
into an unlisted code or a bad date.

### 15. Petrinex well infrastructure (`sources/petrinex_well_infrastructure.py`; scoped to AB and SK)

15.1 **Download**: `Well Infrastructure` zips for AB and SK (67 MB for Alberta).

15.2 **Changes** → `well_infrastructure` (AB and SK rows): 19 columns renamed; one row per well (the first linked
facility kept); codes upper-cased; "N/A" statuses → blank; dates kept as given.

15.3 **Checks**: fails on too few rows (AB 500,000, SK 100,000), duplicate wells, or under 99% with a licensee; warns
on Alberta field names under 95% filled or spud dates not YYYY-MM-DD.

---

## Part C: gold

### 16. Company groups (`pipeline/company_ids.py`, `build_companies`)

16.1 **Reads**: `volumes` (each code's latest name and province), the Petrinex BA list, `company_links`,
`business_associates` (Saskatchewan amalgamations), `facility_operator_history`, and the **confirmed** rows of
`reference/company_review.csv`.

16.2 **Rules, in order**:
1. Every volume reporter, every linked code and every confirmed code on the BA list gets a company (`CO-<code>`) with
   its identifiers (BA code, names, Business Numbers).
2. A child confirmed under two different parents gets neither (reported).
3. **Confirmed review rows** first: subsidiary, successor (with its date) and alias.
4. **Official amalgamations, Saskatchewan only** (`AMALGAMATION_PROVINCES`): an amalgamated code that matters becomes
   a successor of the code it merged into; chains are followed; a confirmed parent wins; loops are skipped.
5. **Same company** for codes still without a parent: an SK or BC code whose cleaned name equals exactly one Alberta
   reporter's joins it (BC falls back to the single ACTIVE Alberta BA-list code of that name).
6. Each company's group = the top of its parent chain.

16.3 **Checks**: fails on a parent cycle; warns on unusable review rows, amalgamation loops, a Business Number in two
groups, or a placeholder Business Number.

16.4 **Store**, one transaction: `companies`, `company_identifiers`, `loads` (`companies`, unit `table`).

### 17. Conformed tables (`pipeline/conformed.py`, `build_conformed_safely`)

17.1 **`incident_events`** = every source's incidents in one table: AER releases projected unchanged (source `aer`,
province AB) plus BC pipeline incidents (source `bcer`, operator code from their name link, cause, volume in m³). The
report, summaries and monthly series count `source = "aer"` only; the Incidents page shows both.

17.2 **The map's tables** (`pipeline/conformed_map.py`), every province in one shape:
- **`well_locations`**: a map well is a licence (BC: the WA number) at its surface location: BC's `bc_well_locations`,
  Alberta's ST37 rows, Saskatchewan's first placed completion per licence (completion → licence through Petrinex Well
  Infrastructure).
- **`facility_locations`**: BC's facility list (cancelled permits left out), Alberta's ST102 points, and Petrinex
  reporting facilities with no point (all of Saskatchewan's) placed at the wells of their land location: the same LSD
  ("well site"), else section, else township (`conformed_map.place`).
- **`pipeline_segments`**: BC's (operator code from the name link), Alberta's and Saskatchewan's segments with routes.
- **`inactive_well_events`**: BC's dormant wells and Alberta's inactive wells (Directive 013), each province's own rule.
- **`incident_events`** also takes AER releases' points (from step 9) and Saskatchewan's incidents (source `sk`).
- **`well_production`**: BC's per-well rows copied in (well ID = WA number - event), replacing only BC's rows.

17.3 **Store**, one transaction: the conformed tables and `loads` (`conformed`). No checks.

### 18. Facility transfers (`pipeline/gold/transfers.py`, `build_transfers`, first part of `build_gold`)

18.1 **Moves**: consecutive operator periods of the same facility where the operator changes, grouped by month ×
seller × buyer (facility count, names, top 3 facility types).

18.2 **Kind**:
- `merger`: the seller is a successor in the buyer's group; or the seller turned AMALGAMATED on the Alberta BA list
  within 6 months and this buyer got at least half of what it moved in that time;
- `internal`: both codes in one group;
- `asset transfer`: everything else.
A "deal" (10+ facilities in one move) is used for counts only.

18.3 **Store**, one transaction: `facility_transfers` and `loads`. No checks.

### 19. Operator and company summaries (`pipeline/gold/operator_summary.py`, `build_operator_summary`)

19.1 **Per BA code** (one row per code in `volumes`): volumes over the last 12 stored months and the 12 before (metric
definitions from `backend/metrics.py`); boe = (oil + condensate) m³ × 6.2898 + gas 10³m³ × 35.3147 ÷ 6, per day; liquids
share, water/oil ratio, flared + vented share; changes only when both periods are full and large enough.

19.2 **Parts**, each **totalled per BA code first, then joined on the code** (never a row-to-row join, which would
multiply rows): company group, BA status, facilities (Petrinex + BC, cancelled BC permits left out), well licences, AER
releases, inactive wells, GHGRP (latest year and the one before, by linked names and confirmed aliases), grants
(relevant only), transfers (not internal), wells. A part runs only if its source has loaded.

19.3 **Operator numbers** (`assign_operator_ids`): a code seen for the first time gets the next number; numbers never
change (`operator_numbers`, committed before the summary).

19.4 **Company summary** (`compute_company_summary`): one row per company group, members without volumes included;
counts and volumes summed, shares and changes recalculated from the sums, top failure type and cause recounted.

19.5 **Store**, one transaction: `operator_summary`, `company_summary` and their `loads`. A table whose columns
changed is recreated first.

### 20. Monthly series per target (`pipeline/gold/monthly.py`, `build_target_monthly`)

20.1 Each target on `business_context/target_operators.csv` → its BA codes → their whole company groups.

20.2 Rows per target × month (2022-01 on) × "All" plus each province with volumes: the same metrics per month, plus
wellbores spudded, facilities bought and sold (internal moves left out, mergers kept), and AER releases (All and AB
rows only).

20.3 **Store**: `target_monthly` in one transaction, then its `loads` row. Menu 8 copies it to an export database.

### 21. The Exports page's files (`pipeline/gold/exports.py`, `build_exports`)

Every export on the Exports page, written ready to download so a download only streams a file: each one built from the
stored tables (`EXPORTS`: operator × month, facility × month, the target list's monthly series, operator × year with
GHGRP and grants, the wells, facilities, deals, BC land holdings and incidents registers, the summaries and the
target-list cuts), keys first, written gzipped to `data/exports/latest/<key>.csv.gz` (through a `.tmp` file), then the
index `manifest.json` (title, grain, rows, size, saved CSV size, build time, the data's latest month, and each column with
what it holds). One failing export keeps its previous file; an export with no rows is dropped from the index. About 70 s.
Menu 5 runs it too. `GET /exports` serves the index, `GET /exports/<key>` the file with `Content-Encoding: gzip`.

### 22. Company link suggestions (`pipeline/company_candidates.py`, `write_candidates`)

Suggestions for a person to review, never applied: brand families, unlinked GHGRP oil and gas reporters, AMALGAMATED
codes whose facilities now sit with one operator, shared Business Numbers. Written to `data/company_candidates.csv`
(or the review file on the very first run). A failure here is printed only.

---

## Which step writes each table

| Table | Step | Layer |
|---|---|---|
| `petrinex_ba`, `petrinex_facilities` | 1 | loader |
| `insitu_presentations` (+ `data/vector_db/aer_insitu_*`) | 2 | loader |
| `volumes` | 3 (AB, SK), 6 (BC) | loader / silver |
| `facility_volumes`, `volume_facilities` | 3 (AB, SK), 6 (BC) | loader / silver |
| `well_licences`, `incidents`, `inactive_wells` | 4 | loader |
| `bronze_files` | 5 (every pipeline source) | bronze |
| `quality_checks` | 5, 14 | |
| `company_links` | 5 (per source) | silver |
| `bc_well_production`, `bc_well_injection`, `bc_codes`, `bc_completions`, `bc_well_locations`, `bc_facilities` | 6 | silver |
| `business_associates` | 6 (BC), 12 (AB, SK) | silver |
| `well_infrastructure` | 6 (BC), 13 (AB, SK) | silver |
| `facility_operator_history` | 6 (BC), 11 (AB, SK) | silver |
| `bc_incidents`, `bc_dormant_wells`, `bc_pipelines` | 7 | silver |
| `bc_titles`, `bc_title_owners`, `bc_title_tracts`, `bc_title_rights`, `bc_title_wells`, `bc_title_shapes` | 8 | silver |
| `ghgrp_emissions`, `ghgrp_sources` | 9 | silver |
| `federal_grants` | 10 | silver |
| `companies`, `company_identifiers` | 14 | gold |
| `incident_events` | 15 | gold (conformed) |
| `facility_transfers` | 16 | gold |
| `operator_summary`, `company_summary`, `operator_numbers` | 17 | gold |
| `target_monthly` | 18 | gold |
| `data/exports/latest/*.csv.gz`, `manifest.json` (files) | 19 | exports |
| `update_runs`, `update_log` | around the whole update (see below) | bookkeeping |
| `loads` | every step (one row per source and unit) | |

## The update log (`backend/update_log.py`)

`update_all_sources` records each run from outside the steps: `update_log.start` reads the `loads` records before step
1, and `update_log.finish` (in a `finally`, so a failed run is recorded too) compares them afterwards. Each source in
`update_log.SOURCES` is **changed** (a newer `loads` time: rows before and after, new months), **unchanged** or
**failed** (the run's failures, by `alerts.record` key); failures in steps 16–22 are listed too. The run and its "what's
new" lines go to `update_runs`, each source's result to `update_log`, in one transaction; nothing is ever overwritten, so
the history builds up. Each source also has a usual rhythm (days); `freshness` flags it overdue past 1.5 × that.
`GET /updates` serves both; the app shows them as the bell's "What's new", a toast when a new update is recorded, and the
Data sources page's What's new, Sources and Update history. Logging never stops an update: its errors are printed only.

## Order dependencies to keep

- **BCER (6) runs first among the pipeline sources**: name linking in 7–10 includes BC volume names, and the land grid
  in 8 is fitted to BCER's well locations.
- **Petrinex volumes (3) run before the pipeline sources**: name linking uses the volume reporters' names, and the
  grants query (10) is built from them.
- **Company groups (14) run after every source** and before gold (15–18), which all read the groups.

## Known gaps (not bugs fixed yet)

- Steps 1–4 keep no bronze copy, so they can't be rebuilt without downloading again.
- Step 2 commits its table before embedding (a failed embedding leaves the table newer than the vectors).
- Step 19 recreates a changed table before its write transaction, and commits operator numbers before the summary.
- Step 20 writes the table and its `loads` row in two transactions.
- Steps 17–20 have no quality checks; only the sources and company groups (16) do.
- A failed download in a pipeline source currently reports as E900 ("unexpected") instead of a download code, and a
  source fetching several files fails whole when one file can't be downloaded (seen with BCER's dormant-well report).
