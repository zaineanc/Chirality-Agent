import React, { useEffect, useMemo, useRef, useState } from "react";
import { C, ui, styleIf } from "../../styles/theme";
import { LITH } from "./wellColours";
import { num, niceStep } from "./format";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Icon from "../common/Icon";
import { GR_MAX, GR_CUTOFF, ROP_MAX, GAS_MAX, C_MIN, C_MAX, PORO_MAX, GAS, SHOW, WINDOWS, Key,
         readoutAt, Readout } from "./WellLogView";
import { useStageFocus, STAGE_COLOUR } from "./WellLogStages";

// PROTOTYPE: the composite log laid out along the lateral, as geosteering displays do: measured depth (MD) runs left to
// right (heel to toe) and every track is a band across the page. On top, the well path in true vertical depth (TVD),
// coloured by the formation the bit is in, with a dashed line at the TVD where the well entered each formation (one well
// gives no dip, so the layers aren't drawn as flat bands: the well can climb within a zone it entered lower); then
// formations along MD, the MD axis with frac stages,
// lithology (each 0.5 m interval as percentages of its described cells, stacked up the band), gamma ray with sand /
// shale shading at the cutoff, ROP, total gas, C1–C5 (log scale) and porosity with show evaluation. Wheel or drag to
// move along the hole; the window buttons set the length shown. `colours` / `hidden` = the 3D tab's formation colours
// and the formations filtered out there; `formations` = the 3D data's (top and base MD); `stages` = { intervals, picked,
// focus } (WellLogStages.js): the picked stages' intervals are highlighted and the window follows the pick.
const GUTTERS = [124, 84], RIGHT = 10;  // the name and scale column: wide, and on a narrow screen (with short names)
const GAP_M = 2;  // metres without a sample that break a curve
const SHORT = { path: "TVD (m)", md: "MD (m)", poro: "Porosity" };
// the bands: [key, name, weight, least height in px]
const BANDS = [["path", "Well path · TVD (m)", 3, 120], ["formation", "Formation", 0.55, 20], ["md", "MD (m) · stages", 0.7, 26],
               ["lith", "Lithology", 1, 30], ["gr", "Gamma ray", 1.7, 54], ["rop", "ROP", 1.1, 36], ["gas", "Total gas", 1.2, 40],
               ["c", "C1–C5", 1.7, 54], ["poro", "Porosity · show", 1, 34]];
// an SVG path command: move to the first point, then line to each next one
const pathCommand = k => {
  if (k) return "L";
  return "M";
};

export default function WellLogLateral({ data, path, formations, colours = {}, hidden = new Set(), controls, stages: chosen }) {
  const [span, setSpan] = useState("all");
  const [start, setStart] = useState(null);
  useStageFocus(chosen.focus, setSpan, setStart);
  const [hover, setHover] = useState(null);   // the pointer's x in px (null = off the plot)
  const [box, setBox] = useState({ w: 900, h: 520 });
  const ref = useRef(null);
  const drag = useRef(null);
  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([e]) => setBox({ w: Math.max(280, e.contentRect.width), h: Math.max(380, e.contentRect.height) }));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);

  const extent = useMemo(() => {
    const md = data.track.md, lith = data.lithology.rows;
    if (!md.length && !lith.length) return [0, 1];
    return [Math.min(md[0] ?? Infinity, lith[0]?.[0] ?? Infinity), Math.max(md[md.length - 1] ?? 0, lith[lith.length - 1]?.[1] ?? 0)];
  }, [data]);
  // the length shown: the whole log, or the window picked (never longer than the log)
  let size = extent[1] - extent[0];
  if (span !== "all") size = Math.min(span, extent[1] - extent[0]);
  const from = Math.max(extent[0], Math.min(start ?? extent[0], extent[1] - size));
  let G = GUTTERS[0];
  if (box.w < 560) G = GUTTERS[1];  // the narrow gutter, with short band names
  const plotW = box.w - G - RIGHT;
  const X = md => G + ((md - from) / size) * plotW;
  const mdAt = px => from + ((px - G) / plotW) * size;
  const moveTo = f => setStart(Math.max(extent[0], Math.min(extent[1] - size, f)));

  // band heights: by weight in the space there is, never under their least height (then the panel scrolls down)
  const bands = useMemo(() => {
    const total = BANDS.reduce((t, b) => t + b[2], 0);
    const free = box.h - 8;
    let y = 0;
    return BANDS.map(([key, name, weight, least]) => {
      const h = Math.max(least, Math.floor((weight / total) * free));
      const band = { key, name, y, h };
      y += h;
      return band;
    });
  }, [box.h]);
  const B = Object.fromEntries(bands.map(b => [b.key, b]));
  const height = bands[bands.length - 1].y + bands[bands.length - 1].h;

  // the curves sampled once per pixel column (mean of the samples in it), so a long log stays light to draw
  const cols = useMemo(() => {
    const { md, curves } = data.track;
    const out = [];
    let i = md.findIndex(m => m >= from);
    if (i < 0) return out;
    for (let px = 0; px < plotW; px += 1) {
      const lo = from + (px / plotW) * size, hi = from + ((px + 1) / plotW) * size;
      const acc = {};
      while (i < md.length && md[i] < hi) {
        if (md[i] >= lo) for (const k in curves) { const v = curves[k][i]; if (v != null) (acc[k] = acc[k] || []).push(v); }
        i += 1;
      }
      out.push(Object.fromEntries(Object.entries(acc).map(([k, v]) => [k, v.reduce((a, b) => a + b, 0) / v.length])));
    }
    return out;
  }, [data, from, size, plotW]);

  const tvdAt = md => {
    const i = path.findIndex(r => r[0] >= md);
    if (i === 0) return path[0][3];
    if (i < 0) return path[path.length - 1][3];  // deeper than the last survey point
    const t = (md - path[i - 1][0]) / (path[i][0] - path[i - 1][0] || 1);
    return path[i - 1][3] + t * (path[i][3] - path[i - 1][3]);
  };

  const codes = data.lithology.codes;
  const inView = data.lithology.rows.filter(r => r[1] > from && r[0] < from + size);
  // more intervals than pixel columns: intervals sharing a column are merged (counts summed, mean porosity, best show)
  let visible = inView;
  if (inView.length > plotW) {
    visible = Object.values(inView.reduce((acc, r) => {
      const px = Math.floor(X(r[0]) - G);
      const b = acc[px] || (acc[px] = [mdAt(G + px), mdAt(G + px + 1), r[2].map(() => 0), [], null]);
      r[2].forEach((n, k) => { b[2][k] += n; });
      if (r[3] != null) b[3].push(r[3]);
      const rank = { Good: 3, Fair: 2, Poor: 1 };
      if (r[4] && (rank[r[4]] || 0) > (rank[b[4]] || 0)) b[4] = r[4];
      return acc;
    }, {})).map(b => {
      let porosity = null;
      if (b[3].length) porosity = b[3].reduce((a, v) => a + v, 0) / b[3].length;
      return [b[0], b[1], b[2], porosity, b[4]];
    });
  }
  const span0 = r => Math.max(0.6, X(Math.min(r[1], from + size)) - X(Math.max(r[0], from)));

  // the formations drawn (top and base MD; the log's own list when the 3D data has none)
  let allForms = data.formations;
  if (formations?.length) allForms = formations;
  const forms = allForms.filter(f => !hidden.has(f.name));
  const formsInView = forms.filter(f => (f.base_md ?? f.top_md) >= from && f.top_md <= from + size);

  // the well path band: TVD (down) against MD, scaled to the path in view
  const pathIn = path.filter(r => r[0] >= from && r[0] <= from + size);
  const pts = [[from, tvdAt(from)], ...pathIn.map(r => [r[0], r[3]]), [from + size, tvdAt(from + size)]];
  const tvds = pts.map(p => p[1]);
  const tLo0 = Math.min(...tvds), tHi0 = Math.max(...tvds);
  const pad = Math.max(4, (tHi0 - tLo0) * 0.25);
  const tLo = tLo0 - pad, tHi = tHi0 + pad;
  const P = B.path;
  const yT = t => P.y + 16 + ((t - tLo) / (tHi - tLo || 1)) * (P.h - 22);
  // the path in runs of one formation each (the formation at each segment's midpoint), drawn in its colour
  const formationAt = m => forms.find(f => f.top_md <= m && m < (f.base_md ?? Infinity));
  const runs = [];
  pts.slice(1).forEach(([m, tv], k) => {
    const [m0, t0] = pts[k];
    const f = formationAt((m0 + m) / 2);
    const last = runs[runs.length - 1];
    if (last && last.f === f) last.pts.push([m, tv]);
    else runs.push({ f, pts: [[m0, t0], [m, tv]] });
  });
  const tvdTicks = (() => {
    const step = niceStep((tHi - tLo) / Math.max(2, (P.h - 22) / 34)), out = [];
    for (let v = Math.ceil(tLo / step) * step; v <= tHi; v += step) out.push(v);
    return out;
  })();

  const lin = (band, v, max) => B[band].y + B[band].h - 4 - Math.max(0, Math.min(1, v / max)) * (B[band].h - 18);
  const logy = v => B.c.y + B.c.h - 4 - Math.max(0, Math.min(1, (Math.log10(Math.max(v, C_MIN)) - Math.log10(C_MIN)) /
    (Math.log10(C_MAX) - Math.log10(C_MIN)))) * (B.c.h - 18);
  // a curve joins its samples across pixel columns without one (zoomed in, under one sample per column) and breaks
  // only at a real gap in the log (over GAP_M metres)
  const gapPx = Math.max(2, (GAP_M / size) * plotW);
  const curve = (key, fy) => {
    let d = "", last = null;
    cols.forEach((r, px) => {
      if (r[key] == null) return;
      let command = "M";
      if (last != null && px - last <= gapPx) command = "L";
      d += `${command}${G + px + 0.5},${fy(r[key])}`;
      last = px;
    });
    return d;
  };
  const step = niceStep(size / Math.max(3, plotW / 90));
  const ticks = [];
  for (let m = Math.ceil(from / step) * step; m <= from + size; m += step) ticks.push(m);
  const stages = data.stages.filter(st => st.md >= from && st.md <= from + size);

  let at = null;
  if (hover != null) at = mdAt(hover);
  const readout = readoutAt(data, at, tvdAt, chosen.intervals);
  const marked = chosen.intervals.filter(st => chosen.picked.includes(st.zone) && st.to > from && st.from < from + size);
  const cutY = lin("gr", GR_CUTOFF, GR_MAX);

  const onMove = e => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left;
    if (drag.current) {
      const dMd = ((drag.current.x - px) / plotW) * size;
      moveTo(drag.current.from + dMd);
    }
    if (px >= G && px <= G + plotW) setHover(px);
    else setHover(null);
  };
  // the wheel moves along the hole by whichever direction scrolled more
  const onWheel = e => {
    let delta = e.deltaY;
    if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) delta = e.deltaX;
    moveTo(from + (delta / plotW) * size);
  };
  // the whole log can't be dragged: there the pointer only reads values
  let cursor = "grab";
  if (span === "all") cursor = "crosshair";

  return (
    <div style={s.wrap}>
      <div style={s.tools}>
        {controls}
        <div style={s.chips} role="group" aria-label="Length shown">
          <span style={s.chipsLabel}>Length</span>
          {WINDOWS.map(([k, label]) => {
            const chipStyle = styleIf(ui.chip, span === k, ui.chipOn);
            return (
              <button key={k} type="button" aria-pressed={span === k} onClick={() => setSpan(k)}
                style={chipStyle}>{label}</button>
            );
          })}
          <button type="button" style={ui.chip} aria-label="Toward the heel" onClick={() => moveTo(from - size * 0.5)} disabled={from <= extent[0]}><Icon as={ChevronLeft} /></button>
          <button type="button" style={ui.chip} aria-label="Toward the toe" onClick={() => moveTo(from + size * 0.5)} disabled={from + size >= extent[1]}><Icon as={ChevronRight} /></button>
        </div>
        <span style={s.range}>{num(from, 1)}–{num(from + size, 1)} m MD</span>
      </div>
      <Readout fields={readout} />
      <div ref={ref} style={s.box} onWheel={onWheel}>
        <svg width={box.w} height={height} style={{ ...s.svg, cursor }}
          role="img" aria-label="Composite well log along the lateral"
          onPointerDown={e => { if (span !== "all") { e.currentTarget.setPointerCapture(e.pointerId); drag.current = { x: e.clientX - e.currentTarget.getBoundingClientRect().left, from }; } }}
          onPointerUp={() => { drag.current = null; }}
          onPointerMove={onMove} onPointerLeave={() => { if (!drag.current) setHover(null); }}>
          {/* bands: alternating ground, the name and scale in the gutter */}
          {bands.map((b, k) => {
            let ground = C.bg;
            if (k % 2) ground = C.surface;
            let name = b.name;
            if (G < GUTTERS[0] && SHORT[b.key]) name = SHORT[b.key];
            return (
              <g key={b.key}>
                <rect x={0} y={b.y} width={box.w} height={b.h} fill={ground} />
                <line x1={0} x2={box.w} y1={b.y} y2={b.y} stroke={C.line} />
                <text x={8} y={b.y + 14} fill={C.text} fontSize={12} fontWeight={600}>{name}</text>
              </g>
            );
          })}
          <line x1={G} x2={G} y1={0} y2={height} stroke={C.line} />
          {/* the stages picked: their intervals down every band, named on the MD axis */}
          {marked.map(st => {
            const x0 = X(Math.max(st.from, from)), x1 = X(Math.min(st.to, from + size));
            return (
              <g key={`k${st.zone}`} pointerEvents="none">
                <rect x={x0} y={0} width={Math.max(1, x1 - x0)} height={height} fill={STAGE_COLOUR} fillOpacity={0.1} />
                <line x1={x0} x2={x0} y1={0} y2={height} stroke={STAGE_COLOUR} strokeOpacity={0.6} />
                <line x1={x1} x2={x1} y1={0} y2={height} stroke={STAGE_COLOUR} strokeOpacity={0.6} />
                {x1 - x0 > 44 && <text x={(x0 + x1) / 2} y={B.path.y + 14} fill={STAGE_COLOUR} fontSize={11} fontWeight={600}
                  textAnchor="middle">Stage {st.zone}</text>}
              </g>
            );
          })}
          <BandScale g={G} band={B.gr} lo="0" hi={`${GR_MAX} API`} />
          <BandScale g={G} band={B.rop} lo="0" hi={`${ROP_MAX} m/h`} />
          <BandScale g={G} band={B.gas} lo="0" hi={`${num(GAS_MAX)} u`} />
          <BandScale g={G} band={B.c} lo="1" hi="10⁶ ppm" />
          <BandScale g={G} band={B.poro} lo="0" hi={`${PORO_MAX}%`} />

          {/* MD grid across the log bands */}
          {ticks.map(m => (
            <g key={m}>
              <line x1={X(m)} x2={X(m)} y1={B.lith.y} y2={height} stroke={C.line} strokeOpacity={0.7} />
              <text x={X(m)} y={B.md.y + B.md.h - 6} fill={C.muted} fontSize={11} textAnchor="middle">{num(m)}</text>
            </g>
          ))}

          {/* the well path through the formation layers */}
          <svg x={G} y={P.y} width={plotW} height={P.h} viewBox={`${G} ${P.y} ${plotW} ${P.h}`} overflow="hidden">
            {/* each formation's top where this well entered it: a dashed line at that TVD, named */}
            {forms.map(f => {
              const top = tvdAt(f.top_md), colour = colours[f.name] || C.muted;
              if (top < tLo || top > tHi) return null;
              return (
                <g key={f.name}>
                  <line x1={G} x2={G + plotW} y1={yT(top)} y2={yT(top)} stroke={colour} strokeOpacity={0.75}
                    strokeDasharray="5 4" />
                  <text x={G + plotW - 6} y={yT(top) - 4} fill={C.textSoft} fontSize={10} textAnchor="end">{f.name} top</text>
                </g>
              );
            })}
            {runs.map((r, k) => {
              // a run outside every formation is drawn thin and grey
              let stroke = C.muted;
              let width = 1.5;
              if (r.f) {
                stroke = colours[r.f.name] || C.muted;
                width = 3;
              }
              return (
                <path key={k} d={r.pts.map(([m, tv], j) => `${pathCommand(j)}${X(m)},${yT(tv)}`).join("")}
                  stroke={stroke} strokeWidth={width} fill="none" strokeLinecap="round" />
              );
            })}
            {stages.map(st => <circle key={`p${st.zone}`} cx={X(st.md)} cy={yT(tvdAt(st.md))} r={2.6} fill="var(--log-stage-top)" />)}
          </svg>
          {tvdTicks.map(t => (
            <text key={t} x={G - 6} y={yT(t) + 4} fill={C.muted} fontSize={10} textAnchor="end">{num(t)}</text>
          ))}

          {/* formations along MD */}
          {formsInView.map(f => {
            const x0 = X(Math.max(f.top_md, from)), x1 = X(Math.min(f.base_md ?? from + size, from + size));
            const colour = colours[f.name] || C.muted;
            return (
              <g key={`f${f.name}`}>
                <rect x={x0} y={B.formation.y + 2} width={Math.max(1, x1 - x0)} height={B.formation.h - 4} fill={colour} fillOpacity={0.35} />
                {x1 - x0 > f.name.length * 6 + 8 && (
                  <text x={x0 + 4} y={B.formation.y + B.formation.h / 2 + 4} fill={C.text} fontSize={10}>{f.name}</text>
                )}
              </g>
            );
          })}

          {/* frac stage tops on the MD axis */}
          {stages.map(st => (
            <g key={`s${st.zone}`}>
              <line x1={X(st.md)} x2={X(st.md)} y1={B.md.y} y2={B.md.y + 9} stroke="var(--log-stage-top)" strokeWidth={2} />
              {size <= 600 && <text x={X(st.md) + 3} y={B.md.y + 9} fill="var(--log-stage-top)" fontSize={9}>{st.zone}</text>}
            </g>
          ))}

          {/* lithology: each interval's cells stacked up the band as percentages */}
          {visible.map(r => {
            const total = r[2].reduce((a, b) => a + b, 0) || 1;
            let y = B.lith.y + B.lith.h - 2;
            const w = span0(r), x = X(Math.max(r[0], from));
            return r[2].map((n, k) => {
              if (!n) return null;
              const h = (n / total) * (B.lith.h - 4);
              y -= h;
              return <rect key={`${r[0]}-${k}`} x={x} y={y} width={w} height={h} fill={(LITH[codes[k]] || [null, "transparent"])[1]} />;
            });
          })}

          {/* gamma ray: shading from the cutoff to the curve (sand below the cutoff yellow, shale above grey) */}
          {cols.map((r, px) => {
            if (r.Gamma == null) return null;
            const y = lin("gr", r.Gamma, GR_MAX);
            let fill = "var(--log-shale)";
            if (r.Gamma < GR_CUTOFF) fill = "var(--log-sand)";
            return <rect key={px} x={G + px} width={1} y={Math.min(y, cutY)} height={Math.abs(y - cutY)} fill={fill}
              fillOpacity={0.45} />;
          })}
          <line x1={G} x2={G + plotW} y1={cutY} y2={cutY} stroke={C.muted} strokeDasharray="3 3" />
          <path d={curve("Gamma", v => lin("gr", v, GR_MAX))} stroke="var(--log-gamma)" strokeWidth={1.2} fill="none" />
          <path d={curve("ROP", v => lin("rop", v, ROP_MAX))} stroke="var(--log-rop)" strokeWidth={1} fill="none" />
          <path d={curve("TotalGas", v => lin("gas", v, GAS_MAX))} stroke="var(--log-gas)" strokeWidth={1.2} fill="none" />
          {GAS.map(([k, colour]) => <path key={k} d={curve(k, logy)} stroke={colour} strokeWidth={1} fill="none" />)}

          {/* porosity bars up from the base, the show evaluation as a strip along the top of the band */}
          {visible.map(r => (
            <g key={`p${r[0]}`}>
              {r[3] > 0 && <rect x={X(Math.max(r[0], from))} width={span0(r)}
                y={B.poro.y + B.poro.h - 2 - Math.min(1, r[3] / PORO_MAX) * (B.poro.h - 16)}
                height={Math.min(1, r[3] / PORO_MAX) * (B.poro.h - 16)} fill="var(--log-porosity)" fillOpacity={0.8} />}
              {r[4] && SHOW[r[4]] && <rect x={X(Math.max(r[0], from))} width={span0(r)} y={B.poro.y + 3} height={6} fill={SHOW[r[4]]} />}
            </g>
          ))}

          {/* formation tops down every band */}
          {formsInView.filter(f => f.top_md >= from).map(f => (
            <line key={`t${f.name}`} x1={X(f.top_md)} x2={X(f.top_md)} y1={B.formation.y} y2={height}
              stroke={colours[f.name] || C.textSoft} strokeOpacity={0.9} strokeWidth={1.2} />
          ))}
          {hover != null && <line x1={hover} x2={hover} y1={0} y2={height} stroke={C.text} strokeOpacity={0.6} pointerEvents="none" />}
        </svg>
      </div>
      <div style={s.legend}>
        {codes.filter(c => LITH[c]).map(c => <Key key={c} colour={LITH[c][1]} label={LITH[c][0]} box />)}
        <Key colour={C.muted} label="Well path (formation colour)" />
        <Key colour={C.muted} label="Formation entry (dashed)" />
        <Key colour="var(--log-gamma)" label="Gamma ray" />
        <Key colour="var(--log-sand)" label={`Sand (GR < ${GR_CUTOFF} API)`} box />
        <Key colour="var(--log-rop)" label="ROP" />
        <Key colour="var(--log-gas)" label="Total gas" />
        {GAS.map(([k, colour]) => <Key key={k} colour={colour} label={k} />)}
        <Key colour="var(--log-porosity)" label="Visual porosity" box />
        {Object.entries(SHOW).map(([k, colour]) => <Key key={k} colour={colour} label={`${k} show`} box />)}
        <Key colour="var(--log-stage-top)" label="Frac stage" />
      </div>
    </div>
  );
}

// a band's scale in the gutter: the top value at the top, 0 (or the low end) at the base
function BandScale({ g, band, lo, hi }) {
  return (
    <g>
      <text x={g - 6} y={band.y + 28} fill={C.muted} fontSize={10} textAnchor="end">{hi}</text>
      <text x={g - 6} y={band.y + band.h - 5} fill={C.muted} fontSize={10} textAnchor="end">{lo}</text>
    </g>
  );
}

const s = {
  wrap: { display: "flex", flexDirection: "column", gap: 8, minHeight: 0, flex: 1 },
  tools: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 14px" },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  chipsLabel: { fontSize: 12, color: C.muted, marginRight: 2 },
  range: { fontSize: 12, color: C.textSoft, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  box: { flex: 1, minHeight: 380, overflowY: "auto", overflowX: "hidden", borderRadius: 2, background: C.bg },
  svg: { display: "block", touchAction: "none" },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 14px" }
};
