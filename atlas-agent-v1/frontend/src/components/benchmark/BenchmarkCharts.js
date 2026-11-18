import React, { useCallback, useRef, useState } from "react";
import { C, tint } from "../../styles/theme";
import { QUARTILES, quartileOf, zones } from "./quartiles";

// The Benchmarks page's charts (pages/BenchmarkPage.js), drawn from numbers the backend computed
// (backend/app/pages/bc_benchmark.py). Every chart reads against the same reference: the peer wells' quartiles. For a
// ranked metric the four zones (Q1 best … Q4) are tinted behind the marks with their labels; for a design choice the
// peers' middle half is a grey band. The peers' median is always the dashed line. Blue is the subject: the operator,
// or, with a well picked (`mark` / `focus`), that one well (the operator's own marks then turn light grey).
// Every chart has both axes drawn and titled (xTitle, yTitle) and is exactly as tall as `height`.
const BLUE = C.subject;              // the subject: your well or operator
const TOTAL = "var(--series-total)"; // the peer P50 line
const PEER = C.peer;            // other operators' marks: a neutral grey that clears 3:1 on the panel
const OWN = C.textSoft;             // the operator's own marks while one of its wells is the subject
const BAND = tint(C.text, 8);
const GRID = C.grid;
const AXIS = C.axis;
const YT = 22;                     // px left of the plot for the turned y-axis title
const XT = 40;                     // px under the plot: tick labels and the x-axis title
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const svgStyle = { display: "block" };  // no baseline gap under the chart (it would overflow its box)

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

// The plot's frame: the y axis on its left, the x axis along its bottom, each titled
function Axes({ left, right, top, bottom, height, x, y }) {
  return (
    <g>
      <line x1={left} x2={left} y1={top} y2={bottom} stroke={AXIS} />
      <line x1={left} x2={right} y1={bottom} y2={bottom} stroke={AXIS} />
      {x && <text x={(left + right) / 2} y={height - 5} textAnchor="middle" fontSize="11.5" fill={C.textSoft}>{x}</text>}
      {y && <text transform={`translate(12 ${(top + bottom) / 2}) rotate(-90)`} textAnchor="middle" fontSize="11.5"
        fill={C.textSoft}>{y}</text>}
    </g>
  );
}

// The subject's label (e.g. "Well 18.5") in blue over a dark edge, kept inside the chart
function Tag({ x, y, width, children }) {
  const anchor = x > width - 70 ? "end" : x < 70 ? "start" : "middle";
  return (
    <text x={x} y={y} textAnchor={anchor} fontSize="12" fontWeight="700" fill={BLUE} stroke={C.surface} strokeWidth="3"
      paintOrder="stroke">{children}</text>
  );
}

// A label cut to fit `px` at about `perChar` px a character (the full name is in the hover card)
const fit = (label, px, perChar) => {
  const max = Math.max(4, Math.floor(px / perChar));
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
// the plot's left edge: room for the y title and the widest tick label
const leftFor = labels => YT + 10 + Math.max(10, ...labels.map(t => String(t).length * 6.4));

// Rushmore's box chart by group: each operator's P10-P90 (whiskers), P25-P75 (box) and median (bar), ranked best first,
// numbered for a ranked metric; the quartile zones (or the peers' band) and the peers' median behind them; a picked
// well's value as a blue line across them.
//   rows: [[label, wells, p25, median, p75, isTarget, percentile, quartile, p10, p90]]; peer: { p25, p50, p75 }; better
export function OperatorRanges({ rows, peer, format, unit, better, name, height: room, mark, markLabel, xTitle, yTitle = "Operator" }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const wellMode = mark != null;
  const ZONES = better ? 18 : 0, MARK = wellMode ? 18 : 0;
  const TOP = ZONES + MARK + 4, NUM = better ? 24 : 0, RIGHT = 76;
  const LABEL = YT + NUM + Math.min(190, Math.max(70, width * 0.28));   // the plot's left edge
  const ROW = room ? clamp(Math.floor((room - TOP - XT) / Math.max(1, rows.length)), 18, 36) : 30;
  const values = rows.flatMap(r => [r[8] ?? r[2], r[9] ?? r[4]]).concat([peer.p25, peer.p75, mark]).filter(v => v != null);
  const scale = nice(Math.min(0, ...values), Math.max(...values));
  const plotW = Math.max(40, width - LABEL - RIGHT);
  const x = v => LABEL + ((clamp(v, scale.lo, scale.hi) - scale.lo) / (scale.hi - scale.lo)) * plotW;
  const bottom = TOP + rows.length * ROW;
  const height = bottom + XT;
  const bands = zones(peer, scale.lo, scale.hi, better);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`Operators' ${unit}: P10-P90, middle half and median, ranked`}>
          {bands.length ? bands.map(z => (
            <g key={z.q}>
              <rect x={x(z.from)} y={TOP} width={Math.max(0, x(z.to) - x(z.from))} height={rows.length * ROW} fill={QUARTILES[z.q].tint} />
              {x(z.to) - x(z.from) > 34 && <text x={(x(z.from) + x(z.to)) / 2} y={13} textAnchor="middle" fontSize="11.5"
                fontWeight="700" fill={QUARTILES[z.q].colour}>{QUARTILES[z.q].short}</text>}
            </g>
          )) : <rect x={x(peer.p25)} y={TOP} width={Math.max(1, x(peer.p75) - x(peer.p25))} height={rows.length * ROW} fill={BAND} />}
          {ticks(scale).map(t => (
            <g key={t}>
              <line x1={x(t)} x2={x(t)} y1={TOP} y2={bottom} stroke={GRID} />
              <text x={x(t)} y={bottom + 15} fill={C.muted} fontSize="11" textAnchor="middle">{format(t)}</text>
            </g>
          ))}
          <Axes left={LABEL} right={LABEL + plotW} top={TOP} bottom={bottom} height={height} x={xTitle} y={yTitle} />
          <line x1={x(peer.p50)} x2={x(peer.p50)} y1={TOP} y2={bottom} stroke={TOTAL} strokeDasharray="4 3" />
          {rows.map(([raw, n, p25, med, p75, mine, pct, q, p10, p90], i) => {
            const label = mine && name ? name : raw;  // the chosen operator as the picker names it
            const y = TOP + i * ROW + ROW / 2, colour = mine ? (wellMode ? OWN : BLUE) : PEER;
            return (
              <g key={label} onPointerMove={e => setHover({ x: e.clientX, y: e.clientY, lines: [
                better ? `${i + 1}. ${label}` : label, `P50 ${format(med)} ${unit}`, `P25–P75 ${format(p25)} – ${format(p75)}`, `P10–P90 ${format(p10)} – ${format(p90)}`,
                ...(q ? [`P${pct} · ${QUARTILES[q].short}`] : []), `${n} wells`] })}>
                <rect x={YT} y={TOP + i * ROW} width={width - YT} height={ROW}
                  fill={hover?.lines[0].endsWith(label) ? C.hover : mine ? tint(C.text, 5) : "transparent"} />
                {better && <text x={YT + 2} y={y + 4} fill={mine ? C.text : C.muted} fontSize="12" fontWeight={mine ? 700 : 400}
                  style={{ fontVariantNumeric: "tabular-nums" }}>{i + 1}</text>}
                <text x={LABEL - 8} y={y + 4} fill={mine ? C.text : C.textSoft} fontSize="12.5" fontWeight={mine ? 700 : 400}
                  textAnchor="end">{fit(label, LABEL - 12 - NUM - YT, mine ? 8.4 : 7.2)}</text>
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
          {wellMode && (
            <g pointerEvents="none">
              <line x1={x(mark)} x2={x(mark)} y1={TOP - 2} y2={bottom} stroke={BLUE} strokeWidth="2.5" />
              <Tag x={x(mark)} y={ZONES + 14} width={width}>{markLabel}</Tag>
            </g>
          )}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// The operator's and the peers' median per spud year (learning curve), over the peers' middle half each year; a picked
// well as one labelled point at its spud year
//   years, target, peer, peerLow, peerHigh: same-length lists (null where none); point: { i, v }
export function YearLines({ years, target, peer, peerLow = [], peerHigh = [], format, unit, label, height = 260, point, markLabel,
                            xTitle = "Spud year", yTitle }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const values = [...target, ...peer, ...peerLow, ...peerHigh, point?.v].filter(v => v != null);
  if (!values.length) return <div ref={ref} />;
  const scale = nice(Math.min(0, ...values), Math.max(...values));
  const M = { top: 14, right: 24, bottom: XT, left: leftFor(ticks(scale).map(format)) };
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const x = i => M.left + (years.length > 1 ? (i / (years.length - 1)) * w : w / 2);
  const y = v => M.top + h - ((v - scale.lo) / (scale.hi - scale.lo)) * h;
  const path = list => list.map((v, i) => (v == null ? null : `${x(i)},${y(v)}`)).filter(Boolean).join(" ");
  const band = years.map((_, i) => i).filter(i => peerLow[i] != null && peerHigh[i] != null);
  const area = band.length > 1
    ? [...band.map(i => `${x(i)},${y(peerHigh[i])}`), ...band.slice().reverse().map(i => `${x(i)},${y(peerLow[i])}`)].join(" ") : null;
  const shown = point && point.i >= 0;
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`${label} and peers by spud year`}
          onPointerMove={e => {
            const r = e.currentTarget.getBoundingClientRect();
            const i = clamp(Math.round(((e.clientX - r.left - M.left) / w) * (years.length - 1)), 0, years.length - 1);
            setHover({ i, x: e.clientX, y: e.clientY, lines: [`Spud ${years[i]}`,
              ...(target.length ? [`${label}: ${target[i] == null ? "no wells" : `${format(target[i])} ${unit}`}`] : []),
              ...(shown && point.i === i ? [`${markLabel} ${unit}`] : []),
              `Peer P50: ${format(peer[i])} ${unit}`,
              ...(peerLow[i] != null ? [`Peer P25–P75: ${format(peerLow[i])} – ${format(peerHigh[i])}`] : [])] });
          }}>
          {area && <polygon points={area} fill={tint(C.text, 10)} />}
          {ticks(scale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{format(t)}</text>
            </g>
          ))}
          {years.map((yr, i) => (years.length <= 12 || i % 2 === 0) && (
            <text key={yr} x={x(i)} y={M.top + h + 15} fill={C.muted} fontSize="11" textAnchor="middle">{yr}</text>))}
          <Axes left={M.left} right={M.left + w} top={M.top} bottom={M.top + h} height={height} x={xTitle} y={yTitle} />
          {hover && <line x1={x(hover.i)} x2={x(hover.i)} y1={M.top} y2={M.top + h} stroke={C.muted} strokeDasharray="2 3" />}
          <polyline points={path(peer)} fill="none" stroke={TOTAL} strokeWidth="2" strokeDasharray="5 4" />
          <polyline points={path(target)} fill="none" stroke={BLUE} strokeWidth="2" />
          {target.map((v, i) => v != null && <circle key={i} cx={x(i)} cy={y(v)} r="4" fill={BLUE} stroke={C.surface} strokeWidth="2" />)}
          {shown && (
            <g pointerEvents="none">
              <line x1={x(point.i)} x2={x(point.i)} y1={M.top} y2={M.top + h} stroke={BLUE} strokeOpacity="0.45" strokeDasharray="2 3" />
              <rect x={x(point.i) - 6} y={y(point.v) - 6} width="12" height="12" fill={BLUE} stroke={C.text} strokeWidth="2"
                transform={`rotate(45 ${x(point.i)} ${y(point.v)})`} />
              <Tag x={x(point.i) + (x(point.i) < 70 ? 12 : 0)} y={Math.max(12, y(point.v) - 14)} width={width}>{markLabel}</Tag>
            </g>
          )}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// The operator's wells, one bar each, sorted; for a ranked metric each bar in its quartile's colour over the tinted
// zones, else blue over the peers' band; the peers' median across them; a picked well's bar outlined and labelled
//   wells: [{ key, label, sub, value }]; peer: { p25, p50, p75 }; better
export function WellBars({ wells, peer, format, unit, better, height = 260, focus, markLabel, xTitle, yTitle }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const list = wells.filter(w => w.value != null).sort((a, b) => a.value - b.value);
  if (!list.length) return <div ref={ref} />;
  const scale = nice(Math.min(0, ...list.map(w => w.value)), Math.max(...list.map(w => w.value), peer.p75 ?? 0));
  const M = { top: focus ? 24 : 10, right: better ? 58 : 14, bottom: XT, left: leftFor(ticks(scale).map(format)) };
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const slot = w / list.length, gap = slot > 6 ? 2 : 0;
  const y = v => M.top + h - ((clamp(v, scale.lo, scale.hi) - scale.lo) / (scale.hi - scale.lo)) * h;
  const bands = zones(peer, scale.lo, scale.hi, better);
  const at = list.findIndex(well => well.key === focus);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`Each well's ${unit}, sorted, against the peers`}>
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
            const q = quartileOf(well.value, peer, better), picked = well.key === focus;
            return (
              <rect key={well.key} x={M.left + i * slot + gap / 2} y={y(Math.max(0, well.value))} width={Math.max(picked ? 3 : 1, slot - gap)}
                height={Math.max(1, Math.abs(y(0) - y(well.value)))} rx={slot > 8 ? 2 : 0}
                fill={q ? QUARTILES[q].colour : BLUE}
                opacity={focus ? (picked ? 1 : 0.45) : hover && hover.key !== well.key ? 0.6 : 1}
                stroke={picked ? C.text : "none"} strokeWidth="1.5"
                onPointerMove={e => setHover({ key: well.key, x: e.clientX, y: e.clientY,
                                               lines: [well.label, `${format(well.value)} ${unit}`, `${i + 1} of ${list.length}`,
                                                       quartileLine(q), well.sub].filter(Boolean) })} />
            );
          })}
          <line x1={M.left} x2={M.left + w} y1={y(peer.p50)} y2={y(peer.p50)} stroke={TOTAL} strokeDasharray="5 4" />
          <Axes left={M.left} right={M.left + w} top={M.top} bottom={M.top + h} height={height} x={xTitle} y={yTitle} />
          <text x={M.left} y={M.top + h + 15} fill={C.muted} fontSize="11">1</text>
          <text x={M.left + w} y={M.top + h + 15} fill={C.muted} fontSize="11" textAnchor="end">{list.length}</text>
          {at >= 0 && <Tag x={M.left + (at + 0.5) * slot} y={Math.max(14, y(Math.max(0, list[at].value)) - 8)} width={width}>{markLabel}</Tag>}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// Rushmore's histogram: the peer wells in bins (each bar in its quartile's colour for a ranked metric), the chosen
// operator's wells as narrower blue bars on the same scale, the peers' median dashed; a picked well as a labelled line
//   edges: bin edges; peerCounts, ownCounts: wells per bin; peer: { p25, p50, p75 }; better
export function Histogram({ edges, peerCounts, ownCounts, peer, better, format, unit, name, height = 260, mark, markLabel,
                            xTitle, yTitle = "Wells" }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  if (!edges?.length) return <div ref={ref} />;
  const yScale = nice(0, Math.max(1, ...peerCounts));
  const M = { top: mark != null ? 24 : 10, right: 18, bottom: XT, left: leftFor(ticks(yScale).map(t => t.toLocaleString())) };
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const lo = edges[0], hi = edges[edges.length - 1];
  const x = v => M.left + ((v - lo) / (hi - lo || 1)) * w;
  const y = v => M.top + h - (v / yScale.hi) * h;
  const slot = w / peerCounts.length;
  const xt = ticks(nice(lo, hi)).filter(v => v >= lo && v <= hi);
  const own = ownCounts.some(n => n > 0);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`Peer wells by ${unit}`}>
          {ticks(yScale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{t.toLocaleString()}</text>
            </g>
          ))}
          {xt.map(v => <text key={v} x={x(v)} y={M.top + h + 15} fill={C.muted} fontSize="11" textAnchor="middle">{format(v)}</text>)}
          {peerCounts.map((n, i) => {
            const mid = (edges[i] + edges[i + 1]) / 2, q = quartileOf(mid, peer, better);
            const bx = M.left + i * slot;
            return (
              <g key={i} onPointerMove={e => setHover({ i, x: e.clientX, y: e.clientY, lines: [
                `${format(edges[i])} – ${format(edges[i + 1])} ${unit}`, `Peers: ${n} wells`, ...(own ? [`${name}: ${ownCounts[i]} wells`] : []),
                quartileLine(q)].filter(Boolean) })}>
                <rect x={bx} y={M.top} width={slot} height={h} fill={hover?.i === i ? C.hover : "transparent"} />
                <rect x={bx + 1} y={y(n)} width={Math.max(1, slot - 2)} height={Math.max(0, y(0) - y(n))} rx="2"
                  fill={q ? QUARTILES[q].colour : PEER} fillOpacity="0.55" />
                {ownCounts[i] > 0 && <rect x={bx + slot * 0.3} y={y(ownCounts[i])} width={Math.max(1, slot * 0.4)}
                  height={Math.max(1, y(0) - y(ownCounts[i]))} rx="2" fill={BLUE} />}
              </g>
            );
          })}
          {peer.p50 != null && <line x1={x(peer.p50)} x2={x(peer.p50)} y1={M.top} y2={M.top + h} stroke={TOTAL} strokeDasharray="5 4" />}
          <Axes left={M.left} right={M.left + w} top={M.top} bottom={M.top + h} height={height} x={xTitle} y={yTitle} />
          {mark != null && (
            <g pointerEvents="none">
              <line x1={x(clamp(mark, lo, hi))} x2={x(clamp(mark, lo, hi))} y1={M.top - 4} y2={M.top + h} stroke={BLUE} strokeWidth="2.5" />
              <Tag x={x(clamp(mark, lo, hi))} y={14} width={width}>{markLabel}</Tag>
            </g>
          )}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// Rushmore's cross-plot: every peer well on two metrics (grey), the chosen operator's (blue), and the P50s of the peers
// (grey dashed) and of the operator (blue dashed) on each axis; a picked well large and labelled
//   points: [{ key, x, y, mine, label }]; xMeta / yMeta: { label, unit, format }; medians: { peerX, peerY, ownX, ownY }
export function CrossPlot({ points, xMeta, yMeta, medians, height = 320, focus, markLabel = "Well" }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const shown = points.filter(p => p.x != null && p.y != null);
  if (!shown.length) return <div ref={ref} />;
  const xs = nice(Math.min(...shown.map(p => p.x)), Math.max(...shown.map(p => p.x)));
  const ys = nice(Math.min(0, ...shown.map(p => p.y)), Math.max(...shown.map(p => p.y)));
  const M = { top: 12, right: 20, bottom: XT, left: leftFor(ticks(ys).map(yMeta.format)) };
  const w = Math.max(60, width - M.left - M.right), h = height - M.top - M.bottom;
  const x = v => M.left + ((v - xs.lo) / (xs.hi - xs.lo)) * w;
  const y = v => M.top + h - ((v - ys.lo) / (ys.hi - ys.lo)) * h;
  const picked = focus ? shown.find(p => p.wa === focus) : null;
  const order = [...shown.filter(p => !p.mine), ...shown.filter(p => p.mine && p !== picked), ...(picked ? [picked] : [])];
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
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`${yMeta.label} against ${xMeta.label}, every peer well`}
          onPointerMove={nearest}>
          {ticks(ys).map(t => (
            <g key={`y${t}`}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{yMeta.format(t)}</text>
            </g>
          ))}
          {ticks(xs).map(t => <text key={`x${t}`} x={x(t)} y={M.top + h + 15} fill={C.muted} fontSize="11" textAnchor="middle">{xMeta.format(t)}</text>)}
          <Axes left={M.left} right={M.left + w} top={M.top} bottom={M.top + h} height={height}
            x={`${xMeta.label} (${xMeta.unit})`} y={`${yMeta.label} (${yMeta.unit})`} />
          {med(medians.peerX, "x", TOTAL)}{med(medians.peerY, "y", TOTAL)}
          {med(medians.ownX, "x", BLUE)}{med(medians.ownY, "y", BLUE)}
          {order.map(p => (
            <circle key={p.key} cx={x(p.x)} cy={y(p.y)} r={p === picked ? 7 : p.mine ? 3.5 : 2.5}
              fill={p.mine ? (picked && p !== picked ? OWN : BLUE) : PEER}
              fillOpacity={picked ? (p === picked ? 1 : 0.35) : p.mine ? 0.9 : 0.45}
              stroke={hover?.key === p.key || p === picked ? C.text : "none"} strokeWidth="2" />
          ))}
          {picked && <Tag x={x(picked.x) + 12} y={Math.max(12, y(picked.y) - 10)} width={width}>{markLabel}</Tag>}
        </svg>
      )}
      <Card at={hover} />
    </div>
  );
}

// Rushmore's well-count bars: wells per operator in the peer group, most first, the chosen operator in blue
//   rows: [[label, wells, isTarget]]
export function CountBars({ rows, name, height: room, xTitle = "Wells", yTitle = "Operator" }) {
  const [ref, width] = useWidth();
  const ROW = room ? clamp(Math.floor((room - XT - 6) / Math.max(1, rows.length)), 16, 32) : 26;
  const LABEL = YT + Math.min(190, Math.max(70, width * 0.28)), RIGHT = 56;
  const scale = nice(0, Math.max(1, ...rows.map(r => r[1])));
  const plotW = Math.max(40, width - LABEL - RIGHT);
  const x = v => LABEL + (v / scale.hi) * plotW;
  const top = 6, bottom = top + rows.length * ROW, height = bottom + XT;
  return (
    <div ref={ref}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label="Wells per operator">
          {ticks(scale).map(t => (
            <g key={t}>
              <line x1={x(t)} x2={x(t)} y1={top} y2={bottom} stroke={GRID} />
              <text x={x(t)} y={bottom + 15} fill={C.muted} fontSize="11" textAnchor="middle">{t.toLocaleString()}</text>
            </g>
          ))}
          <Axes left={LABEL} right={LABEL + plotW} top={top} bottom={bottom} height={height} x={xTitle} y={yTitle} />
          {rows.map(([raw, n, mine], i) => {
            const label = mine && name ? name : raw, y = top + i * ROW + ROW / 2;
            return (
              <g key={raw}>
                <text x={LABEL - 8} y={y + 4} fill={mine ? C.text : C.textSoft} fontSize="12.5" fontWeight={mine ? 700 : 400}
                  textAnchor="end">{fit(label, LABEL - 12 - YT, mine ? 8.4 : 7.2)}</text>
                <rect x={LABEL + 1} y={y - Math.min(8, ROW / 2 - 3)} width={Math.max(2, x(n) - LABEL - 1)} height={Math.min(16, ROW - 6)}
                  rx="2" fill={mine ? BLUE : PEER} />
                <text x={x(n) + 8} y={y + 4} fill={mine ? C.text : C.muted} fontSize="12"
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
  card: { position: "fixed", zIndex: 60, width: 252, background: C.surface, border: `1px solid ${C.line}`, borderRadius: 8,
          padding: "8px 10px", boxShadow: C.shadowFloat, pointerEvents: "none" },
  cardTitle: { fontSize: 13, fontWeight: 700, color: C.text, marginBottom: 2, overflowWrap: "anywhere" },
  cardLine: { fontSize: 12.5, color: C.textSoft, lineHeight: 1.5, fontVariantNumeric: "tabular-nums" }
};
