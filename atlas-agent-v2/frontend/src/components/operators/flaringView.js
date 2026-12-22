import React from "react";
import TimeSeriesChart from "../charts/TimeSeriesChart";
import { BLUE, AQUA, ORANGE, whole, compact, perRate, unitFor } from "../../utils/units";
import { formatOrNull, tickDigits, STACK_KINDS, kindOf, pct2, MONTH, monthRows, lastMonth, anyIn } from "./viewHelpers";

// --- Flaring and venting: flared, vented and fuel gas, and flared + vented as a share of the gas produced
export function flaring(ctx) {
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
