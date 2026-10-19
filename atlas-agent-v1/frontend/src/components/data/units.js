// Conversions, colours and number formats shared by the Data overview and its panels (the same factors as the
// backend's summaries and reports: one place, so the page can't drift from them)
export const BBL_PER_M3 = 6.2898;            // 1 m³ = 6.2898 barrels
export const MCF_PER_E3M3 = 35.3147;         // 1 10³m³ of gas = 35.3147 thousand cubic feet
export const BOE_PER_E3M3 = MCF_PER_E3M3 / 6; // gas: 6 Mcf = 1 boe (energy, not value)

// Series colours: the dataviz skill's validated categorical order on the chart surface C.header (#333333), all >= 3:1;
// the first three validate in any combination. TOTAL is a neutral reference line, never a fourth product.
export const BLUE = "#3987e5", ORANGE = "#d95926", AQUA = "#199e70", TOTAL = "#d9d9d9";

export const whole = v => Math.round(v).toLocaleString();
// The sign follows the rounded value, so a tiny drop shows as 0.0%, not −0.0%
const sign = r => (r > 0 ? "+" : r < 0 ? "−" : "");
export const signed = v => { const r = Math.round(v); return `${sign(r)}${Math.abs(r).toLocaleString()}`; };
export const signedPct = v => { const r = Number(v.toFixed(1)); return `${sign(r)}${Math.abs(r).toFixed(1)}%`; };
export const pctChange = (a, b) => (a != null && b ? (a / b - 1) * 100 : null);

// A month's production in boe: oil and condensate in barrels plus gas at 6 Mcf per barrel
export const boeOf = r => (r.oil_m3 + r.condensate_m3) * BBL_PER_M3 + r.gas_e3m3 * BOE_PER_E3M3;

// A monthly total as the chosen rate: per day (÷ the month's days: an average) or per month (the total)
export const perRate = (total, days, rate) => (rate === "day" ? total / days : total);
// A range's average at the chosen rate: its total ÷ its days, or ÷ its months
export const rangeRate = (total, rows, rate) => {
  if (!rows.length) return null;
  return rate === "day" ? total / rows.reduce((sum, r) => sum + r.days, 0) : total / rows.length;
};
export const unitFor = (unit, rate) => (rate === "day" ? `average ${unit}/day` : `${unit}/month`);

// A change's colour: green when it moves in the operator's favour, red when against (upIsGood says which way is good
// for the measure: more production is good, more water to handle is bad); grey when it rounds to no change. Always
// shown with a ▲/▼ glyph too, so the meaning never rests on colour alone. Theme status colours, legible on the panels.
export const GOOD = "#9BE39B", BAD = "#FFA097";  // >= 4.5:1 on the panel and the highlighted row
export const changeColor = (value, upIsGood = true) => {
  if (value == null || Math.abs(value) < 0.05) return null;
  return (value > 0) === upIsGood ? GOOD : BAD;
};
export const changeGlyph = value => (value == null ? "" : value > 0.05 ? "▲" : value < -0.05 ? "▼" : "■");
