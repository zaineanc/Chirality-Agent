# Basin Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle Atlas in the "Basin" system (deep blue-graphite, cyan second colour, brand gold, Roboto Condensed +
IBM Plex Sans, soft corners by hierarchy) and make Home the BC map with the control panel floating over it.

**Architecture:** Tokens first (`styles/theme.js` palette `C`, `ui`, radii; `global.css` base), so most components change
by token; then shared components; then Home (merging `ControlPanel` and `MapPage` into `pages/HomePage.js` with floating
panels); then the data pages. No backend change.

**Tech Stack:** React 18 (CRA), inline styles + `global.css`, MapLibre GL 4.7.1, `@fontsource`.

**Spec:** `docs/superpowers/specs/2026-10-20-basin-redesign-design.md`.

## Global Constraints

- Palette exactly as the spec's table: bg `#121821`, surface `#171f2b`, raised `#1d2838`, line `#243041`, text `#e8edf3`,
  muted `#8a98aa`, gold `#FFD757`, cyan `#48b8c8` (tint text `#7fd3de`), good `#7fd99b`, bad `#ff9a8f`.
- Radii: floating panels 14px, panels 12px, inputs/buttons 8px, chips 999px.
- Sentence case everywhere: no `textTransform: "uppercase"` left in the app (a grep must find none), no middle-dot meta
  strings added, no "→" on buttons, no explanatory text added.
- New dependency only `@fontsource/ibm-plex-sans`, exact version.
- Speed: Home ready ≤ 2 s after the first visit, details < 0.5 s, a whole-map selection < 1 s (Edge, this PC).
- Contrast: text ≥ 4.5:1 on its surface; chart/map series validated with the dataviz validator on `#121821`.
- `CI=true` build clean; backend tests unchanged and passing (`DATABASE_URL` = the DB copy).

## Review Focus

1. A page switch away from Home and back keeps the job log, chosen report operators, map view, picked point and selection.
2. An operator with no BC points on the map filter shows the quiet line, not an empty broken map.
3. At 420 px the floating panels become a bottom sheet with tabs; nothing overflows the page.
4. A running job's progress is visible on Home without opening another page.
5. Old links `#/map` and `#/` both open Home; the Report badge ("New", "Writing") still works.

---

### Task 1: Tokens, fonts and base styles

**Files:** `frontend/package.json` (+ `@fontsource/ibm-plex-sans`), `src/index.js` (import 400/500/600), `src/styles/theme.js`
(palette `C` with the spec's names plus the old keys mapped so untouched components keep working: `bg`, `header`→`surface`,
`nav`, `panel`→`surface`, `panelAlt`→`raised`, `border`→`line`, `text`, `textSoft`, `muted`, `gold`, `red`→`bad`,
`green`→`good`; new `cyan`, `cyanText`; `FONT` = IBM Plex Sans stack, `FONT_DISPLAY` = Roboto Condensed; `R` = radii;
`ui` rewritten: card 12px radius no border, label sentence case 12px muted, buttons 8px, inputs `raised`),
`src/styles/global.css` (body bg/font, focus ring in cyan, scrollbar tint, table rows, map attribution and controls
restyled, `.map-tip` in the new surface).

- [ ] Validate chart/map colours on `#121821`: `node validate_palette.js "#3987e5,#199e70,#d95926" --mode dark --surface "#121821" --pairs all` and the production ramp `--ordinal`; record results in the commit.
- [ ] Implement; `CI=true` build; Edge screenshots of every page at 1400 px (expect: new colours/fonts everywhere, layout unchanged).
- [ ] Commit `style: Basin tokens and fonts`.

### Task 2: Shared components

**Files:** `components/layout/TopNav.js` (wordmark in Roboto Condensed gold, sentence-case links, gold underline for the
current page, `transparent` prop → translucent bar over Home), `Footer.js` (quiet one line), `SectionNav.js`,
`components/common/{Card,Button,PageHeader,Figures,OperatorSelect,InfoTip}.js`, `components/data/{DataTable,TableFilters}.js`
(quiet rows, sticky header, chips round), chips in `pages/DataPage.js` (`Chips`), `components/sources/*`, `components/report/*`.

- [ ] Implement; `grep -rn "uppercase" src` returns nothing; build; Edge screenshots of every page at 1400/420.
- [ ] Commit `style: shared components in Basin`.

### Task 3: Home = the map, with floating panels

**Files:**
- Create `src/pages/HomePage.js` (the map full-window under the top bar; state from `MapPage` + the control panel's from
  `ControlPanel`), `src/components/home/StatusPanel.js` (left floating panel: data age, free requests with a cyan meter,
  dataset size; New report = `ReportComposer` in a compact mode; Update data, Exports (`ExportsCard` compact) as quiet
  actions; a running or last job condensed from `JobCard`, expandable log), `src/components/home/MapToolbar.js`
  (top-centre: map operator filter, search, Click / Draw area / Clear), `src/components/home/BottomSheet.js` (≤ 640 px:
  tabs Status & report / Layers / Details).
- Modify `LayerRail.js` (floating, collapsible, right side), `DetailPanel.js` / `SelectionPanel.js` (floating right, above
  layers; map never resizes), `constants/pages.js` (Home `""`, no `control-panel` / `map` entries; `#/map` → Home in
  `hooks/usePage.js`), `App.js` (Home kept mounted like the control panel today; badges unchanged), delete
  `pages/ControlPanel.js` and `pages/MapPage.js` once Home covers them.
- The "No British Columbia data for <operator>" line when the filtered layers are empty.

- [ ] Implement; build; Edge: Review Focus 1–5 checked by script (page switch keeps state, empty-operator line, 420 px
  bottom sheet without overflow, a job's progress on Home (start nothing real: mock `/jobs/current` with a Playwright
  route), `#/map` opens Home); timings with the map check (ready ≤ 2 s warm, details < 0.5 s, selection < 1 s).
- [ ] Commit `feat: Home is the map, with the control panel floating`.

### Task 4: Data pages

**Files:** `pages/{ReportPage,DataPage,IncidentsPage,AcquisitionsPage,SourceInfo}.js`,
`components/data/{OverviewHeader,KeyFigures,OverviewPanels,TimeSeriesChart,ColumnChart,Sparkline,BarList,units}.js`
(chart series in validated colours; `changeColor` uses good/bad), `components/sources/{CoverageMatrix,SourceRow}.js`.

- [ ] Implement; build; Edge screenshots of each page at 1400 and 420 px (no overflow, no console errors); check one
  chart's tooltip and one table's filter still work.
- [ ] Commit `style: data pages in Basin`.

### Task 5: Docs and final pass

- [ ] CLAUDE.md (a "Basin redesign" section: tokens, Home, pages, measured speed; update the frontend layout notes),
  README (the web panel description), backend tests on the copy, `CI=true` build, a final Edge pass of every page.
- [ ] Commit `docs: Basin redesign`.
