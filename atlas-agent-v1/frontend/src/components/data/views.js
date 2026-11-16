import React from "react";
import TimeSeriesChart, { monthLabel, tickLabel } from "./TimeSeriesChart";
import ColumnChart from "./ColumnChart";
import BarList from "./BarList";
import PieChart from "./PieChart";
import KeyFigures, { MixBars } from "./KeyFigures";
import { dealMarks } from "../../utils/deals";
import { C, ui } from "../../styles/theme";
import { BBL_PER_M3, MCF_PER_E3M3, BOE_PER_E3M3, BLUE, AQUA, ORANGE, TOTAL, whole, signed, signedPct, compact, pctChange,
         boeOf, perRate, rangeRate, unitFor } from "./units";
import { FileArchive } from "lucide-react";
import Icon from "../common/Icon";

// The Data overview's views. Each is built from the page's picks (ctx) and gives the page what it shows:
//   { key, label, rail: { value, sub, trend }, kpis: [StatTiles tiles], controls: [{ key, label, options, value }],
//     legend: [{ label, color }], render(height) => the chart (height undefined: its natural height, on a phone),
//     flow: true when it is not a chart but content of its own height (scrolls in the stage), empty: text when there is
//     nothing to draw in the months shown, has: false when the operator (or item) has nothing for this view in any month
//     (the page then leaves the view out; chips and lines follow the same rule, over every month, so nothing jumps
//     as the range moves),
//     table: { columns, rows, file, newestFirst, actions } (Show as table) }
// ctx: { rows (every month of the province picked), shown (the months in range), startAt / end (indexes of the first
// and last month shown in rows), rate ("day" | "month"), province, opts (each view's own picks), areas, areasLoading,
// fileFor(what, perRate), exportAll, exporting, deals (the group's facility moves as namedRows: marked on the charts),
// wells (the group's wells by current status in the province: { producing, injection, suspended, ... }; null loading),
// item (a well's or facility's /map/detail when one is open instead of the whole operator; rows are then its months) }
export const PROVINCES = { All: "All", AB: "Alberta", SK: "Saskatchewan", BC: "British Columbia" };
const MEASURES = [["production", "Production (boe)"], ["oil", "Oil (bbl)"], ["gas", "Gas (10³m³)"], ["water", "Water produced (m³)"]];
const COMPARE = [["value", "Values"], ["change", "Change vs last month"], ["pct", "% change vs last month"]];
const DEAL_KEY = { label: "Deal (10+ facilities or a merger)", color: C.gold, dashed: true };
const at = (series, i) => (i >= 0 && i < series.length ? series[i] : null);
const ratio = v => v.toFixed(2);
const pct2 = v => `${v.toFixed(2)}%`;
const MONTH = { key: "month", label: "Month", value: ({ r }) => r.month, format: monthLabel };
const monthRows = shown => shown.map((r, i) => ({ r, i }));
const lastMonth = ctx => monthLabel(ctx.rows[ctx.end].month);
const anyIn = (rows, ...keys) => rows.some(r => keys.some(k => r[k] > 0));  // any month (of all) with one of these
// the measures the operator has (total production always)
const measuresOf = rows => MEASURES.filter(([key]) => key === "production" || (key === "oil" ? anyIn(rows, "oil_m3")
  : key === "gas" ? anyIn(rows, "gas_e3m3") : anyIn(rows, "water_produced_m3")));
const hasDeals = ctx => !ctx.item && dealMarks(ctx.deals || [], ctx.rows.map(r => r.month)).length > 0;
const rangeText = ctx => `${monthLabel(ctx.shown[0].month)} – ${monthLabel(ctx.shown[ctx.shown.length - 1].month)}`;
const waterCutOf = r => {  // water ÷ (water + oil + condensate), by volume
  const w = r.water_produced_m3, l = r.oil_m3 + r.condensate_m3;
  return w + l > 0 ? (w / (w + l)) * 100 : null;
};

// The four tiles of a monthly quantity: the last month shown, its change vs the month before and vs the same month a
// year earlier (looked up in every month, so they work at the start of a range), and the range's average
function quantityTiles(ctx, { label, total, unit, upIsGood = true }) {
  const { rows, shown, end, rate } = ctx;
  const series = rows.map(r => perRate(total(r), r.days, rate));
  const latest = at(series, end), prev = at(series, end - 1), year = at(series, end - 12);
  const u = unitFor(unit, rate), short = u.replace("average ", "");
  const changeTile = (key, against, row) => ({
    key, label: `vs ${row ? monthLabel(row.month) : key === "month" ? "last month" : "a year earlier"}`,
    change: { pct: latest != null && against ? pctChange(latest, against) : null, upIsGood },
    sub: latest != null && against != null ? `${signed(latest - against)} ${short}` : "no earlier month"
  });
  return [
    { key: "latest", label: `${label} · ${lastMonth(ctx)}`, value: latest == null ? null : whole(latest), unit: u,
      badge: end >= rows.length - 2 ? "preliminary" : null },
    changeTile("month", prev, rows[end - 1]),
    changeTile("year", year, rows[end - 12]),
    { key: "avg", label: "Range average", value: whole(rangeRate(shown.reduce((t, r) => t + total(r), 0), shown, rate)),
      sub: `${u} · ${shown.length} months` }
  ];
}

// --- Summary: every product's key figures and the production mix
const PRODUCTS = [
  { key: "total", label: "Total production", unit: "boe", of: boeOf },
  { key: "oil", label: "Oil", unit: "bbl", of: r => r.oil_m3 * BBL_PER_M3 },
  { key: "cond", label: "Condensate", unit: "bbl", of: r => r.condensate_m3 * BBL_PER_M3, cond: true },
  { key: "gas", label: "Gas", unit: "10³m³", of: r => r.gas_e3m3, sub: (v, rate) => `≈ ${whole(v * MCF_PER_E3M3 / 1000)} MMcf/${rate}` },
  { key: "water", label: "Water produced", unit: "bbl", of: r => r.water_produced_m3 * BBL_PER_M3, upIsGood: false,
    sub: (v, rate, row) => { const cut = waterCutOf(row); return cut == null ? null : `water cut ${cut.toFixed(0)}%`; } }
];

function summary(ctx) {
  const { rows, shown, end, rate, startAt } = ctx;
  const endRow = rows[end];
  const months = shown.map(r => r.month);
  const figures = PRODUCTS.filter(p => p.key === "total" || rows.some(r => p.of(r) > 0)).map(p => {
    const series = rows.map(r => perRate(p.of(r), r.days, rate));
    const change = (a, b) => (a != null && b != null ? { pct: pctChange(a, b), abs: a - b } : null);
    return {
      key: p.key, label: p.label, unit: unitFor(p.unit, rate),
      latest: at(series, end), latestSub: p.sub ? p.sub(at(series, end), rate, endRow) : null,
      vsMonth: change(at(series, end), at(series, end - 1)), vsYear: change(at(series, end), at(series, end - 12)),
      range: rangeRate(shown.reduce((t, r) => t + p.of(r), 0), shown, rate),
      trend: series.slice(startAt, end + 1), trendMonths: months, upIsGood: p.upIsGood !== false
    };
  });
  const mixOf = (label, oil, cond, gas) => ({ label, parts: [
    { key: "oil", label: "Oil", value: oil, color: BLUE }, { key: "cond", label: "Condensate", value: cond, color: AQUA },
    { key: "gas", label: "Gas (BOE)", value: gas, color: ORANGE }] });
  const sumOf = f => shown.reduce((t, r) => t + f(r), 0);
  const mix = [
    mixOf(monthLabel(endRow.month), endRow.oil_m3 * BBL_PER_M3, endRow.condensate_m3 * BBL_PER_M3, endRow.gas_e3m3 * BOE_PER_E3M3),
    mixOf("Range", sumOf(r => r.oil_m3) * BBL_PER_M3, sumOf(r => r.condensate_m3) * BBL_PER_M3, sumOf(r => r.gas_e3m3) * BOE_PER_E3M3)
  ];
  // The mix as numbers: each product's boe in the last month shown and over the range, and its share
  const mixRows = [
    ...mix[0].parts.map((part, k) => ({ label: part.label, values: mix.map(bar => bar.parts[k].value) })),
    { label: "Total", values: mix.map(bar => bar.parts.reduce((t, p) => t + p.value, 0)) }
  ].filter(row => row.values.some(v => v > 0)).map((row, _, all) => ({
    ...row, shares: row.values.map((v, b) => { const sum = all[all.length - 1].values[b]; return sum > 0 ? (v / sum) * 100 : null; })
  }));
  const total = figures[0];
  // Active wells = producing + injection / disposal, by current status (one per licence, as on the map)
  const w = ctx.wells, n = k => (w && w[k]) || 0;
  const wellTiles = [{
    key: "wells", label: "Active wells · current status",
    value: w == null ? "…" : Object.keys(w).length ? whole(n("producing") + n("injection")) : null,
    sub: w && Object.keys(w).length ? `${whole(n("producing"))} producing · ${whole(n("injection"))} injection / disposal` : null
  }];
  const kpis = ctx.item ? itemTiles(ctx.item) : wellTiles;
  const liquids = mix[0].parts.slice(0, 2).reduce((t, p) => t + p.value, 0) / (mix[0].parts.reduce((t, p) => t + p.value, 0) || 1);
  return {
    key: "summary", label: "Summary",
    rail: { value: total.latest == null ? null : whole(total.latest), sub: `${total.unit} · ${lastMonth(ctx)}` },
    kpis, flow: true,
    render: height => (
      <div style={height ? { ...s.summary, height, overflowY: "auto" } : s.summary}>
        <KeyFigures rows={figures} columns={{ latest: lastMonth(ctx), preliminary: end >= rows.length - 2 }} />
        <MixBars title={`Production mix (BOE) · liquids ${(liquids * 100).toFixed(0)}% in ${lastMonth(ctx)}`} bars={mix} />
      </div>
    ),
    table: {
      file: ctx.fileFor("production_mix", false), rows: mixRows,
      columns: [
        { key: "product", label: "Product", value: row => row.label },
        ...mix.flatMap((bar, b) => [
          { key: `boe${b}`, label: `${bar.label} (boe)`, value: row => row.values[b], format: whole },
          { key: `share${b}`, label: `${bar.label} share`, value: row => row.shares[b], format: v => `${v.toFixed(1)}%`, digits: 2 }
        ])
      ]
    }
  };
}

// A well's or facility's own tiles on the Summary: its status, its operator, and where it produces from (a well) or what
// it is (a facility)
export function itemTiles(d) {
  const tile = (key, label, value, sub) => ({ key, label, value: value || "—", sub, text: true });
  const status = tile("status", "Status", d.status && d.status[0].toUpperCase() + d.status.slice(1),
                      d.province ? PROVINCES[d.province] : null);
  const operator = tile("operator", "Operator", d.operator_name || d.operator, d.operator_name ? d.operator : null);
  if (d.kind === "facility") {
    return [status, operator, tile("type", "Facility type", d.type, d.id),
            { ...tile("wells", "Linked wells", d.wells?.length ? whole(d.wells.length) : null, d.location), text: false }];
  }
  const spud = d.spud_dates?.[0];
  return [status, operator, tile("field", "Field", d.field, d.formations?.length ? d.formations.join(", ") : null),
          tile("spud", "Spudded", spud, d.location)];
}

// --- Production: one measure over time, as values or as the change vs the month before
const vsLastMonth = (values, mode) => values.map((v, i) => {
  if (i === 0 || v == null || values[i - 1] == null) return null;
  if (mode === "change") return v - values[i - 1];
  return values[i - 1] ? ((v - values[i - 1]) / values[i - 1]) * 100 : null;
});

function productionLines(measure, rows, rate) {
  const u = unit => unitFor(unit, rate);
  const scale = (v, r) => perRate(v, r.days, rate);
  const one = (label, unit, value) => ({ unit: u(unit), series: [{ key: measure, label, color: BLUE, values: rows.map(r => scale(value(r), r)) }] });
  if (measure === "oil") return one("Oil", "bbl", r => r.oil_m3 * BBL_PER_M3);
  if (measure === "gas") return one("Gas", "10³m³", r => r.gas_e3m3);
  if (measure === "water") return one("Water produced", "m³", r => r.water_produced_m3);
  const oil = r => r.oil_m3 * BBL_PER_M3, cond = r => r.condensate_m3 * BBL_PER_M3, gas = r => r.gas_e3m3 * BOE_PER_E3M3;
  return { unit: u("boe"), series: [
    { key: "total", label: "Total", color: TOTAL, values: rows.map(r => scale(oil(r) + cond(r) + gas(r), r)) },
    { key: "oil", label: "Oil", color: BLUE, values: rows.map(r => scale(oil(r), r)) },
    { key: "cond", label: "Condensate", color: AQUA, values: rows.map(r => scale(cond(r), r)) },
    { key: "gas", label: "Gas (BOE)", color: ORANGE, values: rows.map(r => scale(gas(r), r)) }
  ].filter(x => x.key !== "cond" || x.values.some(v => v > 0)) };
}

const QUANTITY = {
  production: { label: "Total production", unit: "boe", total: boeOf },
  oil: { label: "Oil", unit: "bbl", total: r => r.oil_m3 * BBL_PER_M3 },
  gas: { label: "Gas", unit: "10³m³", total: r => r.gas_e3m3 },
  water: { label: "Water produced", unit: "m³", total: r => r.water_produced_m3, upIsGood: false }
};

function production(ctx) {
  const { rows, shown, startAt, end, rate, opts } = ctx;
  const measures = measuresOf(rows);
  const measure = measures.some(([key]) => key === opts.measure) ? opts.measure : "production", mode = opts.compare;
  const deals = hasDeals(ctx);
  const full = productionLines(measure, rows, rate);
  const cut = values => values.slice(startAt, end + 1);
  const series = full.series.map(x => ({ ...x, values: cut(mode === "value" ? x.values : vsLastMonth(x.values, mode)) }));
  const pcts = Object.fromEntries(full.series.map(x => [x.key, { values: cut(x.values), pct: cut(vsLastMonth(x.values, "pct")) }]));
  const format = mode === "value" ? whole : mode === "change" ? signed : signedPct;
  const tickFormat = mode === "pct" ? (v, step) => `${v > 0 ? "+" : ""}${v.toFixed(step < 1 ? 1 : 0)}%`
    : mode === "change" ? (v, step) => `${v > 0 ? "+" : ""}${tickLabel(v, step)}` : undefined;
  const detail = (key, i) => {
    const c = pcts[key];
    if (!c) return null;
    if (mode === "value") return c.pct[i] == null ? null : `${signedPct(c.pct[i])} vs last month`;
    return c.values[i] == null ? null : `of ${whole(c.values[i])}`;
  };
  const totalSeries = rows.map(r => perRate(boeOf(r), r.days, rate));
  const yearChange = pctChange(at(totalSeries, end), at(totalSeries, end - 12));
  const months = shown.map(r => r.month);
  const suffix = mode === "value" ? "" : mode === "change" ? " change vs last month" : " % change vs last month";
  const has = shown.some(r => boeOf(r) || r.water_produced_m3);
  const marks = deals && opts.deals === "on" ? dealMarks(ctx.deals, months) : [];
  return {
    key: "production", label: "Production",
    rail: { value: yearChange == null ? null : signedPct(yearChange), sub: `total vs ${rows[end - 12] ? monthLabel(rows[end - 12].month) : "a year earlier"}`,
            trend: cut(totalSeries) },
    has: rows.some(r => boeOf(r) > 0 || r.water_produced_m3 > 0),
    kpis: quantityTiles(ctx, QUANTITY[measure]),
    controls: [...(measures.length > 1 ? [{ key: "measure", label: "Show", options: measures, value: measure }] : []),
               { key: "compare", label: "Compare", options: COMPARE, value: mode },
               ...(deals ? [{ key: "deals", label: "Deals", options: [["on", "Show"], ["off", "Hide"]], value: opts.deals }] : [])],
    legend: [...(series.length > 1 ? series : []), ...(marks.length ? [DEAL_KEY] : [])],
    empty: has ? null : `No production reported${ctx.province === "All" ? "" : ` in ${PROVINCES[ctx.province]}`} in these months.`,
    render: height => (
      <TimeSeriesChart months={months} series={series} unit={mode === "pct" ? "" : full.unit} formatValue={format}
        includeZero={mode !== "value"} tickFormat={tickFormat} detail={detail} height={height} marks={marks}
        formatEnd={mode === "pct" ? signedPct : mode === "change" ? v => `${v > 0 ? "+" : ""}${compact(v)}` : compact} />
    ),
    table: {
      file: ctx.fileFor(mode === "value" ? measure : `${measure}_${mode}`), rows: monthRows(shown), newestFirst: true,
      columns: [
        MONTH,
        { key: "province", label: "Province", value: () => PROVINCES[ctx.province], csvOnly: true },
        ...series.map(x => ({ key: x.key, label: `${x.label} (${full.unit})${suffix}`, value: ({ i }) => x.values[i], format,
                              digits: mode === "pct" ? 2 : 1 }))
      ],
      actions: ctx.item ? null : (
        <button type="button" style={ui.linkBtn} disabled={ctx.exporting} onClick={ctx.exportAll}>
          <Icon as={FileArchive} />{ctx.exporting ? "Exporting…" : "All monthly columns (zip)"}
        </button>
      )
    }
  };
}

// --- Production by area: the range's production by area, largest first; a pie of the operator's five largest areas
// (over all its months, so each area keeps its colour whatever range is picked) and "Other", beside the bars
const PIE_COLOURS = [BLUE, ORANGE, AQUA, "#c98500", "#d55181"];  // dataviz order, validated on the panel #171f2b
const PIE_OTHER = "#6b7686";  // a neutral grey that still clears 3:1 on the panel
const PIE_SLICES = PIE_COLOURS.length;
export function areaTotals(areas, shown, province, rate) {
  if (!areas || !shown.length) return [];
  const months = new Set(shown.map(r => r.month));
  const latest = shown[shown.length - 1].month;
  const totals = new Map();
  for (const [month, p, a, boe, facilities] of areas.rows) {
    if (!months.has(month) || (province !== "All" && p !== province)) continue;
    const key = `${a}|${p}`;
    const t = totals.get(key) || { name: areas.areas[a], province: p, boe: 0, facilities: 0 };
    t.boe += boe;
    if (month === latest) t.facilities = facilities;
    totals.set(key, t);
  }
  const days = shown.reduce((sum, r) => sum + r.days, 0);
  const scale = total => (rate === "day" ? total / days : total / shown.length);
  const sum = [...totals.values()].reduce((t, a) => t + Math.max(0, a.boe), 0);
  return [...totals.values()].filter(t => t.boe > 0).sort((a, b) => b.boe - a.boe)
    .map(a => ({ ...a, value: scale(a.boe), share: (a.boe / sum) * 100 }));
}

function areas(ctx) {
  const { rate, areaList: all, areaRank = [] } = ctx;
  const unit = unitFor("boe", rate);
  const both = new Set(all.map(a => a.province)).size > 1;
  const top3 = all.slice(0, 3).reduce((t, a) => t + a.share, 0);
  const facilities = all.reduce((t, a) => t + (a.facilities || 0), 0);
  const label = a => (both ? `${a.name} (${a.province})` : a.name);
  const latest = lastMonth(ctx);
  return {
    key: "areas", label: "Production by area", has: ctx.areasLoading || areaRank.length > 0,
    rail: all.length ? { value: all[0].name, sub: `${all[0].share.toFixed(0)}% of production` }
      : { value: ctx.areasLoading ? "Loading…" : null, sub: "largest area" },
    kpis: all.length ? [
      { key: "count", label: "Producing areas", value: whole(all.length), sub: rangeText(ctx) },
      { key: "top", label: "Largest area", value: label(all[0]), sub: `${all[0].share.toFixed(1)}% · ${whole(all[0].value)} ${unit}` },
      { key: "top3", label: "Top 3 areas", value: `${top3.toFixed(0)}%`, sub: "of production in the range" },
      { key: "fac", label: `Reporting facilities · ${latest}`, value: whole(facilities), sub: "in these areas" }
    ] : [],
    empty: all.length ? null : ctx.areasLoading ? "Loading areas…" : "No area data for these months.",
    flow: true,  // on a phone the pie and the bars stack at their own height (the page scrolls)
    render: height => {
      const fit = height ? Math.max(4, Math.floor((height - 8) / 25) - 1) : 10;  // rows of ~25px, one kept for "Other"
      const items = all.slice(0, fit).map((a, k) => ({
        key: `${a.name}|${a.province}`, label: label(a), value: a.value, share: a.share / 100,
        detail: [`${PROVINCES[a.province] || a.province} · number ${k + 1} of ${whole(all.length)} areas in ${rangeText(ctx)}`,
                 a.facilities ? `${whole(a.facilities)} reporting facilities in ${latest}` : `No facilities reporting in ${latest}`],
        onClick: ctx.showArea ? () => ctx.showArea(a) : null
      }));
      const rest = all.slice(fit);
      if (rest.length) {
        const boe = rest.reduce((t, a) => t + a.value, 0), share = rest.reduce((t, a) => t + a.share, 0);
        items.push({ key: "other", label: `Other (${rest.length} areas)`, value: boe, share: share / 100, muted: true,
                     detail: [`Every other area together: ${whole(rest.length)} areas`,
                              `${whole(rest.reduce((t, a) => t + (a.facilities || 0), 0))} reporting facilities in ${latest}`] });
      }
      const bars = <BarList items={items} color={BLUE} formatValue={whole} unit={unit} />;
      // the pie: the five largest areas of all the operator's months in their fixed colours, then everything else
      const keyOf = a => `${a.name}|${a.province}`;
      const coloured = new Map(areaRank.slice(0, PIE_SLICES).map((a, k) => [keyOf(a), PIE_COLOURS[k]]));
      const own = all.filter(a => coloured.has(keyOf(a)))
        .sort((a, b) => PIE_COLOURS.indexOf(coloured.get(keyOf(a))) - PIE_COLOURS.indexOf(coloured.get(keyOf(b))));
      const others = all.filter(a => !coloured.has(keyOf(a)));
      const slices = [
        ...own.map(a => ({ key: keyOf(a), label: label(a), value: a.value, share: a.share, color: coloured.get(keyOf(a)),
                           onClick: ctx.showArea ? () => ctx.showArea(a) : null })),
        ...(others.length ? [{ key: "other", label: `Other (${others.length} areas)`, muted: true, color: PIE_OTHER,
          value: others.reduce((t, a) => t + a.value, 0), share: others.reduce((t, a) => t + a.share, 0) }] : [])
      ];
      // the pie as large as the space leaves beside its legend (rows of ~25 px, the readout line and gaps)
      const size = height ? Math.max(120, Math.min(260, height - 26 * slices.length - 56)) : 220;
      return (
        <div style={s.areas}>
          <div style={s.pie}><PieChart slices={slices} format={whole} unit={unit} size={size} /></div>
          <div style={s.bars}>{bars}</div>
        </div>
      );
    },
    table: {
      file: ctx.fileFor("production_by_area"), rows: all,
      columns: [
        { key: "area", label: "Area", value: a => a.name },
        { key: "province", label: "Province", value: a => PROVINCES[a.province] || a.province },
        { key: "value", label: `Production over the range (${unit})`, value: a => a.value, format: whole },
        { key: "share", label: "Share of production", value: a => a.share, format: v => `${v.toFixed(1)}%`, digits: 2 },
        { key: "facilities", label: `Reporting facilities (${latest})`, value: a => a.facilities, format: whole, digits: 0 }
      ]
    }
  };
}

// --- Water: produced, injected and source water; water per boe; the steam-oil ratio for thermal operators
function water(ctx) {
  const { rows, shown, startAt, end, rate, opts } = ctx;
  const months = shown.map(r => r.month);
  const has = key => anyIn(rows, key);  // every month: lines and chips don't come and go with the range
  const unit = unitFor("m³", rate);
  const lines = [
    { key: "water_produced_m3", label: "Water produced", color: BLUE },
    { key: "water_injected_m3", label: "Water injected", color: ORANGE },
    { key: "source_water_m3", label: "Source water (fresh + brackish)", color: AQUA }
  ].filter(l => has(l.key)).map(l => ({ ...l, values: shown.map(r => perRate(r[l.key] || 0, r.days, rate)) }));
  const perBoe = r => { const b = boeOf(r); return b > 0 ? (r.water_produced_m3 * BBL_PER_M3) / b : null; };
  const sorOf = r => (r.oil_m3 > 0 && r.steam_injected_m3 > 0 ? r.steam_injected_m3 / r.oil_m3 : null);
  const steam = has("steam_injected_m3");
  const endRow = rows[end];
  const cut = waterCutOf(endRow), perBoeNow = perBoe(endRow);
  const latestOf = key => perRate(endRow[key] || 0, endRow.days, rate);
  const produced = has("water_produced_m3");
  const options = [["volumes", "Volumes"], ...(produced ? [["perboe", "Water per boe"]] : []),
                   ...(steam ? [["sor", "Steam-oil ratio"]] : [])];
  const show = options.some(([key]) => key === opts.water) ? opts.water : "volumes";
  const ratioLine = (key, label, of) => [{ key, label, color: BLUE, values: shown.map(of) }];
  const chartSeries = show === "perboe" ? ratioLine("perboe", "Water per boe (bbl/boe)", perBoe)
    : show === "sor" ? ratioLine("sor", "Steam-oil ratio", sorOf) : lines;
  return {
    key: "water", label: "Water", has: lines.length > 0,
    rail: { value: cut == null ? null : `${cut.toFixed(0)}%`, sub: `water cut · ${lastMonth(ctx)}`,
            trend: rows.slice(startAt, end + 1).map(waterCutOf) },
    kpis: [
      { key: "produced", label: `Water produced · ${lastMonth(ctx)}`, value: whole(latestOf("water_produced_m3")), unit },
      { key: "cut", label: "Water cut", value: cut == null ? null : `${cut.toFixed(1)}%`, sub: "of liquids produced" },
      { key: "perboe", label: "Water per boe", value: perBoeNow == null ? null : ratio(perBoeNow), sub: "bbl of water per boe" },
      steam ? { key: "sor", label: "Steam-oil ratio", value: sorOf(endRow) == null ? null : ratio(sorOf(endRow)), sub: "steam ÷ oil" }
        : { key: "injected", label: "Water injected", value: whole(latestOf("water_injected_m3")), unit }
    ],
    controls: options.length > 1 ? [{ key: "water", label: "Show", options, value: show }] : [],
    legend: show === "volumes" && lines.length > 1 ? lines : null,
    empty: lines.length ? null : "No water reported in these months.",
    render: height => (
      <TimeSeriesChart months={months} series={chartSeries} height={height}
        unit={show === "volumes" ? (lines.length === 1 ? unit : "") : ""}
        formatValue={show === "volumes" ? whole : ratio} formatEnd={show === "volumes" ? compact : ratio}
        tickFormat={show === "volumes" ? undefined : (v, step) => v.toFixed(step < 0.1 ? 2 : step < 1 ? 1 : 0)} />
    ),
    table: {
      file: ctx.fileFor("water"), rows: monthRows(shown), newestFirst: true,
      columns: [
        MONTH,
        ...lines.map(l => ({ key: l.key, label: `${l.label} (${unit})`, value: ({ i }) => l.values[i], format: whole })),
        { key: "perboe", label: "Water per boe produced (bbl/boe)", value: ({ r }) => perBoe(r), format: ratio, digits: 3 },
        ...(steam ? [{ key: "sor", label: "Steam-oil ratio", value: ({ r }) => sorOf(r), format: ratio, digits: 3 }] : [])
      ]
    }
  };
}

// --- Flaring and venting: flared, vented and fuel gas, and flared + vented as a share of the gas produced
function flaring(ctx) {
  const { rows, shown, startAt, end, rate, opts } = ctx;
  const months = shown.map(r => r.month);
  const unit = unitFor("10³m³", rate);
  const lines = [
    { key: "flared_e3m3", label: "Flared", color: BLUE },
    { key: "vented_e3m3", label: "Vented", color: ORANGE },
    { key: "fuel_e3m3", label: "Used as fuel", color: AQUA }
  ].filter(l => anyIn(rows, l.key)).map(l => ({ ...l, values: shown.map(r => perRate(r[l.key] || 0, r.days, rate)) }));
  const gas = anyIn(rows, "gas_e3m3");
  const shareOf = r => (r.gas_e3m3 > 0 ? ((r.flared_e3m3 + r.vented_e3m3) / r.gas_e3m3) * 100 : null);
  const endRow = rows[end];
  const latestOf = key => whole(perRate(endRow[key] || 0, endRow.days, rate));
  const share = shareOf(endRow), shareYear = rows[end - 12] ? shareOf(rows[end - 12]) : null;
  const any = shown.some(r => r.flared_e3m3 || r.vented_e3m3 || r.fuel_e3m3);
  const show = gas ? opts.flaring : "volumes";
  return {
    key: "flaring", label: "Flaring and venting", has: lines.length > 0,
    rail: { value: share == null ? null : pct2(share), sub: "of gas flared or vented", trend: rows.slice(startAt, end + 1).map(shareOf) },
    kpis: [
      { key: "flared", label: `Flared · ${lastMonth(ctx)}`, value: latestOf("flared_e3m3"), unit },
      { key: "vented", label: "Vented", value: latestOf("vented_e3m3"), unit },
      { key: "fuel", label: "Used as fuel", value: latestOf("fuel_e3m3"), unit },
      { key: "share", label: "Flared + vented", value: share == null ? null : pct2(share),
        sub: shareYear == null ? "of gas produced" : `of gas produced · ${pct2(shareYear)} a year earlier` }
    ],
    controls: gas ? [{ key: "flaring", label: "Show", options: [["volumes", "Volumes"], ["share", "Share of gas"]], value: show }] : [],
    legend: show === "volumes" && lines.length > 1 ? lines : null,
    empty: any ? null : "No flared, vented or fuel gas reported in these months.",
    render: height => show === "share" ? (
      <TimeSeriesChart months={months} height={height} unit="" formatValue={pct2} formatEnd={pct2}
        tickFormat={(v, step) => `${v.toFixed(step < 1 ? 1 : 0)}%`}
        series={[{ key: "share", label: "Flared + vented, % of gas produced", color: BLUE, values: shown.map(shareOf) }]} />
    ) : (
      <TimeSeriesChart months={months} series={lines} unit="" formatValue={whole} formatEnd={compact} height={height} />
    ),
    table: {
      file: ctx.fileFor("flaring_venting_fuel"), rows: monthRows(shown), newestFirst: true,
      columns: [
        MONTH,
        ...lines.map(l => ({ key: l.key, label: `${l.label} (${unit})`, value: ({ i }) => l.values[i], format: whole })),
        { key: "share", label: "Flared + vented (% of gas produced)", value: ({ r }) => shareOf(r), format: pct2, digits: 3 }
      ]
    }
  };
}

// --- Activity: wellbores spudded, facilities bought and sold, AER releases (Alberta only), per month
function activity(ctx) {
  const { rows, shown, province, opts } = ctx;
  const months = shown.map(r => r.month);
  const total = key => shown.reduce((t, r) => t + (r[key] || 0), 0);
  const series = key => shown.map(r => r[key] || 0);
  const releases = province !== "SK" && province !== "BC" && anyIn(rows, "releases");
  const options = [...(anyIn(rows, "wells_spudded") ? [["drilling", "Wellbores spudded"]] : []),
    ...(anyIn(rows, "facilities_acquired", "facilities_divested") ? [["deals", "Facilities bought and sold"]] : []),
    ...(releases ? [["releases", "AER releases"]] : [])];
  const show = options.some(([key]) => key === opts.activity) ? opts.activity : options[0]?.[0] || "drilling";
  const dealLegend = show === "deals" && dealMarks(ctx.deals || [], months).length ? [DEAL_KEY] : [];
  const perMonth = key => `${(total(key) / Math.max(1, shown.length)).toFixed(1)} a month`;
  const count = (key, label) => ({ key, label, value: ({ r }) => r[key] || 0, format: whole, digits: 0 });
  const chart = {
    drilling: [{ key: "spud", label: "Wellbores spudded", color: BLUE, values: series("wells_spudded") }],
    deals: [{ key: "bought", label: "Facilities bought", color: BLUE, values: series("facilities_acquired") },
            { key: "sold", label: "Facilities sold", color: ORANGE, values: series("facilities_divested"), down: true }],
    releases: [{ key: "rel", label: "AER releases", color: BLUE, values: series("releases") }]
  }[show];
  return {
    key: "activity", label: "Activity", has: options.length > 0,
    rail: { value: whole(total("wells_spudded")), sub: "wellbores spudded", trend: series("wells_spudded") },
    kpis: [
      { key: "spud", label: "Wellbores spudded", value: whole(total("wells_spudded")), sub: perMonth("wells_spudded") },
      { key: "bought", label: "Facilities bought", value: whole(total("facilities_acquired")), sub: rangeText(ctx) },
      { key: "sold", label: "Facilities sold", value: whole(total("facilities_divested")), sub: rangeText(ctx) },
      ...(releases ? [{ key: "rel", label: "AER releases", value: whole(total("releases")), sub: perMonth("releases") }] : [])
    ],
    controls: options.length > 1 ? [{ key: "activity", label: "Show", value: show, options }] : [],
    legend: show === "deals" ? [{ label: "Bought (above the line)", color: BLUE }, { label: "Sold (below)", color: ORANGE },
      ...dealLegend] : null,
    render: height => <ColumnChart months={months} height={height} series={chart}
      marks={show === "deals" ? dealMarks(ctx.deals, months) : []} />,
    table: {
      file: ctx.fileFor("activity", false), rows: monthRows(shown), newestFirst: true,
      columns: [MONTH, count("wells_spudded", "Wellbores spudded"), count("facilities_acquired", "Facilities bought"),
        count("facilities_divested", "Facilities sold"), ...(releases ? [count("releases", "AER releases")] : [])]
    }
  };
}

export const VIEWS = [summary, production, areas, water, flaring, activity];
// one well or facility: no areas or activity (an operator's), and flaring only where a facility reports it
export const ITEM_VIEWS = [summary, production, water, flaring];

const s = {
  summary: { color: C.textSoft },
  areas: { display: "flex", flexWrap: "wrap", gap: 28, alignItems: "flex-start", minWidth: 0 },  // narrow: the bars go under
  pie: { flex: "0 0 280px", maxWidth: "100%", minWidth: 0 },
  bars: { flex: "1 1 320px", minWidth: 0, overflow: "hidden" }  // a block: the key figures keep their height and the summary scrolls as one
};
