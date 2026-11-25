import React, { useRef } from "react";
import { C, R, tint } from "../../styles/theme";
import { QUARTILES } from "./quartiles";

// The Benchmarks rail (pages/BenchmarkPage.js): Overview and Ranking, then each metric group under its name. A metric's
// row is its name, value and a percentile track: the four quartile zones (bottom → top, left to right) with a dot where
// the operator's P50 (or the picked well) sits among the peer wells. A design choice isn't scored: its track is plain and
// the dot shows only where it sits (left = smaller). ↑ ↓ move between rows; only the open one is in the Tab order.
//   rows: [{ key, label, group, value, unit, percentile, quartile, scored }]
export default function BenchmarkRail({ rows, value, onChange }) {
  const refs = useRef({});
  const onKey = e => {
    let step = 0;
    if (e.key === "ArrowDown") step = 1;
    else if (e.key === "ArrowUp") step = -1;
    if (!step) return;
    e.preventDefault();
    const i = rows.findIndex(r => r.key === value);
    const next = rows[(i + step + rows.length) % rows.length];
    onChange(next.key);
    refs.current[next.key]?.focus();
  };
  let group = null;
  return (
    <nav role="tablist" aria-label="Views" aria-orientation="vertical" onKeyDown={onKey} style={s.rail}>
      {rows.map(r => {
        // a group's name (with a rule above) before its first metric
        let head = null;
        if (r.group && r.group !== group) head = r.group;
        group = r.group || group;
        const on = r.key === value;
        let tabIndex = -1, rowStyle = s.row, labelStyle = s.label;
        if (on) {
          tabIndex = 0;
          rowStyle = { ...s.row, ...s.rowOn };
          labelStyle = { ...s.label, color: C.text };
        }
        let valueStyle = s.value;
        if (r.value != null && !r.scored && r.percentile != null) valueStyle = { ...s.value, color: C.textSoft };
        return (
          <React.Fragment key={r.key}>
            {head && <span style={s.head}>{head}</span>}
            <button ref={el => { refs.current[r.key] = el; }} type="button" role="tab" aria-selected={on}
              tabIndex={tabIndex} aria-controls="bench-stage" onClick={() => onChange(r.key)} className="bench-row"
              style={rowStyle} title={describe(r)}>
              <span style={labelStyle}>{r.label}</span>
              {r.value != null && <span style={valueStyle}>{r.value}</span>}
              <Track row={r} />
            </button>
          </React.Fragment>
        );
      })}
    </nav>
  );
}

// The row's hover text: the value with its unit, the percentile and the quartile (or "Design" when not scored)
function describe(r) {
  const parts = [r.label];
  if (r.value != null) parts.push([r.value, r.unit].filter(Boolean).join(" "));
  if (r.percentile != null) parts.push(`P${Math.round(r.percentile)}`);
  if (r.quartile) parts.push(QUARTILES[r.quartile].name);
  else if (r.percentile != null && !r.scored) parts.push("Design");
  return parts.join(" · ");
}

// The percentile track: 44 px, the quartile zones tinted for a scored metric, the dot at the percentile. Nothing for a
// view without one (the Overview)
function Track({ row }) {
  if (row.percentile == null) return <span style={s.trackSpace} aria-hidden="true" />;
  const at = Math.max(0, Math.min(100, row.percentile));
  let dotColour = C.textSoft;
  if (row.quartile) dotColour = QUARTILES[row.quartile].colour;
  let zones = <span style={s.plain} />;
  if (row.scored) {
    // left to right: bottom, 3rd, 2nd, top quartile (a higher percentile is better)
    zones = [4, 3, 2, 1].map(q => <span key={q} style={{ ...s.zone, background: tint(QUARTILES[q].colour, 30) }} />);
  }
  return (
    <span style={s.track} aria-hidden="true">
      {zones}
      <span style={{ ...s.dot, left: `calc(${at}% - 4px)`, background: dotColour }} />
    </span>
  );
}

const TRACK = 44;
const s = {
  // level with the stage's first line (both start 12 px down)
  rail: { display: "flex", flexDirection: "column", gap: 1, minHeight: 0, overflowY: "auto", paddingTop: 12 },
  head: { fontSize: 11.5, fontWeight: 600, color: C.muted, padding: "10px 10px 3px", marginTop: 4,
          borderTop: `1px solid ${C.line}` },
  row: { display: "grid", gridTemplateColumns: `minmax(0, 1fr) auto ${TRACK}px`, alignItems: "center", gap: 10, minHeight: 30,
         padding: "0 10px", background: "transparent", border: "1px solid transparent", borderRadius: R.control,
         fontFamily: "inherit", textAlign: "left", cursor: "pointer", color: C.textSoft },
  rowOn: { background: C.raised },
  label: { fontSize: 13, fontWeight: 600, color: C.textSoft, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  value: { fontSize: 13, color: C.text, fontVariantNumeric: "tabular-nums", textAlign: "right" },
  track: { position: "relative", display: "flex", width: TRACK, height: 8, borderRadius: 2, overflow: "visible" },
  trackSpace: { width: TRACK },
  zone: { flex: 1, height: "100%" },
  plain: { flex: 1, height: "100%", background: tint(C.text, 14), borderRadius: 2 },
  dot: { position: "absolute", top: -1, width: 8, height: 10, borderRadius: 2, boxShadow: `0 0 0 1.5px ${C.bg}` }
};
