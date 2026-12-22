import React from "react";
import TimeSeriesChart from "../charts/TimeSeriesChart";
import { BBL_PER_M3, BLUE, AQUA, ORANGE, whole, compact, boeOf, perRate, unitFor } from "../../utils/units";
import { formatOrNull, ratioDigits, LINE_KINDS, kindOf, ratio, MONTH, monthRows, lastMonth, anyIn, waterCutOf } from "./viewHelpers";

// --- Water: produced, injected and source water; water per boe; the steam-oil ratio for thermal operators
export function water(ctx) {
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
