import React from "react";
import { C } from "../../styles/theme";
import { GRID, ZERO, monthLabel, monthTicks, tickLabel, niceStep, useChartFrame, tipStyles, Marks, MarkLines, AxisTitles, Y_TITLE,
         X_TITLE } from "./TimeSeriesChart";

// Monthly columns in plain SVG, for counts (wells spudded, releases, facilities bought and sold). A series with
// `down: true` hangs below the zero line (e.g. facilities sold under facilities bought), so the two read as opposites
// on one axis. Columns are at most 24px wide with a 4px rounded data end, square at the baseline; hovering (or arrow
// keys) highlights a month and lists every series for it.
//   months: ["2022-01", ...]; series: [{ key, label, color, values: [number per month], down? }]
const M = { top: 10, right: 12, bottom: 36, left: 48 };

// marks: as TimeSeriesChart's (a dashed line and a flag on each marked month, listed in the tooltip)
// xTitle / yTitle: the axes' titles (x "Month"; y what the columns count), as TimeSeriesChart's
export default function ColumnChart({ months, series, height = 170, formatValue = v => Math.round(v).toLocaleString(),
                                      marks = [], xTitle = "Month", yTitle = "" }) {
  const { wrap, width, hover, setHover, onKey } = useChartFrame(months, 260, 600);
  let T = M.top;
  if (marks.length) T = 28;  // room for the marks' flags
  const n = months.length;
  let left = M.left, foot = M.bottom;  // foot: room under the plot
  if (yTitle) left += Y_TITLE;
  if (xTitle) foot += X_TITLE;
  const innerW = width - left - M.right, innerH = height - T - foot;
  const slot = innerW / Math.max(n, 1);
  const up = series.filter(s => !s.down), down = series.filter(s => s.down);
  const top = Math.max(1, ...up.flatMap(s => s.values.map(v => v || 0)));
  const bottom = Math.max(0, ...down.flatMap(s => s.values.map(v => v || 0)));
  const step = niceStep(top + bottom, 3);
  const yMax = Math.ceil(top / step) * step, yMin = -Math.ceil(bottom / step) * step;
  const y = v => T + ((yMax - v) / (yMax - yMin || 1)) * innerH;
  const ticks = [];
  for (let t = yMin; t <= yMax + 1e-9; t += step) ticks.push(t);
  const { ticks: xTicks, yearsOnly } = monthTicks(months, innerW);
  // Several up-series share a month side by side; down-series sit under them
  const barW = Math.max(2, Math.min(24, (slot * 0.7) / Math.max(up.length, down.length, 1)));
  const x0 = i => left + i * slot + slot / 2;

  // A column from the zero line to v, with a 4px rounded data end (top for up, bottom for down) and a square base
  const column = (cx, v, isDown, color, key) => {
    if (!v) return null;
    let end = v;  // where the column ends on the axis: below zero for a down-series
    if (isDown) end = -v;
    const h = Math.abs(y(0) - y(end));
    const r = Math.min(4, h, barW / 2);
    const left = cx - barW / 2, right = cx + barW / 2, base = y(0);
    let d;
    if (isDown) {
      d = `M${left},${base} H${right} V${base + h - r} Q${right},${base + h} ${right - r},${base + h} H${left + r} Q${left},${base + h} ${left},${base + h - r} Z`;
    } else {
      d = `M${left},${base} V${base - h + r} Q${left},${base - h} ${left + r},${base - h} H${right - r} Q${right},${base - h} ${right},${base - h + r} V${base} Z`;
    }
    return <path key={key} d={d} fill={color} />;
  };
  const offset = (k, count) => (k - (count - 1) / 2) * (barW + 2);  // 2px gap between side-by-side columns

  const indexAt = clientX => {
    const box = wrap.current.getBoundingClientRect();
    return Math.min(n - 1, Math.max(0, Math.floor((clientX - box.left - left) / slot)));
  };
  // The tooltip opens left of the month near the right edge, so it stays inside the chart
  let tipSide = null;
  if (hover !== null) {
    if (x0(hover) > width - 200) tipSide = { right: width - x0(hover) + 14 };
    else tipSide = { left: x0(hover) + 14 };
  }

  return (
    <div ref={wrap} style={{ position: "relative" }} tabIndex={0} onKeyDown={onKey}
      onBlur={() => setHover(null)} aria-label={`Column chart of ${series.map(s => s.label).join(", ")} by month; arrow keys move through the months`}>
      <svg width={width} height={height} role="img" style={{ display: "block" }}
        onPointerMove={e => setHover(indexAt(e.clientX))} onPointerLeave={() => setHover(null)}>
        {ticks.map(t => {
          let stroke = GRID;
          if (t === 0) stroke = ZERO;
          // Down-series' ticks are labelled as positive counts
          return (
            <g key={t}>
              <line x1={left} x2={width - M.right} y1={y(t)} y2={y(t)} stroke={stroke} />
              <text x={left - 8} y={y(t)} dy="0.32em" textAnchor="end" style={s.tick}>
                {tickLabel(Math.abs(t), step)}
              </text>
            </g>
          );
        })}
        <AxisTitles left={left} right={width - M.right} top={T} bottom={T + innerH} height={height} x={xTitle} y={yTitle} />
        <Marks marks={marks} x={x0} top={T} bottom={T + innerH} />
        {hover !== null && <rect x={left + hover * slot} y={T} width={slot} height={innerH} fill={C.hover} />}
        {months.map((m, i) => (
          <g key={m}>
            {up.map((sr, k) => column(x0(i) + offset(k, up.length), sr.values[i], false, sr.color, sr.key))}
            {down.map((sr, k) => column(x0(i) + offset(k, down.length), sr.values[i], true, sr.color, sr.key))}
          </g>
        ))}
        {xTicks.map(t => {
          // The month's name, with the year under each January (and the first tick); just the year when crowded
          let label = monthLabel(t.m).slice(0, 3);
          if (yearsOnly) label = t.m.slice(0, 4);
          return (
            <g key={t.m}>
              <text x={x0(t.i)} y={T + innerH + 16} textAnchor="middle" style={s.tick}>
                {label}
              </text>
              {!yearsOnly && (t.month === 1 || t.i === xTicks[0].i) && (
                <text x={x0(t.i)} y={T + innerH + 29} textAnchor="middle" style={s.year}>{t.m.slice(0, 4)}</text>
              )}
            </g>
          );
        })}
      </svg>
      {hover !== null && (
        <div style={{ ...s.tip, top: T, ...tipSide }}>
          <div style={s.tipMonth}>{monthLabel(months[hover])}</div>
          {series.map(sr => {
            let valueText = "—";
            if (sr.values[hover] != null) valueText = formatValue(sr.values[hover]);
            return (
              <div key={sr.key} style={s.tipRow}>
                <span style={{ ...s.key, background: sr.color }} />
                <span style={s.tipValue}>{valueText}</span>
                <span style={s.tipName}>{sr.label}</span>
              </div>
            );
          })}
          <MarkLines marks={marks} at={hover} />
        </div>
      )}
    </div>
  );
}

const s = {
  tick: { fill: C.muted, fontSize: 11, fontVariantNumeric: "tabular-nums" },
  year: { fill: C.textSoft, fontSize: 12, fontWeight: 600 },
  ...tipStyles,
  tip: { ...tipStyles.tip, minWidth: 150, zIndex: 2 },
  key: { width: 10, height: 10, borderRadius: 8, flex: "none" }
};
