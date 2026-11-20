import React, { useCallback, useMemo, useRef, useState } from "react";
import { Box } from "lucide-react";
import DataTable, { fileName } from "../data/DataTable";
import Icon from "../common/Icon";
import { niceScale, tickCount, labelGap, ticksOf, minorTicksOf } from "../benchmark/scale";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../../styles/theme";

// PROTOTYPE: the Stages tab of the well view (Well3DView): the frac stages as flat charts beside the 3D scene. Stages
// along the lateral (one bar per stage, as wide as its interval, coloured by formation, for the picked measure), the
// pumping pace (stages per day) and every stage's numbers as a table. Clicking a stage picks it (the 3D tab picks the
// same one); Show in 3D opens it there. The workbook gives each stage's interval top only: an interval runs to the next
// stage's top, the last one to TD.
const MEASURES = [
  { key: "proppant_t", label: "Proppant", unit: "t", digits: 1 },
  { key: "intensity", label: "Intensity", unit: "t/m", digits: 2 },
  { key: "clean_m3", label: "Fluid", unit: "m³", digits: 1 },
  { key: "pressure_avg_mpa", label: "Pressure", unit: "MPa", digits: 1, max: "pressure_max_mpa" },
  { key: "rate_avg_m3min", label: "Rate", unit: "m³/min", digits: 1 },
  { key: "isip_mpa", label: "ISIP", unit: "MPa", digits: 1 }
];
const AVG = "var(--series-total)";
const XT = 44;   // px under a plot: tick labels and the axis title
const TICK_LABEL = 17;

// a number with thousands separators and at most `d` decimals, "—" when missing
const num = (v, d = 0) => {
  if (v == null || Number.isNaN(v)) return "—";
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
};
const mean = list => {
  const v = list.filter(x => x != null);
  if (!v.length) return null;
  return v.reduce((a, b) => a + b, 0) / v.length;
};
const sum = list => list.reduce((a, b) => a + (b || 0), 0);
// the formation the hole is in at a measured depth (the last whose top is above it)
const formationAt = (formations, md) => [...formations].reverse().find(f => f.top_md <= md)?.name;
const shortDate = d => {
  if (!d) return "";
  return new Date(`${d}T12:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });
};

// An element's width as it changes (the charts fill their box)
function useWidth() {
  const [width, setWidth] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    observer.current.observe(node);
  }, []);
  return [ref, width];
}

// The stages heel to toe with their intervals, formation and proppant intensity
function stageRows(data) {
  const sorted = data.stages.filter(st => st.md != null).sort((a, b) => a.md - b.md);
  return sorted.map((st, k) => {
    let to = Math.max(data.td_md ?? st.md, st.md + 1);
    if (k + 1 < sorted.length) to = sorted[k + 1].md;
    const length = to - st.md;
    let intensity = null;
    if (st.proppant_t != null && length > 0) intensity = st.proppant_t / length;
    return { ...st, from: st.md, to, length, intensity, formation: st.formation || formationAt(data.formations, st.md) };
  });
}

// data: the well (stages, formations, td_md); colours: { formation: colour }; picked: a stage's zone (or null);
// onPick(zone); onShow3d(zone): the 3D tab with that stage picked
export default function WellStagesView({ data, id, colours, picked, onPick, onShow3d, narrow }) {
  const rows = useMemo(() => stageRows(data), [data]);
  // the measures with data (no data, no option)
  const measures = MEASURES.filter(m => rows.some(r => r[m.key] != null));
  const [measureKey, setMeasureKey] = useState(measures[0]?.key);
  const measure = measures.find(m => m.key === measureKey) || measures[0];
  const days = useMemo(() => {
    const byDay = {};
    rows.forEach(r => {
      if (!r.date) return;
      if (!byDay[r.date]) byDay[r.date] = [];
      byDay[r.date].push(r.zone);
    });
    return Object.keys(byDay).sort().map(date => ({ date, zones: byDay[date] }));
  }, [rows]);
  const stage = rows.find(r => r.zone === picked) || null;

  // the key figures over the charts
  const treated = rows.length && rows[rows.length - 1].to - rows[0].from;
  const proppant = sum(rows.map(r => r.proppant_t)), fluid = sum(rows.map(r => r.clean_m3));
  const figures = [["Stages", num(rows.length)], ["Treated", `${num(treated)} m`]];
  if (proppant > 0) figures.push(["Proppant", `${num(proppant)} t`]);
  if (proppant > 0 && treated > 0) figures.push(["Intensity", `${num(proppant / treated, 2)} t/m`]);
  if (fluid > 0) figures.push(["Fluid", `${num(fluid)} m³`]);
  const avgPressure = mean(rows.map(r => r.pressure_avg_mpa)), avgRate = mean(rows.map(r => r.rate_avg_m3min));
  if (avgPressure != null) figures.push(["Avg pressure", `${num(avgPressure, 1)} MPa`]);
  if (avgRate != null) figures.push(["Avg rate", `${num(avgRate, 1)} m³/min`]);
  if (days.length) {
    figures.push(["Frac days", num(days.length)]);
    figures.push(["Stages/day", num(rows.length / days.length, 1)]);
  }
  // the formations the stages sit in, in order along the hole, for the legend
  const formationsHit = [...new Set(rows.map(r => r.formation).filter(Boolean))];

  const columns = [
    { key: "zone", label: "Stage", value: r => r.zone, digits: 0 },
    { key: "from", label: "From (m)", value: r => r.from, digits: 1 },
    { key: "to", label: "To (m)", value: r => r.to, digits: 1 },
    { key: "length", label: "Length (m)", value: r => r.length, digits: 1 },
    { key: "date", label: "Date", value: r => r.date },
    { key: "start", label: "Start", value: r => r.start },
    { key: "formation", label: "Formation", value: r => r.formation },
    ...MEASURES.filter(m => measures.includes(m)).map(m => ({ key: m.key, label: `${m.label} (${m.unit})`,
                                                              value: r => r[m.key], digits: m.digits })),
  ];
  if (rows.some(r => r.pressure_max_mpa != null)) {
    columns.push({ key: "pmax", label: "Max pressure (MPa)", value: r => r.pressure_max_mpa, digits: 1 });
  }
  let tableHeight = 300;
  if (narrow) tableHeight = 360;

  return (
    <div style={s.page}>
      <div style={s.figures}>
        {figures.map(([label, value]) => (
          <span key={label} style={s.figure}><span style={s.figLabel}>{label}</span><b style={s.figValue}>{value}</b></span>
        ))}
      </div>

      <section style={s.panel} aria-label="Stages along the lateral">
        <div style={s.panelHead}>
          <h3 style={s.panelTitle}>Lateral</h3>
          <div style={s.chips} role="group" aria-label="Measure">
            {measures.map(m => (
              <button key={m.key} type="button" aria-pressed={m.key === measure.key} onClick={() => setMeasureKey(m.key)}
                style={styleIf(s.chip, m.key === measure.key, ui.chipOn)}>{m.label}</button>
            ))}
          </div>
        </div>
        <div style={s.legend}>
          {formationsHit.map(f => (
            <span key={f} style={s.legendItem}><span style={{ ...s.swatch, background: colours[f] || C.subject }} />{f}</span>
          ))}
          <span style={s.legendItem}><span style={s.dash} />Avg</span>
          {measure.max && <span style={s.legendItem}><span style={s.maxKey} />Max</span>}
        </div>
        <StageBars rows={rows} measure={measure} colours={colours} picked={picked} onPick={onPick} />
      </section>

      {stage && (
        <div style={s.pickedCard} aria-live="polite">
          <div style={{ minWidth: 0 }}>
            <b>Stage {stage.zone}</b>
            <span style={s.pickedLine}>
              {num(stage.from, 1)}–{num(stage.to, 1)} m MD ({num(stage.length, 1)} m) · {stage.formation || "—"}
              {stage.date && ` · ${shortDate(stage.date)}`}{stage.start && ` ${stage.start}`}
            </span>
            <span style={s.pickedLine}>
              {MEASURES.filter(m => stage[m.key] != null).map(m => `${m.label} ${num(stage[m.key], m.digits)} ${m.unit}`).join(" · ")}
            </span>
          </div>
          <button type="button" style={ui.chip} onClick={() => onShow3d(stage.zone)}><Icon as={Box} />Show in 3D</button>
        </div>
      )}

      {days.length > 1 && (
        <section style={s.panel} aria-label="Stages per day">
          <div style={s.panelHead}><h3 style={s.panelTitle}>Pace</h3></div>
          <DayBars days={days} picked={stage} onPick={onPick} />
        </section>
      )}

      <section style={s.panel} aria-label="Every stage">
        <div style={s.panelHead}><h3 style={s.panelTitle}>Table</h3></div>
        <DataTable collapsible={false} columns={columns} rows={rows} file={fileName(id, "frac_stages")} height={tableHeight} />
      </section>
    </div>
  );
}

// One bar per stage along the hole (x = MD, each bar its interval's width), height = the measure, in its formation's
// colour; the average dashed; pressure's maximum as a tick over each bar; the picked stage outlined
function StageBars({ rows, measure, colours, picked, onPick }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const height = 300;
  const values = rows.map(r => r[measure.key]).filter(v => v != null);
  const tops = rows.map(r => r[measure.max]).filter(v => v != null);
  const yScale = niceScale(0, Math.max(1e-9, ...values, ...tops), tickCount(height - 16 - XT, 34));
  const yLabels = ticksOf(yScale).map(t => num(t, measure.digits));
  const M = { top: 16, right: 16, bottom: XT, left: 30 + Math.max(...yLabels.map(l => l.length)) * 6.4 };
  const w = Math.max(80, width - M.left - M.right), h = height - M.top - M.bottom;
  const lo = rows[0].from, hi = rows[rows.length - 1].to;
  const x = md => M.left + ((md - lo) / (hi - lo || 1)) * w;
  const y = v => M.top + h - (v / yScale.hi) * h;
  const xScale = niceScale(lo, hi, tickCount(w, labelGap([num(hi)])));
  const inside = v => v >= lo && v <= hi;
  const avg = mean(values);
  return (
    <div ref={ref} style={{ position: "relative" }} onPointerLeave={() => setHover(null)}>
      {width > 0 && (
        <svg width={width} height={height} style={{ display: "block" }} role="img"
          aria-label={`${measure.label} for each stage along the lateral`}>
          {ticksOf(yScale).map((t, k) => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={C.grid} />
              <line x1={M.left - 5} x2={M.left} y1={y(t)} y2={y(t)} stroke={C.axis} />
              <text x={M.left - 8} y={y(t) + 4} fontSize="11" fill={C.muted} textAnchor="end">{yLabels[k]}</text>
            </g>
          ))}
          {minorTicksOf(yScale).map(t => <line key={`m${t}`} x1={M.left - 3} x2={M.left} y1={y(t)} y2={y(t)} stroke={C.axis} />)}
          {rows.map(r => {
            const v = r[measure.key];
            if (v == null) return null;
            const x0 = x(r.from) + 0.5, bw = Math.max(1, x(r.to) - x(r.from) - 1);
            const on = r.zone === picked;
            let opacity = 0.85;
            if (picked != null && !on) opacity = 0.45;
            if (hover?.zone === r.zone) opacity = 1;
            let stroke = "none";
            if (on) stroke = C.text;
            const onMove = e => setHover({ zone: r.zone, x: e.clientX, y: e.clientY });
            return (
              <g key={r.zone} onPointerMove={onMove} onClick={() => onPick(r.zone)} style={{ cursor: "pointer" }}>
                <rect x={x(r.from)} y={M.top} width={Math.max(1, x(r.to) - x(r.from))} height={h} fill="transparent" />
                <rect x={x0} y={y(v)} width={bw} height={Math.max(1, y(0) - y(v))} fill={colours[r.formation] || C.subject}
                  fillOpacity={opacity} stroke={stroke} strokeWidth="2" />
                {measure.max && r[measure.max] != null && (
                  <line x1={x0} x2={x0 + bw} y1={y(r[measure.max])} y2={y(r[measure.max])} stroke={C.text} strokeWidth="2" />
                )}
                {bw >= 16 && <text x={x0 + bw / 2} y={y(Math.max(v, r[measure.max] ?? v)) - 5} fontSize="10.5"
                  fill={C.muted} textAnchor="middle">{r.zone}</text>}
              </g>
            );
          })}
          {avg != null && <line x1={M.left} x2={M.left + w} y1={y(avg)} y2={y(avg)} stroke={AVG} strokeDasharray="5 4" />}
          <line x1={M.left} x2={M.left} y1={M.top} y2={M.top + h} stroke={C.axis} />
          <line x1={M.left} x2={M.left + w} y1={M.top + h} y2={M.top + h} stroke={C.axis} />
          {ticksOf(xScale).filter(inside).map(t => (
            <g key={`x${t}`}>
              <line x1={x(t)} x2={x(t)} y1={M.top + h} y2={M.top + h + 5} stroke={C.axis} />
              <text x={x(t)} y={M.top + h + TICK_LABEL} fontSize="11" fill={C.muted} textAnchor="middle">{num(t)}</text>
            </g>
          ))}
          {minorTicksOf(xScale).filter(inside).map(t => (
            <line key={`xm${t}`} x1={x(t)} x2={x(t)} y1={M.top + h} y2={M.top + h + 3} stroke={C.axis} />
          ))}
          <text x={M.left + w / 2} y={height - 5} fontSize="11.5" fill={C.textSoft} textAnchor="middle">MD (m), heel → toe</text>
          <text transform={`translate(12 ${M.top + h / 2}) rotate(-90)`} fontSize="11.5" fill={C.textSoft}
            textAnchor="middle">{`${measure.label} (${measure.unit})`}</text>
        </svg>
      )}
      <StageCard hover={hover} rows={rows} />
    </div>
  );
}

// The hovered stage's numbers beside the pointer
function StageCard({ hover, rows }) {
  if (!hover) return null;
  const r = rows.find(row => row.zone === hover.zone);
  if (!r) return null;
  const left = Math.max(8, Math.min(window.innerWidth - 268, hover.x + 16));
  let when = "";
  if (r.date) when = `${shortDate(r.date)} ${r.start || ""}`.trim();
  return (
    <div role="tooltip" style={{ ...s.card, left, top: hover.y + 14 }}>
      <div style={s.cardTitle}>Stage {r.zone}</div>
      <div style={s.cardLine}>{num(r.from, 1)}–{num(r.to, 1)} m · {num(r.length, 1)} m</div>
      {r.formation && <div style={s.cardLine}>{r.formation}</div>}
      {when && <div style={s.cardLine}>{when}</div>}
      {MEASURES.filter(m => r[m.key] != null).map(m => (
        <div key={m.key} style={s.cardLine}>{m.label} {num(r[m.key], m.digits)} {m.unit}</div>
      ))}
      {r.pressure_max_mpa != null && <div style={s.cardLine}>Max pressure {num(r.pressure_max_mpa, 1)} MPa</div>}
    </div>
  );
}

// Stages pumped per day; the picked stage's day darker. Clicking a day picks its first stage.
function DayBars({ days, picked, onPick }) {
  const [ref, width] = useWidth();
  const height = 170;
  const yScale = niceScale(0, Math.max(1, ...days.map(d => d.zones.length)), tickCount(height - 12 - XT, 28));
  const M = { top: 12, right: 16, bottom: XT, left: 44 };
  const w = Math.max(80, width - M.left - M.right), h = height - M.top - M.bottom;
  const slot = w / days.length;
  const y = v => M.top + h - (v / yScale.hi) * h;
  // label every day when there is room, else every 2nd, 5th, 7th…
  const every = [1, 2, 5, 7, 14].find(k => slot * k >= 48) || 30;
  return (
    <div ref={ref}>
      {width > 0 && (
        <svg width={width} height={height} style={{ display: "block" }} role="img" aria-label="Stages pumped per day">
          {ticksOf(yScale).filter(Number.isInteger).map(t => (
            <g key={t}>
              <line x1={M.left} x2={M.left + w} y1={y(t)} y2={y(t)} stroke={C.grid} />
              <line x1={M.left - 5} x2={M.left} y1={y(t)} y2={y(t)} stroke={C.axis} />
              <text x={M.left - 8} y={y(t) + 4} fontSize="11" fill={C.muted} textAnchor="end">{t}</text>
            </g>
          ))}
          {days.map((d, i) => {
            const on = picked?.date === d.date;
            let fill = C.peer;
            if (on) fill = C.subject;
            // bars at most 56 px wide, centred in their day's slot (a few days would otherwise fill the width)
            const bw = Math.max(2, Math.min(56, slot * 0.7));
            const bx = M.left + i * slot + (slot - bw) / 2;
            return (
              <g key={d.date} onClick={() => onPick(d.zones[0])} style={{ cursor: "pointer" }}>
                <title>{`${shortDate(d.date)}: ${d.zones.length} stages (${d.zones.join(", ")})`}</title>
                <rect x={bx} y={y(d.zones.length)} width={bw} height={Math.max(1, y(0) - y(d.zones.length))} rx="2" fill={fill} />
                {slot >= 22 && <text x={bx + bw / 2} y={y(d.zones.length) - 4} fontSize="10.5" fill={C.muted}
                  textAnchor="middle">{d.zones.length}</text>}
                <line x1={bx + bw / 2} x2={bx + bw / 2} y1={M.top + h} y2={M.top + h + 4} stroke={C.axis} />
                {i % every === 0 && <text x={bx + bw / 2} y={M.top + h + TICK_LABEL} fontSize="11" fill={C.muted}
                  textAnchor="middle">{shortDate(d.date)}</text>}
              </g>
            );
          })}
          <line x1={M.left} x2={M.left} y1={M.top} y2={M.top + h} stroke={C.axis} />
          <line x1={M.left} x2={M.left + w} y1={M.top + h} y2={M.top + h} stroke={C.axis} />
          <text x={M.left + w / 2} y={height - 5} fontSize="11.5" fill={C.textSoft} textAnchor="middle">Pumping day</text>
          <text transform={`translate(12 ${M.top + h / 2}) rotate(-90)`} fontSize="11.5" fill={C.textSoft}
            textAnchor="middle">Stages</text>
        </svg>
      )}
    </div>
  );
}

const s = {
  page: { display: "flex", flexDirection: "column", gap: 12, minHeight: 0, flex: 1, overflowY: "auto", paddingRight: 2 },
  figures: { display: "flex", flexWrap: "wrap", gap: "4px 20px" },
  figure: { display: "inline-flex", alignItems: "baseline", gap: 6 },
  figLabel: { fontSize: 12, color: C.muted },
  figValue: { fontSize: 15, color: C.text, fontVariantNumeric: "tabular-nums" },
  panel: { display: "flex", flexDirection: "column", gap: 8, padding: "10px 12px", border: `1px solid ${C.line}`,
           borderRadius: R.panel, minWidth: 0 },
  panelHead: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" },
  panelTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 16, color: C.text },
  chips: { display: "flex", flexWrap: "wrap", gap: 5 },
  chip: { ...ui.chip, padding: "3px 10px", fontSize: 12.5 },
  legend: { display: "flex", flexWrap: "wrap", gap: "2px 16px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  dash: { width: 16, height: 0, borderTop: `2px dashed ${AVG}`, flex: "none" },
  maxKey: { width: 12, height: 0, borderTop: `2px solid ${C.text}`, flex: "none" },
  pickedCard: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, padding: "8px 12px",
                background: C.raised, borderRadius: R.panel, fontSize: 13, color: C.text, flexWrap: "wrap" },
  pickedLine: { display: "block", fontSize: 12.5, color: C.textSoft, fontVariantNumeric: "tabular-nums" },
  card: { position: "fixed", zIndex: 60, width: 252, background: C.surface, border: `1px solid ${C.line}`, borderRadius: 8,
          padding: "8px 10px", boxShadow: C.shadowFloat, pointerEvents: "none" },
  cardTitle: { fontSize: 13, fontWeight: 700, color: C.text, marginBottom: 2 },
  cardLine: { fontSize: 12.5, color: C.textSoft, lineHeight: 1.5, fontVariantNumeric: "tabular-nums" }
};
