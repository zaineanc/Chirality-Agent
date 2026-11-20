import React, { useId } from "react";
import { GRID, Y_TITLE, X_TITLE, useChartFrame, tipStyles, AxisTitles } from "../data/TimeSeriesChart";
import { niceScale, ticksOf, tickCount } from "../benchmark/scale";
import { whole } from "../data/units";
import { C } from "../../styles/theme";

// Compare by producing month (month 1 = each well's first producing month): per side the median well (P50) with the
// P10-P90 band behind it, or each well's own line when the side has under MIN_BAND wells. A month where a side has
// under MIN_BAND wells loses its band and its median turns dashed (too few wells to trust). Hover or arrow keys: each
// side's value and wells that month.
//   sides: [{ key, name, colour, band: { p10, p50, p90, count } | null, lines: [{ id, label, values }] | null }]
export const MIN_BAND = 3;
const HEIGHT = 230;  // the default height (the panel); the Compare window passes its own
const TIP_W = 190;  // the tooltip's width
const M = { top: 12, right: 14, bottom: 34 + X_TITLE, left: 44 + Y_TITLE };

// the producing months' x-axis labels: 1, then every 6 or 12, as the room allows
function monthTicksOf(length, innerW) {
  let every = 3;
  if (length > 18 || innerW < 260) every = 6;
  if (length > 36) every = 12;
  const ticks = [1];
  for (let m = every; m <= length; m += every) ticks.push(m);
  return ticks;
}

// a polyline's path through the points where `keep(k)` holds, broken where it doesn't
function pathOf(values, x, y, keep) {
  let d = "", open = false;
  values.forEach((v, k) => {
    if (v == null || !keep(k)) {
      open = false;
      return;
    }
    if (open) d += `L${x(k).toFixed(1)} ${y(v).toFixed(1)}`;
    else d += `M${x(k).toFixed(1)} ${y(v).toFixed(1)}`;
    open = true;
  });
  return d;
}

// the band's area over the months where `keep(k)` holds (one area per unbroken run)
function bandOf(low, high, x, y, keep) {
  const runs = [];
  let run = [];
  low.forEach((v, k) => {
    if (v != null && high[k] != null && keep(k)) run.push(k);
    else if (run.length) { runs.push(run); run = []; }
  });
  if (run.length) runs.push(run);
  return runs.filter(r => r.length > 1).map(r => {
    // the upper edge left to right (a move to the first point, then lines), the lower edge back
    const top = r.map(k => `L${x(k).toFixed(1)} ${y(high[k]).toFixed(1)}`).join("").replace(/^L/, "M");
    const bottom = [...r].reverse().map(k => `L${x(k).toFixed(1)} ${y(low[k]).toFixed(1)}`).join("");
    return `${top}${bottom}Z`;
  });
}

export default function AlignedChart({ sides, unit, yTitle, height = HEIGHT }) {
  const length = Math.max(1, ...sides.map(s => {
    if (s.band) return s.band.p50.length;
    return Math.max(0, ...(s.lines || []).map(l => l.values.length));
  }));
  const months = Array.from({ length }, (_, k) => String(k + 1));
  const { wrap, width, hover, setHover, onKey } = useChartFrame(months, 240, 320);
  const innerW = width - M.left - M.right, innerH = height - M.top - M.bottom;
  // the y axis fits the medians and well lines (the band's upper edge may run off the top: a few strong wells'
  // early months would otherwise squash every median flat), up to twice the highest median
  let lineTop = 0, bandTop = 0;
  sides.forEach(s => {
    if (s.band) {
      s.band.p50.forEach(v => { if (v != null && v > lineTop) lineTop = v; });
      s.band.p90.forEach(v => { if (v != null && v > bandTop) bandTop = v; });
    }
    (s.lines || []).forEach(l => l.values.forEach(v => { if (v != null && v > lineTop) lineTop = v; }));
  });
  const top = Math.max(lineTop, Math.min(bandTop, lineTop * 2));
  const clip = `aligned-${useId().replace(/:/g, "")}`;
  const scale = niceScale(0, top || 1, tickCount(innerH, 34));
  let step = 1;
  if (length > 1) step = innerW / (length - 1);
  const x = k => M.left + k * step;
  const y = v => M.top + innerH - (v - scale.lo) / (scale.hi - scale.lo) * innerH;
  const onMove = e => {
    const box = e.currentTarget.getBoundingClientRect();
    const k = Math.round((e.clientX - box.left - M.left) / step);
    setHover(Math.max(0, Math.min(length - 1, k)));
  };
  let tip = null;
  if (hover != null) {
    // beside the crosshair, on whichever side has room, never past the chart's edges
    let left = x(hover) + 12;
    if (left > width - TIP_W) left = x(hover) - TIP_W - 12;
    left = Math.max(0, Math.min(left, width - TIP_W));
    tip = (
      <div style={{ ...tipStyles.tip, left, top: M.top, width: TIP_W, boxSizing: "border-box" }}>
        <div style={tipStyles.tipMonth}>Month {hover + 1}</div>
        {sides.map(s => <TipRows key={s.key} side={s} k={hover} />)}
      </div>
    );
  }
  return (
    <div ref={wrap} style={s.wrap}>
      <svg width={width} height={height} role="img" tabIndex={0} onKeyDown={onKey} style={s.svg}
        aria-label={`By producing month, ${unit}: ${sides.map(sd => sd.name).join(" and ")}`}
        onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {ticksOf(scale).map(v => (
          <g key={v}>
            <line x1={M.left} x2={M.left + innerW} y1={y(v)} y2={y(v)} stroke={GRID} />
            <text x={M.left - 6} y={y(v) + 4} textAnchor="end" style={s.tick}>{whole(v)}</text>
          </g>
        ))}
        {monthTicksOf(length, innerW).map(m => (
          <g key={m}>
            <line x1={x(m - 1)} x2={x(m - 1)} y1={M.top + innerH} y2={M.top + innerH + 4} stroke={C.axis} />
            <text x={x(m - 1)} y={M.top + innerH + 16} textAnchor="middle" style={s.tick}>{m}</text>
          </g>
        ))}
        <defs><clipPath id={clip}><rect x={M.left} y={M.top} width={innerW} height={innerH} /></clipPath></defs>
        <g clipPath={`url(#${clip})`}>{sides.map(sd => <Side key={sd.key} side={sd} x={x} y={y} />)}</g>
        {hover != null && <line x1={x(hover)} x2={x(hover)} y1={M.top} y2={M.top + innerH} stroke={C.axis} strokeDasharray="3 3" />}
        <AxisTitles left={M.left} right={M.left + innerW} top={M.top} bottom={M.top + innerH} height={height}
          x="Producing month" y={yTitle} />
      </svg>
      {tip}
    </div>
  );
}

// One side: its band and median (solid where 3+ wells, dashed where fewer), or each well's line
function Side({ side, x, y }) {
  if (side.lines) {
    return side.lines.map(l => (
      <path key={l.id} d={pathOf(l.values, x, y, () => true)} fill="none" stroke={side.colour} strokeWidth={2}
        strokeLinejoin="round" />
    ));
  }
  const { p10, p50, p90, count } = side.band;
  const enough = k => count[k] >= MIN_BAND;
  const few = k => count[k] < MIN_BAND || (k + 1 < count.length && count[k + 1] < MIN_BAND);
  return (
    <g>
      {bandOf(p10, p90, x, y, enough).map((d, i) => <path key={i} d={d} fill={side.colour} fillOpacity={0.16} stroke="none" />)}
      <path d={pathOf(p50, x, y, enough)} fill="none" stroke={side.colour} strokeWidth={2} strokeLinejoin="round" />
      <path d={pathOf(p50, x, y, few)} fill="none" stroke={side.colour} strokeWidth={1.5} strokeDasharray="4 3" />
    </g>
  );
}

// A side's rows in the tooltip: its median and wells that month, or each well's value
function TipRows({ side, k }) {
  const dot = <span style={{ ...s.dot, background: side.colour }} />;
  if (side.lines) {
    return side.lines.filter(l => l.values[k] != null).map(l => (
      <div key={l.id} style={tipStyles.tipRow}>{dot}<span style={s.tipName}>{l.label}</span><b>{whole(l.values[k])}</b></div>
    ));
  }
  const v = side.band.p50[k];
  if (v == null) return null;
  return (
    <div style={tipStyles.tipRow}>{dot}<span style={s.tipName}>P50 · {side.band.count[k]} wells</span><b>{whole(v)}</b></div>
  );
}

const s = {
  wrap: { position: "relative", width: "100%" },
  svg: { display: "block", outline: "none" },
  tick: { fill: C.muted, fontSize: 11, fontVariantNumeric: "tabular-nums" },
  dot: { width: 8, height: 8, borderRadius: "50%", flex: "none" },
  tipName: { color: C.textSoft, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
             maxWidth: 140 }
};
