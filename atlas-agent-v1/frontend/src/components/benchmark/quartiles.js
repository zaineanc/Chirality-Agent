import { tint } from "../../styles/theme";

// The Benchmarks page's one ranking language, as Rushmore Reviews word it: top, 2nd, 3rd and bottom quartile of the peer
// wells (backend/app/pages/bc_benchmark.py: an operator's median placed among the peer wells). P25 / P50 / P75 stay the
// boundaries, never the ranks. The same colours on the scorecard, the league table and every chart (styles/tokens.css
// --q1 … --q4, a light and a dark value each): green (best) through amber to coral (worst), always with the word beside.
export const QUARTILES = {
  1: { short: "Top", name: "Top quartile", colour: "var(--q1)", tint: tint("var(--q1)", 10) },
  2: { short: "2nd", name: "2nd quartile", colour: "var(--q2)", tint: tint("var(--q2)", 7) },
  3: { short: "3rd", name: "3rd quartile", colour: "var(--q3)", tint: tint("var(--q3)", 7) },
  4: { short: "Bottom", name: "Bottom quartile", colour: "var(--q4)", tint: tint("var(--q4)", 10) }
};

// A value's quartile against the peers' P25 / median / P75 (better: "low" | "high"; null for a design choice)
export function quartileOf(value, peer, better) {
  if (!better || value == null || peer.p25 == null) return null;
  const rank = value >= peer.p75 ? 4 : value >= peer.p50 ? 3 : value >= peer.p25 ? 2 : 1;  // 4 = highest values
  return better === "high" ? 5 - rank : rank;
}

// The four zones along a value axis, worst to best in the direction the axis runs: [{ q, from, to }] in values
export function zones(peer, lo, hi, better) {
  if (!better || peer.p25 == null) return [];
  const cuts = [lo, peer.p25, peer.p50, peer.p75, hi];
  return [0, 1, 2, 3].map(k => ({ q: better === "high" ? 4 - k : k + 1, from: cuts[k], to: cuts[k + 1] }));
}
