import React, { useEffect, useRef, useState } from "react";
import { C } from "../../styles/theme";
import { SURFACE, monthLabel, monthTicks, tickLabel } from "./TimeSeriesChart";

// Monthly columns in plain SVG, for counts (wells spudded, releases, facilities bought and sold). A series with
// `down: true` hangs below the zero line (e.g. facilities sold under facilities bought), so the two read as opposites
// on one axis. Columns are at most 24px wide with a 4px rounded data end, square at the baseline; hovering (or arrow
// keys) highlights a month and lists every series for it.
//   months: ["2022-01", ...]; series: [{ key, label, color, values: [number per month], down? }]
const GRID = "#454545";
const ZERO = "#7a7a7a";
const M = { top: 10, right: 12, bottom: 36, left: 48 };

export default function ColumnChart({ months, series, height = 170, formatValue = v => Math.round(v).toLocaleString() }) {
  const wrap = useRef(null);
  const [width, setWidth] = useState(600);
  const [hoverState, setHover] = useState(null);
  useEffect(() => {
    if (!wrap.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(260, entry.contentRect.width)));
    observer.observe(wrap.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => setHover(null), [months.length, months[0]]);  // eslint-disable-line react-hooks/exhaustive-deps

  const n = months.length;
  const hover = hoverState !== null && hoverState < n ? hoverState : null;
  const innerW = width - M.left - M.right, innerH = height - M.top - M.bottom;
  const slot = innerW / Math.max(n, 1);
  const up = series.filter(s => !s.down), down = series.filter(s => s.down);
  const top = Math.max(1, ...up.flatMap(s => s.values.map(v => v || 0)));
  const bottom = Math.max(0, ...down.flatMap(s => s.values.map(v => v || 0)));
  const niceStep = span => {
    const raw = span / 3;
    const power = 10 ** Math.floor(Math.log10(raw || 1));
    return [1, 2, 2.5, 5, 10].map(f => f * power).find(st => st >= raw) || power;
  };
  const step = niceStep(top + bottom);
  const yMax = Math.ceil(top / step) * step, yMin = -Math.ceil(bottom / step) * step;
  const y = v => M.top + ((yMax - v) / (yMax - yMin || 1)) * innerH;
  const ticks = [];
  for (let t = yMin; t <= yMax + 1e-9; t += step) ticks.push(t);
  const { ticks: xTicks, yearsOnly } = monthTicks(months, innerW);
  // Several up-series share a month side by side; down-series sit under them
  const barW = Math.max(2, Math.min(24, (slot * 0.7) / Math.max(up.length, down.length, 1)));
  const x0 = i => M.left + i * slot + slot / 2;

  // A column from the zero line to v, with a 4px rounded data end (top for up, bottom for down) and a square base
  const column = (cx, v, isDown, color, key) => {
    if (!v) return null;
    const h = Math.abs(y(0) - y(isDown ? -v : v));
    const r = Math.min(4, h, barW / 2);
    const left = cx - barW / 2, right = cx + barW / 2, base = y(0);
    const d = isDown
      ? `M${left},${base} H${right} V${base + h - r} Q${right},${base + h} ${right - r},${base + h} H${left + r} Q${left},${base + h} ${left},${base + h - r} Z`
      : `M${left},${base} V${base - h + r} Q${left},${base - h} ${left + r},${base - h} H${right - r} Q${right},${base - h} ${right},${base - h + r} V${base} Z`;
    return <path key={key} d={d} fill={color} />;
  };
  const offset = (k, count) => (k - (count - 1) / 2) * (barW + 2);  // 2px gap between side-by-side columns

  const indexAt = clientX => {
    const box = wrap.current.getBoundingClientRect();
    return Math.min(n - 1, Math.max(0, Math.floor((clientX - box.left - M.left) / slot)));
  };
  const onKey = e => {
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      setHover(h => Math.min(n - 1, Math.max(0, (h ?? n - 1) + (e.key === "ArrowRight" ? 1 : -1))));
    } else if (e.key === "Escape") setHover(null);
  };
  const tipLeft = hover !== null && x0(hover) > width - 200;

  return (
    <div ref={wrap} style={{ position: "relative", background: SURFACE, borderRadius: 2 }} tabIndex={0} onKeyDown={onKey}
      onBlur={() => setHover(null)} aria-label={`Column chart of ${series.map(s => s.label).join(", ")} by month; arrow keys move through the months`}>
      <svg width={width} height={height} role="img" style={{ display: "block" }}
        onPointerMove={e => setHover(indexAt(e.clientX))} onPointerLeave={() => setHover(null)}>
        {ticks.map(t => (
          <g key={t}>
            <line x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? ZERO : GRID} />
            <text x={M.left - 8} y={y(t)} dy="0.32em" textAnchor="end" style={s.tick}>{tickLabel(Math.abs(t), step)}</text>
          </g>
        ))}
        {hover !== null && <rect x={M.left + hover * slot} y={M.top} width={slot} height={innerH} fill="#ffffff" fillOpacity={0.06} />}
        {months.map((m, i) => (
          <g key={m}>
            {up.map((sr, k) => column(x0(i) + offset(k, up.length), sr.values[i], false, sr.color, sr.key))}
            {down.map((sr, k) => column(x0(i) + offset(k, down.length), sr.values[i], true, sr.color, sr.key))}
          </g>
        ))}
        {xTicks.map(t => (
          <g key={t.m}>
            <text x={x0(t.i)} y={height - M.bottom + 16} textAnchor="middle" style={s.tick}>
              {yearsOnly ? t.m.slice(0, 4) : monthLabel(t.m).slice(0, 3)}
            </text>
            {!yearsOnly && (t.month === 1 || t.i === xTicks[0].i) && (
              <text x={x0(t.i)} y={height - M.bottom + 29} textAnchor="middle" style={s.year}>{t.m.slice(0, 4)}</text>
            )}
          </g>
        ))}
      </svg>
      {hover !== null && (
        <div style={{ ...s.tip, top: M.top, ...(tipLeft ? { right: width - x0(hover) + 14 } : { left: x0(hover) + 14 }) }}>
          <div style={s.tipMonth}>{monthLabel(months[hover])}</div>
          {series.map(sr => (
            <div key={sr.key} style={s.tipRow}>
              <span style={{ ...s.key, background: sr.color }} />
              <span style={s.tipValue}>{sr.values[hover] == null ? "—" : formatValue(sr.values[hover])}</span>
              <span style={s.tipName}>{sr.label}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const s = {
  tick: { fill: C.muted, fontSize: 11, fontVariantNumeric: "tabular-nums" },
  year: { fill: C.textSoft, fontSize: 10, fontWeight: 700 },
  tip: {
    position: "absolute", pointerEvents: "none", background: C.nav, border: `1px solid ${C.border}`, borderRadius: 2,
    padding: "8px 10px", minWidth: 150, boxShadow: "0 2px 8px rgba(0,0,0,0.35)", zIndex: 2
  },
  tipMonth: { fontSize: 12, color: C.muted, marginBottom: 4 },
  tipRow: { display: "flex", alignItems: "center", gap: 6, fontSize: 13, lineHeight: 1.6 },
  tipValue: { color: C.text, fontWeight: 700, fontVariantNumeric: "tabular-nums" },
  tipName: { color: C.textSoft },
  key: { width: 10, height: 10, borderRadius: 2, flex: "none" }
};
