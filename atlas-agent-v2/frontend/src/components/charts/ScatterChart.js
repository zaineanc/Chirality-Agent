import React, { useCallback, useRef, useState } from "react";
import { AxisTitles } from "./TimeSeriesChart";
import { compact } from "../../utils/units";
import { C } from "../../styles/theme";

// A scatter of points on log scales (water, production: both span orders of magnitude). points: [{ key, x, y, group,
// label }]; groups: { group: { color, label, radius } } drawn in that order (the last on top); points at or below zero
// are left out. onPoint(point) on a click; picked: a point's key, ringed. xTitle / yTitle: the axes' titles.
const M = { top: 12, right: 16, bottom: 44, left: 64 };
const STEPS = [1, 2, 5];

export default function ScatterChart({ points, groups, xTitle, yTitle, height = 260, onPoint, picked,
                                       formatX = compact, formatY = compact }) {
  const [width, setWidth] = useState(0);
  const observer = useRef(null);
  const wrap = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    observer.current.observe(node);
  }, []);
  const [hover, setHover] = useState(null);
  const shown = points.filter(p => p.x > 0 && p.y > 0);
  const innerW = Math.max(width - M.left - M.right, 10);
  const innerH = height - M.top - M.bottom;
  const xs = logRange(shown.map(p => p.x));
  const ys = logRange(shown.map(p => p.y));
  const x = v => M.left + ((Math.log10(v) - xs[0]) / (xs[1] - xs[0])) * innerW;
  const y = v => M.top + innerH - ((Math.log10(v) - ys[0]) / (ys[1] - ys[0])) * innerH;
  const xTicks = ticks(xs, innerW / 70);
  const yTicks = ticks(ys, innerH / 36);
  const order = Object.keys(groups);
  const drawn = [...shown].sort((a, b) => order.indexOf(a.group) - order.indexOf(b.group));
  let tip = null;
  if (hover) {
    let left = x(hover.x) + 10;
    if (left > width - 180) left = x(hover.x) - 190;
    tip = (
      <div style={{ ...s.tip, left, top: Math.max(y(hover.y) - 40, 0) }}>
        <div style={s.tipName}>{hover.label}</div>
        <div>{formatX(hover.x)} · {formatY(hover.y)}</div>
      </div>
    );
  }
  return (
    <div ref={wrap} style={s.wrap}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`${yTitle} against ${xTitle}`}>
          {yTicks.map(t => (
            <g key={`y${t}`}>
              <line x1={M.left} x2={M.left + innerW} y1={y(t)} y2={y(t)} stroke={C.grid} />
              <text x={M.left - 6} y={y(t) + 4} textAnchor="end" style={s.tick}>{formatY(t)}</text>
            </g>
          ))}
          {xTicks.map(t => (
            <text key={`x${t}`} x={x(t)} y={M.top + innerH + 16} textAnchor="middle" style={s.tick}>{formatX(t)}</text>
          ))}
          <AxisTitles left={M.left} right={M.left + innerW} top={M.top} bottom={M.top + innerH} height={height}
            x={xTitle} y={yTitle} />
          {drawn.map(p => {
            const g = groups[p.group];
            let stroke = "none";
            if (p.key === picked) stroke = C.text;
            return (
              <circle key={p.key} cx={x(p.x)} cy={y(p.y)} r={g.radius || 3} fill={g.color} fillOpacity={0.75}
                stroke={stroke} strokeWidth={2} style={pointStyle(onPoint)}
                onMouseEnter={() => setHover(p)} onMouseLeave={() => setHover(null)}
                onClick={() => onPoint && onPoint(p)} />
            );
          })}
        </svg>
      )}
      {tip}
      <div style={s.legend}>
        {order.map(k => (
          <span key={k} style={s.key}><span style={{ ...s.dot, background: groups[k].color }} />{groups[k].label}</span>
        ))}
      </div>
    </div>
  );
}

function pointStyle(onPoint) {
  if (onPoint) return { cursor: "pointer" };
  return undefined;
}

// [low, high] in log10, padded a little, from the values (1 to 10 when there are none)
function logRange(values) {
  if (!values.length) return [0, 1];
  let lo = Math.log10(Math.min(...values)), hi = Math.log10(Math.max(...values));
  if (hi - lo < 0.5) {
    lo -= 0.25;
    hi += 0.25;
  }
  const pad = (hi - lo) * 0.04;
  return [lo - pad, hi + pad];
}

// 1-2-5 ticks inside the range, thinned to at most `room` of them
function ticks([lo, hi], room) {
  const out = [];
  for (let p = Math.floor(lo); p <= Math.ceil(hi); p++) {
    STEPS.forEach(m => {
      const v = m * 10 ** p;
      const l = Math.log10(v);
      if (l >= lo && l <= hi) out.push(v);
    });
  }
  let kept = out;
  if (out.length > room) kept = out.filter(v => Math.abs(Math.log10(v) % 1) < 1e-9);
  return kept;
}

const s = {
  wrap: { position: "relative", width: "100%" },
  tick: { fill: C.muted, fontSize: 11 },
  tip: { position: "absolute", pointerEvents: "none", background: C.surface, border: `1px solid ${C.line}`,
         borderRadius: 6, padding: "6px 8px", fontSize: 12, color: C.text, boxShadow: C.shadowFloat, maxWidth: 180 },
  tipName: { fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  legend: { display: "flex", gap: 14, fontSize: 12, color: C.textSoft, paddingLeft: M.left },
  key: { display: "inline-flex", alignItems: "center", gap: 6 },
  dot: { width: 8, height: 8, borderRadius: 4, display: "inline-block" }
};
