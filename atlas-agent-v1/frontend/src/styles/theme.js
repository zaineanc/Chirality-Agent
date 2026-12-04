// Atlas's look: the Atlas Design Kit, in a light and a dark theme (styles/tokens.css holds both sets of values; the
// theme is <html data-theme>, hooks/useTheme.js). Every colour here is a CSS custom property, so inline styles and SVG
// fills follow the theme with no re-render. Colour only where it means something: neutral surfaces, ink text and an
// ink main action; the subject, quartiles, changes and warnings carry the colour; gold is the Atlas mark's only.
export const C = {
  bg: "var(--surface-ground)",       // page background
  surface: "var(--surface-panel)",   // panels, cards, charts, tables, dialogs, menus
  raised: "var(--surface-raised)",   // picked rows, hovered rows, table headers
  input: "var(--surface-input)",     // text fields and selects (white in light, raised in dark)
  float: "var(--float)",             // panels floating over the map
  scrim: "var(--scrim)",             // behind a dialog
  hover: "var(--hover)",             // a hovered chart row or slot
  plot: "var(--plot)",               // inside a frame, under its band (a chart's pinned axis takes it)
  line: "var(--line)",               // dividers, panel edges
  lineControl: "var(--line-control)",  // borders that carry meaning: inputs, chips, secondary buttons
  grid: "var(--grid)",               // chart gridlines
  axis: "var(--axis)",               // chart axis lines
  zero: "var(--zero)",               // a chart's zero line
  text: "var(--ink)",                // primary text and figures; the main button's fill
  textSoft: "var(--ink-soft)",       // secondary text
  muted: "var(--muted)",             // labels, units, ticks
  onInk: "var(--on-ink)",            // text on an ink fill
  link: "var(--link)",
  focus: "var(--focus)",
  brand: "var(--brand-gold)",        // the Atlas mark only
  subject: "var(--subject)",         // your well or operator in charts
  peer: "var(--peer)",
  onSeries: "var(--on-series)",    // text on a series colour (pie slice labels)               // other operators' marks
  good: "var(--good)",               // a change in the operator's favour
  bad: "var(--bad)",                 // a change against it; errors
  caution: "var(--caution)",         // warnings: overdue sources
  cautionTint: "var(--caution-tint)",
  shadowFloat: "var(--shadow-float)",
  shadowDialog: "var(--shadow-dialog)"
};

// A token at a share of its strength over what is behind it (zones, bands, soft fills)
export const tint = (colour, percent) => `color-mix(in srgb, ${colour} ${percent}%, transparent)`;

// `base` with `extra` laid over it when `when` holds: a picked chip or tab, a switched-off row.
// Gives `base` itself otherwise, so an unchanged style keeps its identity.
export function styleIf(base, when, extra) {
  if (when) return { ...base, ...extra };
  return base;
}

// Barlow for the interface and reading; Barlow Semi Condensed for titles, big figures and the wordmark. Both bundled in
// index.js (no font is fetched from the internet).
export const FONT = "'Barlow', 'Segoe UI', sans-serif";
export const FONT_DISPLAY = "'Barlow Semi Condensed', 'Arial Narrow', sans-serif";

// Corners by what a thing is: nearly square, never pills (controls, tags and panels 2, what floats 4; user, 2026-11-25:
// "less rounded squares")
export const R = { float: 4, panel: 2, control: 2, chip: 2 };

// Styles shared by several components; each component keeps its own styles next to it
export const ui = {
  page: { maxWidth: 1320, margin: "0 auto", padding: "28px 28px 48px", display: "flex", flexDirection: "column", gap: 20 },
  // a section: a title over a hairline rule, no box around it (user, 2026-11-25: "less boxes")
  card: { borderTop: `1px solid ${C.line}`, padding: "16px 0 4px" },
  cardHeader: {
    display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 14
  },
  cardTitle: {
    display: "inline-flex", alignItems: "center", gap: 6, margin: 0, fontFamily: FONT_DISPLAY, fontSize: 18,
    fontWeight: 700, color: C.text
  },
  label: { fontSize: 12, fontWeight: 500, color: C.muted },
  statusLine: { fontSize: 14, color: C.text, padding: "2px 0" },
  muted: { fontSize: 13, color: C.muted },
  warning: { fontSize: 13, color: C.caution, marginTop: 6 },
  alert: {
    background: tint(C.bad, 8), border: `1px solid ${tint(C.bad, 45)}`, borderRadius: R.control,
    color: C.bad, padding: "10px 14px", fontSize: 14, marginTop: 8
  },
  input: {
    background: C.input, border: `1px solid ${C.lineControl}`, borderRadius: R.control, color: C.text, fontFamily: FONT,
    fontSize: 14, padding: "7px 11px", minWidth: 220
  },
  // Buttons, link buttons and chips lay out an icon (components/common/Icon.js) and their text in a row
  iconRow: { display: "inline-flex", alignItems: "center", gap: 6 },
  // the main action: an ink fill (one per view)
  button: {
    display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 6,
    background: C.text, color: C.onInk, border: `1px solid ${C.text}`, borderRadius: R.control, padding: "8px 18px",
    fontFamily: FONT, fontSize: 14, fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap"
  },
  // the quieter button: outlined (exports, secondary actions)
  buttonSecondary: { background: "transparent", color: C.text, border: `1px solid ${C.lineControl}` },
  buttonDisabled: { opacity: 0.4, cursor: "not-allowed" },
  linkBtn: {
    display: "inline-flex", alignItems: "center", gap: 5,
    background: "none", border: "none", color: C.link, fontFamily: FONT, cursor: "pointer", fontSize: 13,
    padding: 0, fontWeight: 500
  },
  chip: {
    display: "inline-flex", alignItems: "center", gap: 6,
    background: "transparent", color: C.textSoft, border: `1px solid ${C.lineControl}`, borderRadius: R.chip, padding: "5px 12px",
    fontFamily: FONT, fontSize: 13, cursor: "pointer", whiteSpace: "nowrap"
  },
  // the picked chip / segment: inverted, ink fill (never a tinted accent)
  chipOn: { background: C.text, color: C.onInk, border: `1px solid ${C.text}` }
};
