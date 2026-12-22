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
  let box = height;
  if (labelled) box += 13;  // room for the months under the line
  if (points.length < 2) return <span style={{ display: "inline-block", width, height: box }} />;
  const ys = points.map(([, v]) => v);
  const hi = Math.max(...ys, average ?? -Infinity);
  let lo = 0;
  if (!zero) lo = Math.min(...ys, average ?? Infinity);
  const pad = 3;
  const x = i => pad + (i / (values.length - 1)) * (width - pad * 2);
  // A flat series is drawn across the middle
  const y = v => {
    if (hi === lo) return height / 2;
    return pad + (1 - (v - lo) / (hi - lo)) * (height - pad * 2);
  };
  const d = points.map(([i, v], n) => {
    let command = "L";
    if (n === 0) command = "M";
    return `${command}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
  }).join("");
  const [li, lv] = points[points.length - 1];
  const onMove = e => {
    const rect = e.currentTarget.getBoundingClientRect();
    const i = Math.round(((e.clientX - rect.left - pad) / (width - pad * 2)) * (values.length - 1));
    setHover(Math.max(0, Math.min(values.length - 1, i)));
  };
  let hv = null;  // the hovered month's value
  if (hover != null) hv = values[hover];
  let ariaLabel = "Trend";
  if (labelled) {
    ariaLabel = `Trend ${months[0]} to ${months[months.length - 1]}, from ${format(ys[0])} to ${format(lv)}`;
  }
  // Under the line: the first and last months, or while hovering, the month and value under the pointer (kept inside
  // the trend's own box, so a scrolling table can't clip it)
  let under = null;
  if (labelled && hover != null && hv != null) {
    under = <span style={{ ...s.ends, ...s.readout }}>{short(months[hover])}: {format(hv)}</span>;
  } else if (labelled) {
    under = (
      <span style={s.ends} aria-hidden="true">
        <span>{short(months[0])}</span><span>{short(months[months.length - 1])}</span>
      </span>
    );
  }
  return (
    <span style={{ position: "relative", display: "inline-block", width, height: box }}>
      <svg width={width} height={height} style={{ display: "block", overflow: "visible" }} onPointerMove={onMove}
        onPointerLeave={() => setHover(null)} role="img"
        aria-label={ariaLabel}>
        {zero && <line x1={pad} x2={width - pad} y1={y(0)} y2={y(0)} stroke={C.zero} strokeWidth={1} />}
        {average != null && <line x1={pad} x2={width - pad} y1={y(average)} y2={y(average)} stroke={C.muted} strokeWidth={1} opacity={0.5} />}
        <path d={d} fill="none" stroke={C.subject} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
        {hover != null && hv != null && <circle cx={x(hover)} cy={y(hv)} r={3} fill={C.text} />}
        <circle cx={x(li)} cy={y(lv)} r={3} fill={accent} stroke={C.surface} strokeWidth={1.5} />
      </svg>
      {under}
    </span>
  );
}

const s = {
  ends: { position: "absolute", left: 0, right: 0, bottom: 0, display: "flex", justifyContent: "space-between", fontSize: 10,
          color: C.muted, lineHeight: 1 },
  readout: { justifyContent: "center", color: C.text, fontWeight: 700, whiteSpace: "nowrap" }
};
