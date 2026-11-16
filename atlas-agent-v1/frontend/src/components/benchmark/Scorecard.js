import React from "react";
import { C, R } from "../../styles/theme";

// The Benchmarks overview: every metric the operator has wells for, one row each, grouped (Drilling, Completions,
// Results): its median, the peers' median, where it sits among the peer wells (0-100, 50 = the middle; to the right is
// better for a ranked metric) and, for a ranked metric, whether it is ahead, in line or behind and its rank. A row opens
// that metric.
//   rows: [{ key, label, group, unit, better, mine, peer, percentile, standing, rank, ranked, n }]
export const STANDING = {
  ahead: { text: "Ahead", glyph: "▲", colour: C.good },
  "in line": { text: "In line", glyph: "●", colour: C.textSoft },
  behind: { text: "Behind", glyph: "▼", colour: C.bad }
};

export default function Scorecard({ rows, operator, onOpen, phone }) {
  const groups = [...new Set(rows.map(r => r.group))];
  return (
    <div style={s.wrap} role="table" aria-label={`${operator} against peers, every metric`}>
      {!phone && (
        <div role="row" style={{ ...s.row, ...s.head }}>
          <span role="columnheader">Metric</span>
          <span role="columnheader" style={s.num}>{operator}</span>
          <span role="columnheader" style={s.num}>Peers</span>
          <span role="columnheader">Among peer wells</span>
          <span role="columnheader">Standing</span>
          <span role="columnheader" style={s.num}>Rank</span>
        </div>
      )}
      {groups.map(group => (
        <div key={group} role="rowgroup" style={s.group}>
          <div role="row" style={s.groupHead}><span role="rowheader">{group}</span></div>
          {rows.filter(r => r.group === group).map(r => {
            const st = STANDING[r.standing];
            const standing = st ? <span style={{ ...s.standing, color: st.colour }}><span aria-hidden="true">{st.glyph}</span>{st.text}</span>
              : <span style={s.mutedCell}>Design</span>;
            const rank = r.rank ? `${r.rank} of ${r.ranked}` : "—";
            return (
              <button key={r.key} type="button" role="row" onClick={() => onOpen(r.key)} className="bench-row"
                style={phone ? s.card : { ...s.row, ...s.body }} aria-label={`Open ${r.label}`}>
                {phone ? (
                  <>
                    <span style={s.cardTop}><span style={s.metric}>{r.label}</span>{standing}</span>
                    <span style={s.cardFigures}>
                      <span><b style={s.figure}>{r.mine}</b> <span style={s.unit}>{r.unit}</span></span>
                      <span style={s.mutedCell}>peers {r.peer}{r.rank ? ` · rank ${rank}` : ""}</span>
                    </span>
                    <Strip value={r.percentile} standing={r.standing} />
                  </>
                ) : (
                  <>
                    <span role="cell" style={s.metric}>{r.label}<span style={s.unit}> {r.unit}</span></span>
                    <span role="cell" style={{ ...s.num, ...s.figure }}>{r.mine}</span>
                    <span role="cell" style={{ ...s.num, color: C.textSoft }}>{r.peer}</span>
                    <span role="cell"><Strip value={r.percentile} standing={r.standing} /></span>
                    <span role="cell">{standing}</span>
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

// Where the operator's median sits among the peer wells: a 0-100 track, the middle marked, a dot at its percentile
function Strip({ value, standing }) {
  if (value == null) return <span style={s.mutedCell}>—</span>;
  const colour = STANDING[standing]?.colour || C.muted;
  return (
    <span style={s.strip} title={`P${value}`}>
      <span style={s.track} />
      <span style={s.mid} />
      <span style={{ ...s.dot, left: `${value}%`, background: colour }} />
      <span style={s.stripLabel}>P{value}</span>
    </span>
  );
}

const COLUMNS = "minmax(180px, 1.6fr) 110px 100px minmax(150px, 1.4fr) 100px 80px";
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
  standing: { display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 600 },
  mutedCell: { color: C.muted, fontSize: 12.5 },
  strip: { position: "relative", display: "block", height: 18, marginRight: 34 },
  track: { position: "absolute", left: 0, right: 0, top: 8, height: 2, background: C.raised, borderRadius: 2 },
  mid: { position: "absolute", left: "50%", top: 3, width: 1, height: 12, background: C.muted },
  dot: { position: "absolute", top: 3, width: 12, height: 12, marginLeft: -6, borderRadius: "50%",
         boxShadow: `0 0 0 2px ${C.surface}` },
  stripLabel: { position: "absolute", left: "100%", top: 0, marginLeft: 8, fontSize: 12, color: C.textSoft,
                fontVariantNumeric: "tabular-nums" },
  card: { display: "flex", flexDirection: "column", gap: 6, width: "100%", textAlign: "left", background: C.raised,
          border: "none", borderRadius: R.control + 2, padding: "10px 12px", fontFamily: "inherit", color: C.text, cursor: "pointer" },
  cardTop: { display: "flex", justifyContent: "space-between", gap: 10, fontSize: 13.5 },
  cardFigures: { display: "flex", justifyContent: "space-between", gap: 10, alignItems: "baseline", fontSize: 13.5 }
};
