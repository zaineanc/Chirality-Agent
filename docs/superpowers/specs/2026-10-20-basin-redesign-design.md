# Atlas "Basin" redesign: design

Date: 2026-10-20. Branch `basin-redesign` (from `map-terrain`, so it includes the map's terrain shading).

## Intent

The interface looks unpolished, boxy and "typical AI": square grey boxes, all-caps labels everywhere, little hierarchy.
The user wants it modern and calm: **the first impression should be that the dashboard isn't cluttered**. Keep the
Chirality branding (gold `#FFD757`, condensed headings) but add more colours. The user chose direction **"Basin"** from
three mockups (`.superpowers/brainstorm/.../directions.html`, `basin-pages.html`): deep blue-graphite, cyan as the
second colour, the map as the home page with the control panel floating over it.

## Goals

1. A new visual system across every page: colours, type, surfaces, spacing, corners, states.
2. **Home = the map.** The Control panel's contents move into one floating panel over the map; the Map tab merges into
   home. Layers float on the other side.
3. Every other page (Report, Data overview, Incidents, Acquisitions, Data sources) keeps its content and structure,
   restyled in the new system.
4. Calm hierarchy: one clear headline per page, quieter secondary text, fewer borders, generous spacing.

## Non-goals

- No new features, data, endpoints or report changes. What each page shows stays the same (a restyle, not a rebuild),
  except the Control panel's move onto the map.
- No light mode.
- No new chart types.

## Anti-goals (a failure even if it works)

- Clutter on first view (more boxes, more labels, more numbers than today).
- The usual generated-design tells: all-caps labels, meta strings joined with middle dots, the same rounded card with the
  same shadow for everything, gradient washes as decoration, a monospace face for small labels, "→" on buttons.
- Slower pages (the map's speed targets still hold: page ready ≤ 2 s on this PC after the first visit; details < 0.5 s).
- Text or chart colours that fail contrast on the new background.
- Explanatory text added to pages (the user's standing preference: labels, units and legends only).

## Visual system (Basin)

| Token | Hex | Use |
|---|---|---|
| `bg` | `#121821` | Page background (a faint radial glow `#1d2a3a` behind the map only) |
| `surface` | `#171f2b` | Panels (floating panels at ~86% opacity with a blur over the map) |
| `raised` | `#1d2838` | Inputs, chips, table hover, slots |
| `line` | `#243041` / `#263345` | Hairlines between groups (used sparingly) |
| `text` | `#e8edf3` | Primary text |
| `muted` | `#8a98aa` | Secondary text and labels (sentence case) |
| `gold` | `#FFD757` | Brand: primary button, current page, Atlas highlights (facilities, selection) |
| `cyan` | `#48b8c8` | Second colour: data lines, progress, selected chips (`#7fd3de` text on a 18% cyan tint) |
| `good` / `bad` | `#7fd99b` / `#ff9a8f` | Changes in or against the operator's favour (always with ▲▼) |

- **Type:** Roboto Condensed (bundled already) for headings, the wordmark and large figures; **IBM Plex Sans** for body
  and UI, bundled with `@fontsource` like Roboto Condensed (no Google Fonts request). Sentence case everywhere; no
  tracked all-caps labels.
- **Corners by hierarchy:** floating panels 14px, panels 12px, inputs and buttons 8px, chips fully round. No square
  boxes; no identical card kit.
- **Depth:** panels separated by surface tone, not borders; one soft shadow only on floating panels over the map.
- **Charts and map:** chart series and map colours re-validated with the dataviz validator against `#121821` (and the
  map's own surface); the map keeps OpenFreeMap's dark style, tinted toward the blue-graphite where the style allows.

## Layout

- **Top bar:** the wordmark in gold, then the pages: Home (map), Report, Data overview, Incidents, Acquisitions, Data
  sources. Translucent over the map on Home, solid elsewhere. Phone: scrolls sideways as today.
- **Home:** the map fills the window under the top bar.
  - Left floating panel (≈300px): data age, free requests (with a cyan meter) and dataset size in one row; New report
    (operator chips, recipients, Write report as the gold button, Update + Report as a quieter one); Update data and
    Exports as quiet actions; while a job runs, the panel shows its progress and log in place (collapsible).
  - Right floating panel: layers, colour-by and legend (today's left rail), collapsible.
  - Details / selection panel: floats on the right when something is picked or selected (today's right column), above
    the layers panel; the map does not resize when it opens (the "every other click" lesson).
  - Search and the Click / Draw area / Clear tools: a small floating bar at the top centre of the map.
  - Phone (≤ 640px): panels become a bottom sheet with tabs (Status & report / Layers / Details).
- **Other pages:** a page header (title + one muted line), then content on `surface` panels; tables with quiet rows
  (hairline only between rows, hover on `raised`), sticky header; filter bars and chips in the new chip style.

## How it gets made (my calls)

- Keep React (CRA), the existing components and inline-style approach; replace `styles/theme.js` tokens (palette `C`,
  `ui`) and `global.css` so most components change by token; restyle components that hard-code uppercase or square
  styles. No CSS framework.
- `@fontsource/ibm-plex-sans` (pinned exact version) is the only new dependency.
- Home merges `ControlPanel` and `MapPage`; the control panel's state (job, chosen operators, last report) keeps
  surviving page switches as today (App holds it).
- **Home is a British Columbia map for now (user's decision, 2026-10-20):** Alberta and Saskatchewan wells have no
  coordinates yet. Default view: all operators' BC data. A map filter set to an operator with no BC points keeps the BC
  view and shows one quiet line on the map ("No British Columbia data for <operator>"), never an error.
- **Two operator choices, kept apart (my call):** the map's filter ("All operators" or a target's company group,
  remembered as `atlas.map.operator`) sits in the top-centre floating bar with search and the selection tools; the report's
  operators (up to 2) stay as chips in the left panel. They are different jobs (what to look at vs. what to report on).
- **Home stays mounted (my call):** like the control panel today, so the job log, chosen operators, map view, picked
  point, selection and drawn areas all survive a visit to another page; the map is resized when Home is shown again.
  Old `#/map` links open Home.
- The footer (Crown copyright acknowledgement and data credits) stays on every page; on Home it becomes a small line
  inside the map's attribution area or the left panel's foot.

## Constraints

- Lean UI: no explanatory notes or ⓘ boxes added; labels, units and legends only.
- Accessibility: text ≥ 4.5:1 on its surface, visible keyboard focus, reduced motion respected, no page overflow at
  420px.
- Speed targets as in the BC map spec; tests (backend) unchanged and passing; `CI=true` build clean.
- Verify in Edge at 1400 and 420 px with screenshots of every page.

## Left to the builder

Exact spacing scale, icon use (if any), transition details (one subtle panel open/close at most), table density,
how the job log is condensed in the floating panel, and anything not named above.
