import React from "react";
import { C, FONT_DISPLAY, R } from "../../styles/theme";
import { signedPct, changeColor, changeGlyph } from "../../utils/units";
import Sparkline from "./Sparkline";

// A view's KPIs as a row of tiles: a label, one figure and a line under it (sub, else the unit). A change tile shows its
// percentage with ▲/▼, green when it favours the operator and red when not (upIsGood); its absolute change goes in the
// line under it.
//   tiles: [{ key, label, value (text), unit, sub, badge, change: { pct, upIsGood }, text (a name, not a figure: smaller,
//   wrapping) }]
//   wide (a tile): a segmented cell at least 200 px wide (a date that must not be cut)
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
        let cellStyle = tileStyle;
        if (segmented && t.wide) cellStyle = { ...tileStyle, flexBasis: 200 };
        return (
          <div key={t.key} style={cellStyle}>
            <span style={labelStyle}>{t.label}{t.badge && <span style={s.badge}>{t.badge}</span>}</span>
            {figure}
            {(t.sub || t.unit) && <span style={s.sub}>{t.sub || t.unit}</span>}
          </div>
        );
      })}
    </div>
  );
}

// A figures panel's contents (the Operators page's chart views on a wide screen, beside the chart), BarrelTrace-like:
// `rows` (a view's products: label and unit, a sparkline over the range shown, the latest figure, its MoM and YoY) over
// the view's tiles as rows (label and its line on the left, the figure on the right, a sparkline between when the tile
// has a `trend`)
export function FigureList({ rows, tiles }) {
  return (
    <div style={s.list}>
      {(rows || []).map(r => <ProductRow key={r.key} row={r} />)}
      {(tiles || []).map(t => <TileRow key={t.key} t={t} />)}
    </div>
  );
}

function ProductRow({ row }) {
  return (
    <div style={s.productRow}>
      <span style={s.productLine}>
        <span style={s.productName}>{row.label} <span style={s.listSub}>{row.unit}</span></span>
        <span style={s.listValue}>{row.value ?? "—"}</span>
      </span>
      <span style={s.productLine}>
        <Sparkline values={row.trend} width={64} height={22} zero={false} />
        <span style={s.changes}>
          <Change pct={row.mom} upIsGood={row.upIsGood} label="MoM" />
          <Change pct={row.yoy} upIsGood={row.upIsGood} label="YoY" />
        </span>
      </span>
    </div>
  );
}

// A change in %, coloured by whether up is good, with its label after it (a dash when there is none)
function Change({ pct, upIsGood, label }) {
  if (pct == null) return <span style={s.change}>— {label}</span>;
  const color = changeColor(pct, upIsGood);
  return (
    <span style={{ ...s.change, ...(color && { color }) }}>
      <span aria-hidden="true" style={s.listArrow}>{changeGlyph(pct)}</span>{signedPct(pct)}
      <span style={s.changeLabel}> {label}</span>
    </span>
  );
}

function TileRow({ t }) {
  let figure;
  if (t.change) {
    const color = changeColor(t.change.pct, t.change.upIsGood !== false);
    let changeText = "—";
    if (t.change.pct != null) {
      changeText = <><span aria-hidden="true" style={s.listArrow}>{changeGlyph(t.change.pct)}</span>{signedPct(t.change.pct)}</>;
    }
    figure = <span style={{ ...s.listValue, ...(color && { color }) }}>{changeText}</span>;
  } else {
    figure = <span style={s.listValue} title={t.value ?? undefined}>{t.value ?? "—"}</span>;
  }
  // the line under the label: the tile's sub-line, else its unit; with both, the unit goes beside the figure
  const under = t.sub || t.unit;
  let unit = null;
  if (t.unit && t.sub) unit = t.unit;
  return (
    <div style={s.listRow}>
      <span style={s.listLeft}>
        <span style={s.listLabel}>{t.label}{t.badge && <span style={s.badge}>{t.badge}</span>}</span>
        {under && <span style={s.listSub}>{under}</span>}
      </span>
      {t.trend && <Sparkline values={t.trend} width={64} height={24} zero={false} />}
      <span style={s.listRight}>{figure}{unit && <span style={s.listUnit}>{unit}</span>}</span>
    </div>
  );
}

const s = {
  list: { display: "flex", flexDirection: "column" },
  listRow: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, padding: "9px 0",
             borderBottom: `1px solid ${C.line}` },
  productRow: { display: "flex", flexDirection: "column", gap: 4, padding: "9px 0", borderBottom: `1px solid ${C.line}` },
  productLine: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, minWidth: 0 },
  productName: { fontSize: 13, fontWeight: 600, color: C.text, whiteSpace: "nowrap", overflow: "hidden",
                 textOverflow: "ellipsis", minWidth: 0 },
  changes: { display: "flex", gap: 8 },
  change: { fontSize: 11.5, fontWeight: 600, color: C.muted, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  changeLabel: { fontWeight: 400, color: C.muted },
  listLeft: { display: "flex", flexDirection: "column", gap: 2, minWidth: 0, flex: 1 },
  listLabel: { fontSize: 13, color: C.textSoft, display: "flex", flexWrap: "wrap", alignItems: "center", gap: "2px 6px" },
  listSub: { fontSize: 11.5, color: C.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  listRight: { display: "flex", flexDirection: "column", alignItems: "flex-end", flex: "none" },
  listValue: { fontSize: 16, fontWeight: 650, color: C.text, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  listUnit: { fontSize: 11.5, color: C.muted },
  listArrow: { fontSize: 11, marginRight: 4 },
  row: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10 },
  tile: { padding: "4px 0", display: "flex", flexDirection: "column",
          gap: 3, minWidth: 0 },
  label: { fontSize: 12, color: C.muted, display: "flex", flexWrap: "wrap", alignItems: "center", gap: "2px 6px" },
  badge: { fontSize: 10, color: C.onInk, background: C.text, borderRadius: R.chip, padding: "0 6px", fontWeight: 600 },
  value: { fontFamily: FONT_DISPLAY, fontSize: "var(--figure-size)", fontWeight: 700, color: C.text, lineHeight: 1.1,
           fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  text: { fontSize: 16, lineHeight: 1.3, whiteSpace: "normal", overflowWrap: "anywhere" },
  arrow: { fontSize: 14, marginRight: 4, verticalAlign: "2px" },
  // segmented
  strip: { display: "flex", flexWrap: "wrap", gap: 1, background: C.line, border: `1px solid ${C.line}`,
           borderRadius: R.panel, overflow: "hidden" },
  cell: { flex: "1 1 150px", minWidth: 0, display: "flex", flexDirection: "column", gap: 3, padding: "var(--tile-pad)",
          background: C.surface },
  cellLabel: { color: C.textSoft, fontWeight: 600 },
  sub: { fontSize: 12, color: C.textSoft, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }
};
