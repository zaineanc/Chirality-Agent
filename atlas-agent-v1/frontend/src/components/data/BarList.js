import React, { useState } from "react";
import { C } from "../../styles/theme";
import { SURFACE } from "./TimeSeriesChart";

// Ranked horizontal bars: one per item, longest first, the value and share at each bar's tip (one magnitude, so one
// hue). Hovering a row shows its details. items: [{ key, label, value, share, detail?, muted? }]; a muted item
// ("Other") shows its value and share without a bar
export default function BarList({ items, color, formatValue, unit }) {
  const [hover, setHover] = useState(null);
  // Scaled to the named items: a catch-all "Other" (muted) can be larger than any of them, so it gets no bar
  const max = Math.max(1, ...items.filter(i => !i.muted).map(i => i.value));
  const pct = item => Math.max(0.5, (item.value / max) * 100);  // of the track, which leaves room for the label
  return (
    <div style={s.wrap} role="list" onPointerLeave={() => setHover(null)}>
      {items.map(item => (
        <div key={item.key} role="listitem" style={{ ...s.row, ...(hover === item.key ? s.rowOn : {}) }}
          onPointerEnter={() => setHover(item.key)} tabIndex={0} onFocus={() => setHover(item.key)} onBlur={() => setHover(null)}
          aria-label={`${item.label}: ${formatValue(item.value)} ${unit}, ${(item.share * 100).toFixed(0)}%`}>
          <span style={{ ...s.label, ...(item.muted ? s.labelMuted : {}) }} title={item.label}>{item.label}</span>
          <span style={s.track}>
            {!item.muted && <span style={{ ...s.bar, width: `${pct(item)}%`, background: color }} />}
            <span style={{ ...s.value, left: item.muted ? 0 : `calc(${pct(item)}% + 8px)` }}>
              {formatValue(item.value)} <span style={s.share}>{(item.share * 100).toFixed(item.share < 0.01 ? 1 : 0)}%</span>
            </span>
          </span>
          {hover === item.key && item.detail && <span style={s.detail}>{item.detail}</span>}
        </div>
      ))}
    </div>
  );
}

const s = {
  wrap: { background: SURFACE, borderRadius: 8, padding: "10px 12px", display: "flex", flexDirection: "column", gap: 2 },
  row: { display: "grid", gridTemplateColumns: "minmax(90px, 32%) 1fr", alignItems: "center", gap: 10, padding: "3px 4px",
         borderRadius: 8, position: "relative", outline: "none" },
  rowOn: { background: "rgba(255,255,255,0.05)" },
  label: { fontSize: 13, color: C.text, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  labelMuted: { color: C.muted, fontStyle: "italic" },
  // The track stops 120px short of the row's end, so the value at the longest bar's tip always fits
  track: { position: "relative", height: 18, marginRight: 120, minWidth: 40 },
  // <= 24px thick (14 here), 4px rounded data end, square at the start (the baseline)
  bar: { position: "absolute", left: 0, top: 2, height: 14, borderRadius: "0 4px 4px 0" },
  value: { position: "absolute", top: 1, fontSize: 12, color: C.text, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" },
  share: { color: C.muted },
  detail: { gridColumn: "1 / -1", fontSize: 12, color: C.textSoft, padding: "2px 0 4px" }
};
