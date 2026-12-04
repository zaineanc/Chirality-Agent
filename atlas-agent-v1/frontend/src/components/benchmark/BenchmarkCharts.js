import React, { useCallback, useRef, useState } from "react";
import { C, tint } from "../../styles/theme";
import { QUARTILES, quartileOf, zones } from "./quartiles";
import { niceScale, tickCount, labelGap, ticksOf, minorTicksOf } from "./scale";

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

// The plot's frame: the y axis on its left, the x axis along its bottom, each titled, with tick marks outside the plot
// (labelled ticks 5 px long, minor ones 3 px). xTicks / yTicks: { major: [px], minor: [px] }
function Axes({ left, right, top, bottom, height, x, y, xTicks = NO_TICKS, yTicks = NO_TICKS }) {
  return (
    <g>
      <line x1={left} x2={left} y1={top} y2={bottom} stroke={AXIS} />
      <line x1={left} x2={right} y1={bottom} y2={bottom} stroke={AXIS} />
      {xTicks.major.map(px => <line key={`xM${px}`} x1={px} x2={px} y1={bottom} y2={bottom + 5} stroke={AXIS} />)}
      {xTicks.minor.map(px => <line key={`xm${px}`} x1={px} x2={px} y1={bottom} y2={bottom + 3} stroke={AXIS} />)}
      {yTicks.major.map(px => <line key={`yM${px}`} x1={left - 5} x2={left} y1={px} y2={px} stroke={AXIS} />)}
      {yTicks.minor.map(px => <line key={`ym${px}`} x1={left - 3} x2={left} y1={px} y2={px} stroke={AXIS} />)}
      {x && <text x={(left + right) / 2} y={height - 5} textAnchor="middle" fontSize="11.5" fill={C.textSoft}>{x}</text>}
      {y && <text transform={`translate(12 ${(top + bottom) / 2}) rotate(-90)`} textAnchor="middle" fontSize="11.5"
        fill={C.textSoft}>{y}</text>}
    </g>
  );
}

// A chart's x axis as its own strip that sticks to the bottom of the box scrolling the chart (the Benchmarks stage, a
// Dashboard tile), so the scale stays in view while many rows scroll past (user: "make the axis pinned"). When the chart
// fits, it sits right under the plot and looks the same as an axis drawn in the plot. Its background is the frame's, so
// rows scrolling under it are hidden.
//   left, right: the plot's edges; ticks: [{ px, label }]; minor: [px]; title: the axis title
function PinnedXAxis({ width, left, right, ticks, minor, title }) {
  return (
    <svg width={width} height={XT} style={s.pinnedAxis} aria-hidden="true">
      <line x1={left} x2={right} y1={0.5} y2={0.5} stroke={AXIS} />
      {ticks.map(t => (
        <g key={t.px}>
          <line x1={t.px} x2={t.px} y1={0} y2={5} stroke={AXIS} />
          <text x={t.px} y={TICK_LABEL} fill={C.muted} fontSize="11" textAnchor="middle">{t.label}</text>
        </g>
      ))}
      {minor.map(px => <line key={`m${px}`} x1={px} x2={px} y1={0} y2={3} stroke={AXIS} />)}
      {title && <text x={(left + right) / 2} y={XT - 5} textAnchor="middle" fontSize="11.5" fill={C.textSoft}>{title}</text>}
    </svg>
  );
}

// The subject's label (e.g. "Well 18.5") in blue over a dark edge, kept inside the chart
function Tag({ x, y, width, children }) {
  // near either edge the label is anchored on that side so it stays inside
  let anchor = "middle";
  if (x > width - 70) anchor = "end";
  else if (x < 70) anchor = "start";
  return (
    <text x={x} y={y} textAnchor={anchor} fontSize="12" fontWeight="700" fill={BLUE} stroke={C.surface} strokeWidth="3"
      paintOrder="stroke">{children}</text>
  );
}

// A label cut to fit `px` at about `perChar` px a character (the full name is in the hover card)
const fit = (label, px, perChar) => {
  const max = Math.max(4, Math.floor(px / perChar));
  if (label.length > max) return `${label.slice(0, max - 1)}…`;
  return label;
};

const NO_TICKS = { major: [], minor: [] };
const TICK_LABEL = 17;             // px below the x axis to a tick label's baseline (clear of the 5 px tick mark)
const Y_GAP = 34;                  // px a vertical axis needs per labelled tick
// The tick marks for a scale on an axis: `at` maps a value to px; minor ticks only inside [lo, hi] when given
const tickMarks = (scale, at, lo = -Infinity, hi = Infinity) => {
  const inside = v => v >= lo && v <= hi;
  return { major: ticksOf(scale).filter(inside).map(at), minor: minorTicksOf(scale).filter(inside).map(at) };
};
// a hover card's quartile line (none for a design choice)
const quartileLine = q => {
  if (!q) return null;
  return QUARTILES[q].short;
};
// An operator row's label: the chosen operator (mine) as the picker names it, the others as given
const rowLabel = (raw, mine, name) => {
  if (mine && name) return name;
  return raw;
};
// An operator row's text: the chosen operator bold in the main text colour, the others softer.
// label: the name's colour; figure: the value's colour; perChar: px a character for fit()
const rowLook = mine => {
  if (mine) return { label: C.text, figure: C.text, weight: 700, perChar: 8.4 };
  return { label: C.textSoft, figure: C.muted, weight: 400, perChar: 7.2 };
};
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
  // above the plot: a line for the quartile labels (a ranked metric) and one for the picked well's label;
  // a ranked metric also numbers its rows (NUM: that column's width)
  let ZONES = 0, NUM = 0, MARK = 0;
  if (better) {
    ZONES = 18;
    NUM = 24;
  }
  if (wellMode) MARK = 18;
  const TOP = ZONES + MARK + 4, RIGHT = 76;
  const LABEL = YT + NUM + Math.min(190, Math.max(70, width * 0.28));   // the plot's left edge
  // the rows share the room given, 18-72 px each; the box, whiskers and median grow with the row (BH: half the box)
  let ROW = 30;
  if (room) ROW = clamp(Math.floor((room - TOP - XT) / Math.max(1, rows.length)), 18, 72);
  const BH = clamp(Math.round(ROW * 0.3), 6, 14);
  const values = rows.flatMap(r => [r[8] ?? r[2], r[9] ?? r[4]]).concat([peer.p25, peer.p75, mark]).filter(v => v != null);
  const plotW = Math.max(40, width - LABEL - RIGHT);
  const low = Math.min(0, ...values), high = Math.max(...values);
  const scale = niceScale(low, high, tickCount(plotW, labelGap([format(low), format(high)])));
  const x = v => LABEL + ((clamp(v, scale.lo, scale.hi) - scale.lo) / (scale.hi - scale.lo)) * plotW;
  const bottom = TOP + rows.length * ROW;  // the plot svg's height; the pinned x axis (XT) goes under it
  const bands = zones(peer, scale.lo, scale.hi, better);
  // behind the rows: the quartile zones (labelled where wide enough) for a ranked metric, else the peers' middle half
  let backdrop;
  if (bands.length) {
    backdrop = bands.map(z => (
      <g key={z.q}>
        <rect x={x(z.from)} y={TOP} width={Math.max(0, x(z.to) - x(z.from))} height={rows.length * ROW}
          fill={QUARTILES[z.q].tint} />
        {x(z.to) - x(z.from) > 34 && <text x={(x(z.from) + x(z.to)) / 2} y={13} textAnchor="middle" fontSize="11.5"
          fontWeight="700" fill={QUARTILES[z.q].colour}>{QUARTILES[z.q].short}</text>}
      </g>
    ));
  } else {
    backdrop = <rect x={x(peer.p25)} y={TOP} width={Math.max(1, x(peer.p75) - x(peer.p25))} height={rows.length * ROW}
      fill={BAND} />;
  }
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={bottom} style={svgStyle} role="img" aria-label={`Operators' ${unit}: P10-P90, middle half and median, ranked`}>
          {backdrop}
          {ticksOf(scale).map(t => <line key={t} x1={x(t)} x2={x(t)} y1={TOP} y2={bottom} stroke={GRID} />)}
          <Axes left={LABEL} right={LABEL + plotW} top={TOP} bottom={bottom} height={bottom} y={yTitle} />
          <line x1={x(peer.p50)} x2={x(peer.p50)} y1={TOP} y2={bottom} stroke={TOTAL} strokeDasharray="4 3" />
          {rows.map(([raw, n, p25, med, p75, mine, pct, q, p10, p90], i) => {
            const label = rowLabel(raw, mine, name);
            const look = rowLook(mine);
            const y = TOP + i * ROW + ROW / 2;
            // the chosen operator in blue, or light grey while one of its wells is the subject
            let colour = PEER;
            let boxOpacity = 0.35;
            if (mine) {
              colour = BLUE;
              if (wellMode) colour = OWN;
              boxOpacity = 0.55;
            }
            // the hovered row is highlighted (its card's title ends with the label), the chosen operator's shaded
            let rowFill = "transparent";
            if (hover?.lines[0].endsWith(label)) rowFill = C.hover;
            else if (mine) rowFill = tint(C.text, 5);
            const onMove = e => {
              let title = label;
              if (better) title = `${i + 1}. ${label}`;
              const lines = [title, `P50 ${format(med)} ${unit}`, `P25–P75 ${format(p25)} – ${format(p75)}`,
                `P10–P90 ${format(p10)} – ${format(p90)}`];
              if (q) lines.push(`P${pct} · ${QUARTILES[q].short}`);
              lines.push(`${n} wells`);
              setHover({ x: e.clientX, y: e.clientY, lines });
            };
            return (
              <g key={label} onPointerMove={onMove}>
                <rect x={YT} y={TOP + i * ROW} width={width - YT} height={ROW} fill={rowFill} />
                {better && <text x={YT + 2} y={y + 4} fill={look.figure} fontSize="12" fontWeight={look.weight}
                  style={{ fontVariantNumeric: "tabular-nums" }}>{i + 1}</text>}
                <text x={LABEL - 8} y={y + 4} fill={look.label} fontSize="12.5" fontWeight={look.weight}
                  textAnchor="end">{fit(label, LABEL - 12 - NUM - YT, look.perChar)}</text>
                {p10 != null && <line x1={x(p10)} x2={x(p90)} y1={y} y2={y} stroke={colour} strokeWidth="1.5" />}
                {p10 != null && [p10, p90].map((v, k) => <line key={k} x1={x(v)} x2={x(v)} y1={y - BH + 2} y2={y + BH - 2} stroke={colour} strokeWidth="1.5" />)}
                <rect x={x(p25)} y={y - BH} width={Math.max(2, x(p75) - x(p25))} height={BH * 2} rx="2" fill={colour}
                  fillOpacity={boxOpacity} stroke={colour} strokeWidth="1" />
                <line x1={x(med)} x2={x(med)} y1={y - BH - 1} y2={y + BH + 1} stroke={look.label} strokeWidth="2.5" />
                <text x={x(Math.max(p90 ?? p75, med)) + 10} y={y + 4} fill={look.figure} fontSize="12"
                  fontWeight={look.weight}>
                  {format(med)}
                  {q && <tspan fill={QUARTILES[q].colour} fontWeight="700">{`  ${QUARTILES[q].short}`}</tspan>}
                </text>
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
      {width > 0 && (
        <PinnedXAxis width={width} left={LABEL} right={LABEL + plotW} title={xTitle}
          ticks={ticksOf(scale).map(t => ({ px: x(t), label: format(t) }))} minor={minorTicksOf(scale).map(x)} />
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
  const plotH = height - 14 - XT;
  // a line over the years reads by its shape: the axis spans the values, not from zero
  const scale = niceScale(Math.min(...values), Math.max(...values), tickCount(plotH, Y_GAP));
  const M = { top: 14, right: 24, bottom: XT, left: leftFor(ticksOf(scale).map(format)) };
  const w = Math.max(60, width - M.left - M.right), h = plotH;
  // every year gets a tick mark; labels every 1, 2, 5 or 10 years, whichever first leaves room for "2026"
  const perYear = w / Math.max(1, years.length - 1);
  const every = [1, 2, 5, 10].find(k => perYear * k >= labelGap(["2026"])) || 10;
  // a single year sits mid-plot
  const x = i => {
    if (years.length > 1) return M.left + (i / (years.length - 1)) * w;
    return M.left + w / 2;
  };
  const y = v => M.top + h - ((v - scale.lo) / (scale.hi - scale.lo)) * h;
  // a line's points, skipping the years without a value
  const path = list => list.map((v, i) => {
    if (v == null) return null;
    return `${x(i)},${y(v)}`;
  }).filter(Boolean).join(" ");
  const band = years.map((_, i) => i).filter(i => peerLow[i] != null && peerHigh[i] != null);
  // the peers' P25-P75 band as one polygon: along the P75s, then back along the P25s
  let area = null;
  if (band.length > 1) {
    const upper = band.map(i => `${x(i)},${y(peerHigh[i])}`);
    const lower = band.slice().reverse().map(i => `${x(i)},${y(peerLow[i])}`);
    area = [...upper, ...lower].join(" ");
  }
  const shown = point && point.i >= 0;
  // the picked well's label: moved right, clear of the axis, near the left edge
  let tagX = 0;
  if (shown) {
    tagX = x(point.i);
    if (tagX < 70) tagX += 12;
  }
  // the hover card for the spud year under the pointer
  const onMove = e => {
    const r = e.currentTarget.getBoundingClientRect();
    const i = clamp(Math.round(((e.clientX - r.left - M.left) / w) * (years.length - 1)), 0, years.length - 1);
    const lines = [`Spud ${years[i]}`];
    if (target.length) {
      let own = "no wells";
      if (target[i] != null) own = `${format(target[i])} ${unit}`;
      lines.push(`${label}: ${own}`);
    }
    if (shown && point.i === i) lines.push(`${markLabel} ${unit}`);
    lines.push(`Peer P50: ${format(peer[i])} ${unit}`);
    if (peerLow[i] != null) lines.push(`Peer P25–P75: ${format(peerLow[i])} – ${format(peerHigh[i])}`);
    setHover({ i, x: e.clientX, y: e.clientY, lines });
  };
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`${label} and peers by spud year`}
          onPointerMove={onMove}>
          {area && <polygon points={area} fill={tint(C.text, 10)} />}
          {ticksOf(scale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{format(t)}</text>
            </g>
          ))}
          {years.map((yr, i) => yr % every === 0 && (
            <text key={yr} x={x(i)} y={M.top + h + TICK_LABEL} fill={C.muted} fontSize="11" textAnchor="middle">{yr}</text>))}
          <Axes left={M.left} right={M.left + w} top={M.top} bottom={M.top + h} height={height} x={xTitle} y={yTitle}
            xTicks={{ major: years.map((yr, i) => yr % every === 0 && x(i)).filter(v => v !== false),
                      minor: years.map((yr, i) => yr % every !== 0 && x(i)).filter(v => v !== false) }}
            yTicks={tickMarks(scale, y)} />
          {hover && <line x1={x(hover.i)} x2={x(hover.i)} y1={M.top} y2={M.top + h} stroke={C.muted} strokeDasharray="2 3" />}
          <polyline points={path(peer)} fill="none" stroke={TOTAL} strokeWidth="2" strokeDasharray="5 4" />
          <polyline points={path(target)} fill="none" stroke={BLUE} strokeWidth="2" />
          {target.map((v, i) => v != null && <circle key={i} cx={x(i)} cy={y(v)} r="4" fill={BLUE} stroke={C.surface} strokeWidth="2" />)}
          {shown && (
            <g pointerEvents="none">
              <line x1={x(point.i)} x2={x(point.i)} y1={M.top} y2={M.top + h} stroke={BLUE} strokeOpacity="0.45" strokeDasharray="2 3" />
              <rect x={x(point.i) - 6} y={y(point.v) - 6} width="12" height="12" fill={BLUE} stroke={C.text} strokeWidth="2"
                transform={`rotate(45 ${x(point.i)} ${y(point.v)})`} />
              <Tag x={tagX} y={Math.max(12, y(point.v) - 14)} width={width}>{markLabel}</Tag>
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
  // room above for the picked well's label, and right of the plot for the quartile labels
  let top = 10, right = 14;
  if (focus) top = 24;
  if (better) right = 58;
  const plotH = height - top - XT;
  const scale = niceScale(Math.min(0, ...list.map(w => w.value)), Math.max(...list.map(w => w.value), peer.p75 ?? 0),
    tickCount(plotH, Y_GAP));
  const M = { top, right, bottom: XT, left: leftFor(ticksOf(scale).map(format)) };
  const w = Math.max(60, width - M.left - M.right), h = plotH;
  const slot = w / list.length;
  // the well-count axis: well 1, then round numbers as far apart as the labels allow, each under its bar's centre
  const barX = n => M.left + (n - 0.5) * slot;
  const countScale = niceScale(1, list.length, tickCount(w, labelGap([list.length])));
  const counted = [1, ...ticksOf(countScale).filter(n => n > 1 && n <= list.length)]
    .filter((n, k, all) => k === 0 || barX(n) - barX(all[0]) >= labelGap([list.length]));
  const countMinor = minorTicksOf(countScale).filter(n => n >= 1 && n <= list.length && Number.isInteger(n));
  // bars wide enough get a gap between them and rounded corners
  let gap = 0, barRx = 0;
  if (slot > 6) gap = 2;
  if (slot > 8) barRx = 2;
  const y = v => M.top + h - ((clamp(v, scale.lo, scale.hi) - scale.lo) / (scale.hi - scale.lo)) * h;
  const bands = zones(peer, scale.lo, scale.hi, better);
  const at = list.findIndex(well => well.key === focus);
  // behind the bars: the quartile zones (labelled where tall enough) for a ranked metric, else the peers' middle half
  let backdrop;
  if (bands.length) {
    backdrop = bands.map(z => (
      <g key={z.q}>
        <rect x={M.left} y={y(z.to)} width={w} height={Math.max(0, y(z.from) - y(z.to))} fill={QUARTILES[z.q].tint} />
        {y(z.from) - y(z.to) > 14 && <text x={M.left + w + 6} y={(y(z.from) + y(z.to)) / 2 + 4} fontSize="11.5"
          fontWeight="700" fill={QUARTILES[z.q].colour}>{QUARTILES[z.q].short}</text>}
      </g>
    ));
  } else {
    backdrop = <rect x={M.left} y={y(peer.p75)} width={w} height={Math.max(1, y(peer.p25) - y(peer.p75))}
      fill={BAND} />;
  }
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`Each well's ${unit}, sorted, against the peers`}>
          {backdrop}
          {ticksOf(scale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{format(t)}</text>
            </g>
          ))}
          {counted.map(n => <text key={n} x={barX(n)} y={M.top + h + TICK_LABEL} fill={C.muted} fontSize="11"
            textAnchor="middle">{n.toLocaleString()}</text>)}
          {list.map((well, i) => {
            const q = quartileOf(well.value, peer, better), picked = well.key === focus;
            let fill = BLUE;
            if (q) fill = QUARTILES[q].colour;
            // with a well picked the other bars fade; otherwise every bar but the hovered one does
            let opacity = 1;
            if (focus && !picked) opacity = 0.45;
            else if (!focus && hover && hover.key !== well.key) opacity = 0.6;
            // the picked well's bar is outlined and never thinner than 3 px
            let minWidth = 1, stroke = "none";
            if (picked) {
              minWidth = 3;
              stroke = C.text;
            }
            return (
              <rect key={well.key} x={M.left + i * slot + gap / 2} y={y(Math.max(0, well.value))}
                width={Math.max(minWidth, slot - gap)}
                height={Math.max(1, Math.abs(y(0) - y(well.value)))} rx={barRx}
                fill={fill}
                opacity={opacity}
                stroke={stroke} strokeWidth="1.5"
                onPointerMove={e => setHover({ key: well.key, x: e.clientX, y: e.clientY,
                                               lines: [well.label, `${format(well.value)} ${unit}`, `${i + 1} of ${list.length}`,
                                                       quartileLine(q), well.sub].filter(Boolean) })} />
            );
          })}
          <line x1={M.left} x2={M.left + w} y1={y(peer.p50)} y2={y(peer.p50)} stroke={TOTAL} strokeDasharray="5 4" />
          <Axes left={M.left} right={M.left + w} top={M.top} bottom={M.top + h} height={height} x={xTitle} y={yTitle}
            xTicks={{ major: counted.map(barX), minor: countMinor.filter(n => !counted.includes(n)).map(barX) }}
            yTicks={tickMarks(scale, y)} />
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
  // room above for the picked well's label
  let top = 10;
  if (mark != null) top = 24;
  const plotH = height - top - XT;
  const yScale = niceScale(0, Math.max(1, ...peerCounts), tickCount(plotH, Y_GAP));
  const M = { top, right: 18, bottom: XT, left: leftFor(ticksOf(yScale).map(t => t.toLocaleString())) };
  const w = Math.max(60, width - M.left - M.right), h = plotH;
  const lo = edges[0], hi = edges[edges.length - 1];
  const x = v => M.left + ((v - lo) / (hi - lo || 1)) * w;
  const y = v => M.top + h - (v / yScale.hi) * h;
  const slot = w / peerCounts.length;
  const xScale = niceScale(lo, hi, tickCount(w, labelGap([format(lo), format(hi)])));
  const xt = ticksOf(xScale).filter(v => v >= lo && v <= hi);
  const own = ownCounts.some(n => n > 0);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`Peer wells by ${unit}`}>
          {ticksOf(yScale).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{t.toLocaleString()}</text>
            </g>
          ))}
          {xt.map(v => <text key={v} x={x(v)} y={M.top + h + TICK_LABEL} fill={C.muted} fontSize="11" textAnchor="middle">{format(v)}</text>)}
          {peerCounts.map((n, i) => {
            const mid = (edges[i] + edges[i + 1]) / 2, q = quartileOf(mid, peer, better);
            const bx = M.left + i * slot;
            let binFill = "transparent";
            if (hover?.i === i) binFill = C.hover;
            let barFill = PEER;
            if (q) barFill = QUARTILES[q].colour;
            const onMove = e => {
              const lines = [`${format(edges[i])} – ${format(edges[i + 1])} ${unit}`, `Peers: ${n} wells`];
              if (own) lines.push(`${name}: ${ownCounts[i]} wells`);
              lines.push(quartileLine(q));
              setHover({ i, x: e.clientX, y: e.clientY, lines: lines.filter(Boolean) });
            };
            return (
              <g key={i} onPointerMove={onMove}>
                <rect x={bx} y={M.top} width={slot} height={h} fill={binFill} />
                <rect x={bx + 1} y={y(n)} width={Math.max(1, slot - 2)} height={Math.max(0, y(0) - y(n))} rx="2"
                  fill={barFill} fillOpacity="0.55" />
                {ownCounts[i] > 0 && <rect x={bx + slot * 0.3} y={y(ownCounts[i])} width={Math.max(1, slot * 0.4)}
                  height={Math.max(1, y(0) - y(ownCounts[i]))} rx="2" fill={BLUE} />}
              </g>
            );
          })}
          {peer.p50 != null && <line x1={x(peer.p50)} x2={x(peer.p50)} y1={M.top} y2={M.top + h} stroke={TOTAL} strokeDasharray="5 4" />}
          <Axes left={M.left} right={M.left + w} top={M.top} bottom={M.top + h} height={height} x={xTitle} y={yTitle}
            xTicks={tickMarks(xScale, x, lo, hi)} yTicks={tickMarks(yScale, y)} />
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
  const plotH = height - 12 - XT;
  const ys = niceScale(Math.min(0, ...shown.map(p => p.y)), Math.max(...shown.map(p => p.y)), tickCount(plotH, Y_GAP));
  const M = { top: 12, right: 20, bottom: XT, left: leftFor(ticksOf(ys).map(yMeta.format)) };
  const w = Math.max(60, width - M.left - M.right), h = plotH;
  const xLow = Math.min(...shown.map(p => p.x)), xHigh = Math.max(...shown.map(p => p.x));
  const xs = niceScale(xLow, xHigh, tickCount(w, labelGap([xMeta.format(xLow), xMeta.format(xHigh)])));
  const x = v => M.left + ((v - xs.lo) / (xs.hi - xs.lo)) * w;
  const y = v => M.top + h - ((v - ys.lo) / (ys.hi - ys.lo)) * h;
  let picked = null;
  if (focus) picked = shown.find(p => p.wa === focus);
  // drawing order: the peers, then the operator's wells, the picked well last (on top)
  const order = [...shown.filter(p => !p.mine), ...shown.filter(p => p.mine && p !== picked)];
  if (picked) order.push(picked);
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
  // a P50 as a dashed line across the plot: upright for the x metric, level for the y metric
  const med = (v, axis, colour) => {
    if (v == null) return null;
    if (axis === "x") {
      return <line x1={x(v)} x2={x(v)} y1={M.top} y2={M.top + h} stroke={colour} strokeDasharray="5 4" />;
    }
    return <line x1={M.left} x2={M.left + w} y1={y(v)} y2={y(v)} stroke={colour} strokeDasharray="5 4" />;
  };
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label={`${yMeta.label} against ${xMeta.label}, every peer well`}
          onPointerMove={nearest}>
          {ticksOf(ys).map(t => (
            <g key={`y${t}`}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={GRID} />
              <text x={M.left - 8} y={y(t) + 4} fill={C.muted} fontSize="11" textAnchor="end">{yMeta.format(t)}</text>
            </g>
          ))}
          {ticksOf(xs).map(t => (
            <g key={`x${t}`}>
              <line x1={x(t)} x2={x(t)} y1={M.top} y2={M.top + h} stroke={GRID} />
              <text x={x(t)} y={M.top + h + TICK_LABEL} fill={C.muted} fontSize="11" textAnchor="middle">{xMeta.format(t)}</text>
            </g>
          ))}
          <Axes left={M.left} right={M.left + w} top={M.top} bottom={M.top + h} height={height}
            x={`${xMeta.label} (${xMeta.unit})`} y={`${yMeta.label} (${yMeta.unit})`}
            xTicks={tickMarks(xs, x)} yTicks={tickMarks(ys, y)} />
          {med(medians.peerX, "x", TOTAL)}{med(medians.peerY, "y", TOTAL)}
          {med(medians.ownX, "x", BLUE)}{med(medians.ownY, "y", BLUE)}
          {order.map(p => {
            // peers small and grey, the operator's wells blue; a picked well large, its operator's other wells light
            // grey and everything else faded
            let r = 2.5;
            if (p === picked) r = 7;
            else if (p.mine) r = 3.5;
            let fill = PEER;
            if (p.mine && picked && p !== picked) fill = OWN;
            else if (p.mine) fill = BLUE;
            let opacity = 0.45;
            if (picked && p === picked) opacity = 1;
            else if (picked) opacity = 0.35;
            else if (p.mine) opacity = 0.9;
            let stroke = "none";
            if (hover?.key === p.key || p === picked) stroke = C.text;
            return <circle key={p.key} cx={x(p.x)} cy={y(p.y)} r={r} fill={fill} fillOpacity={opacity} stroke={stroke}
              strokeWidth="2" />;
          })}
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
  // the rows share the room given, 16-32 px each
  let ROW = 26;
  if (room) ROW = clamp(Math.floor((room - XT - 6) / Math.max(1, rows.length)), 16, 32);
  const LABEL = YT + Math.min(190, Math.max(70, width * 0.28)), RIGHT = 56;
  const plotW = Math.max(40, width - LABEL - RIGHT);
  const most = Math.max(1, ...rows.map(r => r[1]));
  const scale = niceScale(0, most, tickCount(plotW, labelGap([most.toLocaleString()])));
  const x = v => LABEL + (v / scale.hi) * plotW;
  const top = 6, bottom = top + rows.length * ROW, height = bottom + XT;
  return (
    <div ref={ref}>
      {width > 0 && (
        <svg width={width} height={height} style={svgStyle} role="img" aria-label="Wells per operator">
          {ticksOf(scale).map(t => (
            <g key={t}>
              <line x1={x(t)} x2={x(t)} y1={top} y2={bottom} stroke={GRID} />
              <text x={x(t)} y={bottom + TICK_LABEL} fill={C.muted} fontSize="11" textAnchor="middle">{t.toLocaleString()}</text>
            </g>
          ))}
          <Axes left={LABEL} right={LABEL + plotW} top={top} bottom={bottom} height={height} x={xTitle} y={yTitle}
            xTicks={tickMarks(scale, x)} />
          {rows.map(([raw, n, mine], i) => {
            const label = rowLabel(raw, mine, name), y = top + i * ROW + ROW / 2;
            const look = rowLook(mine);
            let barFill = PEER;
            if (mine) barFill = BLUE;
            return (
              <g key={raw}>
                <text x={LABEL - 8} y={y + 4} fill={look.label} fontSize="12.5" fontWeight={look.weight}
                  textAnchor="end">{fit(label, LABEL - 12 - YT, look.perChar)}</text>
                <rect x={LABEL + 1} y={y - Math.min(8, ROW / 2 - 3)} width={Math.max(2, x(n) - LABEL - 1)} height={Math.min(16, ROW - 6)}
                  rx="2" fill={barFill} />
                <text x={x(n) + 8} y={y + 4} fill={look.figure} fontSize="12"
                  fontWeight={look.weight}>{n.toLocaleString()}</text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}

const s = {
  pinnedAxis: { display: "block", position: "sticky", bottom: 0, background: C.plot },
  card: { position: "fixed", zIndex: 60, width: 252, background: C.surface, border: `1px solid ${C.line}`, borderRadius: 4,
          padding: "8px 10px", boxShadow: C.shadowFloat, pointerEvents: "none" },
  cardTitle: { fontSize: 13, fontWeight: 700, color: C.text, marginBottom: 2, overflowWrap: "anywhere" },
  cardLine: { fontSize: 12.5, color: C.textSoft, lineHeight: 1.5, fontVariantNumeric: "tabular-nums" }
};
