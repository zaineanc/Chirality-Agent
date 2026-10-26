import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import TimeSeriesChart, { monthLabel } from "../data/TimeSeriesChart";
import ColumnChart from "../data/ColumnChart";
import StatTiles from "../data/StatTiles";
import RangeBrush from "../data/RangeBrush";
import BarList from "../data/BarList";
import { BLUE, AQUA, ORANGE, TOTAL, BBL_PER_M3, BOE_PER_E3M3, whole, compact, pctChange } from "../data/units";
import { STATUS } from "../../constants/map";
import { postMapSelectionDetails } from "../../api/client";
import { DEAL_FACILITIES } from "../../utils/deals";
import { C, FONT_DISPLAY, R, ui } from "../../styles/theme";
import { RotateCcw, X } from "lucide-react";
import Icon from "../common/Icon";

// "More details" on Home: a large window over the map for the clicked well or facility (from its /map/detail, already
// loaded) or the selection (POST /map/selection/details): KPI tiles, a production chart with its own picks and a range
// brush (operator changes marked on their months), then lists. Esc, the × or a click outside closes it.
//   kind: "well" | "facility" | "selection"; detail: the point's details; body: the selection's request; result: its
//   combined numbers (/map/selection); onOpen(kind, id) opens a listed point's details (and closes this)
const num = (v, digits = 0) => (v == null ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits }));
const daysIn = m => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();
const statusLabel = Object.fromEntries(STATUS.map(([k, label]) => [k, label]));

export default function MoreDetails({ kind, detail, body, result, onOpen, onClose }) {
  const box = useRef(null);
  const [extra, setExtra] = useState({ data: null, error: null });
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    box.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    if (kind !== "selection") return;
    let current = true;
    postMapSelectionDetails(body).then(d => { if (current) setExtra({ data: d, error: null }); })
      .catch(e => { if (current) setExtra({ data: null, error: e.message }); });
    return () => { current = false; };
  }, [kind, JSON.stringify(body)]);  // eslint-disable-line react-hooks/exhaustive-deps

  const view = kind === "well" ? wellView(detail) : kind === "facility" ? facilityView(detail)
    : extra.data ? selectionView(result, extra.data) : null;
  const title = kind === "selection" ? "Selection" : detail?.name || detail?.id;
  const sub = kind === "well" ? `${detail.label || `WA ${detail.id}`} · ${detail.operator_name || detail.operator || "No operator"}`
    : kind === "facility" ? `${detail.id} · ${detail.type || ""} · ${detail.operator_name || detail.operator || "No operator"}`
    : view?.sub;

  // on the page's body, so no panel's stacking (Home's layout) can put the top bar over it
  return createPortal(
    <div style={s.backdrop} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label={`More details: ${title}`} tabIndex={-1} style={s.dialog}>
        <div style={s.head}>
          <div style={{ minWidth: 0 }}>
            <h2 style={s.title}>{title}</h2>
            {sub && <div style={ui.muted}>{sub}</div>}
          </div>
          <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={20} /></button>
        </div>
        <div style={s.body}>
          {extra.error && <div style={ui.alert}>{extra.error}</div>}
          {!view && !extra.error && <div style={ui.muted}>Loading…</div>}
          {view && (
            <>
              <StatTiles tiles={view.kpis} />
              {view.charts.length > 0 && <ChartCard charts={view.charts} marks={view.marks || []} />}
              <div style={s.grid}>
                {view.sections.filter(Boolean).map(sec => (
                  <section key={sec.title} style={s.section}>
                    <h3 style={s.sectionTitle}>{sec.title}</h3>
                    {sec.render(onOpen)}
                  </section>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}

// The chart: one of the view's charts at a time (chips), the range brush under it, operator changes marked
//   charts: [{ key, label, unit, months, series, columns? (a ColumnChart), format }]
function ChartCard({ charts, marks }) {
  const [key, setKey] = useState(charts[0].key);
  const chart = charts.find(c => c.key === key) || charts[0];
  const n = chart.months.length;
  const [range, setRange] = useState(null);   // [from, to] indexes, null = every month
  const [from, to] = range && range[1] < n ? range : [0, n - 1];
  const cut = v => v.slice(from, to + 1);
  const months = cut(chart.months);
  const series = chart.series.map(x => ({ ...x, values: cut(x.values) }));
  const shownMarks = marks.filter(m => m.i >= from && m.i <= to).map(m => ({ ...m, i: m.i - from }));
  const total = chart.series[0].values;
  return (
    <section style={s.chartCard}>
      <div style={s.chartHead}>
        <div style={s.chips} role="group" aria-label="Chart">
          {charts.map(c => (
            <button key={c.key} type="button" aria-pressed={c.key === chart.key} onClick={() => setKey(c.key)}
              style={{ ...ui.chip, ...(c.key === chart.key ? ui.chipOn : {}) }}>{c.label}</button>
          ))}
        </div>
        <span style={ui.muted}>{chart.unit}</span>
      </div>
      {(series.length > 1 || shownMarks.length > 0) && (
        <div style={s.legend}>
          {series.length > 1 && series.map(x => (
            <span key={x.key} style={s.legendItem}><span style={{ ...s.lineKey, background: x.color }} />{x.label}</span>
          ))}
          {shownMarks.length > 0 && (
            <span style={s.legendItem}><span style={{ ...s.lineKey, background: "none", borderTop: `2px dashed ${C.gold}`, height: 0 }} />
              Operator change</span>
          )}
        </div>
      )}
      {chart.columns ? (
        <ColumnChart months={months} height={280} series={series} marks={shownMarks} formatValue={chart.format || whole} />
      ) : (
        <TimeSeriesChart months={months} height={300} series={series} unit={series.length === 1 ? chart.unit : ""}
          formatValue={chart.format || whole} formatEnd={chart.formatEnd || compact} marks={shownMarks} />
      )}
      {n > 2 && (
        <div style={s.rangeRow}>
          <RangeBrush months={chart.months} values={total} from={from} to={to}
            onChange={(a, b) => setRange(a === 0 && b === n - 1 ? null : [a, b])} />
          <span style={s.rangeText}>{monthLabel(months[0])} – {monthLabel(months[months.length - 1])}</span>
          {range && <button type="button" style={ui.linkBtn} onClick={() => setRange(null)}><Icon as={RotateCcw} />All months</button>}
        </div>
      )}
    </section>
  );
}

// Per-day production charts from monthly volumes: { months, oil, cond, gas (10³m³), water } (totals, any may be absent)
function productionCharts({ months, oil = [], cond = [], gas = [], water = [], boe }) {
  const perDay = (v, f = 1) => v.map((x, i) => (x == null ? null : (x * f) / daysIn(months[i])));
  const any = v => v.some(x => x > 0);
  const total = boe || months.map((m, i) => ((oil[i] || 0) + (cond[i] || 0)) * BBL_PER_M3 / daysIn(m) + (gas[i] || 0) * BOE_PER_E3M3 / daysIn(m));
  const charts = [{ key: "boe", label: "Production", unit: "average boe/day", months, series: onlyOne([
    { key: "total", label: "Total", color: TOTAL, values: total },
    ...(any(oil) ? [{ key: "oil", label: "Oil", color: BLUE, values: perDay(oil, BBL_PER_M3) }] : []),
    ...(any(cond) ? [{ key: "cond", label: "Condensate", color: AQUA, values: perDay(cond, BBL_PER_M3) }] : []),
    ...(any(gas) ? [{ key: "gas", label: "Gas (BOE)", color: ORANGE, values: perDay(gas, BOE_PER_E3M3) }] : [])]) }];
  if (any(gas)) charts.push({ key: "gas", label: "Gas", unit: "average 10³m³/day", months, format: v => num(v, 1),
    series: [{ key: "gas", label: "Gas", color: BLUE, values: perDay(gas) }] });
  if (any(water)) charts.push({ key: "water", label: "Water", unit: "average m³/day", months, format: v => num(v, 1),
    series: [{ key: "water", label: "Water produced", color: BLUE, values: perDay(water) }] });
  return charts;
}

// A Total line that only repeats the one product under it is left out
const onlyOne = series => (series.length === 2 && series[0].key === "total" ? series.slice(1) : series);
const sum = v => (v || []).reduce((t, x) => t + (x || 0), 0);
const peak = (values, months) => {
  let at = -1;
  values.forEach((v, i) => { if (v != null && (at < 0 || v > values[at])) at = i; });
  return at < 0 ? null : { value: values[at], month: months[at] };
};

function Rows({ rows }) {
  return (
    <dl style={s.rows}>
      {rows.filter(([, v]) => v != null && v !== "").map(([k, v]) => (
        <React.Fragment key={k}><dt style={s.dt}>{k}</dt><dd style={s.dd}>{v}</dd></React.Fragment>
      ))}
    </dl>
  );
}

function List({ items, empty = "None." }) {
  if (!items.length) return <div style={ui.muted}>{empty}</div>;
  return <div style={s.list}>{items.map((it, k) => <div key={k} style={s.listRow}>{it}</div>)}</div>;
}

function wellView(d) {
  const p = d.production || {};
  const months = p.months || [];
  const charts = months.length ? productionCharts({ months, oil: p.oil_m3, cond: p.cond_m3, gas: p.gas_e3m3,
                                                    water: p.water_m3, boe: p.boe_day }) : [];
  const boe = p.boe_day || [];
  const top = peak(boe, months);
  return {
    kpis: [
      { key: "latest", label: months.length ? `Production · ${monthLabel(months[months.length - 1])}` : "Production",
        value: boe.length ? num(boe[boe.length - 1], 1) : null, unit: "average boe/day" },
      { key: "avg", label: "Last 12 months", value: num(d.boe_day_12m, 1), unit: "average boe/day" },
      { key: "peak", label: "Peak month", value: top ? num(top.value, 1) : null,
        sub: top ? `boe/day · ${monthLabel(top.month)}` : null },
      { key: "gas", label: "Gas since 2022", value: num(sum(p.gas_e3m3)), unit: "10³m³" },
      { key: "liquids", label: "Oil + condensate since 2022", value: num((sum(p.oil_m3) + sum(p.cond_m3)) * BBL_PER_M3), unit: "bbl" },
      { key: "water", label: "Water since 2022", value: num(sum(p.water_m3)), unit: "m³" }
    ],
    charts,
    sections: [
      { title: "Well", render: () => <Rows rows={[
        ["Status", `${statusLabel[d.status] || d.status}${d.fluid ? ` (${d.fluid})` : ""}`], ["Field", d.field],
        ["Formations", d.formations?.join(", ")], ["Location", d.location], ["Company group", d.group],
        ["Spud", d.spud_dates?.join(", ")], [d.dormant?.kind === "AB inactive" ? "Inactive since" : "Dormant since", d.dormant?.dormancy_date],
        ["Fractured", d.fracs ? `${d.fracs} operation${d.fracs > 1 ? "s" : ""} since 2022` : null],
        ...Object.entries(d.injection || {}).map(([k, v]) => [k.replace("_", " "), num(v)])]} /> },
      { title: "Facilities at this site", render: onOpen => <List items={d.facilities.map(f => (
        <button type="button" style={s.link} onClick={() => onOpen("facility", f.id)}>{f.name || f.id} ({f.id})</button>))} /> },
      { title: "Incidents within 1 km", render: onOpen => <List items={d.incidents_nearby.map(i => (
        <button type="button" style={s.link} onClick={() => onOpen("incident", i.id)}>
          {i.date} · {i.product || "Incident"} · {i.km} km</button>))} /> }
    ]
  };
}

function facilityView(d) {
  const p = d.production || {};
  const months = p.months || [];
  const charts = [];
  if (months.length) {
    const prod = productionCharts({ months, oil: p.prod_oil, cond: p.prod_cond, gas: p.prod_gas, water: p.prod_water });
    charts.push(...prod);
    if (p.flare_gas || p.vent_gas) {
      const perDay = v => (v || months.map(() => 0)).map((x, i) => x / daysIn(months[i]));
      charts.push({ key: "flare", label: "Flared and vented", unit: "average 10³m³/day", months, format: v => num(v, 2),
        series: [{ key: "flare", label: "Flared", color: BLUE, values: perDay(p.flare_gas) },
                 { key: "vent", label: "Vented", color: ORANGE, values: perDay(p.vent_gas) }] });
    }
  }
  // operator changes on the chart: each period after the first starts with a new operator
  const at = new Map(months.map((m, i) => [m, i]));
  const ops = d.operators || [];
  const marks = ops.slice(1).filter(o => at.has(o.start)).map((o, k) => ({ i: at.get(o.start), kind: "change",
    lines: [`${ops[k].name || ops[k].operator} → ${o.name || o.operator}`] }));
  const gas = p.prod_gas || [];
  const last = months.length - 1;
  return {
    kpis: [
      { key: "gas", label: months.length ? `Gas · ${monthLabel(months[last])}` : "Gas",
        value: gas.length ? num(gas[last] / daysIn(months[last]), 1) : null, unit: "average 10³m³/day" },
      { key: "gasyear", label: "Gas vs a year earlier", change: { pct: gas.length > 12 ? pctChange(gas[last], gas[last - 12]) : null } },
      { key: "flare", label: "Flared since 2022", value: num(sum(p.flare_gas), 1), unit: "10³m³" },
      { key: "ops", label: "Operators", value: num(ops.length), sub: ops.length ? `since ${ops[0].start}` : null }
    ],
    charts, marks,
    sections: [
      { title: "Facility", render: () => <Rows rows={[["Type", d.type], ["Status", d.status], ["Location", d.location],
                                                      ["Location from", d.precision]]} /> },
      { title: "Operator history", render: () => <List items={ops.slice().reverse().map(o => (
        <><span style={s.grow}>{o.name || o.operator}</span><span style={ui.muted}>{o.start}{o.end ? ` – ${o.end}` : " – now"}</span></>))} /> },
      { title: "Wells at this site", render: onOpen => <List items={d.wells.map(w => (
        <button type="button" style={s.link} onClick={() => onOpen("well", w.id)}>{w.name || w.id} (WA {w.id})</button>))} /> }
    ]
  };
}

function selectionView(result, x) {
  const t = result?.totals || {};
  const m = x.monthly;
  const months = m.months;
  const last = months.length - 1;
  const liquids = (m.oil_bbl_day[last] || 0) + (m.cond_bbl_day[last] || 0);
  const water = (m.water_m3_day[last] || 0) * BBL_PER_M3;
  const charts = months.length ? [
    { key: "boe", label: "Production", unit: "average boe/day", months, series: onlyOne([
      { key: "total", label: "Total", color: TOTAL, values: m.boe_day },
      { key: "oil", label: "Oil", color: BLUE, values: m.oil_bbl_day },
      { key: "cond", label: "Condensate", color: AQUA, values: m.cond_bbl_day },
      { key: "gas", label: "Gas (BOE)", color: ORANGE, values: m.gas_e3m3_day.map(v => v * BOE_PER_E3M3) }
    ].filter(s => s.key === "total" || s.values.some(v => v > 0.5))) },
    ...(x.operators_monthly.length > 1 ? [operatorChart(x.operators_monthly, m)] : []),
    { key: "water", label: "Water", unit: "average m³/day", months, format: v => num(v, 1),
      series: [{ key: "water", label: "Water produced", color: BLUE, values: m.water_m3_day }] },
    { key: "wells", label: "Wells reporting", unit: "wells", months, columns: true,
      series: [{ key: "wells", label: "Wells reporting", color: BLUE, values: m.wells_reporting }] }
  ] : [];
  // operator changes on the chart: those of 10+ facilities (all of them when there are none), listed per month
  const at = new Map(months.map((mo, i) => [mo, i]));
  const byMonth = new Map();
  const big = x.moves.filter(mv => mv.facilities >= DEAL_FACILITIES);
  for (const mv of big.length ? big : x.moves) {
    if (!at.has(mv.month)) continue;
    const mark = byMonth.get(mv.month) || { i: at.get(mv.month), kind: "change", lines: [] };
    mark.lines.push(`${mv.from_name || mv.from} → ${mv.to_name || mv.to}: ${num(mv.facilities)} facilit${mv.facilities === 1 ? "y" : "ies"}`);
    byMonth.set(mv.month, mark);
  }
  return {
    sub: [t.wells != null && `${num(t.wells)} wells`, t.facilities != null && `${num(t.facilities)} facilities`]
      .filter(Boolean).join(" · "),
    kpis: [
      { key: "boe", label: months.length ? `Production · ${monthLabel(months[last])}` : "Production",
        value: num(m.boe_day[last]), unit: "average boe/day" },
      { key: "year", label: "vs a year earlier", change: { pct: last >= 12 ? pctChange(m.boe_day[last], m.boe_day[last - 12]) : null },
        sub: last >= 12 ? `${num(m.boe_day[last - 12])} boe/day in ${monthLabel(months[last - 12])}` : null },
      { key: "wells", label: "Wells", value: num(t.wells), sub: `${num(t.by_status?.producing || 0)} producing` },
      { key: "cut", label: "Water cut", value: water + liquids > 0 ? `${((water / (water + liquids)) * 100).toFixed(0)}%` : null,
        sub: "water ÷ (water + liquids)" },
      { key: "inc", label: "Incidents, 5 years", value: num(t.incidents_5y) },
      { key: "moves", label: "Operator changes since 2022", value: num(t.moves_since_2022) }
    ],
    charts, marks: [...byMonth.values()],
    sections: [
      { title: "Operators, share of boe (last 12 months)", render: () => (
        <BarList color={BLUE} unit="" formatValue={() => ""}
          items={(result?.operators || []).slice(0, 10).map(([ba, name, share]) => ({ key: ba, label: name, value: share, share }))} />) },
      { title: "Formations (last 12 months)", render: () => x.formations.length ? (
        <BarList color={BLUE} unit="" formatValue={() => ""}
          items={x.formations.slice(0, 10).map(([name, share]) => ({ key: name, label: name, value: share, share }))} />)
        : <div style={ui.muted}>No formation recorded.</div> },
      { title: "Largest wells", render: onOpen => <List items={x.top_wells.map(([id, name, op, status, boe]) => (
        <><span style={s.stackCell}>
            <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
            <span style={s.subLine}>{op} · {statusLabel[status] || status}</span>
          </span>
          <span style={s.value}>{num(boe, 1)} boe/day</span></>))} /> },
      { title: "Wells by status", render: () => <List items={STATUS.filter(([k]) => t.by_status?.[k]).map(([k, label, c]) => (
        <><span style={{ ...s.dot, background: c }} aria-hidden="true" /><span style={s.grow}>{label}</span>
          <span style={s.value}>{num(t.by_status[k])}</span></>))} /> },
      { title: "Facilities by type", render: () => <List items={x.facilities_by_type.map(([type, n]) => (
        <><span style={s.grow}>{type}</span><span style={s.value}>{num(n)}</span></>))} /> },
      { title: "Incidents (5 years)", render: onOpen => <List items={x.incidents.map(i => (
        <><button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("incident", i.id)}>
          {i.date} · {i.product || "Incident"}</button>
          <span style={ui.muted}>{i.volume_m3 != null ? `${num(i.volume_m3, 1)} m³` : ""}</span></>))} /> },
      { title: "Operator changes since 2022", render: () => <List items={x.moves.slice().reverse().map(mv => (
        <><span style={s.grow}>{mv.from_name || mv.from} → {mv.to_name || mv.to}</span>
          <span style={ui.muted}>{monthLabel(mv.month)} · {num(mv.facilities)}</span></>))} /> }
    ]
  };
}

// The largest operators' boe/day: the top 3 in the validated colours, everyone else together as "Other"
function operatorChart(ops, m) {
  const colours = [BLUE, AQUA, ORANGE];
  const top = ops.slice(0, 3);
  const other = m.boe_day.map((v, i) => Math.max(0, v - top.reduce((t, o) => t + o.boe_day[i], 0)));
  return { key: "operators", label: "By operator", unit: "average boe/day", months: m.months, series: [
    ...top.map((o, k) => ({ key: o.operator, label: o.name, color: colours[k], values: o.boe_day })),
    ...(other.some(v => v > 0.5) ? [{ key: "other", label: "Other", color: TOTAL, values: other }] : [])] };
}

const s = {
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: "rgba(8, 12, 18, 0.66)", display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  dialog: { width: "min(1180px, 100%)", maxHeight: "min(900px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: "0 18px 48px rgba(0,0,0,0.5)", display: "flex", flexDirection: "column", outline: "none", minWidth: 0 },
  head: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, padding: "18px 22px 12px",
          borderBottom: `1px solid ${C.line}` },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 24, color: C.text, overflowWrap: "anywhere" },
  close: { background: "none", border: "none", color: C.muted, fontSize: 26, lineHeight: 1, cursor: "pointer", padding: 0 },
  body: { overflowY: "auto", overflowX: "hidden", padding: "16px 22px 22px", display: "flex", flexDirection: "column", gap: 16 },
  chartCard: { background: C.bg, borderRadius: R.panel, padding: "14px 16px", display: "flex", flexDirection: "column", gap: 10,
               minWidth: 0 },
  chartHead: { display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 18px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  lineKey: { width: 14, height: 3, borderRadius: 8, flex: "none" },
  rangeRow: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 14px" },
  rangeText: { fontSize: 13, color: C.text, whiteSpace: "nowrap" },
  grid: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(320px, 100%), 1fr))", gap: 16 },
  section: { background: C.raised, borderRadius: R.panel, padding: "12px 14px", display: "flex", flexDirection: "column",
             gap: 8, minWidth: 0 },
  sectionTitle: { margin: 0, fontSize: 13, fontWeight: 600, color: C.text },
  rows: { display: "grid", gridTemplateColumns: "auto 1fr", gap: "4px 12px", margin: 0, fontSize: 13 },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
  list: { display: "flex", flexDirection: "column", gap: 4, maxHeight: 260, overflowY: "auto" },
  listRow: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, minWidth: 0 },
  grow: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", textAlign: "left" },
  value: { color: C.text, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  stackCell: { flex: 1, minWidth: 0, display: "flex", flexDirection: "column" },
  subLine: { fontSize: 12, color: C.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  dot: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  link: { background: "none", border: "none", color: C.cyanText, fontFamily: "inherit", fontSize: 13, textAlign: "left",
          padding: 0, cursor: "pointer" }
};
