import { monthLabel } from "../charts/TimeSeriesChart";
import { BBL_PER_M3, MCF_PER_E3M3, whole, pctChange, boeOf, perRate, unitFor } from "../../utils/units";
import { at, formatOrNull, rateSuffix, lastMonth, waterCutOf } from "./viewHelpers";

// The figures the Summary and Production views share: each product's row and the per-well figures
export const PRODUCTS = [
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
export function productFigures(ctx) {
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
export function wellFigures(ctx) {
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
