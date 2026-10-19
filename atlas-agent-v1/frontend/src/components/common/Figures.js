import React from "react";
import { C, ui } from "../../styles/theme";

// A row of headline figures (label, value, optional note), in hairline-divided cells that wrap on narrow screens.
//   items: [{ label, value, note }] (an item with no value is left out)
export default function Figures({ items, dim = false, size = 26 }) {
  return (
    <div style={{ ...s.row, opacity: dim ? 0.5 : 1 }}>
      {items.filter(i => i.value != null).map(i => (
        <div key={i.label} style={s.cell}>
          <span style={ui.label}>{i.label}</span>
          <span style={{ ...s.value, fontSize: size }}>{i.value}</span>
          {i.note && <span style={s.note}>{i.note}</span>}
        </div>
      ))}
    </div>
  );
}

const s = {
  row: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 1, background: C.border,
         border: `1px solid ${C.border}`, marginBottom: 16 },
  cell: { display: "flex", flexDirection: "column", gap: 4, padding: "12px 16px", background: C.panel },
  value: { fontWeight: 700, color: C.text, fontVariantNumeric: "tabular-nums" },
  note: { fontSize: 12, color: C.muted }
};
