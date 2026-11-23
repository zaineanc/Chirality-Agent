// A well's drilling and completion facts as [label, text] rows, for the map's Details panel (brief) and its More
// details window (all of them): BC's from /map/detail's `drilling` (bc_well_metrics, worked out as Benchmarks does), and
// any province's frac water and proppant from `frac_fluids` (the AER's and BCER's frac disclosures; BC's proppant is
// estimated from mass shares, so it reads "~"). A fact the well doesn't have gives no row.

// "1,322 m" / "34 m/day" (none when missing)
function amount(value, unit, digits = 0) {
  if (value == null) return null;
  const text = Number(value).toLocaleString(undefined, { maximumFractionDigits: digits });
  if (!unit) return text;
  return `${text} ${unit}`;
}

// "2021-03-01 – 2021-03-12" (one date when both are the same; none without the first)
function span(first, last) {
  if (!first) return null;
  if (!last || last === first) return first;
  return `${first} – ${last}`;
}

// "Montney · top 2,150 m MD" (the formation alone without its top)
function target(f) {
  if (!f.target_formation) return null;
  if (f.target_top_md == null) return f.target_formation;
  return `${f.target_formation} · top ${amount(f.target_top_md, "m")} MD`;
}

// "29 · 2,803 m" (stages, then the treated length)
function stagesText(f) {
  if (f.frac_stages == null) return null;
  const stages = amount(f.frac_stages);
  if (f.treated_m == null) return stages;
  return `${stages} · ${amount(f.treated_m, "m")}`;
}

// "2020-11-04, 39 days" (spud, then the days to rig release)
function drilled(f) {
  if (!f.spud_date) return null;
  if (f.drill_days == null) return f.spud_date;
  return `${f.spud_date}, ${amount(f.drill_days)} days`;
}

export function drillingRows(f) {
  if (!f) return [];
  return [
    ["Spud", f.spud_date], ["Rig release", f.rig_release_date], ["Drill days", amount(f.drill_days)],
    ["Days/well (pad)", amount(f.days_per_well, null, 1)], ["MD", amount(f.td_m, "m")],
    ["Reach", amount(f.reach_m, "m")], ["Drill rate", amount(f.metres_per_day, "m/day")],
    ["Days/1000 m", amount(f.days_per_1000m, null, 1)], ["Rig", f.rig], ["Contractor", f.contractor],
    ["Target", target(f)], ["Pad wells", amount(f.campaign_wells)]
  ].filter(([, v]) => v != null && v !== "");
}

// "~2,610 t" for an estimate (BC), "2,610 t" as reported (AB)
function proppantText(ff) {
  if (!ff || ff.proppant_t == null) return null;
  if (ff.estimated) return `~${amount(ff.proppant_t, "t")}`;
  return amount(ff.proppant_t, "t");
}

// the frac disclosures' figures: water, proppant, and how many disclosures over which dates
export function fluidRows(ff) {
  if (!ff) return [];
  let filed = null;
  if (ff.disclosures > 1) filed = `${ff.disclosures} · ${span(ff.first, ff.last)}`;
  else if (ff.first) filed = span(ff.first, ff.last);
  let perStage = null;
  if (ff.stages && ff.proppant_t != null) perStage = amount(ff.proppant_t / ff.stages, "t", 1);
  return [["Frac water", amount(ff.water_m3, "m³")], ["Proppant", proppantText(ff)],
          ["Stages (disclosed)", amount(ff.stages)], ["Proppant/stage", perStage], ["Disclosed", filed]]
    .filter(([, v]) => v != null && v !== "");
}

export function completionRows(f) {
  if (!f) return [];
  return [
    ["Frac", span(f.frac_first, f.frac_last)], ["Stages", amount(f.frac_stages)], ["Treated", amount(f.treated_m, "m")],
    ["Stage spacing", amount(f.stage_spacing, "m")], ["Stages/day", amount(f.stages_per_day, null, 1)],
    ["Frac days", amount(f.frac_days)], ["RR to frac", amount(f.rr_to_frac, "days")],
    ["First prod.", f.first_prod_month], ["12-mo boe", amount(f.boe_12)],
    ["12-mo boe/100 m", amount(f.boe_12_per_100m)], ["12-mo water/boe", amount(f.water_per_boe_12, "m³", 3)]
  ].filter(([, v]) => v != null && v !== "");
}

// The Details panel's few: drilled (spud, days), MD, rig, target, stages · treated (BC), then frac water and proppant
export function briefRows(f, ff) {
  let rows = [];
  if (f) {
    rows = [["Drilled", drilled(f)], ["MD", amount(f.td_m, "m")], ["Rig", f.rig], ["Target", target(f)],
            ["Stages", stagesText(f)]];
  }
  if (ff) rows.push(["Frac water", amount(ff.water_m3, "m³")], ["Proppant", proppantText(ff)]);
  return rows.filter(([, v]) => v != null && v !== "");
}
