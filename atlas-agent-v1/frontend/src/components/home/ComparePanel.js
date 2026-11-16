import React, { useEffect, useMemo, useState } from "react";
import TimeSeriesChart, { monthLabel } from "../data/TimeSeriesChart";
import { postMapCompare } from "../../api/client";
import { BBL_PER_M3, whole, compact, signedPct, pctChange, changeColor } from "../data/units";
import { markStyle } from "../../constants/map";
import { Maximize2 } from "lucide-react";
import Icon from "../common/Icon";
import { C, ui } from "../../styles/theme";

// Home's Compare panel: two operators' production side by side, from the wells the map shows for each (the map's
// province, formation, field, well statuses and wells layer: /map/compare), so it always agrees with the map, the
// selection and the table. The wells' own volumes, as in the selection (not facility totals or the whole group's
// reported series of Operator Data). A measure and a range to pick, one chart, a few figures for each.
//   operators: [{ name, colour, shape }] (two, or [] while fewer are picked); query: the map's filters
//   ({ target, statuses, province, formation, field, layers }); rate: "day" | "month"; picker: the operator picker
//   shown while fewer than two are picked (the same operators as Filters); onMore: opens the More details window
const MEASURES = [["boe", "Total (boe)", "boe"], ["liquids", "Liquids", "bbl"], ["gas", "Gas", "10³m³"], ["water", "Water", "m³"]];
const RANGES = [["12", "1 year", 12], ["36", "3 years", 36], ["all", "All", null]];
const daysIn = m => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();
const share = (part, total) => (total > 0 ? (part / total) * 100 : null);

export default function ComparePanel({ operators, picked = [], query, rate, dataVersion, picker, onMore }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [chosenMeasure, setMeasure] = useState("boe");
  const [range, setRange] = useState("36");
  const key = JSON.stringify(query);
  const ready = operators.length === 2;

  useEffect(() => {
    if (!ready) return;
    let current = true;
    setData(null);
    setError(null);
    postMapCompare(query)
      .then(d => { if (current) setData(d); })
      .catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [key, ready, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  // per month and operator, per day: boe, liquids (bbl), gas, water; the months end at the last one with any volume
  // (BC's newest month can still be all zeros)
  const view = useMemo(() => {
    if (!data) return null;
    const per = data.groups.map(g => {
      const m = g.monthly;
      return data.months.map((_, i) => ({ boe: m.boe_day[i], liquids: m.oil_bbl_day[i] + m.cond_bbl_day[i],
                                          gas: m.gas_e3m3_day[i], water: m.water_m3_day[i], reporting: m.wells_reporting[i] }));
    });
    const reported = i => per.some(p => p[i].boe > 0 || p[i].water > 0);
    let last = data.months.length - 1;
    while (last >= 0 && !reported(last)) last--;
    const all = data.months.slice(0, last + 1);
    const count = RANGES.find(([k]) => k === range)[2];
    const from = count ? Math.max(0, all.length - count) : 0;
    // the measures either operator has any volume of, over all its months (Total always)
    const has = new Set(MEASURES.map(([k]) => k).filter(k => k === "boe" || per.some(p => p.some(r => r[k] > 0))));
    return { per, all, from, has, wells: data.groups.map(g => g.wells) };
  }, [data, range]);

  if (!ready) {
    // what's missing: every operator is on the map (none picked), or one more is needed; the same picks as Filters
    const ask = picked.length === 1 ? `Pick one more operator to compare with ${picked[0].replace(/\.$/, "")}.`
      : "Pick two operators to compare. The map shows every operator until you do.";
    return <div style={s.stack}><span style={ui.muted}>{ask}</span>{picker}</div>;
  }
  if (error) return <div style={s.stack}><div style={ui.alert}>{error}</div></div>;
  if (!view) return <div style={s.stack}><span style={ui.muted}>Loading…</span></div>;
  const { per, all, from, has, wells } = view;
  const measure = has.has(chosenMeasure) ? chosenMeasure : "boe";  // a measure neither operator has falls back to Total
  if (!all.length) return <div style={s.stack}><span style={ui.muted}>No production from either operator's wells on the map.</span></div>;

  const months = all.slice(from);
  const [, , unitBase] = MEASURES.find(([k]) => k === measure);
  const unit = rate === "day" ? `average ${unitBase}/day` : `${unitBase}/month`;
  const scaled = (v, i) => (v == null ? null : rate === "day" ? v : v * daysIn(all[i]));
  const at = (o, i, k = measure) => scaled(per[o][i][k], i);
  const lines = operators.map((op, o) => ({ key: op.name, label: op.name, color: op.colour,
                                            values: months.map((_, j) => at(o, from + j)) }));
  const end = all.length - 1, yearAgo = end - 12;
  // over the range: totals in per-day × days, so months of different lengths weigh right
  const sum = (o, k) => months.reduce((t, m, j) => t + (per[o][from + j][k] || 0) * daysIn(m), 0);
  const days = months.reduce((t, m) => t + daysIn(m), 0);
  const figures = operators.map((_, o) => {
    const boe = sum(o, "boe"), liquids = sum(o, "liquids"), water = sum(o, "water");
    return {
      latest: at(o, end),
      year: yearAgo >= 0 ? pctChange(at(o, end), at(o, yearAgo)) : null,
      average: rate === "day" ? sum(o, measure) / days : sum(o, measure) / months.length,
      liquids: share(liquids, boe),
      cut: share(water, water + liquids / BBL_PER_M3),
      wells: wells[o],
      reporting: per[o][end].reporting
    };
  });
  const pct = v => (v == null ? "—" : `${v.toFixed(v < 10 ? 1 : 0)}%`);
  const num = v => (v == null ? "—" : whole(v));
  const rows = [
    { label: monthLabel(all[end]), sub: unit, cells: figures.map(f => num(f.latest)) },
    { label: "vs a year earlier", cells: figures.map(f => (f.year == null ? "—" : signedPct(f.year))),
      colours: figures.map(f => changeColor(f.year, measure !== "water")) },
    { label: "Range average", sub: unit, cells: figures.map(f => num(f.average)) },
    ...(has.has("liquids") ? [{ label: "Liquids share", sub: "of boe", cells: figures.map(f => pct(f.liquids)) }] : []),
    ...(has.has("water") ? [{ label: "Water cut", sub: "of liquids", cells: figures.map(f => pct(f.cut)) }] : []),
    { label: "Wells on the map", sub: `reporting in ${monthLabel(all[end])}`,
      cells: figures.map(f => `${whole(f.wells)} · ${whole(f.reporting)}`) }
  ];

  return (
    <div style={s.stack}>
      {onMore && <button type="button" style={s.more} onClick={onMore}><Icon as={Maximize2} />More details</button>}
      {has.size > 1 && <Chips label="Show" options={MEASURES.filter(([k]) => has.has(k)).map(([k, l]) => [k, l])} value={measure}
        onChange={setMeasure} />}
      <Chips label="Range" options={RANGES.map(([k, l]) => [k, l])} value={range} onChange={setRange} />
      <div style={s.legend}>
        {operators.map(o => (
          <span key={o.name} style={s.legendItem}><span style={markStyle(o.shape, o.colour, 12)} />{o.name}</span>
        ))}
      </div>
      <TimeSeriesChart months={months} series={lines} unit={unit} formatValue={whole} formatEnd={compact} height={220} />
      <table style={s.table}>
        <thead>
          <tr><th style={s.th} />{operators.map(o => (
            <th key={o.name} style={{ ...s.th, ...s.num }} aria-label={o.name}><span style={markStyle(o.shape, o.colour, 12)} /></th>
          ))}</tr>
        </thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.label}>
              <td style={s.td}><span style={s.rowLabel}>{r.label}</span>{r.sub && <span style={s.sub}>{r.sub}</span>}</td>
              {r.cells.map((c, i) => <td key={i} style={{ ...s.td, ...s.num, color: r.colours?.[i] || C.text }}>{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      <span style={s.note}>{monthLabel(months[0])} – {monthLabel(all[end])} · the wells the map shows</span>
    </div>
  );
}

function Chips({ label, options, value, onChange }) {
  return (
    <div style={s.chips} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          style={{ ...ui.chip, padding: "3px 10px", ...(value === key ? ui.chipOn : {}) }}>{text}</button>
      ))}
    </div>
  );
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 10, padding: "12px 14px 16px" },
  more: { ...ui.button, ...ui.buttonSecondary, padding: "6px 12px", alignSelf: "flex-start" },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  legend: { display: "flex", flexDirection: "column", gap: 4 },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, minWidth: 0 },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { padding: "4px 6px", borderBottom: `1px solid ${C.line}`, fontWeight: 600 },
  td: { padding: "6px", borderBottom: `1px solid ${C.line}`, verticalAlign: "top" },
  num: { textAlign: "right", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", fontWeight: 600 },
  rowLabel: { display: "block", color: C.text },
  sub: { display: "block", fontSize: 11, color: C.muted },
  note: { fontSize: 12, color: C.muted }
};
