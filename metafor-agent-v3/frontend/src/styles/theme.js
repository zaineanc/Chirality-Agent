// Palette from chiralityresearch.org: grey background, gold accents, white text, square corners
export const C = {
  bg: "#525252",          // page background (site hero)
  header: "#333333",      // darker grey the site header fades from
  nav: "#3A3A3A",
  panel: "#454545",       // cards, table rows
  panelAlt: "#4D4D4D",
  border: "#5C5C5C",
  text: "#FFFFFF",
  textSoft: "#F2F2F2",
  muted: "#B4B5B5",       // site secondary grey
  gold: "#FFD757",        // site primary accent
  red: "#FF8A80",
  green: "#9BE39B",
  black: "#000000"
};

// Roboto Condensed: a free stand-in for the site's licensed Univers Condensed (bundled in index.js)
export const FONT = "'Roboto Condensed', 'Arial Narrow', sans-serif";

// Styles shared by several components; each component keeps its own styles next to it
export const ui = {
  page: { maxWidth: 1440, margin: "0 auto", padding: 24, display: "flex", flexDirection: "column", gap: 16 },
  card: { background: C.panel, border: `1px solid ${C.border}`, borderRadius: 4, padding: "16px 18px" },
  cardHeader: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" },
  cardTitle: {
    margin: "0 0 10px", fontSize: 15, fontWeight: 700, color: C.gold, textTransform: "uppercase", letterSpacing: "0.06em"
  },
  statusLine: { fontSize: 14, color: C.text, padding: "2px 0" },
  muted: { fontSize: 13, color: C.muted },
  ok: { fontSize: 13, color: C.green, marginTop: 6 },
  warning: { fontSize: 13, color: C.gold, marginTop: 6 },
  alert: {
    background: C.header, border: `1px solid ${C.red}`, borderRadius: 2, color: C.red,
    padding: "10px 14px", fontSize: 14, marginTop: 8
  },
  input: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.text, fontFamily: FONT,
    fontSize: 14, padding: "6px 10px", outline: "none", minWidth: 220
  },
  button: {
    marginTop: 6, alignSelf: "flex-start", background: C.gold, color: C.black, border: "none", borderRadius: 2,
    padding: "8px 22px", fontFamily: FONT, fontSize: 15, fontWeight: 700, textTransform: "uppercase",
    letterSpacing: "0.04em", cursor: "pointer", boxShadow: "0 2px 4px rgba(0,0,0,0.25)"
  },
  buttonDisabled: { opacity: 0.4, cursor: "not-allowed" },
  linkBtn: {
    background: "none", border: "none", color: C.gold, fontFamily: FONT, cursor: "pointer", fontSize: 13,
    padding: 0, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em"
  }
};
