import React from "react";
import ColumnChart from "../charts/ColumnChart";
import { dealMarks } from "../../utils/deals";
import { ui } from "../../styles/theme";
import { BLUE, ORANGE, whole } from "../../utils/units";
import { DEAL_KEY, MONTH, monthRows, anyIn, rangeText } from "./viewHelpers";

// --- Activity: wellbores spudded, facilities bought and sold, AER releases (Alberta only), per month. Spuds also lists
// the wells the operator holds that were spudded since 2022 (/data/drilling: spud date everywhere; rig release, drill
// days and depth for BC, the only regulator that publishes them), with rig releases per month beside the spuds.
// The chart's y-axis title for each Show pick
const ACTIVITY_TITLE = { drilling: "Wells", deals: "Facilities", releases: "Releases" };

// ctx.drilling's rows as objects, in the province picked
function drillingWells(ctx) {
  const block = ctx.drilling?.wells;
  if (!block) return [];
  const list = block.rows.map(r => Object.fromEntries(block.fields.map((f, k) => [f, r[k]])));
  if (ctx.province === "All") return list;
  return list.filter(w => w.province === ctx.province);
}

// the middle value of a list of numbers (null when empty)
function median(values) {
  const sorted = values.filter(v => v != null).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const half = Math.floor(sorted.length / 2);
  if (sorted.length % 2) return sorted[half];
  return (sorted[half - 1] + sorted[half]) / 2;
}

export function activity(ctx) {
  const { rows, shown, province, opts } = ctx;
  const months = shown.map(r => r.month);
  const first = months[0];
  const last = months[months.length - 1];
  const total = key => shown.reduce((t, r) => t + (r[key] || 0), 0);
  const series = key => shown.map(r => r[key] || 0);
  const releases = province !== "SK" && province !== "BC" && anyIn(rows, "releases");

  // the spudded wells: all of them (to decide what to offer, so options don't change with the range) and those in range
  const allMonths = new Set(rows.map(r => r.month));
  const spudAll = drillingWells(ctx).filter(w => allMonths.has(w.month));
  const spudShown = spudAll.filter(w => w.month >= first && w.month <= last);
  const hasRigRelease = spudAll.some(w => w.rig_release);
  const inRange = date => date && date.slice(0, 7) >= first && date.slice(0, 7) <= last;
  const rigReleases = spudAll.filter(w => inRange(w.rig_release));
  const rigReleasesPerMonth = months.map(m => rigReleases.filter(w => w.rig_release.slice(0, 7) === m).length);
  // only BCER publishes rig releases: say so beside spuds from every province
  let rrLabel = "Rig rel.";
  let daysSub = "P50, spud to RR";
  if (province !== "BC") {
    rrLabel = "Rig rel. (BC)";
    daysSub = "P50, spud to RR (BC)";
  }

  // Show: only what the operator has in some month
  const options = [];
  if (anyIn(rows, "wells_spudded") || spudAll.length) options.push(["drilling", "Spuds"]);
  if (anyIn(rows, "facilities_acquired", "facilities_divested")) options.push(["deals", "Deals"]);
  if (releases) options.push(["releases", "Releases"]);
  // the pick, or the first option there is
  let show = options[0]?.[0] || "drilling";
  if (options.some(([key]) => key === opts.activity)) show = opts.activity;
  const deals = show === "deals";
  const drilling = show === "drilling";
  let dealLegend = [];
  if (deals && dealMarks(ctx.deals || [], months).length) dealLegend = [DEAL_KEY];
  const perMonth = key => `${(total(key) / Math.max(1, shown.length)).toFixed(1)}/mo`;
  const count = (key, label) => ({ key, label, value: ({ r }) => r[key] || 0, format: whole, digits: 0 });

  const drillingSeries = [{ key: "spud", label: "Spuds", color: BLUE, values: series("wells_spudded") }];
  if (hasRigRelease) drillingSeries.push({ key: "rr", label: rrLabel, color: ORANGE, values: rigReleasesPerMonth });
  const chart = {
    drilling: drillingSeries,
    deals: [{ key: "bought", label: "Fac. bought", color: BLUE, values: series("facilities_acquired") },
            { key: "sold", label: "Fac. sold", color: ORANGE, values: series("facilities_divested"), down: true }],
    releases: [{ key: "rel", label: "AER releases", color: BLUE, values: series("releases") }]
  }[show];

  const kpis = [{ key: "spud", label: "Spuds", value: whole(total("wells_spudded")), sub: perMonth("wells_spudded") }];
  if (hasRigRelease) {
    kpis.push({ key: "rr", label: rrLabel, value: whole(rigReleases.length), sub: rangeText(ctx) });
    const days = median(spudShown.map(w => w.drill_days));
    if (days != null) kpis.push({ key: "days", label: "Drill days", value: whole(days), sub: daysSub });
  }
  kpis.push({ key: "bought", label: "Fac. bought", value: whole(total("facilities_acquired")), sub: rangeText(ctx) },
            { key: "sold", label: "Fac. sold", value: whole(total("facilities_divested")), sub: rangeText(ctx) });
  if (releases) {
    kpis.push({ key: "rel", label: "AER releases", value: whole(total("releases")), sub: perMonth("releases") });
  }
  let controls = [];
  if (options.length > 1) controls = [{ key: "activity", label: "Show", value: show, options }];
  let legend = null;
  if (deals) legend = [{ label: "Bought", color: BLUE }, { label: "Sold", color: ORANGE }, ...dealLegend];
  if (drilling && hasRigRelease) legend = [{ label: "Spuds", color: BLUE }, { label: rrLabel, color: ORANGE }];

  // the table: Spuds lists the wells spudded in range (each opens its well on this page); the others, the months
  const monthColumns = [MONTH, count("wells_spudded", "Spuds"), count("facilities_acquired", "Fac. bought"),
    count("facilities_divested", "Fac. sold")];
  if (releases) monthColumns.push(count("releases", "AER releases"));
  let table = { file: ctx.fileFor("activity", false), rows: monthRows(shown), newestFirst: true, columns: monthColumns };
  if (drilling && spudAll.length) {
    const nameOf = new Map(spudShown.map(w => [w.id, w.name]));
    const openWell = id => {
      if (!ctx.openWell) return null;
      return <button type="button" style={ui.linkBtn} onClick={() => ctx.openWell(id, nameOf.get(id))}>Open</button>;
    };
    const wellColumns = [
      { key: "open", label: "Well", tableOnly: true, value: w => w.id, format: openWell },
      { key: "name", label: "Name", value: w => w.name },
      { key: "province", label: "Prov.", value: w => w.province },
      { key: "licence", label: "Licence", value: w => w.licence },
      { key: "spud", label: "Spud", value: w => w.spud },
      { key: "rig_release", label: "Rig rel.", value: w => w.rig_release },
      { key: "drill_days", label: "Drill days", value: w => w.drill_days, format: whole, digits: 0 },
      { key: "td_m", label: "MD (m)", value: w => w.td_m, format: whole, digits: 0 },
      { key: "direction", label: "Direction", value: w => w.direction },
      { key: "formation", label: "Formation", value: w => w.formation },
      { key: "status", label: "Status", value: w => w.status }
    ];
    table = { file: ctx.fileFor("spuds", false), rows: spudShown, newestFirst: true, columns: wellColumns };
  }
  return {
    key: "activity", label: "Activity", has: options.length > 0,
    rail: { value: whole(total("wells_spudded")), sub: "spuds", trend: series("wells_spudded") },
    kpis,
    controls,
    legend,
    render: height => {
      let marks = [];
      if (deals) marks = dealMarks(ctx.deals, months);
      return <ColumnChart months={months} height={height} series={chart} yTitle={ACTIVITY_TITLE[show]} marks={marks} />;
    },
    table
  };
}
