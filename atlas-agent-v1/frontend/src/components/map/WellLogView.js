import React, { useEffect, useMemo, useRef, useState } from "react";
import { getWellLogs } from "../../api/client";
import { C, ui, styleIf } from "../../styles/theme";
import { LITH } from "./wellColours";
import { ChevronDown, ChevronUp } from "lucide-react";
import Icon from "../common/Icon";
import useRemembered from "../../hooks/useRemembered";
import WellLogLateral from "./WellLogLateral";
import { StagePicker, stageIntervals, stageAt, stageFocus, useStageFocus, STAGE_COLOUR } from "./WellLogStages";

// PROTOTYPE: a composite (mud) log in the usual geological layout: depth (MD, metres) increasing downward, tracks side
// by side with their scales in a header, formation tops as lines across every track. Tracks: formation names, depth
// with frac stage tops, lithology from the cuttings (each 0.5 m interval as percentages of its described cells),
// gamma ray with sand / shale shading at a cutoff, rate of penetration, total gas, C1–C5 on a log scale, and visual
// porosity with show evaluation. Scroll the wheel to move down the hole; the window buttons set the depth shown.
// View (a dropdown): "Horizontal view" (WellLogLateral.js: MD left to right, the tracks as bands, the well path in
// TVD on top; the default) or "Vertical view" (this layout); remembered. Stages (WellLogStages.js): pick frac stages to
// highlight their intervals and zoom the log to them, in either view.
export const GR_MAX = 250, GR_CUTOFF = 75;    // API; the sand (left of the cutoff) / shale (right) shading
export const ROP_MAX = 100, GAS_MAX = 5000;   // m/h; total gas units
export const C_MIN = 1, C_MAX = 1e6;          // ppm, log scale
export const PORO_MAX = 15;                   // %
export const GAS = [["C1", "var(--log-c1)"], ["C2", "var(--log-c2)"], ["C3", "var(--log-c3)"], ["C4", "var(--log-c4)"], ["C5", "var(--log-c5)"]];
export const SHOW = { Good: C.good, Fair: C.caution, Poor: C.muted };
const TRACKS = [["Formation", 132], ["MD (m)", 64], ["Lithology", 96], ["Gamma ray", 170], ["ROP", 100],
                ["Total gas", 120], ["C1–C5", 170], ["Porosity · show", 92]];
export const WINDOWS = [["all", "All"], [500, "500 m"], [200, "200 m"], [100, "100 m"], [50, "50 m"]];
const HEAD = 46;
// a number with thousands separators, "—" when missing
export const num = (v, d = 0) => {
  if (v == null) return "—";
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
};
const LAYOUTS = [["lateral", "Horizontal"], ["vertical", "Vertical"]];

// The readout's fields at measured depth `at` (null = off the log): always the same ones in fixed-width slots, so the
// values change in place without moving the rest. Curves from the nearest sample.
export function readoutAt(data, at, tvdAt, intervals = []) {
  const md = data.track.md;
  let row = null;
  if (at != null && md.length) {
    let lo = 0, hi = md.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (md[mid] < at) lo = mid + 1; else hi = mid; }
    // the nearer of the two samples either side of `at`
    let i = lo;
    if (lo > 0 && Math.abs(md[lo - 1] - at) < Math.abs(md[lo] - at)) i = lo - 1;
    row = Object.fromEntries(Object.entries(data.track.curves).map(([k, v]) => [k, v[i]]));
  }
  const codes = data.lithology.codes;
  // off the log every value reads "—" (the slots stay, so the readout doesn't jump)
  let lith = null, formation = null;
  let mdText = "—", tvdText = "—", grText = "—", ropText = "—", gasText = "—", c1Text = "—";
  if (at != null) {
    lith = data.lithology.rows.find(r => r[0] <= at && at < r[1]);
    formation = [...data.formations].reverse().find(f => f.top_md <= at);
    mdText = `${num(at, 1)} m`;
    tvdText = `${num(tvdAt(at), 1)} m`;
    grText = `${num(row?.Gamma, 1)} API`;
    ropText = `${num(row?.ROP, 1)} m/h`;
    gasText = num(row?.TotalGas);
    c1Text = `${num(row?.C1)} ppm`;
  }
  // the interval's rock types as shares of its described cells: "Shale 70%, Siltstone 30%"
  let lithText = "—";
  if (lith) {
    const cells = lith[2].reduce((a, b) => a + b, 0);
    lithText = codes.map((c, k) => {
      if (!lith[2][k]) return null;
      return `${(LITH[c] || [c])[0]} ${Math.round(100 * lith[2][k] / cells)}%`;
    }).filter(Boolean).join(", ");
  }
  let porosityText = "—";
  if (lith?.[3] != null) porosityText = `${num(lith[3], 1)}%`;
  const stage = stageAt(intervals, at);
  let stageText = "—";
  if (stage) stageText = stage.zone;
  return [
    ["MD", mdText, 108], ["TVD", tvdText, 112],
    ["GR", grText, 100], ["ROP", ropText, 104],
    ["Total gas", gasText, 108], ["C1", c1Text, 118],
    ["Lithology", lithText, 300], ["Porosity", porosityText, 96],
    ["Show", lith?.[4] || "—", 84], ["Stage", stageText, 74], ["Formation", formation?.name || "—", 210]
  ];
}

export function Readout({ fields }) {
  return (
    <div style={s.readout} aria-live="polite" aria-label="Values at the pointer's depth">
      {fields.map(([label, value, width]) => (
        <span key={label} style={{ ...s.field, width }}>
          <span style={s.fieldLabel}>{label}</span> <span style={s.fieldValue}>{value}</span>
        </span>
      ))}
    </div>
  );
}

// formations / colours / hidden: the 3D tab's (top and base MD, each formation's colour, those filtered out)
export default function WellLogView({ id, path, formations, colours, hidden }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [layout, setLayout] = useRemembered("atlas.well.logLayout", "lateral");
  const [picked, setPicked] = useState([]);   // the stages picked (zones), kept when the view changes
  useEffect(() => {
    let current = true;
    getWellLogs(id).then(d => current && setData(d)).catch(e => current && setError(e.message));
    return () => { current = false; };
  }, [id]);
  const intervals = useMemo(() => {
    if (!data) return [];
    return stageIntervals(data);
  }, [data]);
  const focus = useMemo(() => stageFocus(intervals, picked), [intervals, picked]);
  if (error) return <div style={ui.alert}>{error}</div>;
  if (!data) return <div style={ui.muted}>Loading…</div>;
  const controls = (
    <>
      <label style={s.chips}>
        <span style={s.chipsLabel}>View</span>
        <select style={s.select} value={layout} aria-label="View" onChange={e => setLayout(e.target.value)}>
          {LAYOUTS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </label>
      <StagePicker intervals={intervals} picked={picked} onChange={setPicked} />
    </>
  );
  const stages = { intervals, picked, focus };
  if (layout === "vertical") return <VerticalLog data={data} path={path} controls={controls} stages={stages} />;
  return <WellLogLateral data={data} path={path} formations={formations} colours={colours} hidden={hidden}
    controls={controls} stages={stages} />;
}

function VerticalLog({ data, path, controls, stages: chosen }) {
  const [span, setSpan] = useState("all");
  const [top, setTop] = useState(null);
  useStageFocus(chosen.focus, setSpan, setTop);
  const [hover, setHover] = useState(null);
  const box = useRef(null);
  const [height, setHeight] = useState(500);

  useEffect(() => {
    if (!box.current) return undefined;
    const ro = new ResizeObserver(([e]) => setHeight(Math.max(240, e.contentRect.height)));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, [data]);

  const extent = useMemo(() => {
    const md = data.track.md;
    const lith = data.lithology.rows;
    if (!md.length && !lith.length) return [0, 1];
    return [Math.min(md[0] ?? Infinity, lith[0]?.[0] ?? Infinity), Math.max(md[md.length - 1] ?? 0, lith[lith.length - 1]?.[1] ?? 0)];
  }, [data]);
  // the depth shown: the whole log, or the window picked (never longer than the log)
  let size = extent[1] - extent[0];
  if (span !== "all") size = Math.min(span, extent[1] - extent[0]);
  const from = Math.max(extent[0], Math.min(top ?? extent[0], extent[1] - size));
  const plot = height - HEAD;
  const y = md => ((md - from) / size) * plot;
  const mdAt = py => from + (py / plot) * size;

  // the curves sampled once per pixel row (mean of the samples in it), so a long log stays light to draw
  const rows = useMemo(() => {
    const { md, curves } = data.track;
    const out = [];
    let i = md.findIndex(m => m >= from);
    if (i < 0) return out;
    for (let py = 0; py < plot; py += 1) {
      const lo = mdAt(py), hi = mdAt(py + 1);
      const acc = {};
      while (i < md.length && md[i] < hi) {
        if (md[i] >= lo) {
          for (const k in curves) {
            const v = curves[k][i];
            if (v != null) (acc[k] = acc[k] || []).push(v);
          }
        }
        i += 1;
      }
      const mean = Object.fromEntries(Object.entries(acc).map(([k, v]) => [k, v.reduce((a, b) => a + b, 0) / v.length]));
      out.push(mean);
    }
    return out;
  }, [data, from, size, plot]);  // eslint-disable-line react-hooks/exhaustive-deps

  const tvdAt = md => {
    const i = path.findIndex(r => r[0] >= md);
    if (i === 0) return path[0][3];
    if (i < 0) return path[path.length - 1][3];  // deeper than the last survey point
    const t = (md - path[i - 1][0]) / (path[i][0] - path[i - 1][0] || 1);
    return path[i - 1][3] + t * (path[i][3] - path[i - 1][3]);
  };

  const codes = data.lithology.codes;
  const inView = data.lithology.rows.filter(r => r[1] > from && r[0] < from + size);
  // more intervals than pixel rows (a long window): intervals sharing a pixel row are merged (counts summed, the mean
  // porosity, the best show), so the drawing stays light
  let visible = inView;
  if (inView.length > plot) {
    visible = Object.values(inView.reduce((acc, r) => {
      const py = Math.floor(y(r[0]));
      const b = acc[py] || (acc[py] = [mdAt(py), mdAt(py + 1), r[2].map(() => 0), [], null]);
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
  const formations = data.formations.filter(f => f.top_md >= from && f.top_md <= from + size);
  const stages = data.stages.filter(s => s.md >= from && s.md <= from + size);
  let x = 0;
  const left = TRACKS.map(([, w]) => { const at = x; x += w; return at; });
  const width = x;
  const X = name => left[TRACKS.findIndex(t => t[0] === name)];
  const W = name => TRACKS.find(t => t[0] === name)[1];
  const lin = (name, v, max) => X(name) + Math.max(0, Math.min(1, v / max)) * W(name);
  const logx = (v) => X("C1–C5") + Math.max(0, Math.min(1, (Math.log10(Math.max(v, C_MIN)) - Math.log10(C_MIN)) / (Math.log10(C_MAX) - Math.log10(C_MIN)))) * W("C1–C5");
  // a curve joins its samples across pixel rows without one (zoomed in) and breaks only at a real gap (over 2 m)
  const gapPx = Math.max(2, (2 / size) * plot);
  const line = (key, fx) => {
    let d = "", last = null;
    rows.forEach((r, py) => {
      if (r[key] == null) return;
      let command = "M";
      if (last != null && py - last <= gapPx) command = "L";
      d += `${command}${fx(r[key])},${HEAD + py + 0.5}`;
      last = py;
    });
    return d;
  };
  const step = niceStep(size / Math.max(3, plot / 70));
  const ticks = [];
  for (let m = Math.ceil(from / step) * step; m <= from + size; m += step) ticks.push(m);
  const scroll = dir => setTop(Math.max(extent[0], Math.min(extent[1] - size, from + dir * size * 0.5)));
  let at = null;
  if (hover != null) at = mdAt(hover);
  const readout = readoutAt(data, at, tvdAt, chosen.intervals);
  const marked = chosen.intervals.filter(st => chosen.picked.includes(st.zone) && st.to > from && st.from < from + size);
  const onPointerMove = e => {
    const py = e.clientY - e.currentTarget.getBoundingClientRect().top - HEAD;
    if (py >= 0 && py < plot) setHover(py);
    else setHover(null);
  };

  return (
    <div style={s.wrap}>
      <div style={s.tools}>
        {controls}
        <div style={s.chips} role="group" aria-label="Depth window">
          <span style={s.chipsLabel}>Depth</span>
          {WINDOWS.map(([k, label]) => {
            const chipStyle = styleIf(ui.chip, span === k, ui.chipOn);
            return (
              <button key={k} type="button" aria-pressed={span === k} onClick={() => setSpan(k)}
                style={chipStyle}>{label}</button>
            );
          })}
          <button type="button" style={ui.chip} aria-label="Up the hole" onClick={() => scroll(-1)} disabled={from <= extent[0]}><Icon as={ChevronUp} /></button>
          <button type="button" style={ui.chip} aria-label="Down the hole" onClick={() => scroll(1)} disabled={from + size >= extent[1]}><Icon as={ChevronDown} /></button>
        </div>
        <span style={s.range}>{num(from, 1)}–{num(from + size, 1)} m MD</span>
      </div>
      <Readout fields={readout} />
      <div ref={box} style={s.box} onWheel={e => { setTop(Math.max(extent[0], Math.min(extent[1] - size, from + (e.deltaY / plot) * size))); }}>
        <svg width={width} height={height} style={s.svg} role="img" aria-label="Composite well log"
          onPointerMove={onPointerMove}
          onPointerLeave={() => setHover(null)}>
          {TRACKS.map(([name, w], k) => {
            let ground = C.bg;
            if (k % 2) ground = C.surface;
            return (
              <g key={name}>
                <rect x={left[k]} y={0} width={w} height={height} fill={ground} />
                <text x={left[k] + 6} y={15} fill={C.text} fontSize={12} fontWeight={600}>{name}</text>
                <line x1={left[k]} x2={left[k]} y1={0} y2={height} stroke={C.line} />
              </g>
            );
          })}
          <line x1={0} x2={width} y1={HEAD} y2={HEAD} stroke={C.line} />
          {/* scales in the header, as on a printed log */}
          <Scale x={X("Gamma ray")} w={W("Gamma ray")} lo="0" hi={`${GR_MAX} API`} />
          <Scale x={X("ROP")} w={W("ROP")} lo="0" hi={`${ROP_MAX} m/h`} />
          <Scale x={X("Total gas")} w={W("Total gas")} lo="0" hi={`${num(GAS_MAX)} u`} />
          <Scale x={X("C1–C5")} w={W("C1–C5")} lo="1" hi="10⁶ ppm" />
          <Scale x={X("Porosity · show")} w={W("Porosity · show")} lo="0" hi={`${PORO_MAX}%`} />
          {/* grid: depth lines */}
          {ticks.map(m => (
            <g key={m}>
              <line x1={X("Lithology")} x2={width} y1={HEAD + y(m)} y2={HEAD + y(m)} stroke={C.line} strokeOpacity={0.7} />
              <text x={X("MD (m)") + W("MD (m)") - 6} y={HEAD + y(m) + 4} fill={C.muted} fontSize={11} textAnchor="end">{num(m)}</text>
            </g>
          ))}
          {/* the stages picked: their intervals across every track */}
          {marked.map(st => {
            const y0 = HEAD + y(Math.max(st.from, from)), y1 = HEAD + y(Math.min(st.to, from + size));
            return (
              <g key={`k${st.zone}`} pointerEvents="none">
                <rect x={0} y={y0} width={width} height={Math.max(1, y1 - y0)} fill={STAGE_COLOUR} fillOpacity={0.1} />
                <line x1={0} x2={width} y1={y0} y2={y0} stroke={STAGE_COLOUR} strokeOpacity={0.6} />
                <line x1={0} x2={width} y1={y1} y2={y1} stroke={STAGE_COLOUR} strokeOpacity={0.6} />
                <text x={X("MD (m)") + 4} y={Math.max(HEAD + 12, y0 + 12)} fill={STAGE_COLOUR} fontSize={11} fontWeight={600}>Stage {st.zone}</text>
              </g>
            );
          })}
          {/* lithology: each interval's cells as a row of percentages */}
          {visible.map(r => {
            const total = r[2].reduce((a, b) => a + b, 0) || 1;
            let cx = X("Lithology");
            return r[2].map((n, k) => {
              if (!n) return null;
              const w = (n / total) * W("Lithology");
              const el = <rect key={`${r[0]}-${k}`} x={cx} y={HEAD + y(Math.max(r[0], from))} width={w}
                               height={Math.max(0.6, y(Math.min(r[1], from + size)) - y(Math.max(r[0], from)))}
                               fill={(LITH[codes[k]] || [null, "transparent"])[1]} />;
              cx += w;
              return el;
            });
          })}
          {/* gamma ray: shading from the cutoff to the curve (sand = yellow left of it, shale = grey right of it) */}
          {rows.map((r, py) => {
            if (r.Gamma == null) return null;
            const x = lin("Gamma ray", r.Gamma, GR_MAX), cutX = lin("Gamma ray", GR_CUTOFF, GR_MAX);
            let fill = "var(--log-shale)";
            if (r.Gamma < GR_CUTOFF) fill = "var(--log-sand)";
            return <rect key={py} x={Math.min(x, cutX)} y={HEAD + py} width={Math.abs(x - cutX)} height={1} fill={fill}
              fillOpacity={0.45} />;
          })}
          <line x1={lin("Gamma ray", GR_CUTOFF, GR_MAX)} x2={lin("Gamma ray", GR_CUTOFF, GR_MAX)} y1={HEAD} y2={height}
            stroke={C.muted} strokeDasharray="3 3" />
          <path d={line("Gamma", v => lin("Gamma ray", v, GR_MAX))} stroke="var(--log-gamma)" strokeWidth={1.2} fill="none" />
          <path d={line("ROP", v => lin("ROP", v, ROP_MAX))} stroke="var(--log-rop)" strokeWidth={1} fill="none" />
          <path d={line("TotalGas", v => lin("Total gas", v, GAS_MAX))} stroke="var(--log-gas)" strokeWidth={1.2} fill="none" />
          {GAS.map(([k, colour]) => <path key={k} d={line(k, logx)} stroke={colour} strokeWidth={1} fill="none" />)}
          {/* porosity bars and the show evaluation as a strip at the track's right edge */}
          {visible.map(r => (
            <g key={`p${r[0]}`}>
              {r[3] > 0 && <rect x={X("Porosity · show")} y={HEAD + y(Math.max(r[0], from))}
                width={Math.min(1, r[3] / PORO_MAX) * (W("Porosity · show") - 14)}
                height={Math.max(0.6, y(Math.min(r[1], from + size)) - y(Math.max(r[0], from)))} fill="var(--log-porosity)" fillOpacity={0.8} />}
              {r[4] && SHOW[r[4]] && <rect x={X("Porosity · show") + W("Porosity · show") - 10} y={HEAD + y(Math.max(r[0], from))} width={8}
                height={Math.max(0.6, y(Math.min(r[1], from + size)) - y(Math.max(r[0], from)))} fill={SHOW[r[4]]} />}
            </g>
          ))}
          {/* frac stage tops in the depth track */}
          {stages.map(st => (
            <g key={`s${st.zone}`}>
              <line x1={X("MD (m)")} x2={X("MD (m)") + 10} y1={HEAD + y(st.md)} y2={HEAD + y(st.md)} stroke="var(--log-stage-top)" strokeWidth={2} />
              {size <= 600 && <text x={X("MD (m)") + 12} y={HEAD + y(st.md) + 4} fill="var(--log-stage-top)" fontSize={10}>{st.zone}</text>}
            </g>
          ))}
          {/* formation tops across every track */}
          {formations.map(f => (
            <g key={f.name}>
              <line x1={0} x2={width} y1={HEAD + y(f.top_md)} y2={HEAD + y(f.top_md)} stroke={C.textSoft} strokeWidth={1.2} />
              <text x={6} y={HEAD + y(f.top_md) - 4} fill={C.textSoft} fontSize={11}>{f.name}</text>
            </g>
          ))}
          {hover != null && <line x1={0} x2={width} y1={HEAD + hover} y2={HEAD + hover} stroke={C.text} strokeOpacity={0.6} />}
        </svg>
      </div>
      <div style={s.legend}>
        {codes.filter(c => LITH[c]).map(c => <Key key={c} colour={LITH[c][1]} label={LITH[c][0]} box />)}
        <Key colour="var(--log-gamma)" label="Gamma ray" />
        <Key colour="var(--log-sand)" label={`Sand (GR < ${GR_CUTOFF} API)`} box />
        <Key colour="var(--log-rop)" label="ROP" />
        <Key colour="var(--log-gas)" label="Total gas" />
        {GAS.map(([k, colour]) => <Key key={k} colour={colour} label={k} />)}
        <Key colour="var(--log-porosity)" label="Visual porosity" box />
        {Object.entries(SHOW).map(([k, colour]) => <Key key={k} colour={colour} label={`${k} show`} box />)}
        <Key colour={C.textSoft} label="Formation top" />
        <Key colour="var(--log-stage-top)" label="Stage top" />
      </div>
    </div>
  );
}

export function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 5, 10].map(k => k * p).find(v => v >= raw) || 10 * p;
}

function Scale({ x, w, lo, hi }) {
  return (
    <g>
      <text x={x + 6} y={36} fill={C.muted} fontSize={10}>{lo}</text>
      <text x={x + w - 6} y={36} fill={C.muted} fontSize={10} textAnchor="end">{hi}</text>
    </g>
  );
}

// a legend key's mark: a square for an area, a short bar for a curve
function keyShape(box) {
  if (box) return s.swatch;
  return s.lineKey;
}

export function Key({ colour, label, box }) {
  return (
    <span style={s.key}>
      <span style={{ ...keyShape(box), background: colour }} />{label}
    </span>
  );
}

const s = {
  wrap: { display: "flex", flexDirection: "column", gap: 8, minHeight: 0, flex: 1 },
  tools: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 14px" },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  chipsLabel: { fontSize: 12, color: C.muted, marginRight: 2 },
  select: { ...ui.input, padding: "5px 10px", cursor: "pointer" },
  range: { fontSize: 12, color: C.textSoft, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  // one line, never wrapping: wider than the window scrolls sideways instead of pushing the log down
  readout: { display: "flex", gap: 0, overflowX: "auto", whiteSpace: "nowrap", fontSize: 12, height: 20, alignItems: "center",
             fontVariantNumeric: "tabular-nums", scrollbarWidth: "none" },
  field: { flex: "none", overflow: "hidden", textOverflow: "ellipsis", paddingRight: 10 },
  fieldLabel: { color: C.muted },
  fieldValue: { color: C.text },
  box: { flex: 1, minHeight: 240, overflow: "auto", borderRadius: 2, background: C.bg },
  svg: { display: "block" },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 14px" },
  key: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 11, color: C.textSoft },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  lineKey: { width: 14, height: 3, borderRadius: 8, flex: "none" }
};
