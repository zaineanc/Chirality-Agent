import React, { useState } from "react";
import { monthLabel } from "../../charts/TimeSeriesChart";
import { BBL_PER_M3, pctChange } from "../../../utils/units";
import { STATUS, markStyle } from "../../../constants/map";
import { BOE_D } from "../../../utils/rate";
import AlignedChart from "../../home/AlignedChart";
import { FigureTable, PlaceLine, Legend as SideLegend, figureRows, alignedMeasures, alignedSides, alignedUnit, sideTitle, MEASURES } from "../../home/compareFigures";
import { ui, styleIf } from "../../../styles/theme";
import { num } from "../format";
import { statusLabel, NARROW, useSize, List } from "./parts";
import { daysIn } from "../../../utils/rate";
import { anyValue } from "../../../utils/rows";
import { s } from "./styles";

// Compare's window: the two operators' wells as the map shows them (/map/compare with details), side by side: each
// measure's chart with both lines, a table of figures beside it, then each one's wells by status, largest wells and
// formations. The months end at the last one either reported (BC's newest month can still be all zeros).
export function compareView(x, operators) {
  const g = x.groups;
  const reported = i => g.some(o => o.monthly.boe_day[i] > 0 || o.monthly.water_m3_day[i] > 0);
  let end = x.months.length - 1;
  while (end >= 0 && !reported(end)) end--;
  const months = x.months.slice(0, end + 1);
  const cut = v => v.slice(0, end + 1);
  const ops = operators.map((o, k) => ({ ...o, m: g[k].monthly, d: g[k] }));
  const line = (o, values) => ({ key: o.name, label: o.name, color: o.colour, shape: o.shape, values: cut(values) });
  const both = f => ops.map(o => line(o, f(o.m)));
  // boe/d per reporting well (none in a month without one)
  const perWell = m => m.boe_day.map((v, i) => {
    if (m.wells_reporting[i]) return v / m.wells_reporting[i];
    return null;
  });
  let charts = [];
  if (months.length) {
    charts = [
      { key: "boe", label: "Production", unit: BOE_D, months, series: both(m => m.boe_day) },
      { key: "perwell", label: "Per well", unit: BOE_D, months, format: v => num(v, 1), series: both(perWell) },
      { key: "liquids", label: "Liquids", unit: "bbl/d", months,
        series: both(m => m.oil_bbl_day.map((v, i) => v + m.cond_bbl_day[i])) },
      { key: "gas", label: "Gas", unit: "10³m³/d", months, format: v => num(v, 1),
        series: both(m => m.gas_e3m3_day) },
      { key: "water", label: "Water", unit: "m³/d", months, format: v => num(v, 1),
        series: both(m => m.water_m3_day) },
      { key: "wells", label: "Wells reporting", unit: "wells", months, series: both(m => m.wells_reporting) }
    ];
  }
  const last = months.length - 1, year = last - 12;
  // the last 12 months: shares from totals (per day × days), so months of different lengths weigh right
  const recent = months.map((mo, i) => [i, daysIn(mo)]).slice(-12);
  const total = (m, f) => recent.reduce((t, [i, days]) => t + f(m, i) * days, 0);
  const figures = ops.map(o => {
    const m = o.m;
    const boe = total(m, (mm, i) => mm.boe_day[i]), liquids = total(m, (mm, i) => mm.oil_bbl_day[i] + mm.cond_bbl_day[i]);
    const water = total(m, (mm, i) => mm.water_m3_day[i]);
    // each figure stays null without the months it needs
    const figure = { latest: null, year: null, avg: null, perWell: null, liquids: null, cut: null,
                     wells: o.d.wells, reporting: null };
    if (last >= 0) {
      figure.latest = m.boe_day[last];
      figure.reporting = m.wells_reporting[last];
      if (m.wells_reporting[last]) figure.perWell = m.boe_day[last] / m.wells_reporting[last];
    }
    if (year >= 0) figure.year = pctChange(m.boe_day[last], m.boe_day[year]);
    if (recent.length) figure.avg = boe / recent.reduce((t, [, days]) => t + days, 0);
    if (boe > 0) figure.liquids = (liquids / boe) * 100;
    // water cut on volumes: liquids back to m³
    const liquidsM3 = liquids / BBL_PER_M3;
    if (water + liquidsM3 > 0) figure.cut = (water / (water + liquidsM3)) * 100;
    return figure;
  });
  // a missing figure shows as a dash; a share has one decimal under 10 %
  const pct = v => {
    if (v == null) return "—";
    if (v < 10) return `${v.toFixed(1)}%`;
    return `${v.toFixed(0)}%`;
  };
  const change = v => {
    if (v == null) return "—";
    let sign = "";
    if (v > 0) sign = "+";
    return `${sign}${v.toFixed(1)}%`;
  };
  let at = "";
  if (last >= 0) at = monthLabel(months[last]);
  const rows = [
    [`Prod. · ${at}`, BOE_D, f => num(f.latest)], ["YoY", null, f => change(f.year)],
    ["12-mo", BOE_D, f => num(f.avg)], [`Per well · ${at}`, BOE_D, f => num(f.perWell, 1)]
  ];
  // the liquids and water rows only when either operator has some
  if (ops.some(o => anyValue(o.m.oil_bbl_day) || anyValue(o.m.cond_bbl_day))) {
    rows.push(["Liquids", "% of boe, 12-mo", f => pct(f.liquids)]);
  }
  if (ops.some(o => anyValue(o.m.water_m3_day))) rows.push(["WC", "12-mo", f => pct(f.cut)]);
  rows.push(["Wells", null, f => num(f.wells)], [`Reporting · ${at}`, null, f => num(f.reporting)]);
  // a side compared on its picked wells lists them with their own figures (Wells page)
  const pickedList = o => {
    if (o.d.scope !== "picked") return [];
    return o.d.list || [];
  };
  let scopeNote = "map wells";
  if (ops.some(o => o.d.scope === "picked")) scopeNote = "picked wells";
  // Aligned (by producing month) only when either side has wells with a known start
  const pages = [];
  if (g.some(o => o.aligned)) {
    pages.push({ key: "aligned", label: "Aligned", render: () => <AlignedPage x={x} operators={operators} /> });
  }
  return {
    sub: `${ops.map(o => o.name).join(" vs ")} · ${scopeNote}`,
    pages,
    chartsLabel: "Calendar",
    kpis: ops.flatMap((o, k) => [
      { key: `boe${k}`, label: `${o.name} · ${at}`, value: num(figures[k].latest), unit: BOE_D },
      { key: `year${k}`, label: "YoY", change: { pct: figures[k].year } }
    ]),
    charts,
    sections: [
      { title: "Side by side", render: () => (
        <table className="atlas-table" style={s.compare}>
          <thead><tr><th style={s.compareTh} />{ops.map(o => (
            <th key={o.name} style={{ ...s.compareTh, textAlign: "right" }} aria-label={o.name}>
              <span style={markStyle(o.shape, o.colour, 10)} /></th>))}</tr></thead>
          <tbody>{rows.map(([label, sub, f]) => (
            <tr key={label}>
              <td style={s.compareTd}><span style={{ display: "block" }}>{label}</span>{sub && <span style={s.subLine}>{sub}</span>}</td>
              {figures.map((fig, k) => <td key={k} style={{ ...s.compareTd, ...s.value }}>{f(fig)}</td>)}
            </tr>))}</tbody>
        </table>) },
      // one Wells page: a compact column per operator (statuses, formations, then its picked or largest wells)
      ...ops.map(o => ({ title: o.name, page: "Wells", size: 1, split: o.name.split(" ")[0],
                         render: onOpen => <OperatorWells o={o} picked={pickedList(o)} onOpen={onOpen} /> }))
    ]
  };
}

// Compare's Aligned page: by producing month, each side's median well and P10-P90 band (or its wells' lines) filling
// the page, beside the per-well figures with B's difference from A and a single well's place among the other side
function AlignedPage({ x, operators }) {
  const [chosen, setMeasure] = useState("boe");
  const [setPlot, plot] = useSize();
  const [setPage, pageSize] = useSize();
  const groups = x.groups;
  // a narrow window stacks the chart over the figures, and the page scrolls
  let layout = s.alignedPage;
  if (pageSize.w > 0 && pageSize.w < NARROW) layout = { ...s.alignedPage, ...s.alignedStacked };
  const has = alignedMeasures(groups);
  let measure = "boe";
  if (has.includes(chosen)) measure = chosen;
  const unit = alignedUnit(measure);
  return (
    <div ref={setPage} style={layout}>
      <section style={s.chartCard}>
        <div style={s.chartHead}>
          <span style={s.sectionTitle}>Producing month</span>
          {has.length > 1 && (
            <span style={s.headRight} role="group" aria-label="Show">
              {MEASURES.filter(([k]) => has.includes(k)).map(([k, label]) => (
                <button key={k} type="button" aria-pressed={measure === k} onClick={() => setMeasure(k)}
                  style={styleIf({ ...ui.chip, padding: "3px 10px" }, measure === k, ui.chipOn)}>{label}</button>
              ))}
            </span>
          )}
        </div>
        <SideLegend sides={operators.map((op, i) => ({ ...op, title: sideTitle(op, groups[i]) }))} />
        <div ref={setPlot} style={s.plot}>
          {plot.h > 80 && <AlignedChart sides={alignedSides(groups, operators, measure)} unit={unit}
            yTitle={`Prod. (${unit})`} height={plot.h} />}
        </div>
      </section>
      <section style={s.section}>
        <h3 style={s.sectionTitle}>Per well · P50</h3>
        <div style={s.alignedSide}>
          <FigureTable operators={operators} rows={figureRows(groups)} delta />
          <PlaceLine place={x.place} operators={operators} groups={groups} />
        </div>
      </section>
    </div>
  );
}

// One operator's column on Compare's Wells page: its wells by status in one line, its formations (12-mo boe share,
// top FORMATIONS_SHOWN), then its picked wells (with their own figures) or else its largest wells, paged to fit
const FORMATIONS_SHOWN = 4;
function OperatorWells({ o, picked, onOpen }) {
  const statuses = STATUS.filter(([k]) => o.d.by_status?.[k]);
  const formations = (o.d.formations || []).slice(0, FORMATIONS_SHOWN);
  let wells = <List rowHeight={40} empty="No prod." items={(o.d.top_wells || []).map(([id, name, status, boe]) => (
    <><span style={s.stackCell}>
        <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
        <span style={s.subLine}>{statusLabel[status] || status}</span>
      </span>
      <span style={s.value}>{num(boe, 1)} {BOE_D}</span></>))} />;
  let wellsTitle = "Top wells";
  if (picked.length) {
    wellsTitle = `Picked · ${num(picked.length)}`;
    wells = <List rowHeight={40} items={picked.map(([id, name, status, first, , ip3, cum12]) => (
      <><span style={s.stackCell}>
          <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
          <span style={s.subLine}>{wellLine(status, first)}</span>
        </span>
        <span style={{ ...s.stackCell, alignItems: "flex-end" }}>
          <span style={s.value}>{wellFigure(ip3, v => `${num(v)} ${BOE_D}`, "3-mo")}</span>
          <span style={s.subLine}>{wellFigure(cum12, v => `${(v / 1000).toFixed(1)} Mboe`, "12-mo")}</span>
        </span></>))} />;
  }
  return (
    <div style={s.opWells}>
      {statuses.length > 0 && (
        <div style={s.statusLine}>
          {statuses.map(([k, label, c]) => (
            <span key={k} style={s.statusItem}><span style={{ ...s.dot, background: c }} aria-hidden="true" />{label}
              <b style={s.statusCount}>{num(o.d.by_status[k])}</b></span>
          ))}
        </div>
      )}
      {formations.length > 0 && (
        <div style={s.miniBlock}>
          <span style={s.miniTitle}>Formations · 12-mo</span>
          {formations.map(([name, share]) => {
            let shown = (share * 100).toFixed(0);
            if (share < 0.01) shown = "<1";
            return (
              <div key={name} style={s.miniRow}>
                <span style={s.shareLabel} title={name}>{name}</span>
                <span style={s.shareTrack}><span style={{ ...s.shareBar, width: `${Math.max(1, Math.min(100, share * 100))}%` }} /></span>
                <span style={s.value}>{shown}%</span>
              </div>
            );
          })}
        </div>
      )}
      <span style={s.miniTitle}>{wellsTitle}</span>
      {wells}
    </div>
  );
}
// A picked well's status and first producing month ("Producing · on Mar 2024"; older wells: no month)
function wellLine(status, first) {
  const parts = [statusLabel[status] || status];
  if (first) parts.push(`on ${monthLabel(first)}`);
  return parts.filter(Boolean).join(" · ");
}

// "3-mo 412 avg boe/d", or "3-mo —" without it
function wellFigure(value, format, label) {
  if (value == null) return `${label} —`;
  return `${label} ${format(value)}`;
}
