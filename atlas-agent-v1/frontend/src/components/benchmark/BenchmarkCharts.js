import React, { useCallback, useRef, useState } from "react";
import { C } from "../../styles/theme";
import { BLUE, TOTAL } from "../data/units";
import { QUARTILES, quartileOf, zones } from "./quartiles";

// The Benchmarks page's charts (pages/BenchmarkPage.js), drawn from numbers the backend computed
// (backend/app/pages/bc_benchmark.py). Every chart reads against the same reference: the peer wells' quartiles. For a
// ranked metric the four zones (Q1 best … Q4) are tinted behind the marks with their labels; for a design choice the
// peers' middle half is a grey band. The peers' median is always the dashed line; the chosen operator is blue.
const PEER = "#6b7686";            // other operators' marks: a neutral grey that clears 3:1 on the panel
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
const quartileLine = q => (q ? QUARTILES[q].short : null);

// Rushmore's box chart by group: each operator's P10-P90 (whiskers), P25-P75 (box) and median (bar), ranked best first,
// numbered for a ranked metric; the quartile zones (or the peers' band) and the peers' median behind them.
//   rows: [[label, wells, p25, median, p75, isTarget, percentile, quartile, p10, p90]]; peer: { p25, p50, p75 }; better
export function OperatorRanges({ rows, peer, format, unit, better, name, height: room, mark }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const TOP = better ? 22 : 4, LABEL = Math.min(210, width * 0.36), RIGHT = 70, NUM = better ? 26 : 0;
  const ROW = room ? Math.max(18, Math.min(30, Math.floor((room - TOP - 28) / Math.max(1, rows.length)))) : 30;
  const values = rows.flatMap(r => [r[8] ?? r[2], r[9] ?? r[4]]).concat([peer.p25, peer.p75, mark]).filter(v => v != null);
  const scale = nice(Math.min(0, ...values), Math.max(...values));
  const plotW = Math.max(40, width - LABEL - RIGHT);
  const x = v => LABEL + ((Math.max(scale.lo, Math.min(scale.hi, v)) - scale.lo) / (scale.hi - scale.lo)) * plotW;
  const bottom = TOP + rows.length * ROW;
  const height = bottom + 26;
  const bands = zones(peer, scale.lo, scale.hi, better);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`Operators' ${unit}: median and middle half, ranked`}>
          {bands.length ? bands.map(z => (
            <g key={z.q}>
              <rect x={x(z.from)} y={TOP} width={Math.max(0, x(z.to) - x(z.from))} height={rows.length * ROW} fill={QUARTILES[z.q].tint} />
              {x(z.to) - x(z.from) > 22 && <text x={(x(z.from) + x(z.to)) / 2} y={TOP - 7} textAnchor="middle" fontSize="11.5"
                fontWeight="700" fill={QUARTILES[z.q].colour}>{QUARTILES[z.q].short}</text>}
            </g>
          )) : <rect x={x(peer.p25)} y={TOP} width={Math.max(1, x(peer.p75) - x(peer.p25))} height={rows.length * ROW} fill={BAND} />}
          {ticks(scale).map(t => (
            <g key={t}>
              <line x1={x(t)} x2={x(t)} y1={TOP} y2={bottom} stroke={GRID} />
              <text x={x(t)} y={bottom + 16} fill={C.muted} fontSize="11" textAnchor="middle">{format(t)}</text>
            </g>
          ))}
          <line x1={x(peer.p50)} x2={x(peer.p50)} y1={TOP} y2={bottom} stroke={TOTAL} strokeDasharray="4 3" />
          {mark != null && <line x1={x(mark)} x2={x(mark)} y1={TOP} y2={bottom} stroke={BLUE} strokeWidth="2.5" />}
          {rows.map(([raw, n, p25, med, p75, mine, pct, q, p10, p90], i) => {
            const label = mine && name ? name : raw;  // the chosen operator as the picker names it
            const y = TOP + i * ROW + ROW / 2, colour = mine ? BLUE : PEER;
            return (
              <g key={label} onPointerMove={e => setHover({ x: e.clientX, y: e.clientY, lines: [
                better ? `${i + 1}. ${label}` : label, `P50 ${format(med)} ${unit}`, `P25–P75 ${format(p25)} – ${format(p75)}`, `P10–P90 ${format(p10)} – ${format(p90)}`,
                ...(q ? [`P${pct} · ${QUARTILES[q].short}`] : []), `${n} wells`] })}>
                <rect x={0} y={TOP + i * ROW} width={width} height={ROW}
                  fill={hover?.lines[0].endsWith(label) ? "rgba(255,255,255,0.03)" : mine ? "rgba(57,135,229,0.08)" : "transparent"} />
                {better && <text x={6} y={y + 4} fill={mine ? C.text : C.muted} fontSize="12" fontWeight={mine ? 700 : 400}
                  style={{ fontVariantNumeric: "tabular-nums" }}>{i + 1}</text>}
                <text x={LABEL - 10} y={y + 4} fill={mine ? C.text : C.textSoft} fontSize="12.5" fontWeight={mine ? 700 : 400}
                  textAnchor="end">{fit(label, LABEL - 14 - NUM, mine ? 8.4 : 7.2)}</text>
                {p10 != null && <line x1={x(p10)} x2={x(p90)} y1={y} y2={y} stroke={colour} strokeWidth="1.5" />}
                {p10 != null && [p10, p90].map((v, k) => <line key={k} x1={x(v)} x2={x(v)} y1={y - 5} y2={y + 5} stroke={colour} strokeWidth="1.5" />)}
                <rect x={x(p25)} y={y - Math.min(8, ROW / 2 - 3)} width={Math.max(2, x(p75) - x(p25))} height={Math.min(16, ROW - 6)} rx="2" fill={colour}
                  fillOpacity={mine ? 0.55 : 0.35} stroke={colour} strokeWidth="1" />
                <line x1={x(med)} x2={x(med)} y1={y - 9} y2={y + 9} stroke={mine ? C.text : C.textSoft} strokeWidth="2.5" />
                <text x={x(Math.max(p90 ?? p75, med)) + 10} y={y + 4} fill={mine ? C.text : C.muted} fontSize="12"
                  fontWeight={mine ? 700 : 400}>{format(med)}{q && <tspan fill={QUARTILES[q].colour} fontWeight="700">{`  ${QUARTILES[q].short}`}</tspan>}</text>
              </g>
            );
          })}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// The operator's and the peers' median per spud year (learning curve), over the peers' middle half each year
//   years, target, peer, peerLow, peerHigh: same-length lists (null where none)
export function YearLines({ years, target, peer, peerLow = [], peerHigh = [], format, unit, label, height = 260, point }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const M = { top: 14, right: 20, bottom: 30, left: 56 };
  const values = [...target, ...peer, ...peerLow, ...peerHigh, point?.v].filter(v => v != null);
  if (!values.length) return <div ref={ref} />;
  const scale = nice(Math.min(0, ...values), Math.max(...values));
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const x = i => M.left + (years.length > 1 ? (i / (years.length - 1)) * w : w / 2);
  const y = v => M.top + h - ((v - scale.lo) / (scale.hi - scale.lo)) * h;
  const path = list => list.map((v, i) => (v == null ? null : `${x(i)},${y(v)}`)).filter(Boolean).join(" ");
  const band = years.map((_, i) => i).filter(i => peerLow[i] != null && peerHigh[i] != null);
  const area = band.length > 1
    ? [...band.map(i => `${x(i)},${y(peerHigh[i])}`), ...band.slice().reverse().map(i => `${x(i)},${y(peerLow[i])}`)].join(" ") : null;
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`${label} and peers by spud year`}
          onPointerMove={e => {
            const r = e.currentTarget.getBoundingClientRect();
            const i = Math.max(0, Math.min(years.length - 1, Math.round(((e.clientX - r.left - M.left) / w) * (years.length - 1))));
            setHover({ i, x: e.clientX, y: e.clientY, lines: [`Spud ${years[i]}`,
              `${label}: ${target[i] == null ? "no wells" : `${format(target[i])} ${unit}`}`, `Peer P50: ${format(peer[i])} ${unit}`,
              ...(peerLow[i] != null ? [`Peer P25–P75: ${format(peerLow[i])} – ${format(peerHigh[i])}`] : [])] });
          }}>
          {area && <polygon points={area} fill="rgba(211, 219, 228, 0.10)" />}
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
          {point && point.i >= 0 && <rect x={x(point.i) - 6} y={y(point.v) - 6} width="12" height="12" fill={BLUE} stroke={C.text}
            strokeWidth="2" transform={`rotate(45 ${x(point.i)} ${y(point.v)})`} />}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// The operator's wells, one bar each, sorted; for a ranked metric each bar in its quartile's colour over the tinted
// zones, else blue over the peers' band; the peers' median across them
//   wells: [{ key, label, sub, value }]; peer: { p25, p50, p75 }; better
export function WellBars({ wells, peer, format, unit, better, height = 260, focus }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const M = { top: 10, right: better ? 30 : 12, bottom: 22, left: 56 };
  const list = wells.filter(w => w.value != null).sort((a, b) => a.value - b.value);
  if (!list.length) return <div ref={ref} />;
  const scale = nice(Math.min(0, ...list.map(w => w.value)), Math.max(...list.map(w => w.value), peer.p75 ?? 0));
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const slot = w / list.length, gap = slot > 6 ? 2 : 0;
  const y = v => M.top + h - ((Math.max(scale.lo, Math.min(scale.hi, v)) - scale.lo) / (scale.hi - scale.lo)) * h;
  const bands = zones(peer, scale.lo, scale.hi, better);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`Each well's ${unit}, sorted, against the peers`}>
          {bands.length ? bands.map(z => (
            <g key={z.q}>
              <rect x={M.left} y={y(z.to)} width={w} height={Math.max(0, y(z.from) - y(z.to))} fill={QUARTILES[z.q].tint} />
              {y(z.from) - y(z.to) > 14 && <text x={M.left + w + 6} y={(y(z.from) + y(z.to)) / 2 + 4} fontSize="11.5" fontWeight="700"
                fill={QUARTILES[z.q].colour}>{QUARTILES[z.q].short}</text>}
            </g>
          )) : <rect x={M.left} y={y(peer.p75)} width={w} height={Math.max(1, y(peer.p25) - y(peer.p75))} fill={BAND} />}
          {ticks(scale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{format(t)}</text>
            </g>
          ))}
          {list.map((well, i) => {
            const q = quartileOf(well.value, peer, better);
            return (
              <rect key={well.key} x={M.left + i * slot + gap / 2} y={y(Math.max(0, well.value))} width={Math.max(1, slot - gap)}
                height={Math.max(1, Math.abs(y(0) - y(well.value)))} rx={slot > 8 ? 2 : 0}
                fill={q ? QUARTILES[q].colour : BLUE}
                opacity={focus ? (well.key === focus ? 1 : 0.25) : hover && hover.key !== well.key ? 0.6 : 1}
                stroke={well.key === focus ? C.text : "none"}
                onPointerMove={e => setHover({ key: well.key, x: e.clientX, y: e.clientY,
                                               lines: [well.label, `${format(well.value)} ${unit}`, quartileLine(q), well.sub].filter(Boolean) })} />
            );
          })}
          <line x1={M.left} x2={M.left + w} y1={y(peer.p50)} y2={y(peer.p50)} stroke={TOTAL} strokeDasharray="5 4" />
          <text x={M.left + 4} y={height - 6} fill={C.muted} fontSize="11">{list.length} wells</text>
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// Rushmore's histogram: the peer wells in bins (each bar in its quartile's colour for a ranked metric), the chosen
// operator's wells as narrower blue bars on the same scale, the peers' median dashed
//   edges: bin edges; peerCounts, ownCounts: wells per bin; peer: { p25, p50, p75 }; better
export function Histogram({ edges, peerCounts, ownCounts, peer, better, format, unit, name, height = 260, mark }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const M = { top: 10, right: 16, bottom: 30, left: 44 };
  if (!edges?.length) return <div ref={ref} />;
  const yScale = nice(0, Math.max(1, ...peerCounts));
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const lo = edges[0], hi = edges[edges.length - 1];
  const x = v => M.left + ((v - lo) / (hi - lo || 1)) * w;
  const y = v => M.top + h - (v / yScale.hi) * h;
  const slot = w / peerCounts.length;
  const xt = ticks(nice(lo, hi)).filter(v => v >= lo && v <= hi);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`Peer wells by ${unit}`}>
          {ticks(yScale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{t}</text>
            </g>
          ))}
          {xt.map(v => <text key={v} x={x(v)} y={height - 10} fill={C.muted} fontSize="11" textAnchor="middle">{format(v)}</text>)}
          {peerCounts.map((n, i) => {
            const mid = (edges[i] + edges[i + 1]) / 2, q = quartileOf(mid, peer, better);
            const bx = M.left + i * slot;
            return (
              <g key={i} onPointerMove={e => setHover({ i, x: e.clientX, y: e.clientY, lines: [
                `${format(edges[i])} – ${format(edges[i + 1])} ${unit}`, `Peers: ${n} wells`, `${name}: ${ownCounts[i]} wells`,
                quartileLine(q)].filter(Boolean) })}>
                <rect x={bx} y={M.top} width={slot} height={h} fill={hover?.i === i ? "rgba(255,255,255,0.04)" : "transparent"} />
                <rect x={bx + 1} y={y(n)} width={Math.max(1, slot - 2)} height={Math.max(0, y(0) - y(n))} rx="2"
                  fill={q ? QUARTILES[q].colour : PEER} fillOpacity="0.55" />
                {ownCounts[i] > 0 && <rect x={bx + slot * 0.3} y={y(ownCounts[i])} width={Math.max(1, slot * 0.4)}
                  height={Math.max(1, y(0) - y(ownCounts[i]))} rx="2" fill={BLUE} />}
              </g>
            );
          })}
          {peer.p50 != null && <line x1={x(peer.p50)} x2={x(peer.p50)} y1={M.top} y2={M.top + h} stroke={TOTAL} strokeDasharray="5 4" />}
          {mark != null && <line x1={x(Math.max(lo, Math.min(hi, mark)))} x2={x(Math.max(lo, Math.min(hi, mark)))} y1={M.top}
            y2={M.top + h} stroke={BLUE} strokeWidth="2.5" />}
          <line x1={M.left} x2={M.left + w} y1={y(0)} y2={y(0)} stroke={C.muted} />
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// Rushmore's cross-plot: every peer well on two metrics (grey), the chosen operator's (blue), and the P50s of the peers
// (grey dashed) and of the operator (blue dashed) on each axis
//   points: [{ key, x, y, mine, label }]; xMeta / yMeta: { label, unit, format }; medians: { peerX, peerY, ownX, ownY }
export function CrossPlot({ points, xMeta, yMeta, medians, height = 320, focus }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const M = { top: 12, right: 16, bottom: 40, left: 60 };
  const shown = points.filter(p => p.x != null && p.y != null);
  if (!shown.length) return <div ref={ref} />;
  const xs = nice(Math.min(...shown.map(p => p.x)), Math.max(...shown.map(p => p.x)));
  const ys = nice(Math.min(0, ...shown.map(p => p.y)), Math.max(...shown.map(p => p.y)));
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const x = v => M.left + ((v - xs.lo) / (xs.hi - xs.lo)) * w;
  const y = v => M.top + h - ((v - ys.lo) / (ys.hi - ys.lo)) * h;
  const order = [...shown.filter(p => !p.mine), ...shown.filter(p => p.mine && p.wa !== focus),
                 ...shown.filter(p => focus && p.wa === focus)];  // own wells on top, the picked well last
  const nearest = e => {
    const r = e.currentTarget.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
    let best = null, dist = 144;  // within 12 px
    for (const p of order) {
      const d = (x(p.x) - px) ** 2 + (y(p.y) - py) ** 2;
      if (d < dist) { dist = d; best = p; }
    }
    setHover(best && { key: best.key, x: e.clientX, y: e.clientY, lines: [best.label,
      `${xMeta.label}: ${xMeta.format(best.x)} ${xMeta.unit}`, `${yMeta.label}: ${yMeta.format(best.y)} ${yMeta.unit}`] });
  };
  const med = (v, axis, colour) => (v == null ? null : axis === "x"
    ? <line x1={x(v)} x2={x(v)} y1={M.top} y2={M.top + h} stroke={colour} strokeDasharray="5 4" />
    : <line x1={M.left} x2={M.left + w} y1={y(v)} y2={y(v)} stroke={colour} strokeDasharray="5 4" />);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`${yMeta.label} against ${xMeta.label}, every peer well`}
          onPointerMove={nearest}>
          {ticks(ys).map(t => (
            <g key={`y${t}`}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{yMeta.format(t)}</text>
            </g>
          ))}
          {ticks(xs).map(t => <text key={`x${t}`} x={x(t)} y={M.top + h + 16} fill={C.muted} fontSize="11" textAnchor="middle">{xMeta.format(t)}</text>)}
          <text x={M.left + w} y={height - 4} fill={C.textSoft} fontSize="11.5" textAnchor="end">{xMeta.label} ({xMeta.unit})</text>
          {med(medians.peerX, "x", TOTAL)}{med(medians.peerY, "y", TOTAL)}
          {med(medians.ownX, "x", BLUE)}{med(medians.ownY, "y", BLUE)}
          {order.map(p => (
            <circle key={p.key} cx={x(p.x)} cy={y(p.y)} r={focus && p.wa === focus ? 7 : p.mine ? 3.5 : 2.5}
              fill={p.mine ? BLUE : PEER} fillOpacity={focus ? (p.wa === focus ? 1 : p.mine ? 0.35 : 0.3) : p.mine ? 0.9 : 0.45}
              stroke={hover?.key === p.key || (focus && p.wa === focus) ? C.text : "none"} strokeWidth="2" />
          ))}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// Rushmore's well-count bars: wells per operator in the peer group, most first, the chosen operator in blue
//   rows: [[label, wells, isTarget]]
export function CountBars({ rows, name, height: room }) {
  const [ref, width] = useWidth();
  const ROW = room ? Math.max(16, Math.min(26, Math.floor((room - 6) / Math.max(1, rows.length)))) : 26, LABEL = Math.min(210, width * 0.36), RIGHT = 56;
  const top = Math.max(1, ...rows.map(r => r[1]));
  const plotW = Math.max(40, width - LABEL - RIGHT);
  return (
    <div ref={ref}>
      {width > 0 && (
        <svg width={width} height={rows.length * ROW + 6} role="img" aria-label="Wells per operator">
          {rows.map(([raw, n, mine], i) => {
            const label = mine && name ? name : raw, y = i * ROW + ROW / 2;
            return (
              <g key={raw}>
                <text x={LABEL - 10} y={y + 4} fill={mine ? C.text : C.textSoft} fontSize="12.5" fontWeight={mine ? 700 : 400}
                  textAnchor="end">{fit(label, LABEL - 14, mine ? 8.4 : 7.2)}</text>
                <rect x={LABEL} y={y - Math.min(8, ROW / 2 - 3)} width={Math.max(2, (n / top) * plotW)} height={Math.min(16, ROW - 6)}
                  rx="2" fill={mine ? BLUE : PEER} />
                <text x={LABEL + (n / top) * plotW + 8} y={y + 4} fill={mine ? C.text : C.muted} fontSize="12"
                  fontWeight={mine ? 700 : 400}>{n.toLocaleString()}</text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}

const s = {
  card: { position: "fixed", zIndex: 60, width: 252, background: C.header, border: `1px solid ${C.border}`, borderRadius: 8,
          padding: "8px 10px", boxShadow: "0 2px 8px rgba(0,0,0,0.35)", pointerEvents: "none" },
  cardTitle: { fontSize: 13, fontWeight: 700, color: C.text, marginBottom: 2, overflowWrap: "anywhere" },
  cardLine: { fontSize: 12.5, color: C.textSoft, lineHeight: 1.5, fontVariantNumeric: "tabular-nums" }
};
