// Small helpers the map's panels and well views share. Kept apart from the views themselves so a light panel can use
// them without pulling in the heavy well views (three.js, the log).

// a number with at most `digits` decimals, "—" when missing
export const num = (v, digits = 0) => {
  if (v == null) return "—";
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: digits });
};

// "Mar 4" from "YYYY-MM-DD" (noon, so no time zone moves it to the day before)
export const shortDate = d => {
  if (!d) return "";
  return new Date(`${d}T12:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });
};

// the formation the hole is in at a measured depth (the last whose top is above it)
export const formationAt = (formations, md) => [...formations].reverse().find(f => f.top_md <= md)?.name;

// an axis step of 1, 2 or 5 × a power of ten, at least `raw`
export function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 5, 10].map(k => k * p).find(v => v >= raw) || 10 * p;
}
