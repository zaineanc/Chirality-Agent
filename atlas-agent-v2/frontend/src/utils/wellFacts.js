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
  if (ff.disclosures > 1) filed = `${ff.disclosures} jobs · ${span(ff.first, ff.last)}`;
  else if (ff.first) filed = span(ff.first, ff.last);
  let perStage = null;
  if (ff.stages && ff.proppant_t != null) perStage = amount(ff.proppant_t / ff.stages, "t", 1);
  return [["Frac dates", filed], ["Frac water", amount(ff.water_m3, "m³")], ["Proppant", proppantText(ff)],
          ["Stages (disclosed)", amount(ff.stages)], ["Proppant/stage", perStage]]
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

// BC's casing string types, as an operator names them
const CASING = { COND: "Conductor", SURF: "Surface", INTR: "Intermediate", PROD: "Production", LINE: "Liner", TUBE: "Tubing" };

// "UNC" is uncemented (BCER's code list doesn't define it); "C 50 t" stays as filed
function cementText(cement) {
  if (!cement) return null;
  return cement.split("; ").map(c => {
    if (c === "UNC") return "uncemented";
    return c;
  }).join(", ");
}

// "114.3 mm L80 · 1,135–2,303 m · uncemented": a string's size, grade, its depth (a liner: top to shoe) and cement
function stringText(s) {
  const parts = [];
  if (s.size_mm != null) parts.push([amount(s.size_mm, "mm", 1), s.grade].filter(Boolean).join(" "));
  if (s.liner_top_md != null && s.shoe_md != null) parts.push(`${amount(s.liner_top_md)}–${amount(s.shoe_md, "m")}`);
  else if (s.shoe_md != null) parts.push(`to ${amount(s.shoe_md, "m")}`);
  const cement = cementText(s.cement);
  if (cement) parts.push(cement);
  return parts.join(" · ");
}

// A BC well's casing program, one row per string, shallowest first ("Production 2", when a type repeats)
export function casingRows(strings) {
  if (!strings) return [];
  const seen = {};
  return strings.map(s => {
    seen[s.type] = (seen[s.type] || 0) + 1;
    let label = CASING[s.type] || s.type || "String";
    if (seen[s.type] > 1) label = `${label} ${seen[s.type]}`;
    return [label, stringText(s)];
  }).filter(([, v]) => v);
}

// The string a well produces through, for the Details panel: its liner when it ran one, else its deepest production
// casing ("Liner 114.3 mm, 1,135–2,303 m")
function casingBrief(strings) {
  if (!strings || !strings.length) return null;
  const liners = strings.filter(s => s.type === "LINE");
  if (liners.length) return `Liner ${stringText(liners[liners.length - 1])}`;
  const prod = strings.filter(s => s.type === "PROD");
  if (prod.length) return stringText(prod[prod.length - 1]);
  return null;
}

// The Details panel's few: drilled (spud, days), MD, rig, target, stages · treated, casing (BC), then frac water and
// proppant
export function briefRows(f, ff, casings) {
  let rows = [];
  if (f) {
    rows = [["Drilled", drilled(f)], ["MD", amount(f.td_m, "m")], ["Rig", f.rig], ["Target", target(f)],
            ["Stages", stagesText(f)]];
  }
  rows.push(["Casing", casingBrief(casings)]);
  if (ff) {
    rows.push(["Frac dates", span(ff.first, ff.last)], ["Frac water", amount(ff.water_m3, "m³")],
              ["Proppant", proppantText(ff)]);
  }
  return rows.filter(([, v]) => v != null && v !== "");
}
