import React from "react";
import { C, FONT_DISPLAY, ui } from "../../styles/theme";

// A row of headline figures (label, value, optional note), divided by hairlines (no tiles), wrapping on narrow screens.
//   items: [{ label, value, note }] (an item with no value is left out)
export default function Figures({ items, dim = false, size = 26 }) {
  let opacity = 1;
  if (dim) opacity = 0.5;
  return (
    <div style={{ ...s.row, opacity }}>
      {items.filter(i => i.value != null).map(i => (
        <div key={i.label} style={s.cell} className="figure-cell">
          <span style={ui.label}>{i.label}</span>
          <span style={{ ...s.value, fontSize: size }}>{i.value}</span>
          {i.note && <span style={s.note}>{i.note}</span>}
        </div>
      ))}
    </div>
  );
}

const s = {
  row: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 12, marginBottom: 20 },
  cell: { display: "flex", flexDirection: "column", gap: 6, padding: "4px 18px", borderLeft: `1px solid ${C.line}` },
  value: { fontFamily: FONT_DISPLAY, fontWeight: 700, color: C.text, fontVariantNumeric: "tabular-nums", lineHeight: 1.1 },
  note: { fontSize: 12, color: C.muted }
};
