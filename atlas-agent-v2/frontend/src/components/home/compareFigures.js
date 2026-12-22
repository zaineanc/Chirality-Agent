import React from "react";
import InfoTip from "../common/InfoTip";
import { monthLabel } from "../charts/TimeSeriesChart";
import { whole, signedPct, pctChange } from "../../utils/units";
import { BOE_D } from "../../utils/rate";
import { markStyle } from "../../constants/map";
import { C, R } from "../../styles/theme";

// Compare's per-well figures and the pieces both the Compare panel and its More details window draw them with. Every
// number comes from /map/compare (map_data.compare_wells); these only format and lay them out.
export const MEASURES = [["boe", "Total", "boe"], ["liquids", "Liquids", "bbl"], ["gas", "Gas", "10³m³"], ["water", "Water", "m³"]];
const DASH = "—";
const ALIGNED_TIP = "Wells whose first producing month is in the data (since Jan 2022), so they line up from month 1. "
  + "Month N is a well's Nth month with production (downtime isn't counted). Older wells are left out of the "
  + "Aligned chart and the 3-mo and 12-mo figures.";

// A side's name in headers and legends: its well's name when it's one picked well, else the operator's
export function sideTitle(op, group) {
  if (group.scope === "picked" && group.wells === 1 && group.picks?.length) return group.picks[0][1];
  return op.name;
}

// A per-well median row: the value per side (dash without one) and B's difference from A
function figureRow(label, sub, figures, key, format) {
  const values = figures.map(x => x[key]);
  const cells = values.map(v => {
    if (v == null) return DASH;
    return format(v);
  });
  let delta = null;
  if (values[0] != null && values[1] != null && values[0] !== 0) delta = signedPct(pctChange(values[1], values[0]));
  return { label, sub, cells, delta, empty: values.every(v => v == null) };
}

// The per-well figures as rows: wells, aligned wells, 3-mo, 12-mo, latest, then BC reach and stages when either side
// has them; `brief` = the panel's few (no aligned count, reach or stages); a figure neither side has is left out
export function figureRows(groups, brief = false) {
  const f = groups.map(g => g.figures);
  let latestSub = BOE_D;
  if (f[0].latest_month) latestSub = `${BOE_D} · ${monthLabel(f[0].latest_month)}`;
  const rows = [{ label: "Wells", cells: groups.map(g => whole(g.wells)) }];
  if (!brief) {
    rows.push({ label: "Aligned", sub: "wells", cells: groups.map(g => whole(g.aligned_wells)), tip: ALIGNED_TIP });
  }
  rows.push(figureRow("3-mo", BOE_D, f, "ip3", v => whole(v)),
            figureRow("12-mo", "cum Mboe", f, "cum12", v => (v / 1000).toFixed(1)),
            figureRow("Latest", latestSub, f, "latest", v => whole(v)));
  if (!brief) {
    rows.push(figureRow("Reach", "m", f, "reach", v => whole(v)), figureRow("Stages", null, f, "stages", v => whole(v)));
  }
  return rows.filter(r => !r.empty);
}

// Figures side by side: a row per figure (label, its unit under it), a column per operator (its mark), and with
// `delta` B's difference from A
export function FigureTable({ operators, rows, delta = false }) {
  return (
    <table className="atlas-table" style={s.table}>
      <thead>
        <tr><th style={s.th} />{operators.map(o => (
          <th key={o.name} style={{ ...s.th, ...s.num }} aria-label={o.name}><span style={markStyle(o.shape, o.colour, 12)} /></th>
        ))}{delta && <th style={{ ...s.th, ...s.num, ...s.deltaHead }}>Δ</th>}</tr>
      </thead>
      <tbody>
        {rows.map(r => (
          <tr key={r.label}>
            <td style={s.td}>
              <span style={s.rowLabel}>{r.label}{r.tip && <InfoTip label={r.label}>{r.tip}</InfoTip>}</span>
              {r.sub && <span style={s.sub}>{r.sub}</span>}
            </td>
            {r.cells.map((c, i) => <td key={i} style={{ ...s.td, ...s.num, color: r.colours?.[i] || C.text }}>{c}</td>)}
            {delta && <td style={{ ...s.td, ...s.num, ...s.delta }}>{r.delta || ""}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// "WELL 12 · Pctl 78 among 14 BOREAL wells by 12-mo": a single well's place in the other side
export function PlaceLine({ place, operators, groups }) {
  if (!place) return null;
  const name = groups[place.side].picks?.[0]?.[1] || "The well";
  const other = operators[1 - place.side].name;
  let metric = "12-mo";
  if (place.metric === "ip3") metric = "3-mo";
  return (
    <div style={s.place}>
      <span style={markStyle(operators[place.side].shape, operators[place.side].colour, 10)} />
      <span style={s.placeText}><b>{name}</b> · Pctl {place.pctl} among {place.of} {other} wells by {metric}</span>
    </div>
  );
}

// Each side's mark and name, one per line
export function Legend({ sides }) {
  return (
    <div style={s.legend}>
      {sides.map(o => (
        <span key={o.name} style={s.legendItem}><span style={markStyle(o.shape, o.colour, 12)} />
          <span style={s.legendText} title={o.title}>{o.title}</span></span>
      ))}
    </div>
  );
}

// The measures either side has any of by producing month (Total always)
export function alignedMeasures(groups) {
  return MEASURES.map(([k]) => k).filter(k => k === "boe" || groups.some(g => {
    if (!g.aligned) return false;
    return g.aligned[k].p90.some(v => v > 0) || (g.aligned.lines || []).some(l => l[k].some(v => v > 0));
  }));
}

// AlignedChart's sides for one measure: each side's band (or its wells' lines); a side without aligned wells is left out
export function alignedSides(groups, operators, measure) {
  return operators.map((op, i) => {
    const a = groups[i].aligned;
    let band = null, lines = null;
    if (a && a.lines) lines = a.lines.map(l => ({ id: l.id, label: l.label, values: l[measure] }));
    else if (a) band = { ...a[measure], count: a.count };
    return { key: op.name, name: sideTitle(op, groups[i]), colour: op.colour, band, lines };
  }).filter(sd => sd.band || sd.lines);
}

// a measure's per-day unit ("avg boe/d" for boe)
export function alignedUnit(measure) {
  if (measure === "boe") return BOE_D;
  const [, , base] = MEASURES.find(([k]) => k === measure);
  return `${base}/d`;
}

const s = {
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { padding: "4px 6px", borderBottom: `1px solid ${C.line}`, fontWeight: 600 },
  td: { padding: "6px", borderBottom: `1px solid ${C.line}`, verticalAlign: "top" },
  num: { textAlign: "right", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", fontWeight: 600 },
  deltaHead: { color: C.muted, fontWeight: 500 },
  delta: { color: C.textSoft, fontWeight: 500 },
  rowLabel: { display: "inline-flex", alignItems: "center", gap: 4, color: C.text },
  sub: { display: "block", fontSize: 11, color: C.muted },
  place: { display: "flex", alignItems: "flex-start", gap: 8, fontSize: 13, color: C.textSoft, padding: "8px 10px",
           background: C.raised, borderRadius: R.control },
  placeText: { minWidth: 0, overflowWrap: "anywhere" },
  legend: { display: "flex", flexDirection: "column", gap: 4 },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, minWidth: 0 },
  legendText: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }
};
