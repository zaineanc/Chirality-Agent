// "Basin": deep blue-graphite surfaces, Chirality's gold for the brand and the main action, cyan as the second colour.
// Text colours clear 4.5:1 on every surface (checked 2026-10-20: muted #8a98aa is 5.1:1 on raised, the lowest).
export const C = {
  bg: "#121821",          // page background
  surface: "#171f2b",     // panels
  raised: "#1d2838",      // inputs, chips, hovered rows, slots
  line: "#243041",        // hairlines between groups (used sparingly)
  text: "#e8edf3",
  textSoft: "#d3dbe4",
  muted: "#8a98aa",
  gold: "#FFD757",        // brand: the main button, the current page, Atlas's own highlights
  cyan: "#48b8c8",        // second colour: single data lines, progress, selection
  cyanText: "#7fd3de",    // cyan text on a cyan tint
  cyanTint: "rgba(72, 184, 200, 0.16)",
  good: "#7fd99b",        // a change in the operator's favour
  bad: "#ff9a8f",         // a change against it
  ink: "#121821",         // text on gold
  // Names the components used before the Basin palette, kept so every component reads the new colours
  header: "#121821", nav: "#121821", panel: "#171f2b", panelAlt: "#1d2838", border: "#243041",
  red: "#ff9a8f", green: "#7fd99b", black: "#121821"
};

// IBM Plex Sans for reading and the interface; Roboto Condensed (a free stand-in for the Univers Condensed used on
// chiralityresearch.org) for headings, the wordmark and large figures. Both bundled in index.js.
export const FONT = "'IBM Plex Sans', 'Segoe UI', sans-serif";
export const FONT_DISPLAY = "'Roboto Condensed', 'Arial Narrow', sans-serif";

// Corners by what a thing is: square-ish, like an instrument panel (2026-11-16: no pills, one radius doesn't fit all)
export const R = { float: 8, panel: 6, control: 4, chip: 4 };

// Styles shared by several components; each component keeps its own styles next to it
export const ui = {
  page: { maxWidth: 1320, margin: "0 auto", padding: "28px 28px 48px", display: "flex", flexDirection: "column", gap: 20 },
  card: { background: C.surface, borderRadius: R.panel, padding: "18px 20px" },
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
  ok: { fontSize: 13, color: C.good, marginTop: 6 },
  warning: { fontSize: 13, color: C.gold, marginTop: 6 },
  alert: {
    background: "rgba(255, 154, 143, 0.08)", border: `1px solid rgba(255, 154, 143, 0.35)`, borderRadius: R.control,
    color: C.bad, padding: "10px 14px", fontSize: 14, marginTop: 8
  },
  input: {
    background: C.raised, border: `1px solid ${C.line}`, borderRadius: R.control, color: C.text, fontFamily: FONT,
    fontSize: 14, padding: "7px 11px", minWidth: 220
  },
  // Buttons, link buttons and chips lay out an icon (components/common/Icon.js) and their text in a row
  iconRow: { display: "inline-flex", alignItems: "center", gap: 6 },
  button: {
    display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 6,
    background: C.gold, color: C.ink, border: `1px solid ${C.gold}`, borderRadius: R.control, padding: "8px 18px",
    fontFamily: FONT, fontSize: 14, fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap"
  },
  // The quieter button: outlined (exports, secondary actions)
  buttonSecondary: { background: "transparent", color: C.text, border: `1px solid ${C.line}` },
  buttonDisabled: { opacity: 0.4, cursor: "not-allowed" },
  linkBtn: {
    display: "inline-flex", alignItems: "center", gap: 5,
    background: "none", border: "none", color: C.cyanText, fontFamily: FONT, cursor: "pointer", fontSize: 13,
    padding: 0, fontWeight: 500
  },
  chip: {
    display: "inline-flex", alignItems: "center", gap: 6,
    background: "transparent", color: C.textSoft, border: `1px solid ${C.line}`, borderRadius: R.chip, padding: "5px 12px",
    fontFamily: FONT, fontSize: 13, cursor: "pointer", whiteSpace: "nowrap"
  },
  // the picked chip / segment: inverted, like a pressed switch (not a tinted accent)
  chipOn: { background: C.textSoft, color: C.ink, border: `1px solid ${C.textSoft}` }
};
