import React from "react";
import InfoTip from "../common/InfoTip";
import { C, ui } from "../../styles/theme";

// One status tile: a label (with an info tip), a headline value and one muted line under it
export default function Tile({ label, info, value, sub, tone }) {
  return (
    <section style={s.tile}>
      <div style={s.label}>
        {label}
        {info && <InfoTip label={`About ${label}`}>{info}</InfoTip>}
      </div>
      <div style={{ ...s.value, ...(tone ? { color: tone } : {}) }}>{value}</div>
      {sub && <div style={s.sub}>{sub}</div>}
    </section>
  );
}

const s = {
  tile: { ...ui.card, padding: "12px 16px", display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  label: { ...ui.label, display: "flex", alignItems: "center", gap: 4 },
  value: { fontSize: 22, fontWeight: 700, color: C.text, lineHeight: 1.2, overflowWrap: "anywhere" },
  sub: { ...ui.muted, overflowWrap: "anywhere" }
};
