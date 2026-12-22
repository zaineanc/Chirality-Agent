import React from "react";
import { C, FONT_DISPLAY, R, ui } from "../../styles/theme";
import { whole, compact, signed, signedPct, changeColor, changeGlyph } from "../../utils/units";

// A figure shortened (1.2M, 45.6k), or a dash: the cards' Avg column is narrow
function compactOrDash(v) {
  if (v == null) return "—";
  return compact(v);
}

// A figure as a whole number, or a dash when there is none
function wholeOrDash(v) {
  if (v == null) return "—";
  return whole(v);
}

// The key figures as cards, one per product, side by side (one per row on a phone): the last month shown (and its
// line under it), then MoM, YoY and the range's average as three segments. `month` names the last month shown.
export function KpiCards({ rows, month, phone }) {
  let gridStyle = { ...s.cards, gridTemplateColumns: `repeat(${rows.length}, minmax(0, 1fr))` };
  if (phone) gridStyle = s.cardsPhone;
  return (
    <div style={gridStyle}>
      {rows.map(r => (
        <section key={r.key} style={s.card} aria-label={r.label}>
          <div style={s.cardHead}>
            <span style={s.cardName}>{r.label}</span>
            <span style={s.cardUnit}>{r.unit}</span>
          </div>
          <div>
            <span style={s.cardValue}>{wholeOrDash(r.latest)}</span>
            <span style={s.cardSub}>{r.latestSub || month}</span>
          </div>
          <div style={s.cardStats}>
            <span style={s.cardStat}><span style={s.cardStatLabel}>MoM</span>
              <Change change={r.vsMonth} unit={r.unit} upIsGood={r.upIsGood} /></span>
            <span style={{ ...s.cardStat, ...s.cardStatRule }}><span style={s.cardStatLabel}>YoY</span>
              <Change change={r.vsYear} unit={r.unit} upIsGood={r.upIsGood} /></span>
            <span style={{ ...s.cardStat, ...s.cardStatRule }}><span style={s.cardStatLabel}>Avg</span>
              <span style={s.pct} title={wholeOrDash(r.range)}>{compactOrDash(r.range)}</span></span>
          </div>
        </section>
      ))}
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
export function MixBars({ title, bars, plain = false }) {
  let mixStyle = s.mix;
  if (plain) mixStyle = s.mixPlain;   // inside its own segment: no rule or gap above
  return (
    <div style={mixStyle}>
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
  pct: { fontSize: 12.5, fontWeight: 650, color: C.text, cursor: "default" },
  arrow: { fontSize: 11, marginRight: 4 },
  muted: { color: C.muted },
  mix: { display: "flex", flexDirection: "column", gap: 10, marginTop: 16, paddingTop: 14, borderTop: `1px solid ${C.line}` },
  mixPlain: { display: "flex", flexDirection: "column", gap: 10 },
  // KpiCards: each product its own bordered card (the user asked for clearly separate KPIs)
  cards: { display: "grid", gap: 12 },
  cardsPhone: { display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 10 },
  card: { display: "flex", flexDirection: "column", gap: 10, minWidth: 0, minHeight: 0, padding: "var(--card-pad)",
          border: `1px solid ${C.line}`, borderRadius: R.panel, background: C.surface },
  cardHead: { display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8, minWidth: 0 },
  cardName: { fontSize: 14, fontWeight: 700, color: C.text },
  cardUnit: { fontSize: 12, color: C.muted, whiteSpace: "nowrap" },
  cardValue: { display: "block", fontFamily: FONT_DISPLAY, fontSize: "var(--figure-size)", fontWeight: 700, color: C.text, lineHeight: 1.1,
               fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  cardSub: { display: "block", fontSize: 12, color: C.muted, marginTop: 2 },
  cardStats: { display: "grid", gridTemplateColumns: "auto auto minmax(0, 1fr)", columnGap: 8, borderTop: `1px solid ${C.line}`,
               padding: "8px 0 0" },
  cardStat: { display: "flex", flexDirection: "column", gap: 2, minWidth: 0, paddingLeft: 8, paddingRight: 2, whiteSpace: "nowrap",
              overflow: "hidden", fontVariantNumeric: "tabular-nums" },
  cardStatRule: { borderLeft: `1px solid ${C.line}` },
  cardStatLabel: { fontSize: 11, color: C.muted },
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
