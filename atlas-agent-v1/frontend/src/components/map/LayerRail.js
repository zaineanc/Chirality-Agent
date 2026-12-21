import React, { useState } from "react";
import { BOE_D } from "../../utils/rate";
import { markStyle } from "../../constants/map";
import { Check, ChevronDown, ChevronRight, EyeOff, RotateCcw } from "lucide-react";
import { STATUS, PRODUCTION, OTHER_COLOUR, FACILITY_COLOUR, INCIDENT_COLOUR, DORMANT_COLOUR, MOVE_COLOUR, PIPELINE_COLOUR, GRID_COLOUR, BORDER_COLOUR,
         FACILITY_STATUS, PIPELINE_STATUS, LAND_SALE_BANDS, LAND_SALE_OFFERED, LAND_SALE_UNSOLD, RIGHTS_COLOUR,
         RIGHTS_EXPIRING } from "../../constants/map";
import { C, R, ui, styleIf } from "../../styles/theme";
import Icon from "../common/Icon";
import useRemembered from "../../hooks/useRemembered";
import { FACILITY_KINDS } from "../../constants/facilityKinds";
import { RATES, DAYS_PER_MONTH } from "../../utils/rate";

// The map's layers panel. At the top: how many layers are on, Reset to defaults (every setting here as the map opens:
// switches, statuses, colouring, base map; `onReset`, greyed out while `atDefault`) and Hide all. Then the
// layers in three groups that fold away (remembered), each group's header with its count on and a "Show all / Hide all"
// for the group. A layer is one row: swatch, name, count and a switch; a layer with options (wells, facilities,
// pipelines) has a chevron that opens them under it (remembered; nothing opens by itself) and, while folded, one
// line saying what its options are set to. Status ticks have an "Only" shortcut per row; the facility marker key sits
// behind its own toggle. The base map last.
const LAYERS = [
  ["wells", "Wells", { background: STATUS[0][2], borderRadius: "50%" }],
  ["facilities", "Facilities", { background: "transparent", border: `2px solid ${FACILITY_COLOUR}`, boxSizing: "border-box" }],
  ["incidents", "Incidents", { background: INCIDENT_COLOUR, borderRadius: "50%", border: "1.5px solid #fff",
    color: "#fff", fontSize: 9, fontWeight: 700, lineHeight: 1, display: "inline-flex", alignItems: "center",
    justifyContent: "center", boxSizing: "border-box", width: 12, height: 12, text: "!" }],
  ["dormant", "Inactive/dormant", { border: `2px solid ${DORMANT_COLOUR}`, borderRadius: "50%" }],
  ["moves", "Op. changes", { border: `2px solid ${MOVE_COLOUR}`, borderRadius: "50%" }],
  ["pipelines", "Pipelines", { height: 3, background: PIPELINE_COLOUR, alignSelf: "center", width: 14 }],
  ["borders", "Borders", { height: 2, background: BORDER_COLOUR, alignSelf: "center", width: 14 }],
  ["grid", "Grid", { border: `1px solid ${GRID_COLOUR}`, background: `linear-gradient(${GRID_COLOUR}, ${GRID_COLOUR}) center / 1px 100% no-repeat` }],
  ["land_sales", "Land sales", { background: LAND_SALE_BANDS[3][2], border: `1px solid ${LAND_SALE_BANDS[1][2]}`,
                                 boxSizing: "border-box" }],
  ["rights", "Rights", { background: RIGHTS_COLOUR, opacity: 0.7, border: `1px solid ${RIGHTS_COLOUR}`, boxSizing: "border-box" }]
];
const GROUPS = [["points", "Wells/fac.", ["wells", "facilities"]],
                ["activity", "Activity", ["incidents", "dormant", "moves"]],
                ["lines", "Lines", ["pipelines", "borders", "grid"]],
                ["land", "Land", ["land_sales", "rights"]]];
const WITH_OPTIONS = ["wells", "facilities", "pipelines", "land_sales", "rights"];
const NAME_LAYERS = [["wells", "Wells"], ["facilities", "Facilities"], ["pipelines", "Pipelines"]];
const COLOUR_BY = [["status", "Status"], ["production", "Production"], ["operator", "Operator"]];
// no light base map: the map page is dark in both themes (user, 2026-12-04)
const BASEMAPS = [["satellite", "Satellite"], ["dark", "Dark"], ["none", "None"]];
// the production key's labels (boe/day) as the average month: each number × 365.25 / 12, to two figures
const monthLabel = label => label.replace(/[\d.]+/g, n => {
  const v = Number(n) * DAYS_PER_MONTH;
  const p = 10 ** Math.max(0, Math.floor(Math.log10(v)) - 1);
  return (Math.round(v / p) * p).toLocaleString();
});
// "All statuses", or "3/7 statuses"
const ofText = (n, all, noun) => {
  if (n === all) return `All ${noun}`;
  return `${n}/${all} ${noun}`;
};

// A layer's statuses as tick boxes with their counts (each its own colour, or one for all); "Only" shows just that
// one; at least one shown stays ticked; Show all ticks every one, Default brings back `all` (when given: the map's
// first ticks). A status with nothing on the map (count 0) is left out once the counts are in; its tick is kept.
function StatusTicks({ groups, chosen, onChange, counts = {}, colour, label, all }) {
  const every = groups.map(([k]) => k);
  let shown = groups;
  if (Object.keys(counts).length) shown = groups.filter(([k]) => counts[k] > 0);
  const keys = shown.map(([k]) => k);
  const toggle = key => {
    const next = new Set(chosen);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    if (keys.some(k => next.has(k))) onChange(next);
  };
  const same = list => keys.every(k => chosen.has(k) === list.includes(k));  // as far as the statuses shown go
  if (!shown.length) return null;
  return (
    <div style={s.ticks} role="group" aria-label={label}>
      {shown.map(([k, text, own]) => {
        const on = chosen.has(k), c = own || colour, n = counts[k] || 0;
        return (
          <div key={k} className="tick-row" style={s.tickRow}>
            <button type="button" role="checkbox" aria-checked={on} onClick={() => toggle(k)}
              style={styleIf(s.tickButton, !on, s.tickOff)}>
              <span style={styleIf(s.tick, on, { background: c, borderColor: c })} aria-hidden="true">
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
          style={styleIf(s.segment, value === key, s.segmentOn)}>{text}</button>
      ))}
    </div>
  );
}

export default function LayerRail({ layers, counts, show, onShow, colourBy, onColourBy, statuses, onStatuses, operators,
                                   floating = false, basemap = "satellite", onBasemap, facilityStatuses,
                                   onFacilityStatuses, pipelineStatuses, onPipelineStatuses, firstStatuses, onReset, atDefault = true,
                                   rate = "day", onRate, names, onNames, landPeriod = "year", onLandPeriod,
                                   landPeriods = [], landBuyer = "", onLandBuyer, landBuyers = [], rightsExpiring = 0 }) {
  const [folded, setFolded] = useRemembered("atlas.map.layerGroupsFolded", []);   // groups folded away
  const [opened, setOpened] = useRemembered("atlas.map.layerOptions", ["wells"]);  // layers whose options are open
  const [kindsOpen, setKindsOpen] = useState(false);                                // the facility marker key
  const has = (list, k) => Array.isArray(list) && list.includes(k);
  // puts `k` in a remembered list or takes it out (what was remembered may not be a list)
  const flip = (list, set, k) => {
    if (has(list, k)) set(list.filter(x => x !== k));
    else if (Array.isArray(list)) set([...list, k]);
    else set([k]);
  };

  const shown = layers.filter(k => show[k]);
  const setMany = (keys, on) => onShow({ ...show, ...Object.fromEntries(keys.map(k => [k, on])) });
  const byKey = Object.fromEntries(LAYERS.map(l => [l[0], l]));

  // what a folded layer's options are set to, in a few words
  const summary = key => {
    if (key === "wells") {
      let text = `By ${COLOUR_BY.find(([k]) => k === colourBy)?.[1].toLowerCase()}`;
      if (colourBy === "status") text += ` · ${ofText(statuses.size, STATUS.length, "statuses")}`;
      return text;
    }
    if (key === "facilities" && facilityStatuses) return ofText(facilityStatuses.size, FACILITY_STATUS.length, "statuses");
    if (key === "pipelines" && pipelineStatuses) return ofText(pipelineStatuses.size, PIPELINE_STATUS.length, "statuses");
    if (key === "land_sales") {
      const period = landPeriods.find(([k]) => k === landPeriod)?.[1] || "";
      if (landBuyer.trim()) return `${period} · ${landBuyer.trim()}`;
      return period || null;
    }
    return null;
  };

  const options = key => {
    if (key === "wells") {
      // under the colouring choice: the status ticks, or the key to the production bands or the operators' marks
      let colourKey;
      if (colourBy === "status") {
        colourKey = <StatusTicks groups={STATUS} chosen={statuses} onChange={onStatuses} counts={counts.status}
          label="Well statuses" all={firstStatuses} />;
      } else {
        let legend = null;
        if (colourBy === "production") {
          legend = PRODUCTION.map(([, label, c]) => {
            if (rate === "month") return [monthLabel(label), c];
            return [label, c];
          });
        } else if (colourBy === "operator") {
          legend = [...operators.map(o => [o.name, o.colour, o.shape]), ["Other", OTHER_COLOUR]];
        }
        let unitText = `${BOE_D}, 12-mo`;
        if (rate === "month") unitText = "boe/mo, 12-mo avg";
        colourKey = (
          <div style={s.ticks}>
            {legend.map(([label, c, shape]) => (
              <div key={label} style={s.keyRow}>
                <span style={markStyle(shape, c, 10)} aria-hidden="true" />
                <span style={s.name} title={label}>{label}</span>
              </div>
            ))}
            {colourBy === "production" && <span style={s.unit}>{unitText}</span>}
          </div>
        );
      }
      return (
        <>
          <Segmented label="Colour wells by" options={COLOUR_BY} value={colourBy} onChange={onColourBy} />
          {colourKey}
        </>
      );
    }
    if (key === "facilities") {
      let kindsIcon = ChevronRight;
      if (kindsOpen) kindsIcon = ChevronDown;
      return (
        <>
          {facilityStatuses && <StatusTicks groups={FACILITY_STATUS} chosen={facilityStatuses}
            onChange={onFacilityStatuses} counts={counts.facility_status} colour={FACILITY_COLOUR}
            label="Facility statuses" />}
          <button type="button" style={s.subToggle} aria-expanded={kindsOpen} onClick={() => setKindsOpen(o => !o)}>
            <Icon as={kindsIcon} size={13} />Markers ({FACILITY_KINDS.length})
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
    }
    if (key === "rights") return (
      <div style={s.ticks}>
        <div style={s.keyRow}>
          <span style={{ ...s.landSwatch, background: RIGHTS_COLOUR }} aria-hidden="true" />
          <span style={s.name}>Held</span>
        </div>
        {rightsExpiring > 0 && (
          <div style={s.keyRow}>
            <span style={{ ...s.landSwatch, background: RIGHTS_EXPIRING }} aria-hidden="true" />
            <span style={s.name}>Expiry &lt; 12-mo</span>
            <span style={s.unit}>{rightsExpiring.toLocaleString()}</span>
          </div>
        )}
      </div>
    );
    if (key === "land_sales") return (
      <>
        {landPeriods.length > 1 && <Segmented label="Sales shown" options={landPeriods} value={landPeriod}
          onChange={onLandPeriod} />}
        {onLandBuyer && landBuyers.length > 0 && (
          <>
            <input type="search" list="land-buyers" style={s.buyer} placeholder="Buyer" aria-label="Buyer"
              value={landBuyer} onChange={e => onLandBuyer(e.target.value)} />
            <datalist id="land-buyers">
              {landBuyers.map(b => <option key={b} value={b} />)}
            </datalist>
          </>
        )}
        <div style={s.ticks}>
          {LAND_SALE_BANDS.map(([, label, c]) => (
            <div key={label} style={s.keyRow}>
              <span style={{ ...s.landSwatch, background: c }} aria-hidden="true" />
              <span style={s.name}>{label}</span>
            </div>
          ))}
          <span style={s.unit}>$/ha bonus</span>
          <div style={s.keyRow}>
            <span style={{ ...s.landSwatch, background: LAND_SALE_UNSOLD, opacity: 0.6 }} aria-hidden="true" />
            <span style={s.name}>No bid</span>
          </div>
          {landPeriods.some(([k]) => k === "next") && (
            <div style={s.keyRow}>
              <span style={{ ...s.landSwatch, background: "transparent", border: `1.5px dashed ${LAND_SALE_OFFERED}` }}
                aria-hidden="true" />
              <span style={s.name}>Offered</span>
            </div>
          )}
        </div>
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
    return null;
  };

  const row = key => {
    const [, label, swatch] = byKey[key];
    const on = !!show[key];
    const canOpen = on && WITH_OPTIONS.includes(key) && !!options(key);
    const open = canOpen && has(opened, key);
    let note = null;
    if (canOpen && !open) note = summary(key);
    let countText = "";
    if (counts[key] != null) countText = counts[key].toLocaleString();
    // the options chevron, or an empty slot of its width so every row's switch lines up
    let chevron = <span style={s.chevronGap} aria-hidden="true" />;
    if (canOpen) {
      let action = "Show", title = "Options", icon = ChevronRight;
      if (open) {
        action = "Hide";
        title = "Hide options";
        icon = ChevronDown;
      }
      chevron = (
        <button type="button" className="layer-row" style={s.chevron} aria-expanded={open}
          aria-label={`${action} ${label} options`} title={title}
          onClick={() => flip(opened, setOpened, key)}>
          <Icon as={icon} size={15} />
        </button>
      );
    }
    return (
      <div key={key} style={styleIf(s.layer, open, s.layerOpen)}>
        <div style={s.rowLine}>
          <button type="button" role="switch" aria-checked={on} aria-label={label} onClick={() => onShow({ ...show, [key]: !on })}
            className="layer-row" style={styleIf(s.row, !on, s.rowOff)}>
            <span style={s.swatchBox} aria-hidden="true">
              <span style={styleIf({ ...s.swatch, ...swatch, text: undefined }, !on, s.swatchOff)}>{swatch.text}</span>
            </span>
            <span style={s.nameBox}>
              <span style={s.layerName}>{label}</span>
              {note && <span style={s.note}>{note}</span>}
            </span>
            <span style={s.count}>{countText}</span>
            <span style={styleIf(s.track, on, s.trackOn)} aria-hidden="true">
              <span style={styleIf(s.knob, on, s.knobOn)} />
            </span>
          </button>
          {chevron}
        </div>
        {open && <div style={s.options}>{options(key)}</div>}
      </div>
    );
  };

  // floating: inside the side navbar's panel, without the rail's own frame
  let railClass = "map-rail", railStyle = s.rail;
  if (floating) {
    railClass = undefined;
    railStyle = s.floating;
  }
  return (
    <aside className={railClass} style={railStyle} aria-label="Map layers">
      <div style={s.top}>
        <span style={s.topText}>{shown.length}/{layers.length} on</span>
        <span style={s.topActions}>
          {onReset && <button type="button" style={styleIf(s.topButton, atDefault, s.topOff)} onClick={onReset}
            disabled={atDefault}><Icon as={RotateCcw} size={13} />Defaults</button>}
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
        const someOff = onCount < mine.length;
        let foldIcon = ChevronDown;
        if (isFolded) foldIcon = ChevronRight;
        let groupAction = "Hide all";
        if (someOff) groupAction = "Show all";
        return (
          <section key={id} style={s.group} aria-label={title}>
            <div style={s.groupHead}>
              <button type="button" style={s.groupButton} aria-expanded={!isFolded} onClick={() => flip(folded, setFolded, id)}>
                <Icon as={foldIcon} size={14} />
                <span>{title}</span>
                <span style={s.groupCount}>{onCount}/{mine.length} on</span>
              </button>
              <button type="button" style={s.link} onClick={() => setMany(mine, someOff)}>
                {groupAction}</button>
            </div>
            {!isFolded && mine.map(row)}
          </section>
        );
      })}
      {onNames && (
        <section style={s.group} aria-label="Operator names">
          <div style={s.groupHead}><span style={{ ...s.groupButton, cursor: "default" }}>Names</span>
            <span style={s.groupCount}>zoomed in</span></div>
          <div style={{ ...s.ticks, padding: "0 6px" }} role="group" aria-label="Operator names on">
            {NAME_LAYERS.map(([k, label]) => {
              const on = names[k] !== false;
              return (
                <button key={k} type="button" role="checkbox" aria-checked={on} onClick={() => onNames({ ...names, [k]: !on })}
                  style={styleIf(s.tickButton, !on, s.tickOff)}>
                  <span style={styleIf(s.tick, on, { background: C.text, borderColor: C.text })} aria-hidden="true">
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
  rail: { display: "flex", flexDirection: "column", gap: 12, padding: 14, background: C.surface, borderRight: `1px solid ${C.line}`,
          overflowY: "auto" },
  floating: { display: "flex", flexDirection: "column", gap: 12, padding: "4px 10px 14px", minWidth: 0 },
  // stays in view while the panel scrolls (short screens), on the panel's own colour
  top: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "4px 6px", minHeight: 30,
         position: "sticky", top: 0, zIndex: 1, background: C.surface, margin: "-4px -10px 0", paddingLeft: 16, paddingRight: 16,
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
  link: { background: "none", border: "none", padding: "2px 4px", color: C.link, fontFamily: "inherit", fontSize: 12,
          cursor: "pointer", whiteSpace: "nowrap", alignSelf: "flex-start" },
  layer: { display: "flex", flexDirection: "column", borderRadius: R.control, minWidth: 0 },
  layerOpen: { background: C.hover, paddingBottom: 6 },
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
  trackOn: { background: C.textSoft, borderColor: C.textSoft },
  knob: { position: "absolute", top: 2, left: 2, width: 10, height: 10, borderRadius: "50%", background: C.muted,
          transition: "left 120ms ease" },
  knobOn: { left: 14, background: C.onInk },
  chevron: { width: 26, flex: "none", display: "flex", alignItems: "center", justifyContent: "center", background: "none",
             border: "none", borderRadius: R.control, color: C.muted, cursor: "pointer", padding: 0 },
  chevronGap: { width: 26, flex: "none" },
  options: { display: "flex", flexDirection: "column", gap: 4, margin: "0 8px 0 30px", minWidth: 0 },
  ticks: { display: "flex", flexDirection: "column", gap: 0, minWidth: 0 },
  tickRow: { display: "flex", alignItems: "center", gap: 4, minWidth: 0, borderRadius: 2 },
  tickButton: { display: "flex", alignItems: "center", gap: 8, flex: 1, minWidth: 0, fontSize: 13, color: C.textSoft,
                background: "none", border: "none", padding: "4px 2px", fontFamily: "inherit", textAlign: "left", cursor: "pointer" },
  tickOff: { color: C.muted },
  tick: { width: 14, height: 14, borderRadius: 2, borderWidth: 1.5, borderStyle: "solid", borderColor: C.muted, flex: "none",
          display: "flex", alignItems: "center", justifyContent: "center", color: "#0b0f14", boxSizing: "border-box" },
  only: { flex: "none", background: "none", border: "none", padding: "2px 4px", color: C.link, fontFamily: "inherit",
          fontSize: 12, cursor: "pointer" },
  tickLinks: { display: "flex", gap: 8 },
  segmented: { display: "flex", padding: 2, borderRadius: R.control, background: C.raised, margin: "2px 0 4px" },
  segment: { flex: 1, padding: "5px 6px", border: "none", borderRadius: 2, background: "none", color: C.textSoft,
             fontFamily: "inherit", fontSize: 13, cursor: "pointer" },
  segmentOn: { background: C.textSoft, color: C.onInk, fontWeight: 600 },
  subToggle: { display: "flex", alignItems: "center", gap: 4, background: "none", border: "none", padding: "4px 0",
               color: C.textSoft, fontFamily: "inherit", fontSize: 12, cursor: "pointer", alignSelf: "flex-start" },
  keyRow: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, padding: "3px 0", minWidth: 0 },
  dot: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  unit: { fontSize: 12, color: C.muted, marginTop: 2 },
  buyer: { ...ui.input, width: "100%", boxSizing: "border-box", fontSize: 13, padding: "5px 8px", margin: "6px 0 2px" },
  landSwatch: { width: 14, height: 10, borderRadius: 2, flex: "none", boxSizing: "border-box" },
  line: { width: 18, height: 0, display: "inline-block" },
  lineKey: { display: "flex", gap: 14, flexWrap: "wrap", padding: "2px 0" },
  kinds: { display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "4px 8px", paddingBottom: 2 },
  kind: { display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft, minWidth: 0 },
  kindIcon: { width: 16, height: 16, flex: "none", borderRadius: 2, background: FACILITY_COLOUR, color: "#121821",
              display: "flex", alignItems: "center", justifyContent: "center", border: "1px solid #0b0f14" }
};
