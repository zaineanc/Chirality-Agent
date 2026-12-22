import React from "react";
import TimeSeriesChart, { tickLabel } from "../charts/TimeSeriesChart";
import { dealMarks } from "../../utils/deals";
import { ui } from "../../styles/theme";
import { BBL_PER_M3, BOE_PER_E3M3, BLUE, AQUA, ORANGE, TOTAL, whole, signed, signedPct, compact, pctChange, boeOf, perRate, unitFor } from "../../utils/units";
import { FileArchive } from "lucide-react";
import Icon from "../common/Icon";
import { PROVINCES } from "../../constants/provinces";
import { COMPARE, DEAL_KEY, at, formatOrNull, plus, tickDigits, LINE_KINDS, STACK_KINDS, kindOf, MONTH, monthRows, measuresOf, hasDeals, quantityTiles } from "./viewHelpers";
import { productFigures, wellFigures } from "./productFigures";

// --- Production: one measure over time, as values or as the change vs the month before
const vsLastMonth = (values, mode) => values.map((v, i) => {
  if (i === 0 || v == null || values[i - 1] == null) return null;
  if (mode === "change") return v - values[i - 1];
  if (!values[i - 1]) return null;  // no % change from a zero month
  return ((v - values[i - 1]) / values[i - 1]) * 100;
});

export function productionLines(measure, rows, rate) {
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

export function production(ctx) {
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
