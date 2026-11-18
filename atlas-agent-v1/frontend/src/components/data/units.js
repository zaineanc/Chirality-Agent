import { BOE_D } from "../../utils/rate";

// Conversions, colours and number formats shared by the Data overview and its panels (the same factors as the
// backend's summaries and reports: one place, so the page can't drift from them)
export const BBL_PER_M3 = 6.2898;            // 1 m³ = 6.2898 barrels
export const MCF_PER_E3M3 = 35.3147;         // 1 10³m³ of gas = 35.3147 thousand cubic feet
export const BOE_PER_E3M3 = MCF_PER_E3M3 / 6; // gas: 6 Mcf = 1 boe (energy, not value)

// Series colours (styles/tokens.css --series-*): the dataviz skill's categorical order, validated in every combination on
// the panel surface of both themes (re-checked 2026-11-18). TOTAL is a neutral reference line, never a fourth product.
export const BLUE = "var(--series-blue)", ORANGE = "var(--series-orange)", AQUA = "var(--series-green)", TOTAL = "var(--series-total)";

export const whole = v => Math.round(v).toLocaleString();
// The sign follows the rounded value, so a tiny drop shows as 0.0%, not −0.0%
const sign = r => (r > 0 ? "+" : r < 0 ? "−" : "");
export const signed = v => { const r = Math.round(v); return `${sign(r)}${Math.abs(r).toLocaleString()}`; };
export const signedPct = v => { const r = Number(v.toFixed(1)); return `${sign(r)}${Math.abs(r).toFixed(1)}%`; };
// Short enough for a label at a line's end: 1.06M, 523k, 4.5k, 912
export const compact = v => {
  const a = Math.abs(v), sgn = v < 0 ? "−" : "";
  if (a >= 1e6) return `${sgn}${(a / 1e6).toFixed(a >= 1e7 ? 1 : 2)}M`;
  if (a >= 1e4) return `${sgn}${Math.round(a / 1e3)}k`;
  if (a >= 1e3) return `${sgn}${(a / 1e3).toFixed(1)}k`;
  return `${sgn}${a.toFixed(a < 10 ? 1 : 0)}`;
};
export const pctChange =(a, b) => (a != null && b ? (a / b - 1) * 100 : null);

// A month's production in boe: oil and condensate in barrels plus gas at 6 Mcf per barrel
export const boeOf = r => (r.oil_m3 + r.condensate_m3) * BBL_PER_M3 + r.gas_e3m3 * BOE_PER_E3M3;

// A monthly total as the chosen rate: per day (÷ the month's days: an average) or per month (the total)
export const perRate = (total, days, rate) => (rate === "day" ? total / days : total);
// A range's average at the chosen rate: its total ÷ its days, or ÷ its months
export const rangeRate = (total, rows, rate) => {
  if (!rows.length) return null;
  return rate === "day" ? total / rows.reduce((sum, r) => sum + r.days, 0) : total / rows.length;
};
export const unitFor = (unit, rate) => (rate === "day" ? (unit === "boe" ? BOE_D : `${unit}/d`) : `${unit}/mo`);

// A change's colour: green when it moves in the operator's favour, red when against (upIsGood says which way is good
// for the measure: more production is good, more water to handle is bad); grey when it rounds to no change. Always
// shown with a ▲/▼ glyph too, so the meaning never rests on colour alone. Theme status colours, legible on the panels.
const GOOD = "var(--good)", BAD = "var(--bad)";  // >= 4.5:1 on every surface, both themes
export const changeColor = (value, upIsGood = true) => {
  if (value == null || Math.abs(value) < 0.05) return null;
  return (value > 0) === upIsGood ? GOOD : BAD;
};
export const changeGlyph = value => (value == null ? "" : value > 0.05 ? "▲" : value < -0.05 ? "▼" : "■");
