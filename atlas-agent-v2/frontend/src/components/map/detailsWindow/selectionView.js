import React from "react";
import { monthLabel } from "../../charts/TimeSeriesChart";
import { BLUE, AQUA, ORANGE, TOTAL, BBL_PER_M3, BOE_PER_E3M3, pctChange } from "../../../utils/units";
import { STATUS } from "../../../constants/map";
import { DEAL_FACILITIES } from "../../../utils/deals";
import { BOE_D } from "../../../utils/rate";
import { ui } from "../../../styles/theme";
import { num } from "../format";
import { anyValue } from "../../../utils/rows";
import { statusLabel, onlyOne, Rows, List, PIPELINE_STATUS_NAME, Bars, Shares } from "./parts";
import { s } from "./styles";

// The More details window's content for a selection (POST /map/selection/details)
// an incident's volume ("12.5 m³"), or nothing when none is reported
const volumeText = i => {
  if (i.volume_m3 == null) return "";
  return `${num(i.volume_m3, 1)} m³`;
};

export function selectionView(result, x) {
  const t = result?.totals || {};
  // older answers (a backend before the liability block) have none: an empty one hides the page
  const liability = x.liability || { wells: 0, by_operator: [], oldest: [] };
  const m = x.monthly;
  const months = m.months;
  const last = months.length - 1;
  const liquids = (m.oil_bbl_day[last] || 0) + (m.cond_bbl_day[last] || 0);
  const water = (m.water_m3_day[last] || 0) * BBL_PER_M3;
  const producing = anyValue(m.boe_day);
  const byStatus = STATUS.filter(([k]) => t.by_status?.[k]);
  const charts = [];
  if (months.length) {
    charts.push({ key: "boe", label: "Production", unit: BOE_D, months, series: onlyOne([
      { key: "total", label: "Total", color: TOTAL, values: m.boe_day },
      { key: "oil", label: "Oil", color: BLUE, values: m.oil_bbl_day },
      { key: "cond", label: "Condensate", color: AQUA, values: m.cond_bbl_day },
      { key: "gas", label: "Gas (boe)", color: ORANGE, values: m.gas_e3m3_day.map(v => v * BOE_PER_E3M3) }
    ].filter(s => s.key === "total" || s.values.some(v => v > 0.5))) });
    // the operators' shares only when the selection has more than one
    if (x.operators_monthly.length > 1) charts.push(operatorChart(x.operators_monthly, m));
    charts.push(
      { key: "water", label: "Water", unit: "m³/d", months, format: v => num(v, 1),
        series: [{ key: "water", label: "Water", color: BLUE, values: m.water_m3_day }] },
      { key: "wells", label: "Wells reporting", unit: "wells", months, columns: true,
        series: [{ key: "wells", label: "Wells reporting", color: BLUE, values: m.wells_reporting }] }
    );
  }
  // operator changes on the chart: those of 10+ facilities (all of them when there are none), listed per month
  const at = new Map(months.map((mo, i) => [mo, i]));
  const byMonth = new Map();
  const big = x.moves.filter(mv => mv.facilities >= DEAL_FACILITIES);
  let marked = x.moves;
  if (big.length) marked = big;
  for (const mv of marked) {
    if (!at.has(mv.month)) continue;
    const mark = byMonth.get(mv.month) || { i: at.get(mv.month), kind: "change", lines: [] };
    let noun = "facilities";
    if (mv.facilities === 1) noun = "facility";
    mark.lines.push(`${mv.from_name || mv.from} → ${mv.to_name || mv.to}: ${num(mv.facilities)} ${noun}`);
    byMonth.set(mv.month, mark);
  }
  let latestLabel = "Prod.";
  if (months.length) latestLabel = `Prod. · ${monthLabel(months[last])}`;
  // YoY needs a month a year before the last
  let yearPct = null;
  let yearSub = null;
  if (last >= 12) {
    yearPct = pctChange(m.boe_day[last], m.boe_day[last - 12]);
    yearSub = `${num(m.boe_day[last - 12])} ${BOE_D} · ${monthLabel(months[last - 12])}`;
  }
  let cut = null;
  if (water + liquids > 0) cut = `${((water / (water + liquids)) * 100).toFixed(0)}%`;
  return {
    sub: [t.wells != null && `${num(t.wells)} wells`, t.facilities != null && `${num(t.facilities)} facilities`]
      .filter(Boolean).join(" · "),
    kpis: [
      { key: "boe", label: latestLabel, value: num(m.boe_day[last]), unit: BOE_D, hide: !producing },
      { key: "year", label: "YoY", change: { pct: yearPct }, sub: yearSub, hide: !producing },
      { key: "wells", label: "Wells", value: num(t.wells), sub: `${num(t.by_status?.producing || 0)} producing`, hide: !t.wells },
      { key: "cut", label: "WC", value: cut, hide: !(water + liquids > 0) },
      { key: "inc", label: "Incidents 5-yr", value: num(t.incidents_5y), hide: !t.incidents_5y },
      { key: "moves", label: "Op. changes", value: num(t.moves_since_2022), hide: !t.moves_since_2022 }
    ],
    charts, marks: [...byMonth.values()],
    sections: [
      // the breakdowns as charts: the wells (formation, fluid, direction), then the facilities and pipelines
      { title: "Wells by formation", page: "Mix", size: (x.wells_by_formation || []).length,
        render: () => <Bars list={x.wells_by_formation} unit="wells" /> },
      { title: "Wells by fluid", page: "Mix", size: (x.wells_by_fluid || []).length,
        render: () => <Bars list={x.wells_by_fluid} unit="wells" /> },
      { title: "Wells by direction", page: "Mix", size: (x.wells_by_direction || []).length,
        render: () => <Bars list={x.wells_by_direction} unit="wells" /> },
      { title: "Fac. by type", page: "Fac./pipelines", size: x.facilities_by_type.length,
        render: () => <Bars list={x.facilities_by_type} unit="fac." /> },
      { title: "Pipelines by type, km", page: "Fac./pipelines", size: (result?.pipelines || []).length,
        render: () => <Bars list={result.pipelines} unit="km" digits={1} /> },
      { title: "Pipelines by status, km", page: "Fac./pipelines", size: (x.pipelines_by_status || []).length,
        render: () => <Bars list={x.pipelines_by_status} unit="km" digits={1} names={PIPELINE_STATUS_NAME} /> },
      { title: "Ops · boe share, 12-mo", page: "Ops/formations", size: (result?.operators || []).length, render: () => (
        <Shares items={(result?.operators || []).map(([ba, name, share]) => ({ key: ba, label: name, share }))} />) },
      { title: "Formations, 12-mo", page: "Ops/formations", size: x.formations.length, render: () => (
        <Shares empty="No formation." items={x.formations.map(([name, share]) => ({ key: name, label: name, share }))} />) },
      { title: "Top wells", page: "Wells", size: x.top_wells.length, render: onOpen => <List rowHeight={40} items={x.top_wells.map(([id, name, op, status, boe]) => (
        <><span style={s.stackCell}>
            <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
            <span style={s.subLine}>{op} · {statusLabel[status] || status}</span>
          </span>
          <span style={s.value}>{num(boe, 1)} {BOE_D}</span></>))} /> },
      { title: "Wells by status", page: "Wells", size: byStatus.length, render: () => <List items={byStatus.map(([k, label, c]) => (
        <><span style={{ ...s.dot, background: c }} aria-hidden="true" /><span style={s.grow}>{label}</span>
          <span style={s.value}>{num(t.by_status[k])}</span></>))} /> },
      { title: "Incidents 5-yr", page: "Incidents", size: x.incidents.length, render: onOpen => <List items={x.incidents.map(i => (
        <><button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("incident", i.id)}>
          {i.date} · {i.product || "Incident"}</button>
          <span style={ui.muted}>{volumeText(i)}</span></>))} /> },
      // inactive (AB) and dormant (BC) wells in the selection: the liability side of an acquisition
      { title: "Inactive & dormant", page: "Liability", size: liability.wells, render: () => <Rows rows={liabilityRows(liability)} /> },
      { title: "Held by", page: "Liability", size: liability.by_operator.length, render: () => <List items={liability.by_operator.map(([name, n]) => (
        <><span style={s.grow}>{name}</span><span style={s.value}>{num(n)}</span></>))} /> },
      { title: "Longest inactive", page: "Liability", size: liability.oldest.length, render: onOpen => <List rowHeight={40} items={liability.oldest.map(([id, name, op, since, kind, status]) => (
        <><span style={s.stackCell}>
            <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name}</button>
            <span style={s.subLine}>{op}</span>
          </span>
          <span style={{ ...s.stackCell, alignItems: "flex-end" }}>
            <span style={s.value}>{since || "—"}</span>
            <span style={s.subLine}>{inactiveNote(kind, status)}</span>
          </span></>))} /> },
      { title: "Op. changes since 2022", page: "Op. changes", size: x.moves.length, render: () => <List items={x.moves.slice().reverse().map(mv => (
        <><span style={s.grow}>{mv.from_name || mv.from} → {mv.to_name || mv.to}</span>
          <span style={ui.muted}>{monthLabel(mv.month)} · {num(mv.facilities)}</span></>))} /> }
    ]
  };
}
// The selection's inactive and dormant wells in figures: how many (Alberta's, its non-compliant ones, BC's), and how
// long they have been inactive
function liabilityRows(l) {
  const rows = [["Wells", num(l.wells)]];
  if (l.ab_inactive) rows.push(["AB inactive", num(l.ab_inactive)]);
  if (l.ab_non_compliant) rows.push(["AB non-compliant", num(l.ab_non_compliant)]);
  if (l.bc_dormant) rows.push(["BC dormant", num(l.bc_dormant)]);
  if (l.median_years != null) rows.push(["Median years inactive", num(l.median_years, 1)]);
  if (l.over_10_years) rows.push(["Inactive 10+ yrs", num(l.over_10_years)]);
  return rows;
}

// "AB · Non Compliant" / "BC dormant": a listed well's kind, with Alberta's compliance
function inactiveNote(kind, status) {
  if (kind === "AB inactive") {
    if (status) return `AB · ${status}`;
    return "AB inactive";
  }
  return kind;
}


// The largest operators' boe/day: the top 3 in the validated colours, everyone else together as "Other"
function operatorChart(ops, m) {
  const colours = [BLUE, AQUA, ORANGE];
  const top = ops.slice(0, 3);
  const other = m.boe_day.map((v, i) => Math.max(0, v - top.reduce((t, o) => t + o.boe_day[i], 0)));
  const series = top.map((o, k) => ({ key: o.operator, label: o.name, color: colours[k], values: o.boe_day }));
  if (other.some(v => v > 0.5)) series.push({ key: "other", label: "Other", color: TOTAL, values: other });
  return { key: "operators", label: "By operator", unit: BOE_D, months: m.months, series };
}
