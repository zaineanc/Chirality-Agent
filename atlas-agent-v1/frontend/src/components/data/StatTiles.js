import React from "react";
import { C, FONT_DISPLAY, R } from "../../styles/theme";
import { signedPct, changeColor, changeGlyph } from "./units";

// A view's KPIs as a row of tiles: a label, one figure and a line under it (sub, else the unit). A change tile shows its
// percentage with ▲/▼, green when it favours the operator and red when not (upIsGood); its absolute change goes in the
// line under it.
//   tiles: [{ key, label, value (text), unit, sub, badge, change: { pct, upIsGood }, text (a name, not a figure: smaller,
//   wrapping) }]
//   segmented: the Operators page's look (user: KPIs with contrast and lines to segment them): one strip on the panel
//   colour with a hairline round it and between every figure. The lines are the strip's own colour showing through a
//   1 px gap, so a figure that wraps to a new row is ruled off too, and the last row stretches (no empty cells).
export default function StatTiles({ tiles, segmented = false }) {
  if (!tiles?.length) return null;
  let rowStyle = s.row;
  let tileStyle = s.tile;
  let labelStyle = s.label;
  if (segmented) {
    rowStyle = s.strip;
    tileStyle = s.cell;
    labelStyle = { ...s.label, ...s.cellLabel };
  }
  return (
    <div style={rowStyle}>
      {tiles.map(t => {
        let figure;
        if (t.change) {
          const color = changeColor(t.change.pct, t.change.upIsGood !== false);
          let changeText = "—";
          if (t.change.pct != null) {
            changeText = (
              <><span aria-hidden="true" style={s.arrow}>{changeGlyph(t.change.pct)}</span>{signedPct(t.change.pct)}</>
            );
          }
          figure = <span style={{ ...s.value, ...(color && { color }) }}>{changeText}</span>;
        } else {
          let valueStyle = s.value;
          if (t.text) valueStyle = { ...s.value, ...s.text };  // a name: smaller and wrapping
          figure = <span style={valueStyle} title={t.value ?? undefined}>{t.value ?? "—"}</span>;
        }
        return (
          <div key={t.key} style={tileStyle}>
            <span style={labelStyle}>{t.label}{t.badge && <span style={s.badge}>{t.badge}</span>}</span>
            {figure}
            {(t.sub || t.unit) && <span style={s.sub}>{t.sub || t.unit}</span>}
          </div>
        );
      })}
    </div>
  );
}

const s = {
  row: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10 },
  tile: { padding: "4px 0", display: "flex", flexDirection: "column",
          gap: 3, minWidth: 0 },
  label: { fontSize: 12, color: C.muted, display: "flex", flexWrap: "wrap", alignItems: "center", gap: "2px 6px" },
  badge: { fontSize: 10, color: C.onInk, background: C.text, borderRadius: R.chip, padding: "0 6px", fontWeight: 600 },
  value: { fontFamily: FONT_DISPLAY, fontSize: 26, fontWeight: 700, color: C.text, lineHeight: 1.1,
           fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  text: { fontSize: 16, lineHeight: 1.3, whiteSpace: "normal", overflowWrap: "anywhere" },
  arrow: { fontSize: 14, marginRight: 4, verticalAlign: "2px" },
  // segmented
  strip: { display: "flex", flexWrap: "wrap", gap: 1, background: C.line, border: `1px solid ${C.line}`,
           borderRadius: R.panel, overflow: "hidden" },
  cell: { flex: "1 1 150px", minWidth: 0, display: "flex", flexDirection: "column", gap: 3, padding: "10px 14px",
          background: C.surface },
  cellLabel: { color: C.textSoft, fontWeight: 600 },
  sub: { fontSize: 12, color: C.textSoft, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }
};
