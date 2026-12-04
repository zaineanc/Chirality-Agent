import React, { useCallback, useRef, useState } from "react";
import TimeSeriesChart, { monthLabel, tickLabel } from "./TimeSeriesChart";
import ColumnChart from "./ColumnChart";
import { KpiCards, MixBars } from "./KeyFigures";
import StatTiles from "./StatTiles";
import { dealMarks } from "../../utils/deals";
import { C, R, ui } from "../../styles/theme";
import { BBL_PER_M3, MCF_PER_E3M3, BOE_PER_E3M3, BLUE, AQUA, ORANGE, TOTAL, whole, signed, signedPct, compact, pctChange,
         boeOf, perRate, rangeRate, unitFor } from "./units";
import { FileArchive } from "lucide-react";
import Icon from "../common/Icon";
import InfoTip from "../common/InfoTip";
import { fracs } from "./fracView";
import AreasBoard, { areaStats } from "./AreasBoard";
import { outlook, quarters } from "./outlookView";
import SummaryBoard from "./SummaryBoard";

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
const MEASURES = [["production", "Total"], ["oil", "Oil"], ["gas", "Gas"], ["water", "Water"]];
// The column that tells whether the operator has each measure (total production is always offered)
const MEASURE_COLUMN = { oil: "oil_m3", gas: "gas_e3m3", water: "water_produced_m3" };
const COMPARE = [["value", "Value"], ["change", "MoM"], ["pct", "MoM %"]];
const DEAL_KEY = { label: "Deal (10+ fac. or merger)", color: C.textSoft, dashed: true };
// series[i], or null outside the series (before its first month or after its last)
const at = (series, i) => {
  if (i >= 0 && i < series.length) return series[i];
  return null;
};
// format(v), or null when there is no value (the tile or rail then shows its blank)
const formatOrNull = (v, format) => {
  if (v == null) return null;
  return format(v);
};
// "+" before a positive number (a negative one carries its own "-")
const plus = v => {
  if (v > 0) return "+";
  return "";
};
// The decimals a tick label needs at this step between ticks: one below 1, none above
const tickDigits = step => {
  if (step < 1) return 1;
  return 0;
};
// The same for a ratio's ticks, which can be finer still
const ratioDigits = step => {
  if (step < 0.1) return 2;
  return tickDigits(step);
};
// The rate's short unit: "d" per day, "mo" per month
const rateSuffix = rate => {
  if (rate === "day") return "d";
  return "mo";
};
// The chart kinds a view can offer (the chart panel's icons, DataPage): lines, lines over a soft fill, stacked areas
export const KIND_LABELS = { line: "Line", area: "Area", stack: "Stack" };
const LINE_KINDS = ["line", "area"];
const STACK_KINDS = ["line", "area", "stack"];
// The kind picked (opts.chart) when this view offers it, else a line
function kindOf(opts, kinds) {
  if (kinds.includes(opts.chart)) return opts.chart;
  return "line";
}
const ratio = v => v.toFixed(2);
const pct2 = v => `${v.toFixed(2)}%`;
const MONTH = { key: "month", label: "Month", value: ({ r }) => r.month, format: monthLabel };
const monthRows = shown => shown.map((r, i) => ({ r, i }));
const lastMonth = ctx => monthLabel(ctx.rows[ctx.end].month);
const anyIn = (rows, ...keys) => rows.some(r => keys.some(k => r[k] > 0));  // any month (of all) with one of these
// the measures the operator has (total production always)
const measuresOf = rows => MEASURES.filter(([key]) => key === "production" || anyIn(rows, MEASURE_COLUMN[key]));
const hasDeals = ctx => !ctx.item && dealMarks(ctx.deals || [], ctx.rows.map(r => r.month)).length > 0;
const rangeText = ctx => `${monthLabel(ctx.shown[0].month)} – ${monthLabel(ctx.shown[ctx.shown.length - 1].month)}`;
const waterCutOf = r => {  // water ÷ (water + oil + condensate), by volume
  const w = r.water_produced_m3, l = r.oil_m3 + r.condensate_m3;
  if (w + l > 0) return (w / (w + l)) * 100;
  return null;
};

// The four tiles of a monthly quantity: the last month shown, its change vs the month before and vs the same month a
// year earlier (looked up in every month, so they work at the start of a range), and the range's average
function quantityTiles(ctx, { label, total, unit, upIsGood = true }) {
  const { rows, shown, end, rate } = ctx;
  const series = rows.map(r => perRate(total(r), r.days, rate));
  const latest = at(series, end), prev = at(series, end - 1), year = at(series, end - 12);
  const u = unitFor(unit, rate), short = u.replace("average ", "");
  const changeTile = (key, against, row) => {
    let tileLabel = "YoY";
    if (key === "month") tileLabel = "MoM";
    // no % change from a zero month; the difference still shows
    let pct = null;
    if (latest != null && against) pct = pctChange(latest, against);
    let sub = "n/a";
    if (latest != null && against != null) sub = `${signed(latest - against)} ${short}`;
    return { key, label: tileLabel, change: { pct, upIsGood }, sub };
  };
  return [
    { key: "latest", label: `${label} · ${lastMonth(ctx)}`, value: formatOrNull(latest, whole), unit: u,
      trend: series.slice(ctx.startAt, end + 1) },
    changeTile("month", prev, rows[end - 1]),
    changeTile("year", year, rows[end - 12]),
    { key: "avg", label: "Avg", value: whole(rangeRate(shown.reduce((t, r) => t + total(r), 0), shown, rate)),
      sub: `${u} · ${shown.length} mo` }
  ];
}

// --- Summary: every product's key figures and the production mix
const PRODUCTS = [
  { key: "total", label: "Total", unit: "boe", of: boeOf },
  { key: "oil", label: "Oil", unit: "bbl", of: r => r.oil_m3 * BBL_PER_M3 },
  { key: "cond", label: "Condensate", unit: "bbl", of: r => r.condensate_m3 * BBL_PER_M3, cond: true },
  { key: "gas", label: "Gas", unit: "10³m³", of: r => r.gas_e3m3,
    sub: (v, rate) => `≈ ${whole(v * MCF_PER_E3M3 / 1000)} MMcf/${rateSuffix(rate)}` },
  { key: "water", label: "Water", unit: "bbl", of: r => r.water_produced_m3 * BBL_PER_M3, upIsGood: false,
    sub: (v, rate, row) => formatOrNull(waterCutOf(row), cut => `WC ${cut.toFixed(0)}%`) }
];

// Each product's row in a figures panel (the Production view, beside its chart): its latest month, a sparkline over the
// range shown, and its change vs the month before and the same month a year earlier
function productFigures(ctx) {
  const { rows, end, rate, startAt } = ctx;
  const change = (a, b) => {
    if (a == null || !b) return null;
    return pctChange(a, b);
  };
  return PRODUCTS.filter(p => p.key === "total" || rows.some(r => p.of(r) > 0)).map(p => {
    const series = rows.map(r => perRate(p.of(r), r.days, rate));
    const latest = at(series, end);
    return {
      key: p.key, label: p.label, unit: unitFor(p.unit, rate), value: formatOrNull(latest, whole),
      trend: series.slice(startAt, end + 1), upIsGood: p.upIsGood !== false,
      mom: change(latest, at(series, end - 1)), yoy: change(latest, at(series, end - 12))
    };
  });
}

// "This month" per-well figures (as BarrelTrace's company page): the wells producing in the latest month, avg boe/d per
// well, the share of that month's production from wells in their first 12 months (the outlook's wells: those the group
// holds today, /data/outlook), and the condensate yield. Each only when it has data; none for one well or facility.
function wellFigures(ctx) {
  const tiles = [];
  if (ctx.item) return tiles;
  const scope = ctx.outlook?.scopes?.[ctx.province];
  const n = scope?.new;
  if (n && n.producing > 0) {
    const month = monthLabel(scope.last);
    const total = n.new_rate + n.base_rate;
    tiles.push({ key: "producing", label: `Prod. wells · ${month}`, value: whole(n.producing),
                 sub: `${whole(total / n.producing)} avg boe/d per well` });
    if (total > 0) {
      tiles.push({ key: "newshare", label: "From new wells", value: `${((n.new_rate / total) * 100).toFixed(0)}%`,
                   sub: `${whole(n.wells_12)} wells in first 12 mo` });
    }
  }
  const endRow = ctx.rows[ctx.end];
  const mmcf = endRow.gas_e3m3 * MCF_PER_E3M3 / 1000;
  if (endRow.condensate_m3 > 0 && mmcf > 0) {
    tiles.push({ key: "yield", label: "Cond. yield", value: ((endRow.condensate_m3 * BBL_PER_M3) / mmcf).toFixed(1),
                 sub: `bbl/MMcf · ${lastMonth(ctx)}` });
  }
  return tiles;
}

function summary(ctx) {
  const { rows, shown, end, rate, startAt } = ctx;
  const endRow = rows[end];
  const months = shown.map(r => r.month);
  const figures = PRODUCTS.filter(p => p.key === "total" || rows.some(r => p.of(r) > 0)).map(p => {
    const series = rows.map(r => perRate(p.of(r), r.days, rate));
    const change = (a, b) => {
      if (a == null || b == null) return null;
      return { pct: pctChange(a, b), abs: a - b };
    };
    let latestSub = null;
    if (p.sub) latestSub = p.sub(at(series, end), rate, endRow);
    return {
      key: p.key, label: p.label, unit: unitFor(p.unit, rate),
      latest: at(series, end), latestSub,
      vsMonth: change(at(series, end), at(series, end - 1)), vsYear: change(at(series, end), at(series, end - 12)),
      range: rangeRate(shown.reduce((t, r) => t + p.of(r), 0), shown, rate),
      trend: series.slice(startAt, end + 1), trendMonths: months, upIsGood: p.upIsGood !== false
    };
  });
  const mixOf = (label, oil, cond, gas) => ({ label, parts: [
    { key: "oil", label: "Oil", value: oil, color: BLUE }, { key: "cond", label: "Condensate", value: cond, color: AQUA },
    { key: "gas", label: "Gas (boe)", value: gas, color: ORANGE }] });
  const sumOf = f => shown.reduce((t, r) => t + f(r), 0);
  const mix = [
    mixOf(monthLabel(endRow.month), endRow.oil_m3 * BBL_PER_M3, endRow.condensate_m3 * BBL_PER_M3, endRow.gas_e3m3 * BOE_PER_E3M3),
    mixOf("Range", sumOf(r => r.oil_m3) * BBL_PER_M3, sumOf(r => r.condensate_m3) * BBL_PER_M3, sumOf(r => r.gas_e3m3) * BOE_PER_E3M3)
  ];
  // The mix as numbers: each product's boe in the last month shown and over the range, and its share (of the Total
  // row, the last one; no share when that total is zero)
  const mixRows = [
    ...mix[0].parts.map((part, k) => ({ label: part.label, values: mix.map(bar => bar.parts[k].value) })),
    { label: "Total", values: mix.map(bar => bar.parts.reduce((t, p) => t + p.value, 0)) }
  ].filter(row => row.values.some(v => v > 0)).map((row, _, all) => ({
    ...row, shares: row.values.map((v, b) => {
      const sum = all[all.length - 1].values[b];
      if (sum > 0) return (v / sum) * 100;
      return null;
    })
  }));
  const total = figures[0];
  // Active wells = producing + injection / disposal, by current status (one per licence, as on the map): "…" while they
  // load, nothing when they couldn't be loaded (an empty object)
  const w = ctx.wells, n = k => (w && w[k]) || 0;
  let wellsValue = null, wellsSub = null;
  if (w == null) {
    wellsValue = "…";
  } else if (Object.keys(w).length) {
    wellsValue = whole(n("producing") + n("injection"));
    wellsSub = `${whole(n("producing"))} prod. · ${whole(n("injection"))} inj./disp.`;
  }
  const wellTiles = [{
    key: "wells", label: <>Active wells<InfoTip label="About active wells">Producing + injection/disposal, by current status; one per licence, as on the map.</InfoTip></>,
    value: wellsValue,
    sub: wellsSub
  }, ...wellFigures(ctx)];
  // one well or facility: its own tiles over the cards; the operator's active wells are a segment under them
  let kpis = [];
  if (ctx.item) kpis = itemTiles(ctx.item);
  // the production lines over the range shown, under the cards
  const lines = productionLines("production", rows, rate);
  const trendSeries = lines.series.map(x => ({ ...x, values: x.values.slice(startAt, end + 1) }));
  const trend = boxHeight => (
    <TimeSeriesChart months={months} series={trendSeries} unit={lines.unit} formatValue={whole} formatEnd={compact}
      yTitle={`Prod. (${lines.unit})`} height={boxHeight} />
  );
  const liquids = mix[0].parts.slice(0, 2).reduce((t, p) => t + p.value, 0) / (mix[0].parts.reduce((t, p) => t + p.value, 0) || 1);
  return {
    key: "summary", label: "Summary",
    rail: { value: formatOrNull(total.latest, whole), sub: `${total.unit} · ${lastMonth(ctx)}` },
    kpis, flow: true,
    render: height => {
      // an operator: the overview board (SummaryBoard.js); one well or facility keeps its cards, mix and trend
      if (!ctx.item) {
        return <SummaryBoard ctx={{ ...ctx, marks: summaryMarks(ctx, months) }} height={height}
          products={productSeries(ctx)} wellRows={summaryMonth(ctx)} unit={unitFor("boe", rate)} />;
      }
      // the product cards fill the height given, the active wells and the mix in their own segments under them; on a
      // phone (no height) it takes its own
      let style = s.summary;
      if (height) style = { ...s.summary, height };
      return (
        <div style={style}>
          <KpiCards rows={figures} month={lastMonth(ctx)} phone={!height} />
          <div style={s.summaryFoot}>
            {!ctx.item && <section style={s.wellsSegment} aria-label="Active wells"><StatTiles segmented tiles={wellTiles} /></section>}
            <section style={{ ...s.segment, ...s.segmentWide }} aria-label="Mix">
              <MixBars plain title={`Mix (boe) · liquids ${(liquids * 100).toFixed(0)}% · ${lastMonth(ctx)}`} bars={mix} />
            </section>
          </div>
          <section style={{ ...s.segment, ...s.trendSegment }} aria-label="Production">
            <div style={s.trendHead}>
              <span style={ui.label}>Production</span>
              <span style={s.trendLegend}>
                {trendSeries.map(x => (
                  <span key={x.key} style={s.trendKey}><span style={{ ...s.trendSwatch, background: x.color }} />{x.label}</span>
                ))}
              </span>
            </div>
            <FillHeight fixed={!height} draw={trend} />
          </section>
        </div>
      );
    },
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

// The Summary board's History by product: oil, condensate and gas (as boe) over the months shown, at the page's rate
function productSeries(ctx) {
  const { shown, rate } = ctx;
  return [
    { key: "oil", label: "Oil", color: BLUE, of: r => r.oil_m3 * BBL_PER_M3 },
    { key: "cond", label: "Condensate", color: AQUA, of: r => r.condensate_m3 * BBL_PER_M3 },
    { key: "gas", label: "Gas", color: ORANGE, of: r => r.gas_e3m3 * BOE_PER_E3M3 }
  ].filter(p => ctx.rows.some(r => p.of(r) > 0))
    .map(p => ({ key: p.key, label: p.label, color: p.color, values: shown.map(r => perRate(p.of(r), r.days, rate)) }));
}

// the deal flags on the Summary's History (when Deals is on): only the months with the most facilities moved, so the
// overview chart stays readable (Production shows every one)
const SUMMARY_MARKS = 6;
function summaryMarks(ctx, months) {
  if (ctx.opts.deals !== "on" || !ctx.deals) return [];
  const largest = dealMarks(ctx.deals, months).sort((a, b) => b.size - a.size).slice(0, SUMMARY_MARKS);
  return largest.sort((a, b) => a.i - b.i);
}

// The Summary board's This month: each product (productFigures), then the condensate yield (with its own trend), the
// producing wells and avg boe/d per well and the share from new wells (the outlook's latest month), then the latest
// month with transfers (up to the last month shown)
function summaryMonth(ctx) {
  const { rows, end, startAt } = ctx;
  const extra = [];
  const yieldOf = r => {
    const mmcf = r.gas_e3m3 * MCF_PER_E3M3 / 1000;
    if (r.condensate_m3 > 0 && mmcf > 0) return (r.condensate_m3 * BBL_PER_M3) / mmcf;
    return null;
  };
  const yields = rows.map(yieldOf);
  const latestYield = at(yields, end);
  if (latestYield != null) {
    const change = b => {
      if (b == null || !b) return null;
      return pctChange(latestYield, b);
    };
    extra.push({ key: "yield", label: "Cond. yield", unit: "bbl/MMcf", value: latestYield.toFixed(1),
                 trend: yields.slice(startAt, end + 1).map(v => v || 0), mom: change(at(yields, end - 1)),
                 yoy: change(at(yields, end - 12)) });
  }
  const scope = ctx.outlook?.scopes?.[ctx.province];
  const n = scope?.new;
  if (n && n.producing > 0) {
    const total = n.new_rate + n.base_rate;
    extra.push({ key: "producing", label: "Prod. wells", unit: monthLabel(scope.last), value: whole(n.producing) });
    extra.push({ key: "perwell", label: "Per well", unit: "avg boe/d", value: whole(total / n.producing) });
    if (total > 0) {
      extra.push({ key: "newshare", label: "New wells", unit: "first 12 mo", value: `${((n.new_rate / total) * 100).toFixed(0)}%` });
    }
  }
  return { products: productFigures(ctx), extra, transfers: lastTransfers(ctx.deals || [], rows[end].month) };
}

const TRANSFERS_SHOWN = 4;
// The latest month (up to `last`) in which the operator's facilities changed hands: each move as "From seller" (bought)
// or "To buyer" (sold), largest first; internal moves and moves within the group left out
function lastTransfers(moves, last) {
  const real = moves.filter(r => r.get("kind") !== "internal" && r.get("side") !== "Within the group"
    && r.get("month") <= last);
  if (!real.length) return { month: null, rows: [] };
  const month = real.reduce((m, r) => {
    if (r.get("month") > m) return r.get("month");
    return m;
  }, real[0].get("month"));
  const rows = real.filter(r => r.get("month") === month).map((r, k) => {
    const seller = r.get("from_name") || r.get("from_ba"), buyer = r.get("to_name") || r.get("to_ba");
    let label = `${seller} → ${buyer}`;
    if (r.get("side") === "Sold") label = `To ${buyer}`;
    else if (r.get("side")) label = `From ${seller}`;
    return { key: k, label, text: `${seller} → ${buyer}`, facilities: r.get("facilities") || 0 };
  }).sort((a, b) => b.facilities - a.facilities).slice(0, TRANSFERS_SHOWN);
  return { month: monthLabel(month), rows };
}

// A chart as tall as the room its box leaves (`draw(height)`); a fixed 260 px when the page takes its own height (phone)
function FillHeight({ fixed, draw }) {
  const [boxHeight, setBoxHeight] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBoxHeight(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  if (fixed) return draw(260);
  return (
    <div ref={ref} style={s.fill}>
      {boxHeight > 120 && draw(boxHeight)}
    </div>
  );
}

// A well's or facility's own tiles on the Summary: its status, its operator, and where it produces from (a well) or what
// it is (a facility)
export function itemTiles(d) {
  const tile = (key, label, value, sub) => ({ key, label, value: value || "—", sub, text: true });
  let provinceName = null;
  if (d.province) provinceName = PROVINCES[d.province];
  const status = tile("status", "Status", d.status && d.status[0].toUpperCase() + d.status.slice(1), provinceName);
  // the operator's name over its code; the code alone when there is no name
  let operatorCode = null;
  if (d.operator_name) operatorCode = d.operator;
  const operator = tile("operator", "Operator", d.operator_name || d.operator, operatorCode);
  if (d.kind === "facility") {
    let wellCount = null;
    if (d.wells?.length) wellCount = whole(d.wells.length);
    return [status, operator, tile("type", "Type", d.type, d.id),
            { ...tile("wells", "Wells", wellCount, d.location), text: false }];
  }
  const spud = d.spud_dates?.[0];
  let formations = null;
  if (d.formations?.length) formations = d.formations.join(", ");
  return [status, operator, tile("field", "Field", d.field, formations),
          tile("spud", "Spud", spud, d.location)];
}

// --- Production: one measure over time, as values or as the change vs the month before
const vsLastMonth = (values, mode) => values.map((v, i) => {
  if (i === 0 || v == null || values[i - 1] == null) return null;
  if (mode === "change") return v - values[i - 1];
  if (!values[i - 1]) return null;  // no % change from a zero month
  return ((v - values[i - 1]) / values[i - 1]) * 100;
});

function productionLines(measure, rows, rate) {
  const u = unit => unitFor(unit, rate);
  const scale = (v, r) => perRate(v, r.days, rate);
  const one = (label, unit, value) => ({ unit: u(unit), series: [{ key: measure, label, color: BLUE, values: rows.map(r => scale(value(r), r)) }] });
  if (measure === "oil") return one("Oil", "bbl", r => r.oil_m3 * BBL_PER_M3);
  if (measure === "gas") return one("Gas", "10³m³", r => r.gas_e3m3);
  if (measure === "water") return one("Water", "m³", r => r.water_produced_m3);
  const oil = r => r.oil_m3 * BBL_PER_M3, cond = r => r.condensate_m3 * BBL_PER_M3, gas = r => r.gas_e3m3 * BOE_PER_E3M3;
  return { unit: u("boe"), series: [
    { key: "total", label: "Total", color: TOTAL, values: rows.map(r => scale(oil(r) + cond(r) + gas(r), r)) },
    { key: "oil", label: "Oil", color: BLUE, values: rows.map(r => scale(oil(r), r)) },
    { key: "cond", label: "Condensate", color: AQUA, values: rows.map(r => scale(cond(r), r)) },
    { key: "gas", label: "Gas (boe)", color: ORANGE, values: rows.map(r => scale(gas(r), r)) }
  ].filter(x => x.key !== "cond" || x.values.some(v => v > 0)) };
}

const QUANTITY = {
  production: { label: "Prod.", unit: "boe", total: boeOf },
  oil: { label: "Oil", unit: "bbl", total: r => r.oil_m3 * BBL_PER_M3 },
  gas: { label: "Gas", unit: "10³m³", total: r => r.gas_e3m3 },
  water: { label: "Water", unit: "m³", total: r => r.water_produced_m3, upIsGood: false }
};

// How each Compare mode draws the chart and fills the table: the values themselves, their change vs the month before
// (in the measure's unit) or that change in %. name: the measure's label, unit: its unit
function compareMode(mode, name, unit) {
  if (mode === "value") {
    return { format: whole, formatEnd: compact, tickFormat: undefined, chartUnit: unit, yTitle: `${name} (${unit})`,
             suffix: "", digits: 1 };
  }
  if (mode === "change") {
    return { format: signed, formatEnd: v => `${plus(v)}${compact(v)}`,
             tickFormat: (v, step) => `${plus(v)}${tickLabel(v, step)}`, chartUnit: unit,
             yTitle: `${name} MoM (${unit})`, suffix: " MoM", digits: 1 };
  }
  return { format: signedPct, formatEnd: signedPct,
           tickFormat: (v, step) => `${plus(v)}${v.toFixed(tickDigits(step))}%`, chartUnit: "",
           yTitle: `${name} MoM (%)`, suffix: " MoM %", digits: 2 };
}

function production(ctx) {
  const { rows, shown, startAt, end, rate, opts } = ctx;
  const measures = measuresOf(rows);
  // the measure picked, or total production when this operator (or item) doesn't have it
  let measure = "production";
  if (measures.some(([key]) => key === opts.measure)) measure = opts.measure;
  const mode = opts.compare;
  const deals = hasDeals(ctx);
  const full = productionLines(measure, rows, rate);
  const cut = values => values.slice(startAt, end + 1);
  // Stacking adds the products up, so it is offered for the values of several products only; the stack's top edge is
  // the total, so the Total line is left out of it
  let kinds = LINE_KINDS;
  if (mode === "value" && full.series.length > 1) kinds = STACK_KINDS;
  const kind = kindOf(opts, kinds);
  let lineSet = full.series;
  if (kind === "stack") lineSet = full.series.filter(x => x.key !== "total");
  // the change is taken over every month, so the first month of the range still has one
  const series = lineSet.map(x => {
    let values = x.values;
    if (mode !== "value") values = vsLastMonth(x.values, mode);
    return { ...x, values: cut(values) };
  });
  const pcts = Object.fromEntries(full.series.map(x => [x.key, { values: cut(x.values), pct: cut(vsLastMonth(x.values, "pct")) }]));
  const shownAs = compareMode(mode, QUANTITY[measure].label, full.unit);
  const format = shownAs.format;
  // The hover's second line: beside a value its MoM %; beside a change the value it is a change of
  const detail = (key, i) => {
    const c = pcts[key];
    if (!c) return null;
    if (mode === "value") return formatOrNull(c.pct[i], pct => `${signedPct(pct)} MoM`);
    return formatOrNull(c.values[i], value => `of ${whole(value)}`);
  };
  const totalSeries = rows.map(r => perRate(boeOf(r), r.days, rate));
  const yearChange = pctChange(at(totalSeries, end), at(totalSeries, end - 12));
  const months = shown.map(r => r.month);
  const has = shown.some(r => boeOf(r) || r.water_produced_m3);
  let marks = [];
  if (deals && opts.deals === "on") marks = dealMarks(ctx.deals, months);
  // Show only when there is more than one measure to pick; Deals only when the range has deal marks to show
  const controls = [];
  if (measures.length > 1) controls.push({ key: "measure", label: "Show", options: measures, value: measure });
  controls.push({ key: "compare", label: "Compare", options: COMPARE, value: mode });
  if (deals) {
    controls.push({ key: "deals", label: "Deals", options: [["on", "On"], ["off", "Off"]], value: opts.deals });
  }
  const legend = [];
  if (series.length > 1) legend.push(...series);
  if (marks.length) legend.push(DEAL_KEY);
  let where = "";
  if (ctx.province !== "All") where = ` in ${ctx.province}`;
  let empty = null;
  if (!has) empty = `No prod.${where} in range.`;
  let file = `${measure}_${mode}`;
  if (mode === "value") file = measure;
  let actions = null;
  if (!ctx.item) {  // the full monthly files are the operator's: none for one well or facility
    let exportLabel = "All columns (zip)";
    if (ctx.exporting) exportLabel = "Exporting…";
    actions = (
      <button type="button" style={ui.linkBtn} disabled={ctx.exporting} onClick={ctx.exportAll}>
        <Icon as={FileArchive} />{exportLabel}
      </button>
    );
  }
  return {
    key: "production", label: "Production",
    rail: { value: formatOrNull(yearChange, signedPct), sub: "total YoY",
            trend: cut(totalSeries) },
    has: rows.some(r => boeOf(r) > 0 || r.water_produced_m3 > 0),
    kpis: quantityTiles(ctx, QUANTITY[measure]),
    // the figures panel: every product's row, then the range's average (the latest, MoM and YoY are in the rows)
    figures: productFigures(ctx),
    figureTiles: [...quantityTiles(ctx, QUANTITY[measure]).filter(t => t.key === "avg"), ...wellFigures(ctx)],
    kinds,
    controls,
    legend,
    empty,
    render: height => (
      <TimeSeriesChart months={months} series={series} unit={shownAs.chartUnit} formatValue={format}
        yTitle={shownAs.yTitle} kind={kind}
        includeZero={mode !== "value"} tickFormat={shownAs.tickFormat} detail={detail} height={height} marks={marks}
        formatEnd={shownAs.formatEnd} />
    ),
    table: {
      file: ctx.fileFor(file), rows: monthRows(shown), newestFirst: true,
      columns: [
        MONTH,
        { key: "province", label: "Province", value: () => PROVINCES[ctx.province], csvOnly: true },
        ...series.map(x => ({ key: x.key, label: `${x.label} (${full.unit})${shownAs.suffix}`,
                              value: ({ i }) => x.values[i], format, digits: shownAs.digits,
                              bar: mode === "value", change: mode !== "value" }))
      ],
      actions
    }
  };
}

// --- Production by area: the range's production by area, largest first; a pie of the operator's five largest areas
// (over all its months, so each area keeps its colour whatever range is picked) and "Other", beside the bars
export const PIE_COLOURS = [BLUE, ORANGE, AQUA, "var(--series-4)", "var(--series-5)"];  // the series order (styles/tokens.css), both themes
export const PIE_OTHER = C.peer;  // a neutral grey that still clears 3:1 on the panel
// Areas' layout (px): the figures strip's height over the board
const AREA_FIGURES_H = 104;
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
  // per day: the range's total over its days; per month: over its months
  const scale = total => {
    if (rate === "day") return total / days;
    return total / shown.length;
  };
  const sum = [...totals.values()].reduce((t, a) => t + Math.max(0, a.boe), 0);
  return [...totals.values()].filter(t => t.boe > 0).sort((a, b) => b.boe - a.boe)
    .map(a => ({ ...a, value: scale(a.boe), share: (a.boe / sum) * 100 }));
}

// Each area's production per month over the months shown (avg boe/d: the month's boe over its days; or boe/mo), for the
// areas keyed "<name>|<province>" in `keys`. Returns { key: [value per shown month] }; a month an area didn't report = 0.
export function areaMonthly(areaRows, shown, province, rate, keys) {
  const out = {};
  keys.forEach(k => { out[k] = shown.map(() => 0); });
  if (!areaRows) return out;
  const at = new Map(shown.map((r, i) => [r.month, i]));
  for (const [month, p, a, boe] of areaRows.rows) {
    const i = at.get(month);
    if (i === undefined || (province !== "All" && p !== province)) continue;
    const values = out[`${areaRows.areas[a]}|${p}`];
    if (!values) continue;
    let value = boe;
    if (rate === "day") value = boe / shown[i].days;
    values[i] += value;
  }
  return out;
}

// The Areas view's two ways to split production: by area, or by facility (the operator's largest assets; loaded the
// first time it is picked)
const AREA_BY = [["area", "Areas"], ["facility", "Facilities"]];
const AREA_WORDS = {
  area: { noun: "Area", plural: "Areas", top: "Top area", file: "production_by_area" },
  facility: { noun: "Facility", plural: "Facilities", top: "Top facility", file: "production_by_facility" }
};

function areas(ctx) {
  const { rate, areaRank = [], opts } = ctx;
  const unit = unitFor("boe", rate);
  let by = "area", source = ctx.areaRows, loading = ctx.areasLoading;
  if (opts.areaBy === "facility") {
    by = "facility";
    source = ctx.assetRows;
    loading = ctx.assetsLoading || !ctx.assetRows;
  }
  const words = AREA_WORDS[by];
  // every area (or facility) by its latest month shown (AreasBoard.js): the table, What moved and the top 5 all come
  // from this
  const stats = areaStats(source, ctx.rows, ctx.end, ctx.startAt, ctx.province, rate);
  const all = stats.list;
  const both = new Set(all.map(a => a.province)).size > 1;
  const live = all.filter(a => a.latest > 0);
  const top3 = all.slice(0, 3).reduce((t, a) => t + a.share, 0);
  const facilities = all.reduce((t, a) => t + (a.facilities || 0), 0);
  // an area's name, with its province when the areas span more than one
  const label = a => {
    if (both) return `${a.name} (${a.province})`;
    return a.name;
  };
  const latest = lastMonth(ctx);
  // a click on an area opens it on the map, when the page can
  let onOpen = null;
  if (ctx.showArea && by === "area") onOpen = a => ctx.showArea(a);
  // The top area on the rail and the figures; while the areas load (or when there are none) only the rail's line is left
  let rail = { value: null, sub: "top area" };
  let kpis = [];
  let empty = `No ${words.noun.toLowerCase()} data in range.`;
  if (all.length) {
    rail = { value: all[0].name, sub: `${all[0].share.toFixed(0)}% of prod.` };
    kpis = [
      { key: "count", label: `${words.plural} · ${latest}`, value: whole(live.length), sub: `${whole(all.length)} in 24 mo` },
      { key: "top", label: words.top, value: label(all[0]), sub: `${all[0].share.toFixed(1)}% · ${whole(all[0].latest)} ${unit}` },
      { key: "top3", label: "Top 3", value: `${top3.toFixed(0)}%`, sub: "of prod." }
    ];
    if (by === "area") kpis.push({ key: "fac", label: "Reporting fac.", value: whole(facilities), sub: latest });
    empty = null;
  } else if (loading) {
    rail = { value: "Loading…", sub: "top area" };
    empty = `Loading ${words.plural.toLowerCase()}…`;
  }
  const controls = [{ key: "areaBy", label: "By", options: AREA_BY, value: by }];
  return {
    key: "areas", label: "Areas", has: ctx.areasLoading || areaRank.length > 0,
    rail,
    kpis: [],  // drawn in the view: a strip of figures over the board
    controls,
    empty,
    flow: true,  // on a phone the table and What moved stack at their own height (the page scrolls)
    render: height => {
      let boardHeight;
      if (height) boardHeight = height - AREA_FIGURES_H - 12;
      let areasStyle = s.areasPhone;
      if (height) areasStyle = { ...s.areas, height };
      return (
        <div style={areasStyle}>
          <section style={s.areaFigures} aria-label="Figures"><StatTiles segmented tiles={kpis} /></section>
          <AreasBoard stats={stats} unit={unit} height={boardHeight} both={both} onOpen={onOpen} noun={words.noun} />
        </div>
      );
    },
    table: {
      file: ctx.fileFor(words.file), rows: all,
      columns: [
        { key: "rank", label: "#", value: a => a.rank, digits: 0 },
        { key: "area", label: words.noun, value: a => a.name },
        { key: "province", label: "Province", value: a => PROVINCES[a.province] || a.province },
        { key: "latest", label: `${latest} (${unit})`, value: a => a.latest, format: whole, bar: true },
        { key: "mom", label: "MoM %", value: a => a.mom, format: signedPct, digits: 2, change: true },
        { key: "yoy", label: "YoY %", value: a => a.yoy, format: signedPct, digits: 2, change: true },
        { key: "delta", label: `YoY (${unit})`, value: a => a.delta, format: signed, change: true },
        { key: "share", label: "Share", value: a => a.share, format: v => `${v.toFixed(1)}%`, digits: 2 },
        { key: "facilities", label: `Reporting fac. (${latest})`, value: a => a.facilities, format: whole, digits: 0 }
      ].filter(c => c.key !== "facilities" || by === "area")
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
    { key: "water_produced_m3", label: "Produced", color: BLUE },
    { key: "water_injected_m3", label: "Injected", color: ORANGE },
    { key: "source_water_m3", label: "Source (fresh+brackish)", color: AQUA }
  ].filter(l => has(l.key)).map(l => ({ ...l, values: shown.map(r => perRate(r[l.key] || 0, r.days, rate)) }));
  const perBoe = r => {
    const b = boeOf(r);
    if (b > 0) return (r.water_produced_m3 * BBL_PER_M3) / b;
    return null;
  };
  const sorOf = r => {  // steam injected ÷ oil, in months with both
    if (r.oil_m3 > 0 && r.steam_injected_m3 > 0) return r.steam_injected_m3 / r.oil_m3;
    return null;
  };
  const steam = has("steam_injected_m3");
  const endRow = rows[end];
  const cut = waterCutOf(endRow), perBoeNow = perBoe(endRow);
  const latestOf = key => perRate(endRow[key] || 0, endRow.days, rate);
  const produced = has("water_produced_m3");
  const options = [["volumes", "Volumes"]];
  if (produced) options.push(["perboe", "Water/boe"]);
  if (steam) options.push(["sor", "SOR"]);
  let show = "volumes";
  if (options.some(([key]) => key === opts.water)) show = opts.water;
  const volumes = show === "volumes";
  const ratioLine = (key, label, of) => [{ key, label, color: BLUE, values: shown.map(of) }];
  // The chart: the volumes, or one ratio line (water per boe, or the SOR) with a ratio's decimals
  let chartSeries = lines;
  let yTitle = `Water (${unit})`;
  if (show === "perboe") {
    chartSeries = ratioLine("perboe", "Water/boe (bbl/boe)", perBoe);
    yTitle = "Water/boe (bbl/boe)";
  } else if (show === "sor") {
    chartSeries = ratioLine("sor", "SOR", sorOf);
    yTitle = "SOR";
  }
  let chartUnit = "";
  if (volumes && lines.length === 1) chartUnit = unit;  // one volume line: its unit on the chart
  let formatValue = ratio, formatEnd = ratio, tickFormat = (v, step) => v.toFixed(ratioDigits(step));
  if (volumes) {
    formatValue = whole;
    formatEnd = compact;
    tickFormat = undefined;
  }
  // the last tile: the steam-oil ratio for a thermal operator, else the water injected
  let lastTile;
  if (steam) {
    lastTile = { key: "sor", label: "SOR", value: formatOrNull(sorOf(endRow), ratio) };
  } else {
    lastTile = { key: "injected", label: "Inj. water", value: whole(latestOf("water_injected_m3")), unit };
  }
  let controls = [];
  if (options.length > 1) controls = [{ key: "water", label: "Show", options, value: show }];
  // the volumes as lines or areas (ratios are lines only)
  let waterKinds = [];
  if (volumes) waterKinds = LINE_KINDS;
  let legend = null;
  if (volumes && lines.length > 1) legend = lines;
  let empty = null;
  if (!lines.length) empty = "No water in range.";
  const tableColumns = [
    MONTH,
    ...lines.map(l => ({ key: l.key, label: `${l.label} (${unit})`, value: ({ i }) => l.values[i], format: whole, bar: true })),
    { key: "perboe", label: "Water/boe (bbl/boe)", value: ({ r }) => perBoe(r), format: ratio, digits: 3 }
  ];
  if (steam) tableColumns.push({ key: "sor", label: "SOR", value: ({ r }) => sorOf(r), format: ratio, digits: 3 });
  return {
    key: "water", label: "Water", has: lines.length > 0,
    rail: { value: formatOrNull(cut, c => `${c.toFixed(0)}%`), sub: `WC · ${lastMonth(ctx)}`,
            trend: rows.slice(startAt, end + 1).map(waterCutOf) },
    kpis: [
      { key: "produced", label: `Water · ${lastMonth(ctx)}`, value: whole(latestOf("water_produced_m3")), unit,
        trend: shown.map(r => perRate(r.water_produced_m3 || 0, r.days, rate)) },
      { key: "cut", label: "WC", value: formatOrNull(cut, c => `${c.toFixed(1)}%`) },
      { key: "perboe", label: "Water/boe", value: formatOrNull(perBoeNow, ratio), unit: "bbl/boe" },
      lastTile
    ],
    kinds: waterKinds,
    controls,
    legend,
    empty,
    render: height => (
      <TimeSeriesChart months={months} series={chartSeries} height={height} kind={kindOf(opts, waterKinds)}
        unit={chartUnit}
        yTitle={yTitle}
        formatValue={formatValue} formatEnd={formatEnd}
        tickFormat={tickFormat} />
    ),
    table: {
      file: ctx.fileFor("water"), rows: monthRows(shown), newestFirst: true,
      columns: tableColumns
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
    { key: "fuel_e3m3", label: "Fuel", color: AQUA }
  ].filter(l => anyIn(rows, l.key)).map(l => ({ ...l, values: shown.map(r => perRate(r[l.key] || 0, r.days, rate)) }));
  const gas = anyIn(rows, "gas_e3m3");
  const shareOf = r => {  // flared + vented as a % of the gas produced, in months with gas
    if (r.gas_e3m3 > 0) return ((r.flared_e3m3 + r.vented_e3m3) / r.gas_e3m3) * 100;
    return null;
  };
  const endRow = rows[end];
  const latestOf = key => whole(perRate(endRow[key] || 0, endRow.days, rate));
  const share = shareOf(endRow);
  let shareYear = null;
  if (rows[end - 12]) shareYear = shareOf(rows[end - 12]);
  const any = shown.some(r => r.flared_e3m3 || r.vented_e3m3 || r.fuel_e3m3);
  // "% of gas" only for an operator with gas
  let show = "volumes";
  if (gas) show = opts.flaring;
  let shareSub = "of gas";
  if (shareYear != null) shareSub = `of gas · ${pct2(shareYear)} yr ago`;
  let controls = [];
  if (gas) {
    const options = [["volumes", "Volumes"], ["share", "% of gas"]];
    controls = [{ key: "flaring", label: "Show", options, value: show }];
  }
  let legend = null;
  if (show === "volumes" && lines.length > 1) legend = lines;
  // flared, vented and fuel gas add up, so the volumes can stack; the share is a line
  let flareKinds = [];
  if (show === "volumes") flareKinds = STACK_KINDS;
  let empty = null;
  if (!any) empty = "No flare, vent or fuel gas in range.";
  return {
    key: "flaring", label: "Flaring", has: lines.length > 0,
    rail: { value: formatOrNull(share, pct2), sub: "flared+vented", trend: rows.slice(startAt, end + 1).map(shareOf) },
    kpis: [
      { key: "flared", label: `Flared · ${lastMonth(ctx)}`, value: latestOf("flared_e3m3"), unit,
        trend: shown.map(r => perRate(r.flared_e3m3 || 0, r.days, rate)) },
      { key: "vented", label: "Vented", value: latestOf("vented_e3m3"), unit },
      { key: "fuel", label: "Fuel", value: latestOf("fuel_e3m3"), unit },
      { key: "share", label: "Flared+vented", value: formatOrNull(share, pct2), sub: shareSub }
    ],
    kinds: flareKinds,
    controls,
    legend,
    empty,
    render: height => {
      if (show === "share") {
        return (
          <TimeSeriesChart months={months} height={height} unit="" formatValue={pct2} formatEnd={pct2}
            yTitle="Flared+vented (% of gas)"
            tickFormat={(v, step) => `${v.toFixed(tickDigits(step))}%`}
            series={[{ key: "share", label: "Flared+vented % of gas", color: BLUE, values: shown.map(shareOf) }]} />
        );
      }
      return (
        <TimeSeriesChart months={months} series={lines} unit="" formatValue={whole} formatEnd={compact} height={height}
          yTitle={`Gas (${unit})`} kind={kindOf(opts, flareKinds)} />
      );
    },
    table: {
      file: ctx.fileFor("flaring_venting_fuel"), rows: monthRows(shown), newestFirst: true,
      columns: [
        MONTH,
        ...lines.map(l => ({ key: l.key, label: `${l.label} (${unit})`, value: ({ i }) => l.values[i], format: whole, bar: true })),
        { key: "share", label: "Flared+vented (% of gas)", value: ({ r }) => shareOf(r), format: pct2, digits: 3 }
      ]
    }
  };
}

// --- Activity: wellbores spudded, facilities bought and sold, AER releases (Alberta only), per month. Spuds also lists
// the wells the operator holds that were spudded since 2022 (/data/drilling: spud date everywhere; rig release, drill
// days and depth for BC, the only regulator that publishes them), with rig releases per month beside the spuds.
// The chart's y-axis title for each Show pick
const ACTIVITY_TITLE = { drilling: "Wells", deals: "Facilities", releases: "Releases" };

// ctx.drilling's rows as objects, in the province picked
function drillingWells(ctx) {
  const block = ctx.drilling?.wells;
  if (!block) return [];
  const list = block.rows.map(r => Object.fromEntries(block.fields.map((f, k) => [f, r[k]])));
  if (ctx.province === "All") return list;
  return list.filter(w => w.province === ctx.province);
}

// the middle value of a list of numbers (null when empty)
function median(values) {
  const sorted = values.filter(v => v != null).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const half = Math.floor(sorted.length / 2);
  if (sorted.length % 2) return sorted[half];
  return (sorted[half - 1] + sorted[half]) / 2;
}

function activity(ctx) {
  const { rows, shown, province, opts } = ctx;
  const months = shown.map(r => r.month);
  const first = months[0];
  const last = months[months.length - 1];
  const total = key => shown.reduce((t, r) => t + (r[key] || 0), 0);
  const series = key => shown.map(r => r[key] || 0);
  const releases = province !== "SK" && province !== "BC" && anyIn(rows, "releases");

  // the spudded wells: all of them (to decide what to offer, so options don't change with the range) and those in range
  const allMonths = new Set(rows.map(r => r.month));
  const spudAll = drillingWells(ctx).filter(w => allMonths.has(w.month));
  const spudShown = spudAll.filter(w => w.month >= first && w.month <= last);
  const hasRigRelease = spudAll.some(w => w.rig_release);
  const inRange = date => date && date.slice(0, 7) >= first && date.slice(0, 7) <= last;
  const rigReleases = spudAll.filter(w => inRange(w.rig_release));
  const rigReleasesPerMonth = months.map(m => rigReleases.filter(w => w.rig_release.slice(0, 7) === m).length);
  // only BCER publishes rig releases: say so beside spuds from every province
  let rrLabel = "Rig rel.";
  let daysSub = "P50, spud to RR";
  if (province !== "BC") {
    rrLabel = "Rig rel. (BC)";
    daysSub = "P50, spud to RR (BC)";
  }

  // Show: only what the operator has in some month
  const options = [];
  if (anyIn(rows, "wells_spudded") || spudAll.length) options.push(["drilling", "Spuds"]);
  if (anyIn(rows, "facilities_acquired", "facilities_divested")) options.push(["deals", "Deals"]);
  if (releases) options.push(["releases", "Releases"]);
  // the pick, or the first option there is
  let show = options[0]?.[0] || "drilling";
  if (options.some(([key]) => key === opts.activity)) show = opts.activity;
  const deals = show === "deals";
  const drilling = show === "drilling";
  let dealLegend = [];
  if (deals && dealMarks(ctx.deals || [], months).length) dealLegend = [DEAL_KEY];
  const perMonth = key => `${(total(key) / Math.max(1, shown.length)).toFixed(1)}/mo`;
  const count = (key, label) => ({ key, label, value: ({ r }) => r[key] || 0, format: whole, digits: 0 });

  const drillingSeries = [{ key: "spud", label: "Spuds", color: BLUE, values: series("wells_spudded") }];
  if (hasRigRelease) drillingSeries.push({ key: "rr", label: rrLabel, color: ORANGE, values: rigReleasesPerMonth });
  const chart = {
    drilling: drillingSeries,
    deals: [{ key: "bought", label: "Fac. bought", color: BLUE, values: series("facilities_acquired") },
            { key: "sold", label: "Fac. sold", color: ORANGE, values: series("facilities_divested"), down: true }],
    releases: [{ key: "rel", label: "AER releases", color: BLUE, values: series("releases") }]
  }[show];

  const kpis = [{ key: "spud", label: "Spuds", value: whole(total("wells_spudded")), sub: perMonth("wells_spudded") }];
  if (hasRigRelease) {
    kpis.push({ key: "rr", label: rrLabel, value: whole(rigReleases.length), sub: rangeText(ctx) });
    const days = median(spudShown.map(w => w.drill_days));
    if (days != null) kpis.push({ key: "days", label: "Drill days", value: whole(days), sub: daysSub });
  }
  kpis.push({ key: "bought", label: "Fac. bought", value: whole(total("facilities_acquired")), sub: rangeText(ctx) },
            { key: "sold", label: "Fac. sold", value: whole(total("facilities_divested")), sub: rangeText(ctx) });
  if (releases) {
    kpis.push({ key: "rel", label: "AER releases", value: whole(total("releases")), sub: perMonth("releases") });
  }
  let controls = [];
  if (options.length > 1) controls = [{ key: "activity", label: "Show", value: show, options }];
  let legend = null;
  if (deals) legend = [{ label: "Bought", color: BLUE }, { label: "Sold", color: ORANGE }, ...dealLegend];
  if (drilling && hasRigRelease) legend = [{ label: "Spuds", color: BLUE }, { label: rrLabel, color: ORANGE }];

  // the table: Spuds lists the wells spudded in range (each opens its well on this page); the others, the months
  const monthColumns = [MONTH, count("wells_spudded", "Spuds"), count("facilities_acquired", "Fac. bought"),
    count("facilities_divested", "Fac. sold")];
  if (releases) monthColumns.push(count("releases", "AER releases"));
  let table = { file: ctx.fileFor("activity", false), rows: monthRows(shown), newestFirst: true, columns: monthColumns };
  if (drilling && spudAll.length) {
    const nameOf = new Map(spudShown.map(w => [w.id, w.name]));
    const openWell = id => {
      if (!ctx.openWell) return null;
      return <button type="button" style={ui.linkBtn} onClick={() => ctx.openWell(id, nameOf.get(id))}>Open</button>;
    };
    const wellColumns = [
      { key: "open", label: "Well", tableOnly: true, value: w => w.id, format: openWell },
      { key: "name", label: "Name", value: w => w.name },
      { key: "province", label: "Prov.", value: w => w.province },
      { key: "licence", label: "Licence", value: w => w.licence },
      { key: "spud", label: "Spud", value: w => w.spud },
      { key: "rig_release", label: "Rig rel.", value: w => w.rig_release },
      { key: "drill_days", label: "Drill days", value: w => w.drill_days, format: whole, digits: 0 },
      { key: "td_m", label: "MD (m)", value: w => w.td_m, format: whole, digits: 0 },
      { key: "direction", label: "Direction", value: w => w.direction },
      { key: "formation", label: "Formation", value: w => w.formation },
      { key: "status", label: "Status", value: w => w.status }
    ];
    table = { file: ctx.fileFor("spuds", false), rows: spudShown, newestFirst: true, columns: wellColumns };
  }
  return {
    key: "activity", label: "Activity", has: options.length > 0,
    rail: { value: whole(total("wells_spudded")), sub: "spuds", trend: series("wells_spudded") },
    kpis,
    controls,
    legend,
    render: height => {
      let marks = [];
      if (deals) marks = dealMarks(ctx.deals, months);
      return <ColumnChart months={months} height={height} series={chart} yTitle={ACTIVITY_TITLE[show]} marks={marks} />;
    },
    table
  };
}

export const VIEWS = [summary, production, quarters, outlook, areas, water, flaring, activity, fracs];
// one well or facility: no areas or activity (an operator's), and flaring only where a facility reports it
export const ITEM_VIEWS = [summary, production, water, flaring];

const s = {
  summary: { display: "flex", flexDirection: "column", gap: 12, minHeight: 0, color: C.textSoft },
  summaryFoot: { display: "flex", flexWrap: "wrap", gap: 12, flex: "none" },
  segment: { padding: "12px 14px", border: `1px solid ${C.line}`, borderRadius: R.panel, background: C.surface, minWidth: 200 },
  // the figures strip draws its own frame and rules (StatTiles segmented)
  wellsSegment: { minWidth: 200 },
  segmentWide: { flex: "1 1 420px", minWidth: 0 },
  // the production chart takes whatever height the cards and segments leave
  trendSegment: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 6 },
  trendHead: { display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "4px 16px" },
  trendLegend: { display: "flex", flexWrap: "wrap", gap: "2px 14px" },
  trendKey: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  trendSwatch: { width: 14, height: 2, flex: "none" },
  fill: { flex: 1, minHeight: 0, minWidth: 0, overflow: "hidden" },
  // Areas: the figures strip over two segments, Share (the pie, its legend beside it) and Ranking (the bars); every part
  // in its own bordered segment like the Summary's, so nothing floats on the page. A phone stacks them.
  areas: { height: "100%", display: "flex", flexDirection: "column", gap: 12, minWidth: 0 },
  areasPhone: { display: "flex", flexDirection: "column", gap: 12, minWidth: 0 },
  areaFigures: { flex: "none", minWidth: 0 },
  areaRow: { flex: 1, minHeight: 0, display: "flex", flexWrap: "wrap", gap: 12, minWidth: 0 },
  areaLeft: { flex: "0 1 560px", minWidth: 0, display: "flex", flexDirection: "column", gap: 12 },
  areaSegment: { flex: "none", minWidth: 0, display: "flex", flexDirection: "column", gap: 8 },
  areaTrend: { flex: 1, minHeight: 0, overflow: "hidden" },
  areaRank: { flex: "1 1 420px", minWidth: 0, overflow: "hidden", display: "flex", flexDirection: "column", gap: 8 },
  segmentTitle: { margin: 0, fontSize: 13, fontWeight: 600, color: C.text }
};
