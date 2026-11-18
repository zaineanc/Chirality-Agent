import React, { useEffect, useRef, useState } from "react";
import { C } from "../../styles/theme";

// PROTOTYPE: the two standard directional plots of a well. Vertical section: true vertical depth (down) against the
// distance along the well's closure direction (the bearing from the surface location to total depth), with the
// formation layers (TVD where this well enters each) and the frac stages. Plan view: north against east from the
// surface location, at the same scale on both axes. Hover a stage for its depth. `colours` = each formation's colour (the
// 3D tab's), `hidden` = the formations filtered out there.
// a number with separators, "—" when missing; a float rounding error near zero shows as 0, not -0
const num = (v, d = 0) => {
  if (v == null) return "—";
  let value = Number(v);
  if (Math.abs(v) < 1e-9) value = 0;
  return value.toLocaleString(undefined, { maximumFractionDigits: d });
};
// an SVG path command: move to the first point, then line to each next one
const pathCommand = k => {
  if (k) return "L";
  return "M";
};
const PAD = { l: 58, r: 16, t: 42, b: 34 };  // the top leaves room for the title, then the axis unit

function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 5, 10].map(k => k * p).find(v => v >= raw) || 10 * p;
}
const ticks = (lo, hi, n) => {
  const step = niceStep((hi - lo) / n), out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(v);
  return out;
};

export default function WellSectionView({ data, colours = {}, hidden = new Set() }) {
  const box = useRef(null);
  const [size, setSize] = useState({ w: 900, h: 500 });
  const [hover, setHover] = useState(null);
  useEffect(() => {
    if (!box.current) return undefined;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);
  const path = data.path;
  const [, e1, n1] = path[path.length - 1];
  const az = Math.atan2(e1, n1);                       // the closure bearing, radians from north
  const vs = (e, n) => e * Math.sin(az) + n * Math.cos(az);
  const tvdAt = md => {
    const i = path.findIndex(r => r[0] >= md);
    if (i === 0) return path[0][3];
    if (i < 0) return path[path.length - 1][3];  // deeper than the last survey point
    const t = (md - path[i - 1][0]) / (path[i][0] - path[i - 1][0] || 1);
    return path[i - 1][3] + t * (path[i][3] - path[i - 1][3]);
  };
  const wide = size.w > 760;
  // wide: the section and the plan side by side; narrow: stacked
  let direction = "column";
  let secW = size.w, planW = size.w;
  let secH = size.h * 0.6, planH = size.h - secH - 12;
  if (wide) {
    direction = "row";
    secW = size.w * 0.62;
    planW = size.w - secW - 12;
    secH = size.h;
    planH = size.h;
  }

  // vertical section
  const vsAll = path.map(([, e, n]) => vs(e, n));
  const vsLo = Math.min(0, ...vsAll), vsHi = Math.max(...vsAll) * 1.04;
  const tvdHi = Math.max(...path.map(r => r[3])) * 1.03;
  const sx = v => PAD.l + ((v - vsLo) / (vsHi - vsLo || 1)) * (secW - PAD.l - PAD.r);
  const sy = t => PAD.t + (t / tvdHi) * (secH - PAD.t - PAD.b);
  const secLine = path.map(([, e, n, t], k) => `${pathCommand(k)}${sx(vs(e, n))},${sy(t)}`).join("");

  // plan view: one scale for east and north
  const es = path.map(r => r[1]), ns = path.map(r => r[2]);
  const eLo = Math.min(0, ...es), eHi = Math.max(0, ...es), nLo = Math.min(0, ...ns), nHi = Math.max(0, ...ns);
  const span = Math.max(eHi - eLo, nHi - nLo, 200) * 1.15;
  const scale = Math.min((planW - PAD.l - PAD.r) / span, (planH - PAD.t - PAD.b) / span);
  const cx = (eLo + eHi) / 2, cy = (nLo + nHi) / 2;
  const px = e => PAD.l + (planW - PAD.l - PAD.r) / 2 + (e - cx) * scale;
  const py = nn => PAD.t + (planH - PAD.t - PAD.b) / 2 - (nn - cy) * scale;
  const planLine = path.map(([, e, nn], k) => `${pathCommand(k)}${px(e)},${py(nn)}`).join("");
  const bearing = ((az * 180) / Math.PI + 360) % 360;

  return (
    <div ref={box} style={{ ...s.box, flexDirection: direction }}>
      <svg width={secW} height={secH} style={s.svg} role="img" aria-label="Vertical section">
        <text x={PAD.l} y={16} fill={C.text} fontSize={13} fontWeight={600}>Vertical section · along {num(bearing)}°</text>
        {data.formations.filter(f => !hidden.has(f.name)).map(f => {
          const top = tvdAt(f.top_md), base = Math.max(tvdAt(f.base_md), top + 2), colour = colours[f.name] || C.muted;
          return (
            <g key={f.name}>
              <rect x={PAD.l} y={sy(top)} width={secW - PAD.l - PAD.r} height={sy(base) - sy(top)}
                fill={colour} fillOpacity={0.16} />
              <line x1={PAD.l} x2={secW - PAD.r} y1={sy(top)} y2={sy(top)} stroke={colour} strokeOpacity={0.8} />
              {sy(base) - sy(top) > 11 && <text x={secW - PAD.r - 4} y={sy(top) + 11} fill={C.textSoft} fontSize={10} textAnchor="end">{f.name}</text>}
            </g>
          );
        })}
        {ticks(0, tvdHi, 6).map(t => (
          <g key={`t${t}`}>
            <line x1={PAD.l} x2={secW - PAD.r} y1={sy(t)} y2={sy(t)} stroke={C.line} strokeOpacity={0.6} />
            <text x={PAD.l - 6} y={sy(t) + 4} fill={C.muted} fontSize={10} textAnchor="end">{num(t)}</text>
          </g>
        ))}
        {ticks(vsLo, vsHi, 6).map(v => (
          <text key={`v${v}`} x={sx(v)} y={secH - PAD.b + 16} fill={C.muted} fontSize={10} textAnchor="middle">{num(v)}</text>
        ))}
        <text x={PAD.l - 44} y={PAD.t - 8} fill={C.muted} fontSize={10}>TVD (m)</text>
        <text x={secW - PAD.r} y={secH - 4} fill={C.muted} fontSize={10} textAnchor="end">Vertical section (m)</text>
        <path d={secLine} stroke="var(--log-rop)" strokeWidth={2} fill="none" />
        {data.stages.map(st => (
          <circle key={st.zone} cx={sx(vs(st.xyz[0], st.xyz[1]))} cy={sy(st.xyz[2])} r={4} fill="var(--log-stage-top)"
            onPointerEnter={() => setHover(st)} onPointerLeave={() => setHover(null)} />
        ))}
        {hover && <text x={PAD.l + 8} y={PAD.t + 14} fill="var(--log-stage-top)" fontSize={11}>
          Stage {hover.zone} · {num(hover.md, 1)} m MD · {num(hover.xyz[2], 1)} m TVD · proppant {num(hover.proppant_t, 1)} t</text>}
      </svg>
      <svg width={planW} height={planH} style={s.svg} role="img" aria-label="Plan view">
        <text x={PAD.l} y={16} fill={C.text} fontSize={13} fontWeight={600}>Plan view</text>
        {ticks(cx - span / 2, cx + span / 2, 4).map(v => (
          <g key={`e${v}`}>
            <line x1={px(v)} x2={px(v)} y1={PAD.t} y2={planH - PAD.b} stroke={C.line} strokeOpacity={0.6} />
            <text x={px(v)} y={planH - PAD.b + 16} fill={C.muted} fontSize={10} textAnchor="middle">{num(v)}</text>
          </g>
        ))}
        {ticks(cy - span / 2, cy + span / 2, 4).map(v => (
          <g key={`n${v}`}>
            <line x1={PAD.l} x2={planW - PAD.r} y1={py(v)} y2={py(v)} stroke={C.line} strokeOpacity={0.6} />
            <text x={PAD.l - 6} y={py(v) + 4} fill={C.muted} fontSize={10} textAnchor="end">{num(v)}</text>
          </g>
        ))}
        <text x={planW - PAD.r} y={planH - 4} fill={C.muted} fontSize={10} textAnchor="end">East (m)</text>
        <text x={PAD.l - 44} y={PAD.t - 8} fill={C.muted} fontSize={10}>North (m)</text>
        <path d={planLine} stroke="var(--log-rop)" strokeWidth={2} fill="none" />
        {data.stages.map(st => <circle key={st.zone} cx={px(st.xyz[0])} cy={py(st.xyz[1])} r={3.5} fill="var(--log-stage-top)" />)}
        <circle cx={px(0)} cy={py(0)} r={5} fill={C.text} />
        <text x={px(0) + 8} y={py(0) + 4} fill={C.text} fontSize={11}>Surface</text>
        <text x={px(e1) + 8} y={py(n1) + 4} fill={C.textSoft} fontSize={11}>TD {num(data.td_md)} m MD</text>
      </svg>
    </div>
  );
}

const s = {
  box: { flex: 1, minHeight: 300, display: "flex", gap: 12, overflow: "hidden" },
  svg: { display: "block", background: C.bg, borderRadius: 6, flex: "none" }
};
