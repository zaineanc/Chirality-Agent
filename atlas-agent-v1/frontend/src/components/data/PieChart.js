import React, { useState } from "react";
import { C } from "../../styles/theme";

// A pie of shares with its legend: slices in the order given (each its own colour, a 2 px gap in the panel's colour
// between them), the hovered or focused slice brought forward with its name, value and share in the middle row under the
// pie; the legend names every slice with its share, so identity never rests on colour alone. Slices under 0.5% are left
// out of the drawing (they stay in the legend).
//   slices: [{ key, label, value, share (0–100), color, muted, onClick }], format(value), unit, size (px); a slice or
//   legend row with onClick opens it (click or Enter)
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

export default function PieChart({ slices, format, unit, size = 240, label = "Share of production" }) {
  const [at, setAt] = useState(null);
  const total = slices.reduce((t, s) => t + s.share, 0) || 1;
  const r = size / 2 - 4;
  let from = 0;
  const drawn = slices.map(s => {
    const part = s.share / total, piece = { ...s, from, to: from + part };
    from += part;
    return piece;
  });
  const focus = drawn.find(s => s.key === at);
  let readout = " ";  // a no-break space keeps the row's height while nothing is hovered
  if (focus) {
    readout = <><b style={s.readName}>{focus.label}</b> {format(focus.value)} {unit} · {focus.share.toFixed(1)}%</>;
  }
  return (
    <div style={s.wrap}>
      <svg width={size} height={size} viewBox={`${-size / 2} ${-size / 2} ${size} ${size}`} role="img"
        aria-label={`${label}: ${slices.map(x => `${x.label} ${x.share.toFixed(0)}%`).join(", ")}`} style={s.svg}>
        {drawn.filter(x => x.share >= 0.5).map(x => {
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
      </svg>
      <div style={s.readout} aria-live="polite">
        {readout}
      </div>
      <ul style={s.legend}>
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
  );
}

const s = {
  wrap: { display: "flex", flexDirection: "column", alignItems: "center", gap: 6, minWidth: 0 },
  svg: { display: "block", overflow: "visible" },
  readout: { fontSize: 12, color: C.textSoft, minHeight: 18, textAlign: "center", fontVariantNumeric: "tabular-nums",
             maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  readName: { color: C.text, fontWeight: 600 },
  legend: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 2, width: "100%" },
  item: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, padding: "2px 6px", borderRadius: 6,
          outline: "none" },
  itemOn: { background: C.raised },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  name: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  muted: { color: C.muted },
  share: { color: C.text, fontVariantNumeric: "tabular-nums" }
};
