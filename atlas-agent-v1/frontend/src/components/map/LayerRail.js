import React, { useState } from "react";
import { Check, ChevronDown, ChevronRight, EyeOff, RotateCcw } from "lucide-react";
import { STATUS, PRODUCTION, OTHER_COLOUR, FACILITY_COLOUR, INCIDENT_COLOUR, DORMANT_COLOUR, MOVE_COLOUR, PIPELINE_COLOUR, GRID_COLOUR, BORDER_COLOUR,
         FACILITY_STATUS, PIPELINE_STATUS } from "../../constants/map";
import { C, R, ui } from "../../styles/theme";
import Icon from "../common/Icon";
import useRemembered from "../../hooks/useRemembered";
import { FACILITY_KINDS } from "../../constants/facilityKinds";
import { RATES, DAYS_PER_MONTH } from "../../utils/rate";

// The map's layers panel. At the top: how many layers are on, Reset to defaults (every setting here as the map opens:
// switches, statuses, colouring, base map; `onReset`, greyed out while `atDefault`) and Hide all. Then the
// layers in three groups that fold away (remembered), each group's header with its count on and a "Show all / Hide all"
// for the group. A layer is one row: swatch, name, count and a switch; a layer with options (wells, facilities,
// pipelines, land) has a chevron that opens them under it (remembered; nothing opens by itself) and, while folded, one
// line saying what its options are set to. Status ticks have an "Only" shortcut per row; the facility marker key sits
// behind its own toggle. The base map last.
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
  ["borders", "Province borders", { height: 2, background: BORDER_COLOUR, alignSelf: "center", width: 14 }],
  ["grid", "Township grid", { border: `1px solid ${GRID_COLOUR}`, background: `linear-gradient(${GRID_COLOUR}, ${GRID_COLOUR}) center / 1px 100% no-repeat` }]
];
const GROUPS = [["points", "Wells and facilities", ["wells", "facilities"]],
                ["activity", "Activity", ["incidents", "dormant", "moves"]],
                ["lines", "Lines and areas", ["pipelines", "land", "borders", "grid"]]];
const WITH_OPTIONS = ["wells", "facilities", "pipelines", "land"];
const NAME_LAYERS = [["wells", "Wells"], ["facilities", "Facilities"], ["pipelines", "Pipelines"]];
const COLOUR_BY = [["status", "Status"], ["production", "Production"], ["operator", "Operator"]];
const BASEMAPS = [["satellite", "Satellite"], ["dark", "Dark"], ["light", "Light"], ["none", "None"]];
// the production key's labels (boe/day) as the average month: each number × 365.25 / 12, to two figures
const monthLabel = label => label.replace(/[\d.]+/g, n => {
  const v = Number(n) * DAYS_PER_MONTH;
  const p = 10 ** Math.max(0, Math.floor(Math.log10(v)) - 1);
  return (Math.round(v / p) * p).toLocaleString();
});
const ofText = (n, all, noun) => (n === all ? `All ${noun}` : `${n} of ${all} ${noun}`);

// A layer's statuses as tick boxes with their counts (each its own colour, or one for all); "Only" shows just that
// one; at least one stays ticked; Show all ticks every one, Default brings back `all` (when given: the map's first ticks)
function StatusTicks({ groups, chosen, onChange, counts = {}, colour, label, all }) {
  const every = groups.map(([k]) => k);
  const toggle = key => {
    const next = new Set(chosen);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    if (next.size) onChange(next);
  };
  const same = list => chosen.size === list.length && list.every(k => chosen.has(k));
  return (
    <div style={s.ticks} role="group" aria-label={label}>
      {groups.map(([k, text, own]) => {
        const on = chosen.has(k), c = own || colour, n = counts[k] || 0;
        return (
          <div key={k} className="tick-row" style={s.tickRow}>
            <button type="button" role="checkbox" aria-checked={on} onClick={() => toggle(k)}
              style={{ ...s.tickButton, ...(on ? {} : s.tickOff), ...(n ? {} : s.empty) }}>
              <span style={{ ...s.tick, ...(on ? { background: c, borderColor: c } : {}) }} aria-hidden="true">
                {on && <Icon as={Check} size={10} />}
              </span>
              <span style={s.name} title={text}>{text}</span>
              <span style={s.count}>{n.toLocaleString()}</span>
            </button>
            <button type="button" className="tick-only" style={s.only} aria-label={`Only ${text}`}
              onClick={() => onChange(new Set([k]))}>Only</button>
          </div>
        );
      })}
      {(!same(every) || (all && !same(all))) && (
        <div style={s.tickLinks}>
          {!same(every) && <button type="button" style={s.link} onClick={() => onChange(new Set(every))}>Show all</button>}
          {all && !same(all) && <button type="button" style={s.link} onClick={() => onChange(new Set(all))}>Default</button>}
        </div>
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
                                   landHolders = [], floating = false, basemap = "satellite", onBasemap, facilityStatuses,
                                   onFacilityStatuses, pipelineStatuses, onPipelineStatuses, firstStatuses, onReset, atDefault = true,
                                   rate = "day", onRate, names, onNames }) {
  const [folded, setFolded] = useRemembered("atlas.map.layerGroupsFolded", []);   // groups folded away
  const [opened, setOpened] = useRemembered("atlas.map.layerOptions", ["wells"]);  // layers whose options are open
  const [kindsOpen, setKindsOpen] = useState(false);                                // the facility marker key
  const has = (list, k) => Array.isArray(list) && list.includes(k);
  const flip = (list, set, k) => set(has(list, k) ? list.filter(x => x !== k) : [...(Array.isArray(list) ? list : []), k]);

  const shown = layers.filter(k => show[k]);
  const setMany = (keys, on) => onShow({ ...show, ...Object.fromEntries(keys.map(k => [k, on])) });
  const byKey = Object.fromEntries(LAYERS.map(l => [l[0], l]));

  // what a folded layer's options are set to, in a few words
  const summary = key => {
    if (key === "wells") return `By ${COLOUR_BY.find(([k]) => k === colourBy)?.[1].toLowerCase()}`
      + (colourBy === "status" ? ` · ${ofText(statuses.size, STATUS.length, "statuses")}` : "");
    if (key === "facilities" && facilityStatuses) return ofText(facilityStatuses.size, FACILITY_STATUS.length, "statuses");
    if (key === "pipelines" && pipelineStatuses) return ofText(pipelineStatuses.size, PIPELINE_STATUS.length, "statuses");
    if (key === "land" && landHolders.length) return `Coloured by main holder`;
    return null;
  };

  const options = key => {
    if (key === "wells") {
      const legend = colourBy === "production" ? PRODUCTION.map(([, label, c]) => [rate === "month" ? monthLabel(label) : label, c])
        : colourBy === "operator" ? [...operators.map(o => [o.name, o.colour]), ["Other", OTHER_COLOUR]] : null;
      return (
        <>
          <Segmented label="Colour wells by" options={COLOUR_BY} value={colourBy} onChange={onColourBy} />
          {colourBy === "status" ? (
            <StatusTicks groups={STATUS} chosen={statuses} onChange={onStatuses} counts={counts.status}
              label="Well statuses" all={firstStatuses} />
          ) : (
            <div style={s.ticks}>
              {legend.map(([label, c]) => (
                <div key={label} style={s.keyRow}>
                  <span style={{ ...s.dot, background: c }} aria-hidden="true" />
                  <span style={s.name} title={label}>{label}</span>
                </div>
              ))}
              {colourBy === "production" && <span style={s.unit}>{rate === "month" ? "Average boe/month" : "Average boe/day"}, last 12 months</span>}
            </div>
          )}
        </>
      );
    }
    if (key === "facilities") return (
      <>
        {facilityStatuses && <StatusTicks groups={FACILITY_STATUS} chosen={facilityStatuses} onChange={onFacilityStatuses}
          counts={counts.facility_status} colour={FACILITY_COLOUR} label="Facility statuses" />}
        <button type="button" style={s.subToggle} aria-expanded={kindsOpen} onClick={() => setKindsOpen(o => !o)}>
          <Icon as={kindsOpen ? ChevronDown : ChevronRight} size={13} />Marker key ({FACILITY_KINDS.length} kinds)
        </button>
        {kindsOpen && (
          <div style={s.kinds}>
            {FACILITY_KINDS.map(k => (
              <span key={k.key} style={s.kind} title={k.label}>
                <span style={s.kindIcon} aria-hidden="true"><Icon as={k.icon} size={11} /></span>
                <span style={s.name}>{k.label}</span>
              </span>
            ))}
          </div>
        )}
      </>
    );
    if (key === "pipelines") return (
      <>
        {pipelineStatuses && <StatusTicks groups={PIPELINE_STATUS} chosen={pipelineStatuses} onChange={onPipelineStatuses}
          counts={counts.pipeline_status} colour={PIPELINE_COLOUR} label="Pipeline statuses" />}
        <div style={s.lineKey}>
          <span style={s.keyRow}><span style={{ ...s.line, borderTop: `2px solid ${PIPELINE_COLOUR}` }} aria-hidden="true" />In service</span>
          <span style={s.keyRow}><span style={{ ...s.line, borderTop: `2px dashed ${PIPELINE_COLOUR}` }} aria-hidden="true" />Other</span>
        </div>
      </>
    );
    if (key === "land" && landHolders.length) return (
      <div style={s.ticks}>
        {[...landHolders, ...(landHolders.more ? [{ name: "Other holders", colour: OTHER_COLOUR }] : [])].map(h => (
          <span key={h.name} style={s.keyRow}>
            <span style={{ ...s.swatch, background: `${h.colour}55`, border: `1px solid ${h.colour}` }} aria-hidden="true" />
            <span style={s.name} title={h.name}>{h.name}</span>
          </span>
        ))}
      </div>
    );
    return null;
  };

  const row = key => {
    const [, label, swatch] = byKey[key];
    const on = !!show[key];
    const canOpen = on && WITH_OPTIONS.includes(key) && !!options(key);
    const open = canOpen && has(opened, key);
    const note = canOpen && !open ? summary(key) : null;
    return (
      <div key={key} style={{ ...s.layer, ...(open ? s.layerOpen : {}) }}>
        <div style={s.rowLine}>
          <button type="button" role="switch" aria-checked={on} aria-label={label} onClick={() => onShow({ ...show, [key]: !on })}
            className="layer-row" style={{ ...s.row, ...(on ? {} : s.rowOff) }}>
            <span style={s.swatchBox} aria-hidden="true">
              <span style={{ ...s.swatch, ...swatch, text: undefined, ...(on ? {} : s.swatchOff) }}>{swatch.text}</span>
            </span>
            <span style={s.nameBox}>
              <span style={s.layerName}>{label}</span>
              {note && <span style={s.note}>{note}</span>}
            </span>
            <span style={s.count}>{counts[key] != null ? counts[key].toLocaleString() : ""}</span>
            <span style={{ ...s.track, ...(on ? s.trackOn : {}) }} aria-hidden="true">
              <span style={{ ...s.knob, ...(on ? s.knobOn : {}) }} />
            </span>
          </button>
          {canOpen ? (
            <button type="button" className="layer-row" style={s.chevron} aria-expanded={open}
              aria-label={`${open ? "Hide" : "Show"} ${label} options`} title={open ? "Hide options" : "Options"}
              onClick={() => flip(opened, setOpened, key)}>
              <Icon as={open ? ChevronDown : ChevronRight} size={15} />
            </button>
          ) : <span style={s.chevronGap} aria-hidden="true" />}
        </div>
        {open && <div style={s.options}>{options(key)}</div>}
      </div>
    );
  };

  return (
    <aside className={floating ? undefined : "map-rail"} style={floating ? s.floating : s.rail} aria-label="Map layers">
      <div style={s.top}>
        <span style={s.topText}>{shown.length} of {layers.length} layers on</span>
        <span style={s.topActions}>
          {onReset && <button type="button" style={{ ...s.topButton, ...(atDefault ? s.topOff : {}) }} onClick={onReset}
            disabled={atDefault}><Icon as={RotateCcw} size={13} />Reset to defaults</button>}
          {shown.length > 0 && <button type="button" style={s.topButton} onClick={() => setMany(layers, false)}>
            <Icon as={EyeOff} size={13} />Hide all</button>}
        </span>
      </div>
      {onBasemap && (  // the base map first: a dropdown
        <label style={s.baseRow}>
          <span style={s.baseLabel}>Base map</span>
          <select style={s.baseSelect} value={basemap} aria-label="Base map" onChange={e => onBasemap(e.target.value)}>
            {BASEMAPS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </label>
      )}
      {GROUPS.map(([id, title, keys]) => {
        const mine = keys.filter(k => layers.includes(k));
        if (!mine.length) return null;
        const isFolded = has(folded, id);
        const onCount = mine.filter(k => show[k]).length;
        return (
          <section key={id} style={s.group} aria-label={title}>
            <div style={s.groupHead}>
              <button type="button" style={s.groupButton} aria-expanded={!isFolded} onClick={() => flip(folded, setFolded, id)}>
                <Icon as={isFolded ? ChevronRight : ChevronDown} size={14} />
                <span>{title}</span>
                <span style={s.groupCount}>{onCount} of {mine.length} on</span>
              </button>
              <button type="button" style={s.link} onClick={() => setMany(mine, onCount < mine.length)}>
                {onCount < mine.length ? "Show all" : "Hide all"}</button>
            </div>
            {!isFolded && mine.map(row)}
          </section>
        );
      })}
      {onNames && (
        <section style={s.group} aria-label="Operator names">
          <div style={s.groupHead}><span style={{ ...s.groupButton, cursor: "default" }}>Operator names</span>
            <span style={s.groupCount}>zoomed in</span></div>
          <div style={{ ...s.ticks, padding: "0 6px" }} role="group" aria-label="Operator names on">
            {NAME_LAYERS.map(([k, label]) => {
              const on = names[k] !== false;
              return (
                <button key={k} type="button" role="checkbox" aria-checked={on} onClick={() => onNames({ ...names, [k]: !on })}
                  style={{ ...s.tickButton, ...(on ? {} : s.tickOff) }}>
                  <span style={{ ...s.tick, ...(on ? { background: C.cyan, borderColor: C.cyan } : {}) }} aria-hidden="true">
                    {on && <Icon as={Check} size={10} />}
                  </span>
                  <span style={s.name}>{label}</span>
                </button>
              );
            })}
          </div>
        </section>
      )}
      {onRate && (
        <section style={s.group} aria-label="Production">
          <div style={s.groupHead}><span style={{ ...s.groupButton, cursor: "default" }}>Production</span></div>
          <Segmented label="Production rate" options={RATES} value={rate} onChange={onRate} />
        </section>
      )}
    </aside>
  );
}

const s = {
  rail: { display: "flex", flexDirection: "column", gap: 12, padding: 14, background: C.panel, borderRight: `1px solid ${C.border}`,
          overflowY: "auto" },
  floating: { display: "flex", flexDirection: "column", gap: 12, padding: "4px 10px 14px", minWidth: 0 },
  // stays in view while the panel scrolls (short screens), on the panel's own colour
  top: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "4px 6px", minHeight: 30,
         position: "sticky", top: 0, zIndex: 1, background: "#171f2b", margin: "-4px -10px 0", paddingLeft: 16, paddingRight: 16,
         borderBottom: `1px solid ${C.line}` },
  topText: { fontSize: 13, color: C.muted, whiteSpace: "nowrap" },
  topActions: { display: "flex", gap: 4, flexWrap: "wrap", justifyContent: "flex-end" },
  baseRow: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, padding: "2px 6px" },
  baseLabel: { fontSize: 13, fontWeight: 600, color: C.textSoft },
  baseSelect: { ...ui.input, padding: "5px 10px", cursor: "pointer", minWidth: 150 },
  topButton: { ...ui.chip, padding: "3px 9px", fontSize: 12 },
  topOff: { opacity: 0.45, cursor: "default" },
  group: { display: "flex", flexDirection: "column", gap: 2, minWidth: 0 },
  groupHead: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "0 2px 2px" },
  groupButton: { display: "flex", alignItems: "center", gap: 6, minWidth: 0, background: "none", border: "none", padding: "4px",
                 color: C.textSoft, fontFamily: "inherit", fontSize: 13, fontWeight: 600, cursor: "pointer" },
  groupCount: { fontSize: 12, fontWeight: 400, color: C.muted, whiteSpace: "nowrap" },
  link: { background: "none", border: "none", padding: "2px 4px", color: C.cyanText, fontFamily: "inherit", fontSize: 12,
          cursor: "pointer", whiteSpace: "nowrap", alignSelf: "flex-start" },
  layer: { display: "flex", flexDirection: "column", borderRadius: R.control, minWidth: 0 },
  layerOpen: { background: "rgba(29, 40, 56, 0.55)", paddingBottom: 6 },
  rowLine: { display: "flex", alignItems: "stretch", minWidth: 0 },
  row: { display: "flex", alignItems: "center", gap: 10, flex: 1, minWidth: 0, padding: "7px 6px", background: "none", border: "none",
         borderRadius: R.control, color: C.text, fontFamily: "inherit", fontSize: 14, textAlign: "left", cursor: "pointer" },
  rowOff: { color: C.textSoft },
  swatchBox: { width: 14, display: "flex", justifyContent: "center", flex: "none" },
  swatch: { width: 10, height: 10, flex: "none", boxSizing: "border-box" },
  swatchOff: { opacity: 0.45 },
  nameBox: { flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1 },
  name: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  layerName: { minWidth: 0, overflowWrap: "anywhere", lineHeight: 1.25 },  // a long name wraps instead of being cut
  note: { fontSize: 12, color: C.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  count: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums", flex: "none" },
  track: { width: 28, height: 16, borderRadius: R.chip, background: C.raised, borderWidth: 1, borderStyle: "solid",
           borderColor: C.line, flex: "none", position: "relative", transition: "background 120ms ease" },
  trackOn: { background: C.cyan, borderColor: C.cyan },
  knob: { position: "absolute", top: 2, left: 2, width: 10, height: 10, borderRadius: "50%", background: C.muted,
          transition: "left 120ms ease" },
  knobOn: { left: 14, background: "#0b0f14" },
  chevron: { width: 26, flex: "none", display: "flex", alignItems: "center", justifyContent: "center", background: "none",
             border: "none", borderRadius: R.control, color: C.muted, cursor: "pointer", padding: 0 },
  chevronGap: { width: 26, flex: "none" },
  options: { display: "flex", flexDirection: "column", gap: 4, margin: "0 8px 0 30px", minWidth: 0 },
  ticks: { display: "flex", flexDirection: "column", gap: 0, minWidth: 0 },
  tickRow: { display: "flex", alignItems: "center", gap: 4, minWidth: 0, borderRadius: 6 },
  tickButton: { display: "flex", alignItems: "center", gap: 8, flex: 1, minWidth: 0, fontSize: 13, color: C.textSoft,
                background: "none", border: "none", padding: "4px 2px", fontFamily: "inherit", textAlign: "left", cursor: "pointer" },
  tickOff: { color: C.muted },
  empty: { opacity: 0.6 },
  tick: { width: 14, height: 14, borderRadius: 4, borderWidth: 1.5, borderStyle: "solid", borderColor: C.muted, flex: "none",
          display: "flex", alignItems: "center", justifyContent: "center", color: "#0b0f14", boxSizing: "border-box" },
  only: { flex: "none", background: "none", border: "none", padding: "2px 4px", color: C.cyanText, fontFamily: "inherit",
          fontSize: 12, cursor: "pointer" },
  tickLinks: { display: "flex", gap: 8 },
  segmented: { display: "flex", padding: 2, borderRadius: R.control, background: C.raised, margin: "2px 0 4px" },
  segment: { flex: 1, padding: "5px 6px", border: "none", borderRadius: 6, background: "none", color: C.textSoft,
             fontFamily: "inherit", fontSize: 13, cursor: "pointer" },
  segmentOn: { background: C.cyanTint, color: C.cyanText, fontWeight: 600 },
  subToggle: { display: "flex", alignItems: "center", gap: 4, background: "none", border: "none", padding: "4px 0",
               color: C.textSoft, fontFamily: "inherit", fontSize: 12, cursor: "pointer", alignSelf: "flex-start" },
  keyRow: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, padding: "3px 0", minWidth: 0 },
  dot: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  unit: { fontSize: 12, color: C.muted, marginTop: 2 },
  line: { width: 18, height: 0, display: "inline-block" },
  lineKey: { display: "flex", gap: 14, flexWrap: "wrap", padding: "2px 0" },
  kinds: { display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "4px 8px", paddingBottom: 2 },
  kind: { display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft, minWidth: 0 },
  kindIcon: { width: 16, height: 16, flex: "none", borderRadius: 4, background: FACILITY_COLOUR, color: "#121821",
              display: "flex", alignItems: "center", justifyContent: "center", border: "1px solid #0b0f14" }
};
