import React, { useEffect, useRef, useState } from "react";
import { C } from "../../styles/theme";

// PROTOTYPE: the two standard directional plots of a well. Vertical section: true vertical depth (down) against the
// distance along the well's closure direction (the bearing from the surface location to total depth), with the
// formation layers (TVD where this well enters each) and the frac stages. Plan view: north against east from the
// surface location, at the same scale on both axes. Hover a stage for its depth.
const EARTH = ["#e3cf9a", "#c9a96a", "#a8824a", "#86603a", "#5e3f27"];
const earth = t => {
  const x = Math.max(0, Math.min(1, t)) * (EARTH.length - 1);
  const i = Math.min(EARTH.length - 2, Math.floor(x));
  const mix = (a, b, f) => Math.round(a + (b - a) * f);
  const [p, q] = [EARTH[i], EARTH[i + 1]].map(h => [1, 3, 5].map(j => parseInt(h.slice(j, j + 2), 16)));
  return `rgb(${p.map((v, k) => mix(v, q[k], x - i)).join(",")})`;
};
const num = (v, d = 0) => (v == null ? "—" : (Math.abs(v) < 1e-9 ? 0 : Number(v)).toLocaleString(undefined, { maximumFractionDigits: d }));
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

export default function WellSectionView({ data }) {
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
    if (i <= 0) return i === 0 ? path[0][3] : path[path.length - 1][3];
    const t = (md - path[i - 1][0]) / (path[i][0] - path[i - 1][0] || 1);
    return path[i - 1][3] + t * (path[i][3] - path[i - 1][3]);
  };
  const wide = size.w > 760;
  const secW = wide ? size.w * 0.62 : size.w, planW = wide ? size.w - secW - 12 : size.w;
  const secH = wide ? size.h : size.h * 0.6, planH = wide ? size.h : size.h - secH - 12;

  // vertical section
  const vsAll = path.map(([, e, n]) => vs(e, n));
  const vsLo = Math.min(0, ...vsAll), vsHi = Math.max(...vsAll) * 1.04;
  const tvdHi = Math.max(...path.map(r => r[3])) * 1.03;
  const sx = v => PAD.l + ((v - vsLo) / (vsHi - vsLo || 1)) * (secW - PAD.l - PAD.r);
  const sy = t => PAD.t + (t / tvdHi) * (secH - PAD.t - PAD.b);
  const secLine = path.map(([, e, n, t], k) => `${k ? "L" : "M"}${sx(vs(e, n))},${sy(t)}`).join("");
  const n = data.formations.length;

  // plan view: one scale for east and north
  const es = path.map(r => r[1]), ns = path.map(r => r[2]);
  const eLo = Math.min(0, ...es), eHi = Math.max(0, ...es), nLo = Math.min(0, ...ns), nHi = Math.max(0, ...ns);
  const span = Math.max(eHi - eLo, nHi - nLo, 200) * 1.15;
  const scale = Math.min((planW - PAD.l - PAD.r) / span, (planH - PAD.t - PAD.b) / span);
  const cx = (eLo + eHi) / 2, cy = (nLo + nHi) / 2;
  const px = e => PAD.l + (planW - PAD.l - PAD.r) / 2 + (e - cx) * scale;
  const py = nn => PAD.t + (planH - PAD.t - PAD.b) / 2 - (nn - cy) * scale;
  const planLine = path.map(([, e, nn], k) => `${k ? "L" : "M"}${px(e)},${py(nn)}`).join("");
  const bearing = ((az * 180) / Math.PI + 360) % 360;

  return (
    <div ref={box} style={{ ...s.box, flexDirection: wide ? "row" : "column" }}>
      <svg width={secW} height={secH} style={s.svg} role="img" aria-label="Vertical section">
        <text x={PAD.l} y={16} fill={C.text} fontSize={13} fontWeight={600}>Vertical section · along {num(bearing)}°</text>
        {data.formations.map((f, k) => {
          const top = tvdAt(f.top_md), base = Math.max(tvdAt(f.base_md), top + 2);
          return (
            <g key={f.name}>
              <rect x={PAD.l} y={sy(top)} width={secW - PAD.l - PAD.r} height={sy(base) - sy(top)}
                fill={earth(n > 1 ? k / (n - 1) : 0)} fillOpacity={0.16} />
              <line x1={PAD.l} x2={secW - PAD.r} y1={sy(top)} y2={sy(top)} stroke={earth(n > 1 ? k / (n - 1) : 0)} strokeOpacity={0.7} />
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
        <path d={secLine} stroke="#e8edf3" strokeWidth={2} fill="none" />
        {data.stages.map(st => (
          <circle key={st.zone} cx={sx(vs(st.xyz[0], st.xyz[1]))} cy={sy(st.xyz[2])} r={4} fill="#48b8c8"
            onPointerEnter={() => setHover(st)} onPointerLeave={() => setHover(null)} />
        ))}
        {hover && <text x={PAD.l + 8} y={PAD.t + 14} fill="#7fd3de" fontSize={11}>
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
        <path d={planLine} stroke="#e8edf3" strokeWidth={2} fill="none" />
        {data.stages.map(st => <circle key={st.zone} cx={px(st.xyz[0])} cy={py(st.xyz[1])} r={3.5} fill="#48b8c8" />)}
        <circle cx={px(0)} cy={py(0)} r={5} fill={C.gold} />
        <text x={px(0) + 8} y={py(0) + 4} fill={C.gold} fontSize={11}>Surface</text>
        <text x={px(e1) + 8} y={py(n1) + 4} fill={C.textSoft} fontSize={11}>TD {num(data.td_md)} m MD</text>
      </svg>
    </div>
  );
}

const s = {
  box: { flex: 1, minHeight: 300, display: "flex", gap: 12, overflow: "hidden" },
  svg: { display: "block", background: C.bg, borderRadius: 10, flex: "none" }
};
