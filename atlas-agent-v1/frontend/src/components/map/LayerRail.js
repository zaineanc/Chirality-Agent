import React from "react";
import { STATUS, PRODUCTION, OTHER_COLOUR, FACILITY_COLOUR, INCIDENT_COLOUR, DORMANT_COLOUR, MOVE_COLOUR, PIPELINE_COLOUR } from "../../constants/map";
import { C, ui } from "../../styles/theme";

// The Map page's left rail: layer switches with their swatch and count, "Colour wells by", and the legend for the
// chosen colouring; in Status mode the legend rows also switch each status on or off.
export const LAYERS = [
  ["wells", "Wells", { background: STATUS[0][2], borderRadius: "50%" }],
  ["facilities", "Facilities", { background: "transparent", border: `2px solid ${FACILITY_COLOUR}`, boxSizing: "border-box" }],
  ["incidents", "Incidents", { background: INCIDENT_COLOUR, borderRadius: "50%", border: "1.5px solid #fff",
    color: "#fff", fontSize: 9, fontWeight: 700, lineHeight: 1, display: "inline-flex", alignItems: "center",
    justifyContent: "center", boxSizing: "border-box", width: 12, height: 12, text: "!" }],
  ["dormant", "Inactive / dormant wells", { border: `2px solid ${DORMANT_COLOUR}`, borderRadius: "50%" }],
  ["moves", "Operator changes", { border: `2px solid ${MOVE_COLOUR}`, borderRadius: "50%" }],
  ["pipelines", "Pipelines", { height: 3, background: PIPELINE_COLOUR, alignSelf: "center" }],
  ["land", "Land (PNG titles)", { background: "rgba(57, 135, 229, 0.3)", border: "1px solid #3987e5" }]
];
const COLOUR_BY = [["status", "Status"], ["production", "Production"], ["operator", "Operator"]];

// landHolders: the three holders with most land shown, each with its colour (the rest are "Other")
const BASEMAPS = [["dark", "Dark"], ["satellite", "Satellite"]];

export default function LayerRail({ layers, counts, show, onShow, colourBy, onColourBy, statuses, onStatuses, operators,
                                   landHolders = [], floating = false, basemap = "dark", onBasemap }) {
  const toggleStatus = key => {
    const next = new Set(statuses);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    if (next.size) onStatuses(next);
  };
  const legend = colourBy === "production"
    ? PRODUCTION.map(([, label, c]) => [label, c])
    : colourBy === "operator" ? [...operators.map(o => [o.name, o.colour]), ["Other", OTHER_COLOUR]] : null;
  return (
    <aside className={floating ? undefined : "map-rail"} style={floating ? s.floating : s.rail} aria-label="Map layers">
      <div style={s.group}>
        {!floating && <span style={ui.label}>Layers</span>}
        {LAYERS.filter(([key]) => layers.includes(key)).map(([key, label, swatch]) => (
          <label key={key} style={s.row}>
            <input type="checkbox" checked={!!show[key]} onChange={() => onShow({ ...show, [key]: !show[key] })} />
            <span style={{ ...s.swatch, ...swatch, text: undefined }} aria-hidden="true">{swatch.text}</span>
            <span style={s.name}>{label}</span>
            <span style={s.count}>{counts[key] != null ? counts[key].toLocaleString() : ""}</span>
          </label>
        ))}
        {show.land && landHolders.length > 0 && (
          <div style={s.landKey}>
            {[...landHolders, ...(landHolders.more ? [{ name: "Other holders", colour: OTHER_COLOUR }] : [])].map(h => (
              <span key={h.name} style={s.landRow}>
                <span style={{ ...s.swatch, background: `${h.colour}55`, border: `1px solid ${h.colour}` }} aria-hidden="true" />
                <span style={s.name}>{h.name}</span>
              </span>
            ))}
          </div>
        )}
        {show.pipelines && (
          <div style={s.lineKey}>
            <span style={{ ...s.line, borderTop: `2px solid ${PIPELINE_COLOUR}` }} aria-hidden="true" />In service
            <span style={{ ...s.line, borderTop: `2px dashed ${PIPELINE_COLOUR}`, marginLeft: 10 }} aria-hidden="true" />Other
          </div>
        )}
      </div>
      {onBasemap && (
        <div style={s.group}>
          <span style={ui.label}>Base map</span>
          <div style={s.chips} role="group" aria-label="Base map">
            {BASEMAPS.map(([key, label]) => (
              <button key={key} type="button" aria-pressed={basemap === key} onClick={() => onBasemap(key)}
                style={{ ...s.chip, ...(basemap === key ? s.chipOn : {}) }}>{label}</button>
            ))}
          </div>
        </div>
      )}
      <div style={s.group}>
        <span style={ui.label}>Colour wells by</span>
        <div style={s.chips} role="group">
          {COLOUR_BY.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={colourBy === key} onClick={() => onColourBy(key)}
              style={{ ...s.chip, ...(colourBy === key ? s.chipOn : {}) }}>{label}</button>
          ))}
        </div>
        {colourBy === "status" ? STATUS.map(([key, label, c]) => (
          <button key={key} type="button" aria-pressed={statuses.has(key)} onClick={() => toggleStatus(key)}
            style={{ ...s.legendRow, ...(statuses.has(key) ? {} : s.legendOff) }}>
            <span style={{ ...s.dot, background: c }} aria-hidden="true" />
            <span style={s.name}>{label}</span>
            <span style={s.count}>{(counts.status?.[key] || 0).toLocaleString()}</span>
          </button>
        )) : legend.map(([label, c]) => (
          <div key={label} style={s.legendRow}>
            <span style={{ ...s.dot, background: c }} aria-hidden="true" />
            <span style={s.name}>{label}</span>
          </div>
        ))}
        {colourBy === "production" && <span style={s.unit}>average boe/day, last 12 months</span>}
      </div>
    </aside>
  );
}

const s = {
  landKey: { display: "flex", flexDirection: "column", gap: 4, paddingLeft: 24, fontSize: 12, color: "#d3dbe4" },
  landRow: { display: "flex", alignItems: "center", gap: 8, minWidth: 0 },
  rail: { display: "flex", flexDirection: "column", gap: 18, padding: 14, background: C.panel, borderRight: `1px solid ${C.border}`,
          overflowY: "auto" },
  floating: { display: "flex", flexDirection: "column", gap: 16, padding: "4px 16px 16px" },
  group: { display: "flex", flexDirection: "column", gap: 6 },
  row: { display: "flex", alignItems: "center", gap: 8, fontSize: 14, color: C.text, cursor: "pointer" },
  swatch: { width: 10, height: 10, flex: "none", boxSizing: "border-box" },
  name: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  count: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" },
  chips: { display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 4 },
  chip: { background: C.raised, color: C.textSoft, border: "1px solid transparent", borderRadius: 999, padding: "4px 9px",
          fontFamily: "inherit", fontSize: 13, cursor: "pointer" },
  chipOn: { color: C.cyanText, background: C.cyanTint, border: "1px solid rgba(72, 184, 200, 0.35)", fontWeight: 600 },
  legendRow: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, background: "none", border: "none",
               padding: "2px 0", fontFamily: "inherit", textAlign: "left", cursor: "pointer", width: "100%" },
  legendOff: { opacity: 0.4, textDecoration: "line-through" },
  dot: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  unit: { fontSize: 12, color: C.muted },
  lineKey: { display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: C.muted, paddingLeft: 24 },
  line: { width: 18, height: 0, display: "inline-block" }
};
