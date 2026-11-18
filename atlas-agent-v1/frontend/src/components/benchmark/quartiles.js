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
  // 1 = the lowest values, 4 = the highest
  let rank = 1;
  if (value >= peer.p75) rank = 4;
  else if (value >= peer.p50) rank = 3;
  else if (value >= peer.p25) rank = 2;
  // where higher is better the order flips: the highest values are the top quartile
  if (better === "high") return 5 - rank;
  return rank;
}

// The four zones along a value axis, worst to best in the direction the axis runs: [{ q, from, to }] in values
export function zones(peer, lo, hi, better) {
  if (!better || peer.p25 == null) return [];
  const cuts = [lo, peer.p25, peer.p50, peer.p75, hi];
  // zone k runs from cut k to cut k + 1 (low values first); its quartile flips where higher is better
  return [0, 1, 2, 3].map(k => {
    let q = k + 1;
    if (better === "high") q = 4 - k;
    return { q, from: cuts[k], to: cuts[k + 1] };
  });
}
