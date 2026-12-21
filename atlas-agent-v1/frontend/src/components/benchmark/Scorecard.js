import React from "react";
import { C, R, tint } from "../../styles/theme";
import PublicTag from "../common/PublicTag";
import { QUARTILES } from "./quartiles";

// The Benchmarks overview (the metrics table) and the ranking table, in the page's one ranking language
// (components/benchmark/quartiles.js).

function QuartileTag({ q, long = false }) {
  if (!q) return <span style={s.mutedCell}>N/A</span>;   // a design metric: compared, never scored
  const x = QUARTILES[q];
  let word = x.short;
  if (long) word = x.name;
  return (
    <span style={{ ...s.tag, color: x.colour }}>
      <span aria-hidden="true" style={{ ...s.swatch, background: x.colour }} />{word}
    </span>
  );
}

// Rushmore's metrics table: one row per metric (grouped Drilling, Completions, Results): the operator's P50, quartile and
// rank, then the peer wells' P10 / P25 / P50 / P75 / P90 in performance order (P10 = the best tenth), min, mean, max and
// wells. A row opens that metric.
//   rows: [{ key, label, group, unit, mine, quartile, rank, ranked, perf: [p10..p90], min, mean, max, wells }]
const PEER_COLS = ["P10", "P25", "P50", "P75", "P90", "Min", "Mean", "Max", "Wells"];

// A right-aligned figure; the first peer column (P10) carries the line between the operator's columns and the peers'
const peerColStyle = first => {
  if (first) return { ...s.num, ...s.split };
  return s.num;
};

// One metric row's contents: a two-line card on a phone, the table's cells otherwise
function MetricCells({ r, rank, phone }) {
  if (phone) {
    let rankText = "";
    if (r.rank) rankText = ` · #${rank}`;
    return (
      <>
        <span style={s.cardTop}><span style={s.metric}>{r.label}</span><QuartileTag q={r.quartile} /></span>
        <span style={s.cardFigures}>
          <span><b style={s.figure}>{r.mine}</b> <span style={s.unit}>{r.unit}</span></span>
          <span style={s.mutedCell}>Peer P50 {r.perf[2]}{rankText}</span>
        </span>
      </>
    );
  }
  return (
    <>
      <span role="cell" style={s.metric}>{r.label}<span style={s.unit}> {r.unit}</span></span>
      <span role="cell" style={{ ...s.num, ...s.figure }}>{r.mine}</span>
      <span role="cell"><QuartileTag q={r.quartile} /></span>
      <span role="cell" style={{ ...s.num, color: C.textSoft }}>{rank}</span>
      {[...r.perf, r.min, r.mean, r.max, r.wells].map((v, k) => {
        // the peer P50 (third column) stands out
        let color = C.textSoft;
        if (k === 2) color = C.text;
        return <span key={PEER_COLS[k]} role="cell" style={{ ...peerColStyle(k === 0), color }}>{v}</span>;
      })}
    </>
  );
}

export default function MetricsTable({ rows, operator, onOpen, phone, ownLabel = "Own", height }) {
  const groups = [...new Set(rows.map(r => r.group))];
  let rowStyle = { ...s.mrow, ...s.body };
  if (phone) rowStyle = s.card;
  // given a height (desktop), the rows share it: each group grows by its row count, each row fills its share
  let wrapStyle = s.tableWrap;
  if (height) {
    wrapStyle = { ...s.tableWrap, height };
    rowStyle = { ...rowStyle, ...s.grow };
  }
  const groupStyle = group => {
    if (!height) return s.group;
    return { ...s.group, flex: `${rows.filter(r => r.group === group).length} 1 0`, minHeight: 0 };
  };
  return (
    <div style={wrapStyle} className="atlas-table" role="table" aria-label={`${operator}: metrics`}>
      {!phone && (
        <div role="row" style={{ ...s.mrow, ...s.head }}>
          <span role="columnheader">Metric</span>
          <span role="columnheader" style={s.num}>{ownLabel}</span>
          <span role="columnheader">Quartile</span>
          <span role="columnheader" style={s.num}>Rank</span>
          {PEER_COLS.map(c => <span key={c} role="columnheader" style={peerColStyle(c === "P10")}>{c}</span>)}
        </div>
      )}
      {groups.map(group => (
        <div key={group} role="rowgroup" style={groupStyle(group)}>
          <div role="row" style={s.groupHead}><span role="rowheader">{group}</span></div>
          {rows.filter(r => r.group === group).map(r => {
            let rank = "—";
            if (r.rank) rank = `${r.rank}/${r.ranked}`;
            return (
              <button key={r.key} type="button" role="row" onClick={() => onOpen(r.key)} className="bench-row"
                style={rowStyle} aria-label={`Open ${r.label}`}>
                <MetricCells r={r} rank={rank} phone={phone} />
              </button>
            );
          })}
        </div>
      ))}
    </div>
  );
}

// League table: the operators ranked on every ranked metric together (an operator's score = the average percentile of
// its medians among the peer wells), per metric group and overall, best first, the chosen operator highlighted
//   league: { groups, metrics, rows: [{ operator, wells, mine, scores, overall, quartile, rank, metrics }] }
// The overall score: the bare figure on a phone, a bar coloured by quartile beside it otherwise
function OverallCell({ r, phone }) {
  if (phone) return <span role="cell" style={{ ...s.num, ...s.figure }}>P{r.overall}</span>;
  return (
    <span role="cell" style={s.scoreCell}>
      <span style={s.scoreTrack}>
        <span style={{ ...s.scoreBar, width: `${r.overall}%`, background: QUARTILES[r.quartile].colour }} />
      </span>
      <b style={s.figure}>P{r.overall}</b>
    </span>
  );
}

// One operator's row; the chosen operator (mine) is highlighted, bold and shown under its own name when one is given
function LeagueRow({ r, groups, columns, phone, name, grow }) {
  let rowStyle = { ...s.row, ...s.leagueRow, gridTemplateColumns: columns };
  if (grow) rowStyle = { ...rowStyle, ...s.grow };
  let fontWeight = 500;
  let shownName = r.operator;
  if (r.mine) {
    rowStyle = { ...rowStyle, ...s.mine };
    fontWeight = 700;
    if (name) shownName = name;
  }
  return (
    <div role="row" style={rowStyle}>
      <span role="cell" style={{ ...s.num, ...s.figure }}>{r.rank}</span>
      <span role="cell" style={{ ...s.metric, fontWeight, overflow: "hidden", textOverflow: "ellipsis",
                                 whiteSpace: "nowrap" }} title={r.operator}>{shownName} <PublicTag name={shownName} /></span>
      {!phone && <span role="cell" style={{ ...s.num, color: C.textSoft }}>{r.wells.toLocaleString()}</span>}
      {!phone && r.scores.map((v, k) => {
        // a dash where the operator has no score in that group
        let score = "—";
        if (v != null) score = `P${v}`;
        return <span key={groups[k]} role="cell" style={{ ...s.num, color: C.textSoft }}>{score}</span>;
      })}
      <OverallCell r={r} phone={phone} />
      <span role="cell"><QuartileTag q={r.quartile} /></span>
    </div>
  );
}

export function LeagueTable({ league, phone, name, height }) {
  let columns = `44px minmax(160px, 1.6fr) 70px ${league.groups.map(() => "92px").join(" ")} minmax(140px, 1.2fr) 60px`;
  let overallHeadStyle;
  if (phone) {
    columns = "34px minmax(0, 1fr) 54px 64px";
    overallHeadStyle = s.num;
  }
  return (
    <div style={wrapOf(height)} role="table" aria-label="Operators ranked on every ranked metric">
      <div role="row" style={{ ...s.row, ...s.head, gridTemplateColumns: columns }}>
        <span role="columnheader" style={s.num}>Rank</span>
        <span role="columnheader">Operator</span>
        {!phone && <span role="columnheader" style={s.num}>Wells</span>}
        {!phone && league.groups.map(g => <span key={g} role="columnheader" style={s.num}>{g}</span>)}
        <span role="columnheader" style={overallHeadStyle}>Overall</span>
        <span role="columnheader">Q</span>
      </div>
      {league.rows.map(r => (
        <LeagueRow key={r.operator} r={r} groups={league.groups} columns={columns} phone={phone} name={name} grow={!!height} />
      ))}
    </div>
  );
}

// The table as tall as the room given (desktop: its rows share it), else its own height
function wrapOf(height) {
  if (height) return { ...s.wrap, height };
  return s.wrap;
}

const COLUMNS = "minmax(180px, 1.6fr) 100px 100px minmax(170px, 1.4fr) 70px 70px";
const MCOLS = "minmax(150px, 1.7fr) 64px 84px 86px repeat(9, minmax(48px, 1fr))";
const s = {
  wrap: { display: "flex", flexDirection: "column", gap: 6 },
  tableWrap: { display: "flex", flexDirection: "column", gap: 6, overflowX: "auto" },
  mrow: { display: "grid", gridTemplateColumns: MCOLS, gap: 8, alignItems: "center", padding: "0 10px", minWidth: 840 },
  split: { borderLeft: `1px solid ${C.line}`, paddingLeft: 10 },
  row: { display: "grid", gridTemplateColumns: COLUMNS, gap: 14, alignItems: "center", padding: "0 12px" },
  head: { fontSize: 12, color: C.muted, paddingBottom: 2 },
  body: { width: "100%", minHeight: 31, background: "transparent", border: "none", borderRadius: R.control, textAlign: "left",
          fontFamily: "inherit", fontSize: 13.5, color: C.text, cursor: "pointer" },
  group: { display: "flex", flexDirection: "column", gap: 2 },
  groupHead: { fontSize: 11.5, fontWeight: 600, color: C.muted, padding: "5px 12px 1px", borderTop: `1px solid ${C.line}` },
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
  // a row sharing the table's height (up to 64 px, so a short list stays readable)
  grow: { flex: "1 1 0", maxHeight: 64 },
  leagueRow: { minHeight: 32, fontSize: 13.5, color: C.text, borderRadius: R.control },
  mine: { background: tint(C.subject, 14) },
  scoreCell: { display: "flex", alignItems: "center", gap: 10 },
  scoreTrack: { flex: 1, height: 8, background: C.raised, borderRadius: 4, overflow: "hidden" },
  scoreBar: { display: "block", height: "100%", borderRadius: 2 }
};
