# BC Map: design

Date: 2026-10-20. Deadline: **end of October 2026** (the user's boss needs it; most of the outputs they need are from BC).

## Intent

Atlas is moving from a report tool towards a **data integration tool with spatial analysis**: one click (menu 3) pulls
every public source together, and the user can look at it on a map, for internal research. The first map is **British
Columbia only**, because that is what the user's boss needs now. Alberta and Saskatchewan follow later (their wells have
no coordinates in Atlas yet, see Non-goals).

The Data overview page stays **numbers only**. The map is a new page.

## What the user asked for (their words, summarised)

- A **Map** page, layout "A" from the mockups: the map fills the page, filters on the left, details on the right when you
  click something.
- Layers: **production, acquisitions, incidents, facilities** (and wells), "projected on a map layer" (a real base map
  under the points).
- Sort / filter by **operator, wells and location**.
- **Select several locations at once and see their information combined** ("cluster their information").
- **Performance is a priority.**
- BC must have the same information as AB and SK (the in-progress plan
  `docs/superpowers/plans/2026-10-20-bc-facilities-incidents-dormant.md` does that, see Order of work).

## Goals

1. A Map page (`#/map`, a tab after Data overview) showing every BC well, BC facility, BC pipeline incident and BC
   facility that changed operator, on a base map, for any operator or all operators.
2. Click a well, facility or incident: its details and history in a right-hand panel.
3. Select several places (click, add with Shift+click, or draw a shape; several shapes allowed): the right-hand panel shows
   their combined numbers and an export.
4. Fast at BC scale (targets below), with a data layout that can later take Alberta and Saskatchewan's ~800,000 wells.
5. The coordinates are worked out by menu 3 (no extra step, no LLM requests).

## Non-goals (this round)

- Alberta and Saskatchewan on the map (no well coordinates stored; AB/SK production per well isn't kept). The page and the
  API should not assume BC forever (a `province` field everywhere), but nothing for AB/SK is built now.
- Pipelines as lines (not in the data).
- Changing the report (one LLM request, its evidence) because of the map.
- Spatial analysis beyond selection totals (buffers, heat maps, distance queries...). Later, if wanted.

## Anti-goals (it would be a failure if...)

- The map is slow: stutters when panning, or the page takes long to open.
- A location that was estimated is shown as if it were surveyed (approximate points must say so in their details).
- The page fills with explanatory text (the user's standing preference: no notes or ⓘ boxes; explain in conversation).
- Numbers on the map disagree with the same numbers elsewhere in Atlas without a stated reason.

## What's on the page (layout A)

- **Top bar** (the existing sticky filter bar style): Operator (All, or a target's company group, or any BC operator:
  the existing `OperatorSelect` pattern), Search (well name, WA number, facility code or name, location text), and the
  selection tools: **Click**, **Draw area**, **Clear selection**.
- **Left rail**: layer switches (**Wells**, **Facilities**, **Incidents**, **Acquisitions**); **Colour wells by** (Status,
  Production, Operator); **Well status** filter (producing, suspended, abandoned, dormant, other); base map choice
  (e.g. Map / Satellite if the provider offers both).
- **Map**: points in WebGL; a small legend.
- **Right panel**, one of:
  - **Nothing selected**: totals for what's on screen (wells, facilities, production last month), or empty: builder's
    choice.
  - **One well**: name, WA number, surface location, operator, status and fluid, field, formation(s), spud and drill
    dates, linked facility, monthly production since 2022 (small chart), fracs (from `bc_completions`), injection /
    disposal (from `bc_well_injection`), dormant status (from BC dormant wells, plan Task 5), pipeline incidents within
    about 1 km (my call; builder may tune).
  - **One facility**: code, name, type, operator, status, location (exact or approximate), operator history (from
    `facility_operator_history`), monthly production / flaring / venting (plan Task 4), wells linked to it.
  - **One incident**: date, permit holder (and linked operator), site type, product, volume, cause.
  - **A selection** (several points and/or shapes): wells (by status), facilities, production in the latest month and a
    monthly line since 2022, pipeline incidents in 5 years, facilities that changed operator since 2022, operators present
    with their share of production, and a row per drawn shape; **Export selection** (a CSV of the selected wells with
    their key fields and last-12-month production, plus the monthly totals: zip or two files, builder's choice).
- Colours from the existing palette and the data-viz order already used on the Data overview (blue / aqua / orange,
  gold for facilities and selection outlines).

## Data (all BC; what exists and what this adds)

| Need | Source | State |
|---|---|---|
| Well coordinates | BCER `wells.csv` in `drill_csv.zip` (already downloaded): `Surf Nad83 Lat` / `Surf Nad83 Long`; 39,817 of 39,907 wells have them. Format looks like DDMMSSss (`49085314` = 49°08'53.14"); longitude is west (store negative). **Verify the format against a known well before relying on it.** | New: store them (a new table, e.g. `bc_well_locations`; existing tables keep their columns) |
| Production per well | `bc_well_production` (monthly, 2022-01 →, 11,875 wells, 11,873 located) | Exists |
| Facility list | `facindex.csv` (already downloaded) | Plan Task 3 |
| Facility coordinates | Facilities have survey text only (`NTS B- 038-J/094-H-02` 17,957; `DLS 16-12-084-14` 6,190). **22,858 of 24,150 match a well's surface location exactly** (after removing spaces): use that well's coordinates. The rest: computed from the NTS / DLS grid (approximate, marked so). | New |
| Facility production | `f_receipt.csv` (already downloaded) | Plan Task 4 |
| Pipeline incidents (points) | BCER incidents feature service (has coordinates) | Plan Task 5 |
| Dormant wells | BCER dormant well CSV (by WA number → the well's coordinates) | Plan Task 5 |
| Acquisitions | `facility_transfers` / `facility_operator_history` BC rows (89 BC moves, 2,748 facilities since 2022-01) | Exists |
| Operators | BC codes and company groups as everywhere else in Atlas | Exists |

Known data caveats the page must not hide (in conversation and docs, not on the page): BC volumes in `volumes` are
credited to each well's *current* operator (on the map each well has one operator, so this is consistent); facility gas
is 98.9–99.8% of well gas; BC incidents are pipelines only; "dormant" is BC's rule, not Alberta's "inactive".

## Performance targets

- Map page open, points drawn: **under 2 s** on the office PC after the first load.
- Pan / zoom: smooth with every BC point shown.
- Selection panel: **under 1 s** for any selection, including all of BC.
- Click details: **under 0.5 s**.
- Menu 3 grows by **under 1 minute** for the BC map's work.

## How it gets made (my calls unless marked)

- **Map library**: MapLibre GL JS (open source, WebGL; new npm dependency). Builder may choose deck.gl on top if needed.
- **Points to the browser**: at BC scale (~40k wells, ~24k facilities, ~500 incidents) one compact payload per layer,
  built once and cached on the server (like the incident log's gzipped cache keyed on `loads` times), not map tiles. Keep
  the API shaped so AB/SK can later switch to tiles without changing the page.
- **Selections** computed on the server: point-in-polygon over the cached points, then sums from per-well monthly arrays
  held in memory. The browser sends the shapes and clicked IDs; only results come back.
- **Base map**: a street / terrain map from a provider whose terms allow free internal use **with no account or key**
  (OpenStreetMap-based), so new team members have no extra setup. OpenStreetMap's own tile servers don't allow heavy use.
  **Check the provider's terms before choosing**; record the choice and its terms in CLAUDE.md and the Data sources page
  credits. **Satellite imagery is out of this round** (it needs an account and key); the left rail has no base-map switch
  until then (my call).
- **Selection by BC field** (fields exist in the data) instead of Alberta's township grid: optional, if time allows.
- **Lean UI**: labels, units and legends only.

## Order of work (my call, for the deadline)

1. Plan Tasks 3, 4, 5 (BC facility list, facility production, incidents + dormant wells): the map's layers need them.
   Task 5 loads `bc_incidents` and `bc_dormant_wells` (and BC rows into `incident_events`, which Task 1 built); BC rows
   into `inactive_well_events` wait for Task 2. The map reads `bc_dormant_wells` directly (my call: keeps Alberta-facing
   proof work out of the deadline window).
2. BC coordinates (wells, facilities).
3. The Map page and its API.
4. Plan Tasks 2, 6, 7 (conformed inactive wells; BC incidents/dormant in the Incidents page, report and summaries; docs),
   if the deadline allows; otherwise straight after.

Viewing (my call; the user said not to worry about it): Atlas runs locally as today; the boss sees it on the user's screen
or a copy of Atlas. No hosting, login or stand-alone export this round. Speed targets are for the office PC with its
graphics card.

Deadline scope (my call): everything above is in scope. Build so a usable map exists as early as possible: wells and
facilities with click details and selections first, then incidents, dormant wells and acquisitions layers, drawing shapes,
export and search.

## Constraints (from the project)

- Work in the `bc-registers` worktree; check on the DB copy, never the real `metafor.db`, until merged.
- No column changes to existing downloaded/silver tables; new tables only; bump `rules_version` when cleaning changes.
- AB/SK results unchanged (evidence and summary baselines).
- Tests never touch the network, email or the LLM, and don't change `data/` or `business_context/`.
- BCER data: internal use only (the user's decision, 2026-10-19); credited as "BC Energy Regulator".
- SQL portable (SQLAlchemy Core).

## Left to the builder

Table and endpoint names, payload format, how approximate facility points are computed from NTS / DLS, chart details in
the panel, exact layout sizes, the empty-selection panel, export layout, and anything not named above.
