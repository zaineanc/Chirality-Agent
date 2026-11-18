// The Benchmarks page's explanations, in one place: the info tips (pages/BenchmarkPage.js) and the Guide
// (components/benchmark/BenchmarkGuide.js) read them. Every formula follows backend/app/pages/bc_benchmark.py
// and the BCER source (backend/pipeline/step1_sources/bcer.py); change them together.
export const PEER_HELP = "Peers = horizontal wells in the formation, field and spud years. Wells count for their current operator; peers "
  + "anonymous unless Named; ranks need 5+ wells. Source: BCER.";
export const WELL_HELP = "The picked well against every other operator's well in this group (its own operator's wells left out). "
  + "Source: BCER.";
// How every score is worked out (bc_benchmark.py: _placed, _quartile, _league, _single_well), shared by the info tips
export const PCT = "Percentile P = 100 × (peer wells beaten + ½ × peer wells level) ÷ peer wells.";
export const QUART = "Quartile: Top P ≥ 75 · 2nd 50–74 · 3rd 25–49 · Bottom < 25.";
export const TABLE_HELP = [
  ["Own", "The operator's P50 (median of its wells), or the picked well's value."],
  ["Score", `${PCT} Operator: at its P50, among every well in the group. Well: at its value, among the other operators' wells. `
    + QUART],
  ["Rank", "Operator: place by P50 among operators with 5+ wells. Well: 1 + other operators' wells that beat it, of their "
    + "count + 1."],
  ["Peers", "P10–P90 of the peer wells in performance order: P10 = the value the best 10% reach (the high end where higher "
    + "is better). Min, mean, max, wells: all peer wells."],
  ["Design", "MD, treated length, stages, spacing, RR to frac, frac days: how the well was built. Compared, not scored."],
  ["Use", "Click a row for its charts."]
];
export const LEAGUE_HELP = [
  ["Score", "Avg of the operator's percentiles (P at its P50) over the ranked metrics: per group (Drilling, Completions, "
    + "Results) and overall."],
  ["Who", "Operators with 5+ wells on at least half the ranked metrics; a metric with fewer wells is left out of its average."],
  ["Rank", "By overall score; level scores share a rank (1, 2, 2, 4)."],
  ["Quartile", "Place in the table: Q = ⌊(rank − 1) × 4 ÷ operators⌋ + 1, so the top quarter of operators is Top."]
];
// what each metric measures (bc_benchmark._wells; BCER), as formulas
export const METRIC_HELP = {
  days_per_well: "(Last rig release − first spud) of the pad campaign ÷ wells drilled in it. Pad = surface locations within "
    + "60 m; a gap of over 120 days between spuds starts a new campaign.",
  metres_per_day: "MD ÷ Days/well.",
  days_per_1000m: "Days/well ÷ MD × 1,000.",
  td_m: "Total measured depth.",
  treated_m: "Deepest frac base − shallowest frac top, MD.",
  frac_stages: "Frac stages reported.",
  stage_spacing: "Treated length ÷ Stages.",
  stages_per_day: "Stages ÷ Frac days.",
  rr_to_frac: "First frac date − rig release date.",
  frac_days: "Last frac date − first frac date + 1.",
  boe_12_per_100m: "12-mo boe ÷ Treated length × 100.",
  boe_12: "boe over the first 12 producing months.",
  water_per_boe_12: "12-mo water (m³) ÷ 12-mo boe."
};
// how a metric is scored: the percentile's direction, then quartile and rank
export const scoreHelp = (meta, well) => {
  if (!meta.better) return "Design choice: compared, not scored.";
  // a peer well is beaten when it sits on the worse side
  let worse = "lower";
  if (meta.better === "low") worse = "higher";
  let basis = "At the operator's P50, among every well in the group; Rank = place by P50 among operators with 5+ "
    + "wells.";
  if (well) basis = "At the well's value, among the other operators' wells; Rank = 1 + their wells that beat it.";
  return `${PCT} Beaten = a ${worse} value. ${basis} ${QUART}`;
};
// how to read and use each chart: [the operator, a picked well]
export const CHART_HELP = {
  box: ["Each operator's wells: whiskers P10–P90, box P25–P75, bar P50; ranked by P50, best first. Tints = the peer wells' "
    + "quartiles, dashed = peer P50. Hover a row for its numbers.",
    "Each operator's wells: whiskers P10–P90, box P25–P75, bar P50; ranked by P50, best first. Blue line = the well: the "
    + "operators on its better side beat it on P50. Tints = peer quartiles, dashed = peer P50."],
  histogram: ["Peer wells per bin; bar colour = quartile. Blue bars = own wells on the same bins, to compare the two shapes. "
    + "Dashed = peer P50.",
    "Peer wells per bin; bar colour = quartile. Blue line = the well: the share of peer wells on its better side is its "
    + "percentile. Dashed = peer P50."],
  cross: ["Every peer well on two metrics; pick the X metric. Grey = peers, blue = own; dashed lines = P50s (grey peers, blue "
    + "own). Shows trade-offs, e.g. treated length vs days or boe.",
    "Every peer well on two metrics; pick the X metric. Large blue dot = the well; light = its operator's other wells; grey = "
    + "peers. Dashed = peer P50s."],
  years: ["P50 by spud year: own (blue) vs peers (dashed) and the peers' P25–P75 (band). Shows the learning curve and whether "
    + "a gap is closing.",
    "Peer P50 by spud year (dashed) and P25–P75 (band). Diamond = the well, at its spud year: compare it with that year's band."],
  wells: ["Every own well in the group, sorted low to high; colour = its quartile among peer wells, dashed = peer P50. Shows "
    + "how many wells sit in each quartile. Hover a bar for the well.",
    "Every well of its operator in the group, sorted low to high; colour = quartile among peer wells, dashed = peer P50. "
    + "Outlined bar = the well: where it sits among its operator's wells."],
  count: ["Wells per operator in the peer group: how much each weighs in the peer stats.",
    "Wells per operator in the peer group: how much each weighs in the peer stats."]
};
