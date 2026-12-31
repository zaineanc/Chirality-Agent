import { ChartArea, ChartColumnStacked, ChartLine } from "lucide-react";
import { monthLabel } from "../charts/TimeSeriesChart";
import { dealMarks } from "../../utils/deals";
import { C } from "../../styles/theme";
import { whole, signed, pctChange, perRate, rangeRate, unitFor } from "../../utils/units";

// What the Operators page's views (views.js) share: the measures, small formatters and the quantity tiles
const MEASURES = [["production", "Total"], ["oil", "Oil"], ["gas", "Gas"], ["water", "Water"]];
// The column that tells whether the operator has each measure (total production is always offered)
const MEASURE_COLUMN = { oil: "oil_m3", gas: "gas_e3m3", water: "water_produced_m3" };
export const COMPARE = [["value", "Value"], ["change", "MoM"], ["pct", "MoM %"]];
export const DEAL_KEY = { label: "Deal (10+ fac. or merger)", color: C.textSoft, dashed: true };
// series[i], or null outside the series (before its first month or after its last)
export const at = (series, i) => {
  if (i >= 0 && i < series.length) return series[i];
  return null;
};
// format(v), or null when there is no value (the tile or rail then shows its blank)
export const formatOrNull = (v, format) => {
  if (v == null) return null;
  return format(v);
};
// "+" before a positive number (a negative one carries its own "-")
export const plus = v => {
  if (v > 0) return "+";
  return "";
};
// The decimals a tick label needs at this step between ticks: one below 1, none above
export const tickDigits = step => {
  if (step < 1) return 1;
  return 0;
};
// The same for a ratio's ticks, which can be finer still
export const ratioDigits = step => {
  if (step < 0.1) return 2;
  return tickDigits(step);
};
// The rate's short unit: "d" per day, "mo" per month
export const rateSuffix = rate => {
  if (rate === "day") return "d";
  return "mo";
};
// The chart kinds a view can offer (the chart panel's icons, DataPage): lines, lines over a soft fill, stacked areas
export const KIND_LABELS = { line: "Line", area: "Area", stack: "Stack" };
export const KIND_ICONS = { line: ChartLine, area: ChartArea, stack: ChartColumnStacked };
export const LINE_KINDS = ["line", "area"];
export const STACK_KINDS = ["line", "area", "stack"];
// The kind picked (opts.chart) when this view offers it, else a line
export function kindOf(opts, kinds) {
  if (kinds.includes(opts.chart)) return opts.chart;
  return "line";
}
export const ratio = v => v.toFixed(2);
export const pct2 = v => `${v.toFixed(2)}%`;
export const MONTH = { key: "month", label: "Month", value: ({ r }) => r.month, format: monthLabel };
export const monthRows = shown => shown.map((r, i) => ({ r, i }));
export const lastMonth = ctx => monthLabel(ctx.rows[ctx.end].month);
export const anyIn = (rows, ...keys) => rows.some(r => keys.some(k => r[k] > 0));  // any month (of all) with one of these
// the measures the operator has (total production always)
export const measuresOf = rows => MEASURES.filter(([key]) => key === "production" || anyIn(rows, MEASURE_COLUMN[key]));
export const hasDeals = ctx => !ctx.item && dealMarks(ctx.deals || [], ctx.rows.map(r => r.month)).length > 0;
export const rangeText = ctx => `${monthLabel(ctx.shown[0].month)} – ${monthLabel(ctx.shown[ctx.shown.length - 1].month)}`;
export const waterCutOf = r => {  // water ÷ (water + oil + condensate), by volume
  const w = r.water_produced_m3, l = r.oil_m3 + r.condensate_m3;
  if (w + l > 0) return (w / (w + l)) * 100;
  return null;
};

// The four tiles of a monthly quantity: the last month shown, its change vs the month before and vs the same month a
// year earlier (looked up in every month, so they work at the start of a range), and the range's average
export function quantityTiles(ctx, { label, total, unit, upIsGood = true }) {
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
