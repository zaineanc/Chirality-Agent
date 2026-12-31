import React from "react";
import { monthLabel } from "../../charts/TimeSeriesChart";
import { BLUE, ORANGE, BBL_PER_M3, pctChange } from "../../../utils/units";
import { BOE_D } from "../../../utils/rate";
import { drillingRows, completionRows, fluidRows, casingRows } from "../../../utils/wellFacts";
import WellChemicals from "../WellChemicals";
import { ui } from "../../../styles/theme";
import { num } from "../format";
import { statusLabel, FilesSection, productionCharts, sum, peak, Rows, List } from "./parts";
import { daysIn } from "../../../utils/rate";
import { anyValue } from "../../../utils/rows";
import { s } from "./styles";

// The More details window's content for one well or one facility (from its /map/detail)
export function wellView(d) {
  const p = d.production || {};
  const months = p.months || [];
  let charts = [];
  if (months.length) {
    charts = productionCharts({ months, oil: p.oil_m3, cond: p.cond_m3, gas: p.gas_e3m3, water: p.water_m3,
                                boe: p.boe_day });
  }
  const boe = p.boe_day || [];
  const top = peak(boe, months);
  const producing = anyValue(boe);
  const liquids = (sum(p.oil_m3) + sum(p.cond_m3)) * BBL_PER_M3;
  let latestLabel = "Prod.";
  if (months.length) latestLabel = `Prod. · ${monthLabel(months[months.length - 1])}`;
  let latest = null;
  if (boe.length) latest = num(boe[boe.length - 1], 1);
  let peakValue = null;
  let peakSub = null;
  if (top) {
    peakValue = num(top.value, 1);
    peakSub = `${BOE_D} · ${monthLabel(top.month)}`;
  }
  // the facts: the status with its fluid, Alberta's "inactive" or BC's "dormant" date, the fracs
  let status = String(statusLabel[d.status] || d.status);
  if (d.fluid) status = `${status} (${d.fluid})`;
  let dormantLabel = "Dormant since";
  if (d.dormant?.kind === "AB inactive") dormantLabel = "Inactive since";
  let fractured = null;
  if (d.fracs) {
    let noun = "frac";
    if (d.fracs > 1) noun = "fracs";
    fractured = `${d.fracs} ${noun} since 2022`;
  }
  return {
    kpis: [
      { key: "latest", label: latestLabel, value: latest, unit: BOE_D, hide: !producing },
      { key: "avg", label: "12-mo", value: num(d.boe_day_12m, 1), unit: BOE_D,
        hide: !producing || d.boe_day_12m == null },
      { key: "peak", label: "Peak", value: peakValue, sub: peakSub, hide: !producing },
      { key: "gas", label: "Gas since 2022", value: num(sum(p.gas_e3m3)), unit: "10³m³", hide: !sum(p.gas_e3m3) },
      { key: "liquids", label: "Oil+cond. since 2022", value: num(liquids), unit: "bbl", hide: !liquids },
      { key: "water", label: "Water since 2022", value: num(sum(p.water_m3)), unit: "m³", hide: !sum(p.water_m3) }
    ],
    charts,
    chartsEmpty: "No production reported for this well since 2022.",
    sections: [
      { title: "Well", render: () => <Rows rows={[
        ["Status", status], ["Field", d.field],
        ["Formations", d.formations?.join(", ")], ["Location", d.location], ["Group", d.group],
        ["Spud", d.spud_dates?.join(", ")], [dormantLabel, d.dormant?.dormancy_date],
        ["Fractured", fractured],
        ...Object.entries(d.injection || {}).map(([k, v]) => [k.replace("_", " "), num(v)])]} /> },
      // BC's drilling and completion facts; every page of a well's window is always there, saying when it has nothing
      // (the user's choice, 2026-12-02, an exception to "no data, no option")
      { title: "Drilling", page: "Drilling", size: drillingRows(d.drilling).length,
        empty: "No drilling data for this well.", render: () => <Rows rows={drillingRows(d.drilling)} /> },
      { title: "Casing", page: "Drilling", size: casingRows(d.casings).length,
        empty: "No casing data for this well.", render: () => <Rows rows={casingRows(d.casings)} /> },
      { title: "Completion & results", page: "Drilling", size: completionRows(d.drilling).length + fluidRows(d.frac_fluids).length,
        empty: "No completion data for this well.",
        render: () => <Rows rows={[...completionRows(d.drilling), ...fluidRows(d.frac_fluids)]} /> },
      // every ingredient of its frac disclosures (AB and BC); always there for a well, saying so when it has none (the
      // user's choice, 2026-11-30, an exception to "no data, no option")
      { title: "Frac chemicals", page: "Chemicals", size: 1, bare: true,
        render: () => <WellChemicals rows={d.chemicals} licence={d.licence} jobs={d.frac_jobs} /> },
      { title: "Site facilities", page: "Nearby", size: d.facilities.length, empty: "No facilities at this well's site.",
        render: onOpen => <List items={d.facilities.map(f => (
        <button type="button" style={s.link} onClick={() => onOpen("facility", f.id)}>{f.name || f.id} ({f.id})</button>))} /> },
      { title: "Incidents ≤1 km", page: "Nearby", size: d.incidents_nearby.length, empty: "No incidents within 1 km.",
        render: onOpen => <List items={d.incidents_nearby.map(i => (
        <button type="button" style={s.link} onClick={() => onOpen("incident", i.id)}>
          {i.date} · {i.product || "Incident"} · {i.km} km</button>))} /> },
      { title: "Shared files", page: "Files", size: 1, render: () => <FilesSection wellId={d.id} /> }
    ]
  };
}

// an operator period's end (" – 2024-05"), or " – now" while it lasts
const periodEnd = o => {
  if (o.end) return ` – ${o.end}`;
  return " – now";
};

export function facilityView(d) {
  const p = d.production || {};
  const months = p.months || [];
  const charts = [];
  if (months.length) {
    const prod = productionCharts({ months, oil: p.prod_oil, cond: p.prod_cond, gas: p.prod_gas, water: p.prod_water });
    charts.push(...prod);
    if (p.flare_gas || p.vent_gas) {
      const perDay = v => (v || months.map(() => 0)).map((x, i) => x / daysIn(months[i]));
      // a line with nothing in any month (no venting reported, say) is left out
      charts.push({ key: "flare", label: "Flared+vented", unit: "10³m³/d", months, format: v => num(v, 2),
        series: [{ key: "flare", label: "Flared", color: BLUE, values: perDay(p.flare_gas) },
                 { key: "vent", label: "Vented", color: ORANGE, values: perDay(p.vent_gas) }].filter(x => anyValue(x.values)) });
    }
  }
  // operator changes on the chart: each period after the first starts with a new operator
  const at = new Map(months.map((m, i) => [m, i]));
  const ops = d.operators || [];
  const marks = ops.slice(1).filter(o => at.has(o.start)).map((o, k) => ({ i: at.get(o.start), kind: "change",
    lines: [`${ops[k].name || ops[k].operator} → ${o.name || o.operator}`] }));
  const gas = p.prod_gas || [];
  const last = months.length - 1;
  let gasLabel = "Gas";
  if (months.length) gasLabel = `Gas · ${monthLabel(months[last])}`;
  let gasLatest = null;
  if (gas.length) gasLatest = num(gas[last] / daysIn(months[last]), 1);
  // YoY needs a month a year before the last
  let gasYear = null;
  if (gas.length > 12) gasYear = pctChange(gas[last], gas[last - 12]);
  let opsSince = null;
  if (ops.length) opsSince = `since ${ops[0].start}`;
  return {
    kpis: [
      { key: "gas", label: gasLabel, value: gasLatest, unit: "10³m³/d", hide: !anyValue(gas) },
      { key: "gasyear", label: "Gas YoY", change: { pct: gasYear }, hide: !anyValue(gas) },
      { key: "flare", label: "Flared since 2022", value: num(sum(p.flare_gas), 1), unit: "10³m³", hide: !sum(p.flare_gas) },
      { key: "ops", label: "Operators", value: num(ops.length), sub: opsSince, hide: !ops.length }
    ],
    charts, marks,
    sections: [
      { title: "Facility", render: () => <Rows rows={[["Type", d.type], ["Status", d.status], ["Location", d.location],
                                                      ["Precision", d.precision]]} /> },
      { title: "Op. history", page: "History", size: ops.length, render: () => <List items={ops.slice().reverse().map(o => (
        <><span style={s.grow}>{o.name || o.operator}</span><span style={ui.muted}>{o.start}{periodEnd(o)}</span></>))} /> },
      { title: "Site wells", page: "History", size: d.wells.length, render: onOpen => <List items={d.wells.map(w => (
        <button type="button" style={s.link} onClick={() => onOpen("well", w.id)}>{w.name || w.id} (WA {w.id})</button>))} /> }
    ]
  };
}
