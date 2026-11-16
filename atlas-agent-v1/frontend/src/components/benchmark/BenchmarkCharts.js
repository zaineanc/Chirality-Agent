import React, { useCallback, useRef, useState } from "react";
import { C } from "../../styles/theme";
import { BLUE, TOTAL } from "../data/units";

// The Benchmarks page's charts (pages/BenchmarkPage.js), drawn from numbers the backend computed
// (backend/app/pages/bc_benchmark.py). The chosen operator in blue, peers in grey; the peers' middle half (P25–P75) as a
// band and their median as a dashed line, so every chart reads against the same reference.
const PEER = "#6b7686";            // peers' marks: a neutral grey that clears 3:1 on the panel
const BAND = "rgba(211, 219, 228, 0.08)";
const GRID = "#1f2a39";

// An element's width as it changes (charts fill their box)
function useWidth() {
  const [width, setWidth] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    observer.current.observe(node);
  }, []);
  return [ref, width];
}

// A small card beside the pointer: { x, y, lines: [title, ...rest] }
function Card({ at }) {
  if (!at) return null;
  const left = Math.max(8, Math.min(window.innerWidth - 268, at.x + 16));
  return (
    <div role="tooltip" style={{ ...s.card, left, top: at.y + 14 }}>
      <div style={s.cardTitle}>{at.lines[0]}</div>
      {at.lines.slice(1).map(line => <div key={line} style={s.cardLine}>{line}</div>)}
    </div>
  );
}

// A label cut to fit `px` at about `perChar` px a character (the full name is in the hover card)
const fit = (label, px, perChar) => {
  const max = Math.max(6, Math.floor(px / perChar));
  return label.length > max ? `${label.slice(0, max - 1)}…` : label;
};

const nice = (lo, hi) => {
  const span = hi - lo || Math.abs(hi) || 1;
  const step = 10 ** Math.floor(Math.log10(span / 4));
  const f = [1, 2, 2.5, 5, 10].find(k => span / (k * step) <= 5) || 10;
  const s_ = f * step;
  return { lo: Math.floor(lo / s_) * s_, hi: Math.ceil(hi / s_) * s_, step: s_ };
};
const ticks = ({ lo, hi, step }) => Array.from({ length: Math.round((hi - lo) / step) + 1 }, (_, k) => lo + k * step);

// Each operator's median (dot) and middle half (bar), best first; the peers' band and median behind them.
//   rows: [[label, wells, p25, median, p75, isTarget]]; peer: { p25, p50, p75 }; format(value)
export function OperatorRanges({ rows, peer, format, unit, better }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const ROW = 30, LABEL = Math.min(190, width * 0.34), RIGHT = 70;
  const values = rows.flatMap(r => [r[2], r[4]]).concat([peer.p25, peer.p75]).filter(v => v != null);
  const scale = nice(Math.min(0, ...values), Math.max(...values));
  const plotW = Math.max(40, width - LABEL - RIGHT);
  const x = v => LABEL + ((v - scale.lo) / (scale.hi - scale.lo)) * plotW;
  const height = rows.length * ROW + 44;
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`Operators' ${unit}: median and middle half`}>
          <rect x={x(peer.p25)} y={0} width={Math.max(1, x(peer.p75) - x(peer.p25))} height={rows.length * ROW} fill={BAND} />
          {ticks(scale).map(t => (
            <g key={t}>
              <line x1={x(t)} x2={x(t)} y1={0} y2={rows.length * ROW} stroke={GRID} />
              <text x={x(t)} y={rows.length * ROW + 16} fill={C.muted} fontSize="11" textAnchor="middle">{format(t)}</text>
            </g>
          ))}
          <line x1={x(peer.p50)} x2={x(peer.p50)} y1={0} y2={rows.length * ROW} stroke={TOTAL} strokeDasharray="4 3" />
          {better && <text x={better === "high" ? LABEL + plotW : LABEL} y={rows.length * ROW + 36} fill={C.textSoft} fontSize="11.5"
            fontWeight="600" textAnchor={better === "high" ? "end" : "start"}>{better === "high" ? "Better →" : "← Better"}</text>}
          {rows.map(([label, n, p25, med, p75, mine], i) => {
            const y = i * ROW + ROW / 2, colour = mine ? BLUE : PEER;
            return (
              <g key={label} onPointerMove={e => setHover({ x: e.clientX, y: e.clientY, lines: [label,
                `Median ${format(med)} ${unit}`, `Middle half ${format(p25)} – ${format(p75)}`, `${n} wells`] })}>
                <rect x={0} y={i * ROW} width={width} height={ROW} fill={hover?.lines[0] === label ? "rgba(255,255,255,0.03)" : "transparent"} />
                <text x={LABEL - 10} y={y + 4} fill={mine ? C.text : C.textSoft} fontSize="12.5" fontWeight={mine ? 700 : 400}
                  textAnchor="end">{fit(label, LABEL - 14, mine ? 8.4 : 7.2)}</text>
                <line x1={x(p25)} x2={x(p75)} y1={y} y2={y} stroke={colour} strokeWidth="4" strokeLinecap="round" opacity="0.55" />
                <circle cx={x(med)} cy={y} r="5" fill={colour} stroke={C.surface} strokeWidth="2" />
                <text x={x(Math.max(p75, med)) + 10} y={y + 4} fill={mine ? C.text : C.muted} fontSize="12"
                  fontWeight={mine ? 700 : 400}>{format(med)}</text>
              </g>
            );
          })}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// The operator's and the peers' median per spud year (learning curve)
//   years, target, peer: same-length lists (null where none)
export function YearLines({ years, target, peer, format, unit, label, height = 260 }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const M = { top: 14, right: 20, bottom: 30, left: 56 };
  const values = [...target, ...peer].filter(v => v != null);
  if (!values.length) return <div ref={ref} />;
  const scale = nice(Math.min(0, ...values), Math.max(...values));
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const x = i => M.left + (years.length > 1 ? (i / (years.length - 1)) * w : w / 2);
  const y = v => M.top + h - ((v - scale.lo) / (scale.hi - scale.lo)) * h;
  const path = list => list.map((v, i) => (v == null ? null : `${x(i)},${y(v)}`)).filter(Boolean).join(" ");
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`${label} and peers by spud year`}
          onPointerMove={e => {
            const r = e.currentTarget.getBoundingClientRect();
            const i = Math.max(0, Math.min(years.length - 1, Math.round(((e.clientX - r.left - M.left) / w) * (years.length - 1))));
            setHover({ i, x: e.clientX, y: e.clientY, lines: [`Spud ${years[i]}`,
              `${label}: ${target[i] == null ? "no wells" : `${format(target[i])} ${unit}`}`, `Peers: ${format(peer[i])} ${unit}`] });
          }}>
          {ticks(scale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{format(t)}</text>
            </g>
          ))}
          {years.map((yr, i) => <text key={yr} x={x(i)} y={height - 8} fill={C.muted} fontSize="11" textAnchor="middle">{yr}</text>)}
          {hover && <line x1={x(hover.i)} x2={x(hover.i)} y1={M.top} y2={M.top + h} stroke={C.muted} strokeDasharray="2 3" />}
          <polyline points={path(peer)} fill="none" stroke={TOTAL} strokeWidth="2" strokeDasharray="5 4" />
          <polyline points={path(target)} fill="none" stroke={BLUE} strokeWidth="2" />
          {target.map((v, i) => v != null && <circle key={i} cx={x(i)} cy={y(v)} r="4" fill={BLUE} stroke={C.surface} strokeWidth="2" />)}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// The operator's wells, one bar each, sorted; the peers' band and median across them
//   wells: [{ key, label, sub, value }]; peer: { p25, p50, p75 }
export function WellBars({ wells, peer, format, unit, height = 260 }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const M = { top: 10, right: 12, bottom: 22, left: 56 };
  const list = wells.filter(w => w.value != null).sort((a, b) => a.value - b.value);
  if (!list.length) return <div ref={ref} />;
  const scale = nice(Math.min(0, ...list.map(w => w.value)), Math.max(...list.map(w => w.value), peer.p75 ?? 0));
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const slot = w / list.length, gap = slot > 6 ? 2 : 0;
  const y = v => M.top + h - ((v - scale.lo) / (scale.hi - scale.lo)) * h;
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`Each well's ${unit}, sorted, against the peers`}>
          <rect x={M.left} y={y(peer.p75)} width={w} height={Math.max(1, y(peer.p25) - y(peer.p75))} fill={BAND} />
          {ticks(scale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{format(t)}</text>
            </g>
          ))}
          {list.map((well, i) => (
            <rect key={well.key} x={M.left + i * slot + gap / 2} y={y(Math.max(0, well.value))} width={Math.max(1, slot - gap)}
              height={Math.max(1, Math.abs(y(0) - y(well.value)))} rx={slot > 8 ? 2 : 0}
              fill={hover?.key === well.key ? "#7fb3f0" : BLUE}
              onPointerMove={e => setHover({ key: well.key, x: e.clientX, y: e.clientY,
                                             lines: [well.label, `${format(well.value)} ${unit}`, well.sub].filter(Boolean) })} />
          ))}
          <line x1={M.left} x2={M.left + w} y1={y(peer.p50)} y2={y(peer.p50)} stroke={TOTAL} strokeDasharray="5 4" />
          <text x={M.left + 4} y={height - 6} fill={C.muted} fontSize="11">{list.length} wells, sorted</text>
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

const s = {
  card: { position: "fixed", zIndex: 60, width: 252, background: C.header, border: `1px solid ${C.border}`, borderRadius: 8,
          padding: "8px 10px", boxShadow: "0 2px 8px rgba(0,0,0,0.35)", pointerEvents: "none" },
  cardTitle: { fontSize: 13, fontWeight: 700, color: C.text, marginBottom: 2, overflowWrap: "anywhere" },
  cardLine: { fontSize: 12.5, color: C.textSoft, lineHeight: 1.5, fontVariantNumeric: "tabular-nums" }
};
