# Montney playbook in Atlas: the views and features we need

The Montney playbook (29 December 2026) asks five questions of public data and wants, for each, how far public data
gets us and what else an operator would need. This folder holds the JIP's working files (the well data template). This
README lists what Atlas needs so the team can run the playbook inside the app instead of in spreadsheets.

Design (navigation, layout, components): `docs/superpowers/specs/2026-12-29-playbook-design.md` (on disk only).
Today's plan: `docs/superpowers/plans/2026-12-29-playbook-today.md` (on disk only).

## Can we build it?

Yes for BC, partly for Alberta. Nearly everything the playbook pulls is already loaded; what is missing is a few views
and the calculations behind them. Counts below were checked on the database copy on 2026-12-29 (Montney = BC formation
codes 5000, 4990, 4995, 4997).

| Use case | Public data in Atlas today | Verdict | Main gap |
|---|---|---|---|
| Week 1 data check | Every source's rows, load date, years and licence (menu 9, About the data); joins on province + licence (Linked exports) | Yes | Montney match rate per dataset not computed |
| 1 Completions and production | BC: 8,539 Montney wells with stages, 7,600 with treated length, 7,008 with 12-mo gas and water, 5,656 with frac water. AB: frac jobs with water and proppant | Partly | No bench picks (either province); AB wells carry no formation and no lateral length |
| 2 Water and money | Frac water by source type (AB 25,423 wells), produced water per well per month (Petrinex), disposal and receipts by facility, AB disposal wells, BC water permits, road haul km | Partly | Real costs, routing, storage, current blend ratio (operators) |
| 3 Chemistry and blending | BC: 9,936 Montney water analyses on 6,179 wells, 1969–2026; SO₄ / HCO₃ in nearly all, Ba / Sr in ~8,440. AB: TDS on frac water sources only | Partly (BC), No (AB) | AB analyses (AGS TDS dataset, new source); blend compatibility needs PHREEQC and a chemist |
| 4 Chemistry change | BC: 1,761 Montney wells sampled on 2+ dates, 688 on 3+ | Partly | Whether repeats are monitoring or one-off tests; intervention records (operators) |
| 5 Decision support | Built from 1–4; the haul map shows a pad's water options by road | No build (playbook: a one-page mock-up) | Validated results from 1–4 |

## Views and features

No new page: each use case goes into the page that already holds its data, with the filters that page already has
(Province, Formation, Window, Operator). Every view works for any formation and province Atlas covers; Montney is the
first selection, not a hard-coded one. How much data a view has (wells, samples, years) shows in its own panel counts.

| Use case | Where it goes | What is added |
|---|---|---|
| Week 1 data check | Exports, Tables | A "Data check" export; the Tables page already shows rows and columns |
| 1 Completions and production | Benchmarks; Water → Wells | Per-metre metrics, fluid window, minimum wells, grouping switch |
| 2 Water and money | Water → Movements (balance), Water → Wells (haul map) | Area balance, reuse potential, cost range |
| 3 Chemistry and blending | Water → new Chemistry tab; the map's well Details window | Ion ranges, quality screen, PHREEQC export |
| 4 Chemistry change | Water → Chemistry; the well Details window | Repeat samples, a well's ions over time beside its rate |
| 5 Decision support | Water → Wells haul map, Compare | Nothing new: the mock-up uses 1–4's results |

### Benchmarks (use case 1)
- New metrics beside the drilling and completion ones: frac water per metre, proppant per metre, 6-mo boe per 100 m,
  IP90 (first 90 producing days).
- Filters in the Peer group bar: fluid window (dry gas, liquids-rich gas, oil; from the gas-to-liquids ratio),
  minimum wells per group (20 for the playbook).
- Grouping switch (field, area, vintage band) to check the answer holds.
- Water → Wells already plots water against production per well (boe / m³, Pctl).

### Water → Movements: balance (use case 2)
- Balance by area and month: frac water demand, produced water, disposal and the remainder (Derived).
- Map of surplus and demand by area; reuse potential = the smaller of demand and produced water in the same area and
  window, less what is already reused.
- Cost range (every price Assumed, editable, low / base / high): disposal $10, fresh $1, treatment $6 per m³, blended
  disposal $15–25, trucking from the road haul km Water → Wells already computes. Python computes the result.

### Water → Chemistry, and the well Details window (use cases 3 and 4)
- A Chemistry tab on the Water page (same filter band): samples by area and age on a map, ion ranges (P10 / P50 /
  P90) for Na, K, Ca, Mg, Ba, Sr, Fe, Cl, SO₄, HCO₃, TDS, pH, and wells sampled on 2+ dates.
- Quality screen: charge balance within ±5%, duplicates, drilling-fluid flag; dropped samples counted.
- The map's More details window gets the well's water analyses and, for repeats, its ions over time beside its
  monthly rate.
- Export of the screened samples for PHREEQC (blend screening stays outside Atlas).

### Exports: data check (week 1)
One row per dataset: source, pull date, years, province, rows, join key, % of the formation's wells matched, known
problems (the dead-letter queue's counts), licence terms.

### Across every view
- Labels: each figure tagged Observed, Derived or Assumed (`Badge`). Synthetic data never enters Atlas.
- Wording: "associated with", never "causes".
- Anything shown outside Chirality: Benchmarks' Anonymous mode or the demo's name swap; AER and BCER permission first.

## Not in Atlas (and who has it)

| Missing | Use case | Who has it | What it would change |
|---|---|---|---|
| Bench picks (Upper / Middle / Lower) | 1 | Operators, a geologist, AGS 3D Montney model (AB) | Fair like-for-like groups |
| AB formation per well | 1, 2 | AER ST37 terminating zone (Atlas keeps only 4 ST37 columns today) | Montney grouping in Alberta |
| AB lateral length | 1 | AER directional surveys (not loaded) | Per-metre metrics in Alberta |
| Choke, downtime, daily rates | 1 | Operators | Design vs how wells were run |
| Real disposal, trucking, treatment costs | 2 | Operators | A business case instead of a range |
| Routing, storage, timing; current blend | 2 | Operators | Whether reuse is physically possible |
| AB water analyses | 3 | AGS Montney TDS dataset (D7) | Alberta chemistry |
| Matched fresh samples, jar / scale-loop tests | 3 | Operators, a lab | Measured compatibility |
| Treatment and intervention records | 4 | Operators | Whether chemistry leads problems |

New sources (ST37 terminating zone, AGS TDS, AGS 3D model, AER directional surveys) need the project lead's approval
before they are added.

## Status

| View | Status |
|---|---|
| Benchmarks additions | Planned |
| Water → Balance tab (own tab beside Movements) | Built 2026-12-31: chart, Frac against produced scatter (stands in for the map), area table, Cost panel (fixed placeholder prices; not editable yet; no trucking) |
| Water → Chemistry, well Details analyses | Planned |
| Exports data check | Built 2026-12-31: Check group, `data_check` + `well_match` |
