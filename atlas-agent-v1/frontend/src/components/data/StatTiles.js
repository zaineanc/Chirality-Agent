import React from "react";
import { C, FONT_DISPLAY, R } from "../../styles/theme";
import { signedPct, changeColor, changeGlyph } from "./units";

// A view's KPIs as a row of tiles: a label, one figure and a line under it (sub, else the unit). A change tile shows its
// percentage with ▲/▼, green when it favours the operator and red when not (upIsGood); its absolute change goes in the
// line under it.
//   tiles: [{ key, label, value (text), unit, sub, badge, change: { pct, upIsGood }, text (a name, not a figure: smaller,
//   wrapping) }]
export default function StatTiles({ tiles }) {
  if (!tiles?.length) return null;
  return (
    <div style={s.row}>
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
          <div key={t.key} style={s.tile}>
            <span style={s.label}>{t.label}{t.badge && <span style={s.badge}>{t.badge}</span>}</span>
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
  tile: { background: C.raised, borderRadius: R.control + 2, padding: "11px 14px", display: "flex", flexDirection: "column",
          gap: 3, minWidth: 0 },
  label: { fontSize: 12, color: C.muted, display: "flex", flexWrap: "wrap", alignItems: "center", gap: "2px 6px" },
  badge: { fontSize: 10, color: C.onInk, background: C.text, borderRadius: R.chip, padding: "0 6px", fontWeight: 600 },
  value: { fontFamily: FONT_DISPLAY, fontSize: 26, fontWeight: 700, color: C.text, lineHeight: 1.1,
           fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  text: { fontSize: 16, lineHeight: 1.3, whiteSpace: "normal", overflowWrap: "anywhere" },
  arrow: { fontSize: 14, marginRight: 4, verticalAlign: "2px" },
  sub: { fontSize: 12, color: C.textSoft, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }
};
