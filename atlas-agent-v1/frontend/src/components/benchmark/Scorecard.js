import React from "react";
import { C, R } from "../../styles/theme";
import { QUARTILES } from "./quartiles";

// The Benchmarks overview and league table, in the page's one ranking language (components/benchmark/quartiles.js).
// Scorecard: every metric the operator has wells for, one row each, grouped (Drilling, Completions, Results): its median,
// the peers', where it sits among the peer wells on a Q4 → Q1 strip (right is always better), its quartile and rank.
// A row opens that metric.
//   rows: [{ key, label, group, unit, better, mine, peer, percentile, quartile, rank, ranked }]

export function QuartileTag({ q, long = false }) {
  if (!q) return <span style={s.mutedCell}>Design</span>;
  const x = QUARTILES[q];
  return (
    <span style={{ ...s.tag, color: x.colour }}>
      <span aria-hidden="true" style={{ ...s.swatch, background: x.colour }} />{long ? x.name : x.short}
    </span>
  );
}

export default function Scorecard({ rows, operator, onOpen, phone }) {
  const groups = [...new Set(rows.map(r => r.group))];
  return (
    <div style={s.wrap} role="table" aria-label={`${operator} against peers, every metric`}>
      {!phone && (
        <div role="row" style={{ ...s.row, ...s.head }}>
          <span role="columnheader">Metric</span>
          <span role="columnheader" style={s.num}>P50</span>
          <span role="columnheader" style={s.num}>Peer P50</span>
          <span role="columnheader"><Scale /></span>
          <span role="columnheader">Q</span>
          <span role="columnheader" style={s.num}>Rank</span>
        </div>
      )}
      {groups.map(group => (
        <div key={group} role="rowgroup" style={s.group}>
          <div role="row" style={s.groupHead}><span role="rowheader">{group}</span></div>
          {rows.filter(r => r.group === group).map(r => {
            const rank = r.rank ? `${r.rank}/${r.ranked}` : "—";
            return (
              <button key={r.key} type="button" role="row" onClick={() => onOpen(r.key)} className="bench-row"
                style={phone ? s.card : { ...s.row, ...s.body }} aria-label={`Open ${r.label}`}>
                {phone ? (
                  <>
                    <span style={s.cardTop}><span style={s.metric}>{r.label}</span><QuartileTag q={r.quartile} /></span>
                    <span style={s.cardFigures}>
                      <span><b style={s.figure}>{r.mine}</b> <span style={s.unit}>{r.unit}</span></span>
                      <span style={s.mutedCell}>Peer P50 {r.peer}{r.rank ? ` · #${rank}` : ""}</span>
                    </span>
                    <Strip value={r.percentile} quartile={r.quartile} />
                  </>
                ) : (
                  <>
                    <span role="cell" style={s.metric}>{r.label}<span style={s.unit}> {r.unit}</span></span>
                    <span role="cell" style={{ ...s.num, ...s.figure }}>{r.mine}</span>
                    <span role="cell" style={{ ...s.num, color: C.textSoft }}>{r.peer}</span>
                    <span role="cell"><Strip value={r.percentile} quartile={r.quartile} /></span>
                    <span role="cell"><QuartileTag q={r.quartile} /></span>
                    <span role="cell" style={{ ...s.num, color: C.textSoft }}>{rank}</span>
                  </>
                )}
              </button>
            );
          })}
        </div>
      ))}
    </div>
  );
}

// The strip's key: its four quarters, worst on the left
function Scale() {
  return (
    <span style={s.scale} aria-label="Among peer wells: Q4 (worst) to Q1 (best)">
      {[4, 3, 2, 1].map(q => <span key={q} style={{ ...s.scaleCell, color: QUARTILES[q].colour }}>{QUARTILES[q].short}</span>)}
    </span>
  );
}

// Where the operator's median sits among the peer wells: four tinted quarters (Q4 → Q1; for a design choice, plain), a
// dot at its percentile
function Strip({ value, quartile }) {
  if (value == null) return <span style={s.mutedCell}>—</span>;
  const colour = quartile ? QUARTILES[quartile].colour : C.muted;
  return (
    <span style={s.strip} title={`P${value}`}>
      {[4, 3, 2, 1].map((q, k) => (
        <span key={q} style={{ ...s.quarter, left: `${k * 25}%`, background: quartile ? QUARTILES[q].tint.replace(/[\d.]+\)$/, "0.22)") : C.raised }} />
      ))}
      <span style={{ ...s.dot, left: `${value}%`, background: colour }} />
      <span style={s.stripLabel}>P{value}</span>
    </span>
  );
}

// League table: the operators ranked on every ranked metric together (an operator's score = the average percentile of
// its medians among the peer wells), per metric group and overall, best first, the chosen operator highlighted
//   league: { groups, metrics, rows: [{ operator, wells, mine, scores, overall, quartile, rank, metrics }] }
export function LeagueTable({ league, phone, name }) {
  const columns = phone ? "34px minmax(0, 1fr) 54px 64px" : `44px minmax(160px, 1.6fr) 70px ${league.groups.map(() => "92px").join(" ")} minmax(140px, 1.2fr) 60px`;
  return (
    <div style={s.wrap} role="table" aria-label="Operators ranked on every ranked metric">
      <div role="row" style={{ ...s.row, ...s.head, gridTemplateColumns: columns }}>
        <span role="columnheader" style={s.num}>Rank</span>
        <span role="columnheader">Operator</span>
        {!phone && <span role="columnheader" style={s.num}>Wells</span>}
        {!phone && league.groups.map(g => <span key={g} role="columnheader" style={s.num}>{g}</span>)}
        <span role="columnheader" style={phone ? s.num : undefined}>Overall</span>
        <span role="columnheader">Q</span>
      </div>
      {league.rows.map(r => (
        <div key={r.operator} role="row" style={{ ...s.row, ...s.leagueRow, gridTemplateColumns: columns,
                                                  ...(r.mine ? s.mine : {}) }}>
          <span role="cell" style={{ ...s.num, ...s.figure }}>{r.rank}</span>
          <span role="cell" style={{ ...s.metric, fontWeight: r.mine ? 700 : 500, overflow: "hidden", textOverflow: "ellipsis",
                                     whiteSpace: "nowrap" }} title={r.operator}>{r.mine && name ? name : r.operator}</span>
          {!phone && <span role="cell" style={{ ...s.num, color: C.textSoft }}>{r.wells.toLocaleString()}</span>}
          {!phone && r.scores.map((v, k) => <span key={league.groups[k]} role="cell" style={{ ...s.num, color: C.textSoft }}>
            {v == null ? "—" : `P${v}`}</span>)}
          {phone ? <span role="cell" style={{ ...s.num, ...s.figure }}>P{r.overall}</span> : (
            <span role="cell" style={s.scoreCell}>
              <span style={s.scoreTrack}><span style={{ ...s.scoreBar, width: `${r.overall}%`, background: QUARTILES[r.quartile].colour }} /></span>
              <b style={s.figure}>P{r.overall}</b>
            </span>
          )}
          <span role="cell"><QuartileTag q={r.quartile} /></span>
        </div>
      ))}
    </div>
  );
}

const COLUMNS = "minmax(180px, 1.6fr) 100px 100px minmax(170px, 1.4fr) 70px 70px";
const s = {
  wrap: { display: "flex", flexDirection: "column", gap: 6 },
  row: { display: "grid", gridTemplateColumns: COLUMNS, gap: 14, alignItems: "center", padding: "0 12px" },
  head: { fontSize: 12, color: C.muted, paddingBottom: 2 },
  body: { width: "100%", minHeight: 44, background: "transparent", border: "none", borderRadius: R.control, textAlign: "left",
          fontFamily: "inherit", fontSize: 13.5, color: C.text, cursor: "pointer" },
  group: { display: "flex", flexDirection: "column", gap: 2 },
  groupHead: { fontSize: 12, fontWeight: 600, color: C.muted, padding: "10px 12px 4px", borderTop: `1px solid ${C.line}` },
  metric: { fontWeight: 600, color: C.text, minWidth: 0 },
  unit: { fontWeight: 400, fontSize: 12, color: C.muted },
  num: { textAlign: "right", fontVariantNumeric: "tabular-nums" },
  figure: { fontWeight: 700, color: C.text, fontVariantNumeric: "tabular-nums" },
  tag: { display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 600, fontSize: 13, whiteSpace: "nowrap" },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  mutedCell: { color: C.muted, fontSize: 12.5 },
  scale: { display: "grid", gridTemplateColumns: "repeat(4, 1fr)", marginRight: 34, fontWeight: 700, fontSize: 11.5 },
  scaleCell: { textAlign: "center" },
  strip: { position: "relative", display: "block", height: 18, marginRight: 34 },
  quarter: { position: "absolute", top: 4, width: "calc(25% - 2px)", height: 10, borderRadius: 2 },
  dot: { position: "absolute", top: 3, width: 12, height: 12, marginLeft: -6, borderRadius: "50%",
         boxShadow: `0 0 0 2px ${C.surface}` },
  stripLabel: { position: "absolute", left: "100%", top: 0, marginLeft: 8, fontSize: 12, color: C.textSoft,
                fontVariantNumeric: "tabular-nums" },
  card: { display: "flex", flexDirection: "column", gap: 6, width: "100%", textAlign: "left", background: C.raised,
          border: "none", borderRadius: R.control + 2, padding: "10px 12px", fontFamily: "inherit", color: C.text, cursor: "pointer" },
  cardTop: { display: "flex", justifyContent: "space-between", gap: 10, fontSize: 13.5 },
  cardFigures: { display: "flex", justifyContent: "space-between", gap: 10, alignItems: "baseline", fontSize: 13.5 },
  leagueRow: { minHeight: 40, fontSize: 13.5, color: C.text, borderRadius: R.control },
  mine: { background: "rgba(57,135,229,0.14)" },
  scoreCell: { display: "flex", alignItems: "center", gap: 10 },
  scoreTrack: { flex: 1, height: 8, background: C.raised, borderRadius: 4, overflow: "hidden" },
  scoreBar: { display: "block", height: "100%", borderRadius: 4 }
};
