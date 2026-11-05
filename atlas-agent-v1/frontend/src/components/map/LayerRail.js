import React from "react";
import { Check } from "lucide-react";
import { STATUS, PRODUCTION, OTHER_COLOUR, FACILITY_COLOUR, INCIDENT_COLOUR, DORMANT_COLOUR, MOVE_COLOUR, PIPELINE_COLOUR, GRID_COLOUR,
         FACILITY_STATUS, PIPELINE_STATUS } from "../../constants/map";
import { C, R, ui } from "../../styles/theme";
import Icon from "../common/Icon";
import { FACILITY_KINDS } from "../../constants/facilityKinds";

// The map's layers panel: layers in two groups (points; lines and areas), each a row with its swatch, name, count and
// a switch; a layer's own options and key sit under it while it is on (wells: colour by status / production /
// operator, the statuses as tick boxes that show or hide them; pipelines: in service or not; land: the main holders);
// the base map last.
export const LAYERS = [
  ["wells", "Wells", { background: STATUS[0][2], borderRadius: "50%" }],
  ["facilities", "Facilities", { background: "transparent", border: `2px solid ${FACILITY_COLOUR}`, boxSizing: "border-box" }],
  ["incidents", "Incidents", { background: INCIDENT_COLOUR, borderRadius: "50%", border: "1.5px solid #fff",
    color: "#fff", fontSize: 9, fontWeight: 700, lineHeight: 1, display: "inline-flex", alignItems: "center",
    justifyContent: "center", boxSizing: "border-box", width: 12, height: 12, text: "!" }],
  ["dormant", "Inactive / dormant wells", { border: `2px solid ${DORMANT_COLOUR}`, borderRadius: "50%" }],
  ["moves", "Operator changes", { border: `2px solid ${MOVE_COLOUR}`, borderRadius: "50%" }],
  ["pipelines", "Pipelines", { height: 3, background: PIPELINE_COLOUR, alignSelf: "center", width: 14 }],
  ["land", "Land (PNG titles)", { background: "rgba(57, 135, 229, 0.3)", border: "1px solid #3987e5" }],
  ["grid", "Township grid", { border: `1px solid ${GRID_COLOUR}`, background: `linear-gradient(${GRID_COLOUR}, ${GRID_COLOUR}) center / 1px 100% no-repeat` }]
];
const GROUPS = [["Points", ["wells", "facilities", "incidents", "dormant", "moves"]], ["Lines and areas", ["pipelines", "land", "grid"]]];
const COLOUR_BY = [["status", "Status"], ["production", "Production"], ["operator", "Operator"]];
const BASEMAPS = [["dark", "Dark"], ["satellite", "Satellite"]];

// A layer's status groups as tick boxes with their counts (facilities, pipelines); at least one stays ticked
function StatusTicks({ groups, chosen, onChange, counts = {}, colour, label }) {
  const toggle = key => {
    const next = new Set(chosen);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    if (next.size) onChange(next);
  };
  return (
    <div style={s.options} role="group" aria-label={label}>
      {groups.map(([k, text]) => {
        const on = chosen.has(k);
        return (
          <button key={k} type="button" role="checkbox" aria-checked={on} onClick={() => toggle(k)}
            style={{ ...s.legendRow, ...(on ? {} : s.legendOff) }}>
            <span style={{ ...s.tick, ...(on ? { background: colour, borderColor: colour } : {}) }} aria-hidden="true">
              {on && <Icon as={Check} size={10} />}
            </span>
            <span style={s.name}>{text}</span>
            <span style={s.count}>{(counts[k] || 0).toLocaleString()}</span>
          </button>
        );
      })}
      {chosen.size < groups.length && (
        <button type="button" style={s.reset} onClick={() => onChange(new Set(groups.map(([k]) => k)))}>Show all</button>
      )}
    </div>
  );
}

// One choice of a few, as joined buttons
function Segmented({ options, value, onChange, label }) {
  return (
    <div style={s.segmented} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          style={{ ...s.segment, ...(value === key ? s.segmentOn : {}) }}>{text}</button>
      ))}
    </div>
  );
}

export default function LayerRail({ layers, counts, show, onShow, colourBy, onColourBy, statuses, onStatuses, operators,
                                   landHolders = [], floating = false, basemap = "dark", onBasemap, facilityStatuses,
                                   onFacilityStatuses, pipelineStatuses, onPipelineStatuses }) {
  const toggleStatus = key => {
    const next = new Set(statuses);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    if (next.size) onStatuses(next);  // at least one status stays shown
  };
  const allStatuses = statuses.size === STATUS.length;
  const legend = colourBy === "production"
    ? PRODUCTION.map(([, label, c]) => [label, c])
    : colourBy === "operator" ? [...operators.map(o => [o.name, o.colour]), ["Other", OTHER_COLOUR]] : null;
  const byKey = Object.fromEntries(LAYERS.map(l => [l[0], l]));

  const options = key => {
    if (!show[key]) return null;
    if (key === "wells") return (
      <div style={s.options}>
        <Segmented label="Colour wells by" options={COLOUR_BY} value={colourBy} onChange={onColourBy} />
        {colourBy === "status" ? (
          <>
            {STATUS.map(([k, label, c]) => {
              const on = statuses.has(k);
              return (
                <button key={k} type="button" role="checkbox" aria-checked={on} onClick={() => toggleStatus(k)}
                  style={{ ...s.legendRow, ...(on ? {} : s.legendOff) }}>
                  <span style={{ ...s.tick, ...(on ? { background: c, borderColor: c } : {}) }} aria-hidden="true">
                    {on && <Icon as={Check} size={10} />}
                  </span>
                  <span style={s.name}>{label}</span>
                  <span style={s.count}>{(counts.status?.[k] || 0).toLocaleString()}</span>
                </button>
              );
            })}
            {!allStatuses && (
              <button type="button" style={s.reset} onClick={() => onStatuses(new Set(STATUS.map(([k]) => k)))}>Show all</button>
            )}
          </>
        ) : legend.map(([label, c]) => (
          <div key={label} style={s.keyRow}>
            <span style={{ ...s.dot, background: c }} aria-hidden="true" />
            <span style={s.name}>{label}</span>
          </div>
        ))}
        {colourBy === "production" && <span style={s.unit}>Average boe/day, last 12 months</span>}
      </div>
    );
    if (key === "facilities") return (  // the status groups, then the facility kinds' markers
      <>
      {facilityStatuses && <StatusTicks groups={FACILITY_STATUS} chosen={facilityStatuses} onChange={onFacilityStatuses}
        counts={counts.facility_status} colour={FACILITY_COLOUR} label="Facility statuses" />}
      <div style={s.kinds}>
        {FACILITY_KINDS.map(k => (
          <span key={k.key} style={s.kind} title={k.label}>
            <span style={s.kindIcon} aria-hidden="true"><Icon as={k.icon} size={11} /></span>
            <span style={s.name}>{k.label}</span>
          </span>
        ))}
      </div>
      </>
    );
    if (key === "pipelines") return (
      <>
      {pipelineStatuses && <StatusTicks groups={PIPELINE_STATUS} chosen={pipelineStatuses} onChange={onPipelineStatuses}
        counts={counts.pipeline_status} colour={PIPELINE_COLOUR} label="Pipeline statuses" />}
      <div style={{ ...s.options, ...s.inline }}>
        <span style={s.keyRow}><span style={{ ...s.line, borderTop: `2px solid ${PIPELINE_COLOUR}` }} aria-hidden="true" />In service</span>
        <span style={s.keyRow}><span style={{ ...s.line, borderTop: `2px dashed ${PIPELINE_COLOUR}` }} aria-hidden="true" />Other</span>
      </div>
      </>
    );
    if (key === "land" && landHolders.length) return (
      <div style={s.options}>
        {[...landHolders, ...(landHolders.more ? [{ name: "Other holders", colour: OTHER_COLOUR }] : [])].map(h => (
          <span key={h.name} style={s.keyRow}>
            <span style={{ ...s.swatch, background: `${h.colour}55`, border: `1px solid ${h.colour}` }} aria-hidden="true" />
            <span style={s.name}>{h.name}</span>
          </span>
        ))}
      </div>
    );
    return null;
  };

  return (
    <aside className={floating ? undefined : "map-rail"} style={floating ? s.floating : s.rail} aria-label="Map layers">
      {GROUPS.map(([title, keys]) => {
        const shown = keys.filter(k => layers.includes(k));
        if (!shown.length) return null;
        return (
          <div key={title} style={s.group}>
            <span style={s.groupTitle}>{title}</span>
            {shown.map(key => {
              const [, label, swatch] = byKey[key];
              const on = !!show[key];
              return (
                <div key={key} style={s.layer}>
                  <button type="button" role="switch" aria-checked={on} aria-label={label} onClick={() => onShow({ ...show, [key]: !on })}
                    className="layer-row" style={{ ...s.row, ...(on ? {} : s.rowOff) }}>
                    <span style={s.swatchBox} aria-hidden="true">
                      <span style={{ ...s.swatch, ...swatch, text: undefined }}>{swatch.text}</span>
                    </span>
                    <span style={s.name}>{label}</span>
                    <span style={s.count}>{counts[key] != null ? counts[key].toLocaleString() : ""}</span>
                    <span style={{ ...s.track, ...(on ? s.trackOn : {}) }} aria-hidden="true">
                      <span style={{ ...s.knob, ...(on ? s.knobOn : {}) }} />
                    </span>
                  </button>
                  {options(key)}
                </div>
              );
            })}
          </div>
        );
      })}
      {onBasemap && (
        <div style={s.group}>
          <span style={s.groupTitle}>Base map</span>
          <Segmented label="Base map" options={BASEMAPS} value={basemap} onChange={onBasemap} />
        </div>
      )}
    </aside>
  );
}

const s = {
  rail: { display: "flex", flexDirection: "column", gap: 16, padding: 14, background: C.panel, borderRight: `1px solid ${C.border}`,
          overflowY: "auto" },
  floating: { display: "flex", flexDirection: "column", gap: 14, padding: "2px 10px 14px" },
  group: { display: "flex", flexDirection: "column", gap: 2 },
  groupTitle: { ...ui.label, padding: "0 6px 4px" },
  layer: { display: "flex", flexDirection: "column" },
  row: { display: "flex", alignItems: "center", gap: 10, width: "100%", padding: "7px 6px", background: "none", border: "none",
         borderRadius: R.control, color: C.text, fontFamily: "inherit", fontSize: 14, textAlign: "left", cursor: "pointer" },
  rowOff: { color: C.textSoft },
  swatchBox: { width: 14, display: "flex", justifyContent: "center", flex: "none" },
  swatch: { width: 10, height: 10, flex: "none", boxSizing: "border-box" },
  name: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  count: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" },
  track: { width: 28, height: 16, borderRadius: R.chip, background: C.raised, borderWidth: 1, borderStyle: "solid",
           borderColor: C.line, flex: "none",
           position: "relative", transition: "background 120ms ease" },
  trackOn: { background: C.cyan, borderColor: C.cyan },
  knob: { position: "absolute", top: 2, left: 2, width: 10, height: 10, borderRadius: "50%", background: C.muted,
          transition: "left 120ms ease" },
  knobOn: { left: 14, background: "#0b0f14" },
  options: { display: "flex", flexDirection: "column", gap: 2, margin: "2px 0 8px 30px" },
  inline: { flexDirection: "row", gap: 14 },
  segmented: { display: "flex", padding: 2, borderRadius: R.control, background: C.raised, marginBottom: 6 },
  segment: { flex: 1, padding: "5px 8px", border: "none", borderRadius: 6, background: "none", color: C.textSoft,
             fontFamily: "inherit", fontSize: 13, cursor: "pointer" },
  segmentOn: { background: C.cyanTint, color: C.cyanText, fontWeight: 600 },
  legendRow: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, background: "none", border: "none",
               padding: "3px 0", fontFamily: "inherit", textAlign: "left", cursor: "pointer", width: "100%" },
  legendOff: { color: C.muted },
  tick: { width: 14, height: 14, borderRadius: 4, borderWidth: 1.5, borderStyle: "solid", borderColor: C.muted, flex: "none",
          display: "flex",
          alignItems: "center", justifyContent: "center", color: "#0b0f14", boxSizing: "border-box" },
  reset: { alignSelf: "flex-start", background: "none", border: "none", padding: "2px 0", color: C.cyanText, fontFamily: "inherit",
           fontSize: 12, cursor: "pointer" },
  keyRow: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, padding: "2px 0", minWidth: 0 },
  dot: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  unit: { fontSize: 12, color: C.muted, marginTop: 2 },
  line: { width: 18, height: 0, display: "inline-block" },
  kinds: { display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 4, margin: "2px 0 8px 30px" },
  kind: { display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft, minWidth: 0 },
  kindIcon: { width: 16, height: 16, flex: "none", borderRadius: 4, background: FACILITY_COLOUR, color: "#121821",
              display: "flex", alignItems: "center", justifyContent: "center", border: "1px solid #0b0f14" }
};
