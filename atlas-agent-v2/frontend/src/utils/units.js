import { BOE_D } from "./rate";

// Conversions, colours and number formats shared by the Data overview and its panels (the same factors as the
// backend's summaries: one place, so the page can't drift from them)
export const BBL_PER_M3 = 6.2898;            // 1 m³ = 6.2898 barrels
export const MCF_PER_E3M3 = 35.3147;         // 1 10³m³ of gas = 35.3147 thousand cubic feet
export const BOE_PER_E3M3 = MCF_PER_E3M3 / 6; // gas: 6 Mcf = 1 boe (energy, not value)

// Series colours (styles/tokens.css --series-*): the dataviz skill's categorical order, validated in every combination on
// the panel surface of both themes (re-checked 2026-11-18). TOTAL is a neutral reference line, never a fourth product.
export const BLUE = "var(--series-blue)", ORANGE = "var(--series-orange)", AQUA = "var(--series-green)", TOTAL = "var(--series-total)";

export const whole = v => Math.round(v).toLocaleString();
// a whole number, "—" for a missing one
export const wholeOrDash = v => {
  if (v == null) return "—";
  return whole(v);
};
// a small rate keeps one decimal (under 10), a larger one is whole
export const rateFigure = v => {
  if (Math.abs(v) < 10) return Number(v).toFixed(1);
  return whole(v);
};
// The sign follows the rounded value, so a tiny drop shows as 0.0%, not −0.0%
const sign = r => {
  if (r > 0) return "+";
  if (r < 0) return "−";
  return "";
};
export const signed = v => { const r = Math.round(v); return `${sign(r)}${Math.abs(r).toLocaleString()}`; };
// a signed change in %; past ±999% (a tiny month a year earlier) only ">+999%", so the figure fits its column
const PCT_SHOWN = 999;
export const signedPct = v => {
  const r = Number(v.toFixed(1));
  if (Math.abs(r) > PCT_SHOWN) return `>${sign(r)}${PCT_SHOWN}%`;
  return `${sign(r)}${Math.abs(r).toFixed(1)}%`;
};
// Short enough for a label at a line's end: 1.06M, 523k, 4.5k, 912
export const compact = v => {
  const a = Math.abs(v);
  let sgn = "";
  if (v < 0) sgn = "−";
  if (a >= 1e10) return `${sgn}${(a / 1e9).toFixed(1)}B`;
  if (a >= 1e9) return `${sgn}${(a / 1e9).toFixed(2)}B`;
  if (a >= 1e7) return `${sgn}${(a / 1e6).toFixed(1)}M`;
  if (a >= 1e6) return `${sgn}${(a / 1e6).toFixed(2)}M`;
  if (a >= 1e4) return `${sgn}${Math.round(a / 1e3)}k`;
  if (a >= 1e3) return `${sgn}${(a / 1e3).toFixed(1)}k`;
  if (a < 10) return `${sgn}${a.toFixed(1)}`;
  return `${sgn}${a.toFixed(0)}`;
};
// The change from b to a in percent; none when either is missing (or b is 0)
export const pctChange = (a, b) => {
  if (a != null && b) return (a / b - 1) * 100;
  return null;
};

// A month's production in boe: oil and condensate in barrels plus gas at 6 Mcf per barrel
export const boeOf = r => (r.oil_m3 + r.condensate_m3) * BBL_PER_M3 + r.gas_e3m3 * BOE_PER_E3M3;

// A monthly total as the chosen rate: per day (÷ the month's days: an average) or per month (the total)
export const perRate = (total, days, rate) => {
  if (rate === "day") return total / days;
  return total;
};
// A range's average at the chosen rate: its total ÷ its days, or ÷ its months
export const rangeRate = (total, rows, rate) => {
  if (!rows.length) return null;
  if (rate === "day") return total / rows.reduce((sum, r) => sum + r.days, 0);
  return total / rows.length;
};
// A unit at the chosen rate: "avg boe/d" for boe per day, "<unit>/d" or "<unit>/mo" otherwise
export const unitFor = (unit, rate) => {
  if (rate !== "day") return `${unit}/mo`;
  if (unit === "boe") return BOE_D;
  return `${unit}/d`;
};

// A change's colour: green when it moves in the operator's favour, red when against (upIsGood says which way is good
// for the measure: more production is good, more water to handle is bad); grey when it rounds to no change. Always
// shown with a ▲/▼ glyph too, so the meaning never rests on colour alone. Theme status colours, legible on the panels.
const GOOD = "var(--good)", BAD = "var(--bad)";  // >= 4.5:1 on every surface, both themes
export const changeColor = (value, upIsGood = true) => {
  if (value == null || Math.abs(value) < 0.05) return null;
  if ((value > 0) === upIsGood) return GOOD;
  return BAD;
};
// A change's glyph: ▲ up, ▼ down, ■ when it rounds to no change, nothing when there is no value
export const changeGlyph = value => {
  if (value == null) return "";
  if (value > 0.05) return "▲";
  if (value < -0.05) return "▼";
  return "■";
};
