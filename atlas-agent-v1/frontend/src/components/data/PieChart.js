import React, { useState } from "react";
import { C } from "../../styles/theme";

// A pie of shares with its legend: slices in the order given (each its own colour, a 2 px gap in the panel's colour
// between them), the hovered or focused slice brought forward with its name, value and share in the middle row under the
// pie; the legend names every slice with its share, so identity never rests on colour alone. Every slice with a share
// is drawn: a small one gets at least MIN_PART of the circle (taken from the others in proportion), so it can be seen
// and hovered; its label, legend row and readout keep its true share.
//   slices: [{ key, label, value, share (0–100), color, muted, onClick }], format(value), unit, size (px); a slice or
//   legend row with onClick opens it (click or Enter); beside: the legend to the right of the pie, centred on it
const polar = (r, a) => [r * Math.sin(a), -r * Math.cos(a)];
function arc(r, from, to) {
  if (to - from >= 0.9999) return `M0,${-r}A${r},${r} 0 1 1 0,${r}A${r},${r} 0 1 1 0,${-r}Z`;  // one slice: the whole disc
  const [x0, y0] = polar(r, from * 2 * Math.PI), [x1, y1] = polar(r, to * 2 * Math.PI);
  let largeArc = 0;  // SVG's large-arc flag: a slice over half the pie takes the long way round
  if (to - from > 0.5) largeArc = 1;
  return `M0,0L${x0},${y0}A${r},${r} 0 ${largeArc} 1 ${x1},${y1}Z`;
}

// A legend share: whole percent, "<1" for a sliver
function shareText(share) {
  if (share < 1) return "<1";
  return share.toFixed(0);
}

// The label inside a slice: its share from LABEL_MIN of the pie, its name too from NAME_MIN when the slice is wide
// enough at the label's radius (cut with "…"; the legend always has it whole); none on a sliver
const LABEL_MIN = 0.05;
const NAME_MIN = 0.12;
const CHAR_PX = 6.6;  // ~ one character of the 11 px label
function sliceLabel(x, r) {
  const part = x.to - x.from;
  if (part < LABEL_MIN) return null;
  const whole = part >= 0.9999;
  // the middle of the slice, ~60 % out (the centre for a whole disc)
  let at = [0, 0];
  if (!whole) at = polar(r * 0.6, (x.from + part / 2) * 2 * Math.PI);
  // the room across the slice there: its chord at that radius, never more than the pie is wide
  let room = r * 1.4;
  if (!whole) room = Math.min(2 * r * 0.6 * Math.sin(Math.min(part * Math.PI, Math.PI / 2)), r * 1.4);
  // and never past the circle's edge: the line centred on the point stays inside the disc at its height (a little
  // margin), so a large slice's name can't run out of the pie
  const [lx, ly] = at;
  const inside = 2 * (Math.sqrt(Math.max(0, r * r - ly * ly)) - Math.abs(lx)) - 8;
  room = Math.min(room, inside);
  const fits = Math.floor(room / CHAR_PX);
  let name = null;
  if (part >= NAME_MIN && fits >= 5) {
    name = x.label;
    if (name.length > fits) name = `${name.slice(0, fits - 1)}…`;
  }
  return { at, name, share: `${shareText(x.share)}%` };
}

// What each slice is drawn as (a part of the circle, 0-1): its share, but at least MIN_PART for any slice with one; the
// rest of the circle is shared out among the larger slices in proportion. Too many small slices for that: true parts.
const MIN_PART = 0.015;
function drawnParts(shares) {
  const total = shares.reduce((t, v) => t + v, 0) || 1;
  const parts = shares.map(v => v / total);
  const small = parts.filter(v => v > 0 && v < MIN_PART);
  const room = 1 - small.length * MIN_PART;
  const large = parts.filter(v => v >= MIN_PART).reduce((t, v) => t + v, 0);
  if (!small.length || room <= 0 || large <= 0) return parts;
  return parts.map(v => {
    if (v <= 0) return 0;
    if (v < MIN_PART) return MIN_PART;
    return v / large * room;
  });
}

export default function PieChart({ slices, format, unit, size = 240, label = "Share of production", beside = false }) {
  const [at, setAt] = useState(null);
  const r = size / 2 - 4;
  const parts = drawnParts(slices.map(x => x.share));
  let from = 0;
  const drawn = slices.map((x, k) => {
    const piece = { ...x, from, to: from + parts[k] };
    from += parts[k];
    return piece;
  });
  const focus = drawn.find(s => s.key === at);
  let readout = " ";  // a no-break space keeps the row's height while nothing is hovered
  if (focus) {
    readout = <><b style={s.readName}>{focus.label}</b> {format(focus.value)} {unit} · {focus.share.toFixed(1)}%</>;
  }
  // The readout line under the pie, or (beside) under the pie and its legend, at a fixed width either way: a long
  // name is cut with "…" and never widens anything, so hovering never moves the pie or the legend
  const readoutLine = (
    <div style={s.readout} aria-live="polite">
      {readout}
    </div>
  );
  let wrapStyle = s.wrap, rowStyle = s.column, legendStyle = s.legend;
  if (beside) {
    wrapStyle = s.wrapBeside;
    rowStyle = s.row;
    legendStyle = { ...s.legend, ...s.legendBeside };
  }
  return (
    <div style={wrapStyle}>
      <div style={rowStyle}>
        <div style={{ ...s.disc, width: size }}>
          <svg width={size} height={size} viewBox={`${-size / 2} ${-size / 2} ${size} ${size}`} role="img"
            aria-label={`${label}: ${slices.map(x => `${x.label} ${x.share.toFixed(0)}%`).join(", ")}`} style={s.svg}>
            {drawn.filter(x => x.to > x.from).map(x => {
              // The hovered slice stands out a little and the others fade
              let radius = r, opacity = 1, cursor = "default";
              if (x.key === at) radius = r + 3;
              if (at && x.key !== at) opacity = 0.55;
              if (x.onClick) cursor = "pointer";
              return (
                <path key={x.key} d={arc(radius, x.from, x.to)} fill={x.color}
                  stroke={C.surface} strokeWidth={2} strokeLinejoin="round"
                  opacity={opacity}
                  onMouseEnter={() => setAt(x.key)} onMouseLeave={() => setAt(null)} onClick={x.onClick || undefined}
                  style={{ cursor }} />
              );
            })}
            {drawn.map(x => {
              const label = sliceLabel(x, r);
              if (!label) return null;
              const [lx, ly] = label.at;
              // two lines (name, share) centred on the point, or the share alone
              if (label.name) {
                return (
                  <text key={`label-${x.key}`} x={lx} y={ly} style={s.label} aria-hidden="true">
                    <tspan x={lx} dy="-0.25em">{label.name}</tspan>
                    <tspan x={lx} dy="1.2em" style={s.labelShare}>{label.share}</tspan>
                  </text>
                );
              }
              return (
                <text key={`label-${x.key}`} x={lx} y={ly} dy="0.35em" style={{ ...s.label, ...s.labelShare }}
                  aria-hidden="true">{label.share}</text>
              );
            })}
          </svg>
        </div>
        {!beside && readoutLine}
        <ul style={legendStyle}>
          {slices.map(x => {
            // A row that opens its slice does so on Enter too
            let onKeyDown, title;
            if (x.onClick) {
              onKeyDown = e => { if (e.key === "Enter") x.onClick(); };
              title = "Show on the map";
            }
            return (
              <li key={x.key} tabIndex={0}
                style={{ ...s.item, ...(at === x.key && s.itemOn), ...(x.onClick && { cursor: "pointer" }) }}
                onMouseEnter={() => setAt(x.key)} onMouseLeave={() => setAt(null)}
                onFocus={() => setAt(x.key)} onBlur={() => setAt(null)}
                onClick={x.onClick || undefined} onKeyDown={onKeyDown} title={title}>
                <span style={{ ...s.swatch, background: x.color }} aria-hidden="true" />
                <span style={{ ...s.name, ...(x.muted && s.muted) }} title={x.label}>{x.label}</span>
                <span style={s.share}>{shareText(x.share)}%</span>
              </li>
            );
          })}
        </ul>
      </div>
      {beside && readoutLine}
    </div>
  );
}

const s = {
  wrap: { display: "flex", flexDirection: "column", alignItems: "center", gap: 6, minWidth: 0 },
  wrapBeside: { display: "flex", flexDirection: "column", gap: 6, minWidth: 0 },
  column: { display: "flex", flexDirection: "column", alignItems: "center", gap: 6, minWidth: 0, width: "100%" },
  row: { display: "flex", alignItems: "center", gap: 24, minWidth: 0 },
  disc: { display: "flex", flexDirection: "column", alignItems: "center", gap: 6, flex: "none", maxWidth: "100%" },
  svg: { display: "block", overflow: "visible" },
  // slice labels: plain text in the colour set against the series colours (white on light mode's darker slices, ink on
  // dark mode's lighter ones), no halo; they never take the pointer (the slice under them keeps its hover and click)
  label: { fontSize: 11, fontWeight: 500, fill: C.onSeries, textAnchor: "middle", pointerEvents: "none",
           fontVariantNumeric: "tabular-nums" },
  labelShare: { fontWeight: 700 },
  readout: { fontSize: 12, color: C.textSoft, minHeight: 18, lineHeight: "18px", width: "100%", textAlign: "center", fontVariantNumeric: "tabular-nums",
             maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  readName: { color: C.text, fontWeight: 600 },
  legend: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 2, width: "100%" },
  legendBeside: { flex: "1 1 0", minWidth: 160, width: "auto" },
  item: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, padding: "2px 6px", borderRadius: 2,
          outline: "none" },
  itemOn: { background: C.raised },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  name: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  muted: { color: C.muted },
  share: { color: C.text, fontVariantNumeric: "tabular-nums" }
};
