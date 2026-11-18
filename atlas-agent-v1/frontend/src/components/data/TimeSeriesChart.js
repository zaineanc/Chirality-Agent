import React, { useEffect, useRef, useState } from "react";
import { C } from "../../styles/theme";

// A monthly line chart in plain SVG: one or more 2px lines, one y-axis, no box behind it (it sits on the panel). Each
// line ends in a dot with its latest value beside it (labelEnds); hovering (or arrow keys, once focused) moves a
// crosshair to the nearest month, marks every line there and lists every series. Text never takes a series colour.
//   months: ["2022-01", ...]; series: [{ key, label, color, values: [number per month] }]
export const SURFACE = C.surface;           // the panel the charts sit on: the series colours clear 3:1 on it
export const GRID = "#1f2a39";              // hairline gridlines, one step off the surface
const AXIS = "#2c3a4f";
export const ZERO = "#4a5b72";              // the zero line (or the fitted axis's base): a step brighter than the grid
const DEFAULT_HEIGHT = 320;
const MARK_TOP = 28;                        // the plot's top margin when there are marks: room for their flags
const M = { top: 14, right: 18, bottom: 40, left: 56 };
export const Y_TITLE = 18, X_TITLE = 14;     // px more on the left / bottom for an axis title
const END_ROOM = 58;                        // right margin for the latest values at the lines' ends
const END_GAP = 14;                         // end labels at least this far apart vertically
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const monthLabel = m => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;

// An axis label precise enough for the tick step (13.5M and 14M, not 14M twice)
export const tickLabel = (v, step) => {
  for (const [unit, suffix] of [[1e9, "B"], [1e6, "M"], [1e3, "k"]]) {
    if (Math.abs(v) >= unit) {
      let digits = 0;  // as many decimals as the step needs (0.25M steps → 2)
      while (digits < 3 && Math.abs(Math.round((step / unit) * 10 ** digits) - (step / unit) * 10 ** digits) > 1e-9) digits++;
      return `${(v / unit).toFixed(digits).replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "")}${suffix}`;  // 13.50 → 13.5
    }
  }
  return `${Math.round(v)}`;
};

// A round step that splits `span` into about `ticks` gridlines
export const niceStep = (span, ticks = 4) => {
  const raw = span / ticks;
  const power = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 2.5, 5, 10].map(f => f * power).find(s => s >= raw) || power;
};

// Which months get an x-axis label, given the room: every month, every 2/3/6, or each January (then just the year)
export function monthTicks(months, innerW) {
  const room = Math.max(1, Math.floor(innerW / 64));  // ~64px per "Jan 2026" label
  const every = [1, 2, 3, 6, 12].find(s => Math.ceil(months.length / s) <= room) || 12;
  const ticks = months.map((m, i) => ({ i, m, month: Number(m.slice(5, 7)) }))
    .filter(t => (every === 12 ? t.month === 1 : (t.month - 1) % every === 0));
  return { ticks, yearsOnly: every === 12 };
}

// The frame both charts share: their width (from the container, at least minWidth), the month under the crosshair
// (pointer or arrow keys; Esc clears it), cleared when the months change. A hover index from before a zoom can point
// past the months now shown: it is ignored until the pointer moves.
export function useChartFrame(months, minWidth, initialWidth) {
  const wrap = useRef(null);
  const [width, setWidth] = useState(initialWidth);
  const [hoverState, setHover] = useState(null);
  useEffect(() => {
    if (!wrap.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(minWidth, entry.contentRect.width)));
    observer.observe(wrap.current);
    return () => observer.disconnect();
  }, [minWidth]);
  useEffect(() => setHover(null), [months.length, months[0]]);  // eslint-disable-line react-hooks/exhaustive-deps
  const n = months.length;
  const hover = hoverState !== null && hoverState < n ? hoverState : null;
  const onKey = e => {
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      setHover(h => Math.min(n - 1, Math.max(0, (h ?? n - 1) + (e.key === "ArrowRight" ? 1 : -1))));
    } else if (e.key === "Escape") setHover(null);
  };
  return { wrap, width, hover, setHover, onKey };
}

// The tooltip both charts show: the month, then one row per series
export const tipStyles = {
  tip: {
    position: "absolute", pointerEvents: "none", background: C.nav, border: `1px solid ${C.border}`, borderRadius: 8,
    padding: "8px 10px", boxShadow: "0 2px 8px rgba(0,0,0,0.35)"
  },
  tipMonth: { fontSize: 12, color: C.muted, marginBottom: 4 },
  tipRow: { display: "flex", alignItems: "center", gap: 6, fontSize: 13, lineHeight: 1.6 },
  tipValue: { color: C.text, fontWeight: 700, fontVariantNumeric: "tabular-nums" },
  tipName: { color: C.textSoft }
};

// includeZero: changes (vs last month) always show the zero line. tickFormat(value, step): axis labels (default compact).
// detail(seriesKey, index): an extra note for the tooltip row (e.g. the change vs last month).
// labelEnds: the latest value at each line's end, written with formatEnd (default: the axis's compact labels).
// marks: events drawn on the months they happened, [{ i: index into months, kind: "buy" | "sell" | "change", lines:
// [text] }]: a dashed line with a flag at the top (gold for a purchase or an operator change, grey for a sale); the
// hovered month's tooltip lists their lines.
// xTitle / yTitle: the axes' titles (x "Month"; y the unit unless given; "" for none), drawn beside both axis lines.
export default function TimeSeriesChart({ months, series, unit, formatValue, includeZero = false, tickFormat, detail,
                                         height: HEIGHT = DEFAULT_HEIGHT, labelEnds = true, formatEnd, marks = [],
                                         xTitle = "Month", yTitle }) {
  const { wrap, width, hover, setHover, onKey } = useChartFrame(months, 280, 800);
  const T = marks.length ? MARK_TOP : M.top;
  const yName = yTitle === undefined ? unit : yTitle;
  const left = M.left + (yName ? Y_TITLE : 0), bottom = M.bottom + (xTitle ? X_TITLE : 0);
  const n = months.length;
  const right = labelEnds ? END_ROOM : M.right;
  const innerW = width - left - right;
  const innerH = HEIGHT - T - bottom;
  const x = i => left + (n > 1 ? (i / (n - 1)) * innerW : innerW / 2);

  const values = series.flatMap(s => s.values.filter(v => v != null));
  const max = values.length ? Math.max(...values) : 1;
  const min = values.length ? Math.min(...values) : 0;
  // Lines (not bars) can start above zero: when every value sits well above it, the axis fits the data so month-to-
  // month changes are visible (the tick labels show where it starts); otherwise it includes 0 (and negative values)
  const fit = !includeZero && min > 0.35 * max;
  const lo = fit ? min : Math.min(0, min);
  const hi = Math.max(max, fit ? min : 0, lo + 1e-9);
  const step = niceStep(hi - lo || 1);
  const yMin = Math.floor(lo / step) * step;
  const yMax = Math.max(Math.ceil(hi / step) * step, yMin + step);
  const y = v => T + innerH - ((v - yMin) / (yMax - yMin || 1)) * innerH;
  const yTicks = Array.from({ length: Math.round((yMax - yMin) / step) + 1 }, (_, i) => yMin + i * step);
  const { ticks, yearsOnly } = monthTicks(months, innerW);

  const indexAt = clientX => {
    const box = wrap.current.getBoundingClientRect();
    return Math.min(n - 1, Math.max(0, Math.round(((clientX - box.left - left) / innerW) * (n - 1))));
  };
  // Each line's last value, labelled at its end; labels pushed apart (top to bottom) so they never overlap
  const ends = labelEnds ? series.map(sr => {
    let i = sr.values.length - 1;
    while (i >= 0 && sr.values[i] == null) i--;
    return i < 0 ? null : { key: sr.key, i, v: sr.values[i], color: sr.color, at: y(sr.values[i]) };
  }).filter(Boolean).sort((a, b) => a.at - b.at) : [];
  ends.forEach((e, k) => { if (k && e.at - ends[k - 1].at < END_GAP) e.at = ends[k - 1].at + END_GAP; });
  const endText = v => (formatEnd ? formatEnd(v) : tickFormat ? tickFormat(v, step / 10) : tickLabel(v, step / 10));
  const line = s => s.values.map((v, i) => (v == null ? null : `${x(i).toFixed(1)},${y(v).toFixed(1)}`))
    .reduce((d, p, i, all) => (p === null ? d : d + (i && all[i - 1] !== null ? "L" : "M") + p), "");
  const tipLeft = hover !== null && x(hover) > width - 220;

  return (
    <div ref={wrap} style={{ position: "relative", userSelect: "none" }}
      tabIndex={0} onKeyDown={onKey} onBlur={() => setHover(null)}
      aria-label={`Line chart of ${series.map(s => s.label).join(", ")} by month; arrow keys move through the months`}>
      <svg width={width} height={HEIGHT} role="img" style={{ display: "block", touchAction: "pan-y" }}
        onPointerMove={e => setHover(indexAt(e.clientX))} onPointerLeave={() => setHover(null)}>
        {yTicks.map(t => (
          <g key={t}>
            <line x1={left} x2={width - right} y1={y(t)} y2={y(t)}
              stroke={t === 0 || (t === yMin && yMin > 0) ? ZERO : GRID} strokeWidth={t === 0 && yMin < 0 ? 1.5 : 1} />
            <text x={left - 8} y={y(t)} dy="0.32em" textAnchor="end" style={s.tick}>
              {tickFormat ? tickFormat(t, step) : tickLabel(t, step)}
            </text>
          </g>
        ))}
        {ticks.map(t => (
          <g key={t.m}>
            <line x1={x(t.i)} x2={x(t.i)} y1={T + innerH} y2={T + innerH + 4} stroke={AXIS} />
            <text x={x(t.i)} y={T + innerH + 18} textAnchor="middle" style={s.tick}>
              {yearsOnly ? t.m.slice(0, 4) : MONTHS[t.month - 1]}
            </text>
            {!yearsOnly && (t.month === 1 || t.i === ticks[0].i) && (
              <text x={x(t.i)} y={T + innerH + 32} textAnchor="middle" style={s.year}>{t.m.slice(0, 4)}</text>
            )}
          </g>
        ))}
        <AxisTitles left={left} right={width - right} top={T} bottom={T + innerH} height={HEIGHT} x={xTitle} y={yName} />
        <Marks marks={marks} x={x} top={T} bottom={T + innerH} />
        {hover !== null && (
          <line x1={x(hover)} x2={x(hover)} y1={T} y2={T + innerH} stroke={C.muted} strokeWidth={1} pointerEvents="none" />
        )}
        {series.map(sr => (
          <path key={sr.key} d={line(sr)} fill="none" stroke={sr.color} strokeWidth={2} strokeLinejoin="round"
            strokeLinecap="round" />
        ))}
        {ends.map(e => (
          <g key={e.key}>
            <circle cx={x(e.i)} cy={y(e.v)} r={4} fill={e.color} stroke={SURFACE} strokeWidth={2} />
            <text x={x(e.i) + 9} y={e.at} dy="0.32em" style={s.end}>{endText(e.v)}</text>
          </g>
        ))}
        {hover !== null && series.map(sr => sr.values[hover] == null ? null : (
          <circle key={sr.key} cx={x(hover)} cy={y(sr.values[hover])} r={4.5} fill={sr.color} stroke={SURFACE} strokeWidth={2} />
        ))}
      </svg>
      {hover !== null && (
        <div style={{ ...s.tip, top: T, ...(tipLeft ? { right: width - x(hover) + 12 } : { left: x(hover) + 12 }) }}>
          <div style={s.tipMonth}>{monthLabel(months[hover])}</div>
          {series.map(sr => (
            <div key={sr.key} style={s.tipRow}>
              <span style={{ ...s.key, background: sr.color }} />
              <span style={s.tipValue}>{sr.values[hover] == null ? "—" : formatValue(sr.values[hover])}</span>
              <span style={s.tipName}>{sr.label}{series.length === 1 ? ` ${unit}` : ""}</span>
              {detail && detail(sr.key, hover) && <span style={s.tipDetail}>{detail(sr.key, hover)}</span>}
            </div>
          ))}
          <MarkLines marks={marks} at={hover} />
        </div>
      )}
    </div>
  );
}

// Both axis lines (left and bottom) and their titles: x under the tick labels, y turned up beside them
export function AxisTitles({ left, right, top, bottom, height, x, y }) {
  return (
    <g pointerEvents="none">
      <line x1={left} x2={left} y1={top} y2={bottom} stroke={AXIS} />
      <line x1={left} x2={right} y1={bottom} y2={bottom} stroke={AXIS} />
      {x && <text x={(left + right) / 2} y={height - 4} textAnchor="middle" style={titleStyle}>{x}</text>}
      {y && <text transform={`translate(12 ${(top + bottom) / 2}) rotate(-90)`} textAnchor="middle" style={titleStyle}>{y}</text>}
    </g>
  );
}
const titleStyle = { fill: C.textSoft, fontSize: 12 };

// Marks on a chart: a dashed line from top to bottom on each marked month and a flag above the plot
export function Marks({ marks, x, top, bottom }) {
  return marks.map((m, k) => {
    const cx = x(m.i), sold = m.kind === "sell", color = sold ? C.muted : C.gold;
    return (
      <g key={k} pointerEvents="none">
        <line x1={cx} x2={cx} y1={top} y2={bottom} stroke={color} strokeWidth={1} strokeDasharray="3 3" opacity={0.75} />
        <path d={`M${cx - 5},${top - 14} h10 v6 l-5,6 l-5,-6 Z`} fill={sold ? "none" : color} stroke={color} strokeWidth={1.25} />
      </g>
    );
  });
}

// The hovered month's marks, listed under the tooltip's series
export function MarkLines({ marks, at }) {
  const here = marks.filter(m => m.i === at);
  if (!here.length) return null;
  return (
    <div style={markStyles.list}>
      {here.flatMap((m, k) => m.lines.map((line, j) => (
        <div key={`${k}-${j}`} style={markStyles.line}>
          <span aria-hidden="true" style={{ color: m.kind === "sell" ? C.muted : C.gold }}>{m.kind === "sell" ? "▽" : "▼"}</span>
          {line}
        </div>
      )))}
    </div>
  );
}

const markStyles = {
  list: { marginTop: 6, paddingTop: 6, borderTop: `1px solid ${C.line}`, display: "flex", flexDirection: "column", gap: 2,
          maxWidth: 340 },
  line: { display: "flex", gap: 6, fontSize: 12, color: C.textSoft, lineHeight: 1.45 }
};

const s = {
  tick: { fill: C.muted, fontSize: 12, fontVariantNumeric: "tabular-nums" },
  year: { fill: C.textSoft, fontSize: 12, fontWeight: 600 },
  end: { fill: C.textSoft, fontSize: 12, fontWeight: 600, fontVariantNumeric: "tabular-nums" },
  ...tipStyles,
  tip: { ...tipStyles.tip, minWidth: 180 },
  tipDetail: { color: C.muted, marginLeft: "auto", paddingLeft: 10, fontVariantNumeric: "tabular-nums" },
  key: { width: 12, height: 2, borderRadius: 8, flex: "none" }
};
