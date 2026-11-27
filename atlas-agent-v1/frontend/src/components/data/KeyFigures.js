import React from "react";
import Sparkline from "./Sparkline";
import { C, ui } from "../../styles/theme";
import { whole, signed, signedPct, changeColor, changeGlyph } from "./units";

// The key figures as one compact table: a row per product with the last month shown (badged preliminary: operators
// amend recent months), its change vs the month before and vs the same month a year earlier, the range's average and
// the range as a trend line. A change shows its percentage; the absolute change is in its tooltip.
//   columns: { latest, preliminary }; rows: [{ key, label, unit, latest, latestSub, vsMonth: { pct, abs },
//   vsYear: { pct, abs }, range, trend, trendMonths, upIsGood }]
// A figure as a whole number, or a dash when there is none
function wholeOrDash(v) {
  if (v == null) return "—";
  return whole(v);
}

export default function KeyFigures({ columns, rows }) {
  return (
    <div style={s.wrap}>
      <table className="atlas-table" style={s.table}>
        <thead>
          <tr>
            <th style={{ ...s.th, textAlign: "left" }} />
            <th style={s.th}>{columns.latest}{columns.preliminary && <span style={s.badge}>prelim.</span>}</th>
            <th style={s.th}>MoM</th>
            <th style={s.th}>YoY</th>
            <th style={s.th}>Avg</th>
            <th style={{ ...s.th, textAlign: "left" }}>Trend</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.key}>
              <td style={s.name}>{r.label}<span style={s.unit}>{r.unit}</span></td>
              <td style={s.num}>
                <span style={s.value}>{wholeOrDash(r.latest)}</span>
                {r.latestSub && <span style={s.sub}>{r.latestSub}</span>}
              </td>
              <td style={s.num}><Change change={r.vsMonth} unit={r.unit} upIsGood={r.upIsGood} /></td>
              <td style={s.num}><Change change={r.vsYear} unit={r.unit} upIsGood={r.upIsGood} /></td>
              <td style={s.num}><span style={s.value}>{wholeOrDash(r.range)}</span></td>
              <td style={s.spark}>
                <Sparkline values={r.trend} months={r.trendMonths} average={r.range} format={v => `${whole(v)} ${r.unit}`} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// A change as its percentage with a ▲/▼ glyph, coloured by whether it is good for the operator; the absolute change is
// the tooltip
function Change({ change, unit, upIsGood = true }) {
  if (!change || change.pct == null) return <span style={s.muted}>—</span>;
  const color = changeColor(change.pct, upIsGood);
  return (
    <span style={{ ...s.pct, ...(color && { color }) }} title={`${signed(change.abs)} ${unit}`}>
      <span aria-hidden="true" style={s.arrow}>{changeGlyph(change.pct)}</span>{signedPct(change.pct)}
    </span>
  );
}

// Shares of production as one bar per period, a segment per product (2px surface gap between segments); shares under
// 1% get no segment
//   bars: [{ label, parts: [{ key, label, value, color }] }]
export function MixBars({ title, bars }) {
  return (
    <div style={s.mix}>
      {title && <div style={ui.label}>{title}</div>}
      {bars.map(bar => {
        const total = bar.parts.reduce((sum, p) => sum + Math.max(0, p.value), 0);
        const parts = bar.parts.filter(p => p.value > 0);
        const share = p => p.value / total;
        const pct = p => {
          if (share(p) < 0.01) return "<1%";
          return `${(share(p) * 100).toFixed(0)}%`;
        };
        return (
          <div key={bar.label} style={s.mixRow}>
            <span style={s.mixLabel}>{bar.label}</span>
            <span style={s.mixBar} role="img"
              aria-label={`${bar.label}: ` + parts.map(p => `${p.label} ${(share(p) * 100).toFixed(1)}%`).join(", ")}>
              {total > 0 && parts.filter(p => share(p) >= 0.01).map(p =>
                <span key={p.key} style={{ ...s.segment, flexGrow: share(p), background: p.color }} />)}
            </span>
            <span style={s.mixLegend}>
              {parts.map(p => (
                <span key={p.key} style={s.mixItem}>
                  <span style={{ ...s.swatch, background: p.color }} />{p.label} <b style={s.mixPct}>{pct(p)}</b>
                </span>
              ))}
            </span>
          </div>
        );
      })}
    </div>
  );
}

const s = {
  wrap: { overflowX: "auto" },
  table: { width: "100%", borderCollapse: "collapse", minWidth: 760 },
  th: { ...ui.label, textAlign: "right", padding: "0 12px 8px", borderBottom: `1px solid ${C.line}`, whiteSpace: "nowrap",
        verticalAlign: "bottom" },
  badge: { marginLeft: 6, fontSize: 9, color: C.onInk, background: C.text, borderRadius: 4, padding: "1px 5px" },
  name: { padding: "8px 12px", borderBottom: `1px solid ${C.raised}`, fontSize: 14, fontWeight: 700, color: C.text,
          whiteSpace: "nowrap" },
  unit: { display: "block", fontSize: 12, fontWeight: 400, color: C.muted },
  num: { padding: "8px 12px", textAlign: "right", borderBottom: `1px solid ${C.raised}`, verticalAlign: "middle",
         fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  value: { display: "block", fontSize: 17, fontWeight: 700, color: C.text },
  sub: { display: "block", fontSize: 12, color: C.muted },
  pct: { fontSize: 15, fontWeight: 700, color: C.text, cursor: "default" },
  arrow: { fontSize: 11, marginRight: 4 },
  muted: { color: C.muted },
  spark: { padding: "8px 12px 4px", borderBottom: `1px solid ${C.raised}`, verticalAlign: "middle" },
  mix: { display: "flex", flexDirection: "column", gap: 10, marginTop: 16, paddingTop: 14, borderTop: `1px solid ${C.line}` },
  mixRow: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 14px" },
  mixLabel: { fontSize: 13, color: C.textSoft, flex: "0 0 90px" },
  // Segments touch through a 2px gap in the panel colour, never a stroke
  mixBar: { display: "flex", gap: 2, height: 12, background: C.raised, borderRadius: 2, overflow: "hidden", flex: "1 1 220px" },
  segment: { flexBasis: 0, minWidth: 2 },
  mixLegend: { display: "flex", flexWrap: "wrap", gap: "2px 14px" },
  mixItem: { display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: C.textSoft, whiteSpace: "nowrap" },
  swatch: { width: 10, height: 10, borderRadius: 8, flex: "none" },
  mixPct: { color: C.text, fontVariantNumeric: "tabular-nums" }
};
