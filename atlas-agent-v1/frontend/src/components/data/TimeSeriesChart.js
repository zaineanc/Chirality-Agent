import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { C } from "../../styles/theme";

// A monthly line chart in plain SVG: one or more 2px lines, one y-axis, no box behind it (it sits on the panel). Each
// line ends in a dot with its latest value beside it (labelEnds); hovering (or arrow keys, once focused) moves a
// crosshair to the nearest month, marks every line there and lists every series. Text never takes a series colour.
//   months: ["2022-01", ...]; series: [{ key, label, color, values: [number per month], dashed? (an estimate) }]
//   bands: [{ key, color, low: [...], high: [...] }]: a shaded range under the lines (e.g. an outlook's P90-P10)
export const SURFACE = C.surface;           // the panel the charts sit on: the series colours clear 3:1 on it
export const GRID = C.grid;                // hairline gridlines, one step off the surface
const AXIS = C.axis;
export const ZERO = C.zero;                // the zero line (or the fitted axis's base): a step brighter than the grid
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
  // Months counted from January: every 12th is each January
  const ticks = months.map((m, i) => ({ i, m, month: Number(m.slice(5, 7)) }))
    .filter(t => (t.month - 1) % every === 0);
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
  let hover = null;
  if (hoverState !== null && hoverState < n) hover = hoverState;
  const onKey = e => {
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      let move = -1;
      if (e.key === "ArrowRight") move = 1;
      // From the last month when nothing is marked yet; never past either end
      setHover(h => Math.min(n - 1, Math.max(0, (h ?? n - 1) + move)));
    } else if (e.key === "Escape") setHover(null);
  };
  return { wrap, width, hover, setHover, onKey };
}

// The tooltip both charts show: the month, then one row per series
export const tipStyles = {
  tip: {
    position: "absolute", pointerEvents: "none", background: C.bg, border: `1px solid ${C.line}`, borderRadius: 4,
    padding: "8px 10px", boxShadow: C.shadowFloat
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
// [text] }]: a dashed line with a flag at the top (dark for a purchase or an operator change, lighter for a sale); the
// hovered month's tooltip lists their lines.
// xTitle / yTitle: the axes' titles (x "Month"; y the unit unless given; "" for none), drawn beside both axis lines.
// kind: "line" (default), "area" (each line over a soft fill down to the axis) or "stack" (the series stacked as filled
// areas, each on the ones before it: the top edge is their sum; the hover and the end labels keep each series' own
// value). A stack always starts at zero.
export default function TimeSeriesChart({ months, series, unit, formatValue, includeZero = false, tickFormat, detail,
                                         height: HEIGHT = DEFAULT_HEIGHT, labelEnds = true, formatEnd, marks = [],
                                         xTitle = "Month", yTitle, bands = [], kind = "line" }) {
  const stacked = kind === "stack";
  const drawn = drawnSeries(series, stacked);
  const { wrap, width, hover, setHover, onKey } = useChartFrame(months, 280, 800);
  // the tooltip's own width, measured once it shows (it depends on its labels), to place it inside the chart
  const tip = useRef(null);
  const [tipWidth, setTipWidth] = useState(200);
  useLayoutEffect(() => {
    if (tip.current && tip.current.offsetWidth !== tipWidth) setTipWidth(tip.current.offsetWidth);
  }, [hover, tipWidth]);
  let T = M.top;
  if (marks.length) T = MARK_TOP;
  let yName = yTitle;  // the unit unless a title (or "" for none) is given
  if (yName === undefined) yName = unit;
  let left = M.left, bottom = M.bottom;
  if (yName) left += Y_TITLE;
  if (xTitle) bottom += X_TITLE;
  const n = months.length;
  let right = M.right;
  if (labelEnds) right = END_ROOM;
  const innerW = width - left - right;
  const innerH = HEIGHT - T - bottom;
  // A single month sits in the middle of the plot
  const x = i => {
    if (n > 1) return left + (i / (n - 1)) * innerW;
    return left + innerW / 2;
  };

  const values = [...drawn, ...bands.flatMap(b => [{ values: b.low }, { values: b.high }])]
    .flatMap(s => s.values.filter(v => v != null));
  let max = 1, min = 0;
  if (values.length) {
    max = Math.max(...values);
    min = Math.min(...values);
  }
  // Lines (not bars) can start above zero: when every value sits well above it, the axis fits the data so month-to-
  // month changes are visible (the tick labels show where it starts); otherwise it includes 0 (and negative values)
  const fit = !includeZero && !stacked && kind !== "area" && min > 0.35 * max;
  let lo = Math.min(0, min), floor = 0;
  if (fit) {
    lo = min;
    floor = min;
  }
  const hi = Math.max(max, floor, lo + 1e-9);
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
  const ends = [];
  if (labelEnds) {
    for (const sr of series) {
      let i = sr.values.length - 1;
      while (i >= 0 && sr.values[i] == null) i--;
      if (i >= 0) ends.push({ key: sr.key, i, v: sr.values[i], color: sr.color, at: y(drawnAt(drawn, sr.key, i)) });
    }
    ends.sort((a, b) => a.at - b.at);
  }
  ends.forEach((e, k) => { if (k && e.at - ends[k - 1].at < END_GAP) e.at = ends[k - 1].at + END_GAP; });
  // Axis labels: the chart's own format, or the compact default
  const axisLabel = (v, precision) => {
    if (tickFormat) return tickFormat(v, precision);
    return tickLabel(v, precision);
  };
  const endText = v => {
    if (formatEnd) return formatEnd(v);
    return axisLabel(v, step / 10);
  };
  // A series' SVG path: "M" starts a stretch (the first value, or the first after a gap), "L" continues it, so a
  // missing month breaks the line
  const line = sr => {
    let d = "";
    sr.values.forEach((v, i) => {
      if (v == null) return;
      let command = "M";
      if (i > 0 && sr.values[i - 1] != null) command = "L";
      d += `${command}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
    });
    return d;
  };
  // A band's SVG area: along its high values, back along its low ones, over the months that have both
  const area = b => {
    const at = b.high.map((v, i) => i).filter(i => b.high[i] != null && b.low[i] != null);
    if (at.length < 2) return "";
    const top = at.map(i => `L${x(i).toFixed(1)},${y(b.high[i]).toFixed(1)}`).join("").replace("L", "M");
    const back = [...at].reverse().map(i => `L${x(i).toFixed(1)},${y(b.low[i]).toFixed(1)}`).join("");
    return `${top}${back}Z`;
  };
  // A filled area under a drawn series: down to the one stacked under it (its `base`), else to zero (or the axis's
  // bottom when it starts above zero)
  const zeroLine = Math.min(Math.max(0, yMin), yMax);
  const fill = sr => {
    const at = sr.values.map((v, i) => i).filter(i => sr.values[i] != null);
    if (at.length < 2) return "";
    const top = at.map(i => `L${x(i).toFixed(1)},${y(sr.values[i]).toFixed(1)}`).join("").replace("L", "M");
    const back = [...at].reverse().map(i => `L${x(i).toFixed(1)},${y(baseAt(sr, i, zeroLine)).toFixed(1)}`).join("");
    return `${top}${back}Z`;
  };
  // The tooltip beside the crosshair, kept inside the chart (the panel around a narrow chart clips what spills out):
  // right of it when it fits, else left of it, else as far left as it goes while still fitting (tipLeft)
  let tipSide = null;
  if (hover !== null) tipSide = { left: tipLeft(x(hover), tipWidth, width) };
  // In a stack the rows follow the layers top to bottom, with their total last
  let tipSeries = series;
  if (stacked) tipSeries = [...series].reverse();
  let stackTotal = null;
  if (stacked && hover !== null) stackTotal = series.reduce((t, sr) => t + (sr.values[hover] || 0), 0);

  return (
    <div ref={wrap} style={{ position: "relative", userSelect: "none" }}
      tabIndex={0} onKeyDown={onKey} onBlur={() => setHover(null)}
      aria-label={`Line chart of ${series.map(s => s.label).join(", ")} by month; arrow keys move through the months`}>
      <svg width={width} height={HEIGHT} role="img" style={{ display: "block", touchAction: "pan-y" }}
        onPointerMove={e => setHover(indexAt(e.clientX))} onPointerLeave={() => setHover(null)}>
        {yTicks.map(t => {
          // The zero line (or a fitted axis's base) is brighter than the grid, and thicker with negatives below it
          let stroke = GRID, strokeWidth = 1;
          if (t === 0 || (t === yMin && yMin > 0)) stroke = ZERO;
          if (t === 0 && yMin < 0) strokeWidth = 1.5;
          return (
            <g key={t}>
              <line x1={left} x2={width - right} y1={y(t)} y2={y(t)} stroke={stroke} strokeWidth={strokeWidth} />
              <text x={left - 8} y={y(t)} dy="0.32em" textAnchor="end" style={s.tick}>
                {axisLabel(t, step)}
              </text>
            </g>
          );
        })}
        {ticks.map(t => {
          // The month's name, with the year under each January (and the first tick); just the year when crowded
          let label = MONTHS[t.month - 1];
          if (yearsOnly) label = t.m.slice(0, 4);
          return (
            <g key={t.m}>
              <line x1={x(t.i)} x2={x(t.i)} y1={T + innerH} y2={T + innerH + 4} stroke={AXIS} />
              <text x={x(t.i)} y={T + innerH + 18} textAnchor="middle" style={s.tick}>
                {label}
              </text>
              {!yearsOnly && (t.month === 1 || t.i === ticks[0].i) && (
                <text x={x(t.i)} y={T + innerH + 32} textAnchor="middle" style={s.year}>{t.m.slice(0, 4)}</text>
              )}
            </g>
          );
        })}
        <AxisTitles left={left} right={width - right} top={T} bottom={T + innerH} height={HEIGHT} x={xTitle} y={yName} />
        <Marks marks={marks} x={x} top={T} bottom={T + innerH} right={width - right} />
        {hover !== null && (
          <line x1={x(hover)} x2={x(hover)} y1={T} y2={T + innerH} stroke={C.muted} strokeWidth={1} pointerEvents="none" />
        )}
        {bands.map(b => <path key={b.key} d={area(b)} fill={b.color} fillOpacity={0.16} stroke="none" />)}
        {kind !== "line" && drawn.map(sr => (
          <path key={`fill-${sr.key}`} d={fill(sr)} fill={sr.color} fillOpacity={fillOpacity(stacked)} stroke="none" />
        ))}
        {drawn.map(sr => {
          let dash;
          if (sr.dashed) dash = "6 4";
          return (
            <path key={sr.key} d={line(sr)} fill="none" stroke={sr.color} strokeWidth={2} strokeLinejoin="round"
              strokeLinecap="round" strokeDasharray={dash} />
          );
        })}
        {ends.map(e => (
          <g key={e.key}>
            <circle cx={x(e.i)} cy={y(e.v)} r={4} fill={e.color} stroke={SURFACE} strokeWidth={2} />
            <text x={x(e.i) + 9} y={e.at} dy="0.32em" style={s.end}>{endText(e.v)}</text>
          </g>
        ))}
        {hover !== null && drawn.filter(sr => sr.values[hover] != null).map(sr => (
          <circle key={sr.key} cx={x(hover)} cy={y(sr.values[hover])} r={4.5} fill={sr.color} stroke={SURFACE} strokeWidth={2} />
        ))}
      </svg>
      {hover !== null && (
        <div ref={tip} style={{ ...s.tip, top: T, ...tipSide }}>
          <div style={s.tipMonth}>{monthLabel(months[hover])}</div>
          {tipSeries.map(sr => {
            let valueText = "—";
            if (sr.values[hover] != null) valueText = formatValue(sr.values[hover]);
            return (
              <div key={sr.key} style={s.tipRow}>
                <span style={{ ...s.key, background: sr.color }} />
                <span style={s.tipValue}>{valueText}</span>
                <span style={s.tipName}>{sr.label}{series.length === 1 && ` ${unit}`}</span>
                {detail && detail(sr.key, hover) && <span style={s.tipDetail}>{detail(sr.key, hover)}</span>}
              </div>
            );
          })}
          {stackTotal != null && (
            <div style={{ ...s.tipRow, ...s.tipTotal }}>
              <span style={{ ...s.key, background: "transparent" }} />
              <span style={s.tipValue}>{formatValue(stackTotal)}</span>
              <span style={s.tipName}>Total</span>
            </div>
          )}
          <MarkLines marks={marks} at={hover} />
        </div>
      )}
    </div>
  );
}

// The series as drawn: as given, or stacked (each series' values added to the ones before it, which it keeps as its
// `base`; a missing month counts as zero inside a stack, so the layers never break apart)
function drawnSeries(series, stacked) {
  if (!stacked) return series;
  let below = null;
  return series.map(sr => {
    const values = sr.values.map((v, i) => {
      let under = 0;
      if (below) under = below[i];
      if (v == null && !below) return null;
      return under + (v || 0);
    });
    const out = { ...sr, values, base: below };
    below = values.map(v => v || 0);
    return out;
  });
}
// The tooltip's left edge for a crosshair at cx: 12 px right of it when it fits, else 12 px left of it, else pushed
// inside the chart's width (never past its left edge)
function tipLeft(cx, tipW, width) {
  if (cx + 12 + tipW <= width) return cx + 12;
  if (cx - 12 - tipW >= 0) return cx - 12 - tipW;
  return Math.max(0, width - tipW);
}
// Where a series' point is drawn at month i (its stacked height in a stack)
function drawnAt(drawn, key, i) {
  return drawn.find(d => d.key === key).values[i];
}
// The bottom of a series' fill at month i: the layer under it, else the axis
function baseAt(sr, i, floor) {
  if (sr.base) return sr.base[i];
  return floor;
}
// A stack's layers are solid enough to tell apart; an area's fill stays faint so the lines lead
function fillOpacity(stacked) {
  if (stacked) return 0.55;
  return 0.12;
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

// A mark's colour: lighter for a sale, darker for a purchase or an operator change
const markColor = kind => {
  if (kind === "sell") return C.muted;
  return C.textSoft;
};

// Marks on a chart: a dashed line from top to bottom on each marked month and a flag above the plot (hollow for a sale).
// The largest few (by `size`, LABELLED at most) are named beside their flag with their `label`, unless that would
// crowd another label (LABEL_GAP px); right of the line, or left of it near the plot's right end (`right`)
const LABELLED = 3, LABEL_GAP = 150, LABEL_MAX = 26;
export function Marks({ marks, x, top, bottom, right = Infinity }) {
  const named = new Set();
  const placed = [];
  [...marks].filter(m => m.label).sort((a, b) => (b.size || 0) - (a.size || 0)).forEach(m => {
    if (placed.length >= LABELLED || placed.some(px => Math.abs(px - x(m.i)) < LABEL_GAP)) return;
    placed.push(x(m.i));
    named.add(m);
  });
  return marks.map((m, k) => {
    const cx = x(m.i), color = markColor(m.kind);
    let fill = color;
    if (m.kind === "sell") fill = "none";
    let labelX = cx + 6, anchor = "start";
    if (cx > right - LABEL_GAP) {
      labelX = cx - 6;
      anchor = "end";
    }
    return (
      <g key={k} pointerEvents="none">
        <line x1={cx} x2={cx} y1={top} y2={bottom} stroke={color} strokeWidth={1} strokeDasharray="3 3" opacity={0.75} />
        <path d={`M${cx - 5},${top - 14} h10 v6 l-5,6 l-5,-6 Z`} fill={fill} stroke={color} strokeWidth={1.25} />
        {named.has(m) && (
          <text x={labelX} y={top + 12} textAnchor={anchor} style={markLabelStyle}>{shortLabel(m.label)}</text>
        )}
      </g>
    );
  });
}
// a label cut to LABEL_MAX characters
function shortLabel(text) {
  if (text.length <= LABEL_MAX) return text;
  return `${text.slice(0, LABEL_MAX - 1)}…`;
}
// the label on the plot: muted, with a halo in the panel colour so it reads over lines and fills
const markLabelStyle = { fill: C.textSoft, fontSize: 11, fontWeight: 500, paintOrder: "stroke", stroke: C.surface,
                         strokeWidth: 3, strokeLinejoin: "round" };

// The hovered month's marks, listed under the tooltip's series (▽ for a sale, as its hollow flag)
export function MarkLines({ marks, at }) {
  const here = marks.filter(m => m.i === at);
  if (!here.length) return null;
  return (
    <div style={markStyles.list}>
      {here.flatMap((m, k) => {
        let glyph = "▼";
        if (m.kind === "sell") glyph = "▽";
        return m.lines.map((line, j) => (
          <div key={`${k}-${j}`} style={markStyles.line}>
            <span aria-hidden="true" style={{ color: markColor(m.kind) }}>{glyph}</span>
            {line}
          </div>
        ));
      })}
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
  tip: { ...tipStyles.tip, minWidth: 160, maxWidth: "100%", boxSizing: "border-box", whiteSpace: "nowrap" },
  tipTotal: { borderTop: `1px solid ${C.line}`, marginTop: 4, paddingTop: 2 },
  tipDetail: { color: C.muted, marginLeft: "auto", paddingLeft: 10, fontVariantNumeric: "tabular-nums" },
  key: { width: 12, height: 2, borderRadius: 8, flex: "none" }
};
