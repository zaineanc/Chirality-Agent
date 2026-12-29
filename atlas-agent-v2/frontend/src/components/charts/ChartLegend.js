import React from "react";
import { C } from "../../styles/theme";

// The one legend row above a chart: a dot per series in its colour, labels in the text colour.
// items: [{ key, label, color }]
export default function ChartLegend({ items }) {
  return (
    <div style={s.row}>
      {items.map(i => (
        <span key={i.key} style={s.key} title={i.label}>
          <span style={{ ...s.dot, background: i.color }} />
          <span style={s.label}>{i.label}</span>
        </span>
      ))}
    </div>
  );
}

const s = {
  row: { display: "flex", gap: 14, fontSize: 12, color: C.textSoft, minHeight: 18, flex: "none", minWidth: 0 },
  key: { display: "inline-flex", alignItems: "center", gap: 6, minWidth: 0 },
  dot: { width: 8, height: 8, borderRadius: 4, flex: "none" },
  label: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }
};
