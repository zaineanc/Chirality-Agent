import React, { useState } from "react";
import { C } from "../../styles/theme";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const short = m => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`;

// A small trend line that can be read honestly next to others:
//  - the scale starts at zero (zero = true), so a 10% wiggle looks like 10% whatever the product's size; rows of
//    different sizes aren't blown up to the same height
//  - a faint line at the average (`average`), so a step up or down shows against it
//  - the first and last months under it, and hovering shows each month's value (`format`)
// The last point is the accent dot (the current month). values and months line up; format(v) labels a value.
export default function Sparkline({ values, months = [], width = 170, height = 34, average = null, zero = true,
                                    format = v => Math.round(v).toLocaleString(), accent = C.subject }) {
  const [hover, setHover] = useState(null);
  const points = values.map((v, i) => [i, v]).filter(([, v]) => v != null && Number.isFinite(v));
  const labelled = months.length === values.length && months.length > 1;
  const box = height + (labelled ? 13 : 0);
  if (points.length < 2) return <span style={{ display: "inline-block", width, height: box }} />;
  const ys = points.map(([, v]) => v);
  const hi = Math.max(...ys, average ?? -Infinity), lo = zero ? 0 : Math.min(...ys, average ?? Infinity);
  const pad = 3;
  const x = i => pad + (i / (values.length - 1)) * (width - pad * 2);
  const y = v => (hi === lo ? height / 2 : pad + (1 - (v - lo) / (hi - lo)) * (height - pad * 2));
  const d = points.map(([i, v], n) => `${n ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const [li, lv] = points[points.length - 1];
  const onMove = e => {
    const rect = e.currentTarget.getBoundingClientRect();
    const i = Math.round(((e.clientX - rect.left - pad) / (width - pad * 2)) * (values.length - 1));
    setHover(Math.max(0, Math.min(values.length - 1, i)));
  };
  const hv = hover != null ? values[hover] : null;
  return (
    <span style={{ position: "relative", display: "inline-block", width, height: box }}>
      <svg width={width} height={height} style={{ display: "block", overflow: "visible" }} onPointerMove={onMove}
        onPointerLeave={() => setHover(null)} role="img"
        aria-label={labelled ? `Trend ${months[0]} to ${months[months.length - 1]}, from ${format(ys[0])} to ${format(lv)}` : "Trend"}>
        {zero && <line x1={pad} x2={width - pad} y1={y(0)} y2={y(0)} stroke={C.zero} strokeWidth={1} />}
        {average != null && <line x1={pad} x2={width - pad} y1={y(average)} y2={y(average)} stroke={C.muted} strokeWidth={1} opacity={0.5} />}
        <path d={d} fill="none" stroke={C.subject} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
        {hover != null && hv != null && <circle cx={x(hover)} cy={y(hv)} r={3} fill={C.text} />}
        <circle cx={x(li)} cy={y(lv)} r={3} fill={accent} stroke={C.surface} strokeWidth={1.5} />
      </svg>
      {/* Under the line: the first and last months, or while hovering, the month and value under the pointer (kept
          inside the trend's own box, so a scrolling table can't clip it) */}
      {labelled && (hover != null && hv != null
        ? <span style={{ ...s.ends, ...s.readout }}>{short(months[hover])}: {format(hv)}</span>
        : <span style={s.ends} aria-hidden="true"><span>{short(months[0])}</span><span>{short(months[months.length - 1])}</span></span>)}
    </span>
  );
}

const s = {
  ends: { position: "absolute", left: 0, right: 0, bottom: 0, display: "flex", justifyContent: "space-between", fontSize: 10,
          color: C.muted, lineHeight: 1 },
  readout: { justifyContent: "center", color: C.text, fontWeight: 700, whiteSpace: "nowrap" }
};
