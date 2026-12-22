import React from "react";
import TimeSeriesChart, { monthLabel } from "../charts/TimeSeriesChart";
import { whole, compact, signedPct, BLUE, ORANGE, AQUA } from "../../utils/units";
import { PROVINCES } from "../../constants/provinces";
import PublicTag from "../common/PublicTag";
import { C, R } from "../../styles/theme";

// The Compare page's dashboard (pages/ComparePage.js) from GET /compare: one panel per part, each left out when none
// of the picked operators has data for it (no data, no option). Each operator keeps its colour (COLOURS, by position)
// on every panel. The side-by-side table is split into the section panels; the best value of a row is marked where
// better is clear (the backend's `best`).
export const COLOURS = [BLUE, ORANGE, AQUA, "var(--series-5)"];
const MIX = [["oil", "Oil", BLUE], ["condensate", "Cond.", AQUA], ["gas", "Gas", ORANGE]];

// The table's rows by panel (keys of GET /compare's `table`)
const SECTIONS = [
  ["Figures", "production", ["boe_d", "yoy", "liquids_share", "facilities_active"]],
  ["Wells", "wells", ["wells_producing", "wells_suspended", "wells_abandoned", "inactive_wells", "inactive_non_compliant",
                      "well_licences", "new_licences_12m", "wells_spudded_12m"]],
  ["Deals", "deals", ["facilities_acquired_12m", "facilities_divested_12m", "deals_bought_36m", "deals_sold_36m",
                      "last_deal_month"]],
  ["Incidents", "incidents", ["incidents_5y", "incidents_12m"]],
  ["Emissions", "emissions", ["ghgrp_co2e_t", "ghgrp_co2e_change", "ghgrp_ch4_co2e_t", "ghgrp_flaring_co2e_t",
                              "ghgrp_venting_co2e_t", "ghgrp_fugitive_co2e_t", "flared_vented_share"]],
  ["Rights", "rights", ["tracts", "hectares", "expiring"]]
];
const SHARES = new Set(["liquids_share", "flared_vented_share"]);

function format(key, v) {
  if (v == null || v === "") return "—";
  if (key === "yoy") return signedPct(v);
  if (key === "ghgrp_co2e_change") return signedPct(v * 100);  // a fraction (-0.05 = -5%)
  if (SHARES.has(key)) return `${(v * 100).toFixed(1)}%`;
  if (key === "last_deal_month") return monthLabel(v);
  if (typeof v === "number") return whole(v);
  return String(v);
}

// a colour key that keeps its colour on paper (global.css .print-keep)
export const swatch = (style, colour) => ({ className: "print-keep", style: { ...style, background: colour, "--swatch": colour } });

const hasValue = v => (typeof v === "number" && v !== 0) || (typeof v === "string" && v !== "");

function Panel({ title, area, wide, children }) {
  let style = s.panel;
  if (wide) style = { ...s.panel, gridArea: area };
  return (
    <section style={style} aria-label={title}>
      <h3 style={s.title}>{title}</h3>
      {children}
    </section>
  );
}

// The chart's key: each operator in its colour; one on the target list opens the Operators page
function Legend({ operators, onOperator }) {
  return (
    <div style={s.legend}>
      {operators.map((o, i) => {
        let name = o.name;
        if (o.target && onOperator) {
          name = <button type="button" style={s.nameLink} onClick={() => onOperator(o.target)}>{o.name}</button>;
        }
        return (
          <span key={o.name} style={s.legendItem}><span {...swatch(s.swatch, COLOURS[i])} />{name}<PublicTag name={o.name} /></span>
        );
      })}
    </div>
  );
}

// A section's rows, operators as columns
function SectionTable({ names, rows, extra = [] }) {
  return (
    <div style={s.tableWrap}>
      <table className="atlas-table" style={s.table}>
        <thead>
          <tr>
            <th style={s.th} />
            {names.map((name, i) => (
              <th key={name} style={s.thNum} title={name}>
                <span {...swatch(s.swatch, COLOURS[i])} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.key}>
              <td style={s.label}>{r.label}</td>
              {r.values.map((v, i) => {
                let cell = s.num;
                if (r.best === i) cell = { ...s.num, ...s.best };
                return <td key={names[i]} style={cell}>{format(r.key, v)}</td>;
              })}
            </tr>
          ))}
          {extra.map(r => (
            <tr key={r.label}>
              <td style={s.label}>{r.label}</td>
              {r.values.map((v, i) => <td key={names[i]} style={s.text} title={v || ""}>{v || "—"}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ComparePanels({ data, wide, onOperator }) {
  const names = data.operators.map(o => o.name);
  const byKey = Object.fromEntries(data.table.map(r => [r.key, r]));
  const panels = [];

  const series = data.production.series.map((x, i) => ({ key: x.name, label: x.name, color: COLOURS[i], values: x.values }));
  if (series.some(x => x.values.some(v => v != null))) {
    panels.push(
      <Panel key="chart" title="Production" area="chart" wide={wide}>
        <Legend operators={data.operators} onOperator={onOperator} />
        <TimeSeriesChart months={data.production.months} series={series} unit="avg boe/d" formatValue={whole}
          formatEnd={compact} xTitle="Month" yTitle="avg boe/d" height={260} />
      </Panel>
    );
  }
  if (data.mix.some(m => m.shares)) {
    panels.push(
      <Panel key="mix" title="Mix" area="mix" wide={wide}>
        <div style={s.mixLegend}>
          {MIX.map(([key, label, colour]) => (
            <span key={key} style={s.legendItem}><span {...swatch(s.swatch, colour)} />{label}</span>
          ))}
        </div>
        {data.mix.map((m, i) => (
          <div key={m.name} style={s.mixRow}>
            <span style={s.mixName} title={m.name}><span {...swatch(s.swatch, COLOURS[i])} />{m.name}</span>
            <MixBar shares={m.shares} />
          </div>
        ))}
      </Panel>
    );
  }
  const provinces = [...new Set(data.provinces.flatMap(p => Object.keys(p.values)))];
  if (provinces.length) {
    const rows = provinces.map(p => ({ key: p, label: PROVINCES[p] || p, values: data.provinces.map(x => x.values[p] ?? null),
                                       best: null }));
    panels.push(<Panel key="provinces" title="Provinces" area="provinces" wide={wide}><SectionTable names={names} rows={rows} /></Panel>);
  }
  const extras = {
    incidents: [{ label: "Top failure", values: data.incidents.map(x => x.top_failure) },
                { label: "Top cause", values: data.incidents.map(x => x.top_cause) }],
    emissions: [{ label: "GHGRP year", values: data.emissions.map(x => x.year && String(x.year)) }]
  };
  for (const [title, area, keys] of SECTIONS) {
    const rows = keys.map(k => byKey[k]).filter(Boolean);
    if (!rows.some(r => r.values.some(hasValue))) continue;
    const extra = (extras[area] || []).filter(r => r.values.some(Boolean));
    panels.push(
      <Panel key={area} title={title} area={area} wide={wide}><SectionTable names={names} rows={rows} extra={extra} /></Panel>
    );
  }

  let boardStyle = s.boardPhone;
  if (wide) {
    const shown = new Set(panels.map(p => p.key));
    boardStyle = { ...s.board, gridTemplateAreas: areasFor(shown) };
  }
  return <div style={boardStyle} className="compare-print">{panels}</div>;
}

// The grid's rows on a wide screen: the chart beside the mix, then the tables three to a row
function areasFor(shown) {
  const rows = [];
  const top = ["chart", "mix"].filter(a => shown.has(a));
  if (top.length === 2) rows.push(`"${"chart ".repeat(8)}${"mix ".repeat(4)}"`);
  else if (top.length === 1) rows.push(`"${`${top[0]} `.repeat(12)}"`);
  const rest = ["provinces", "production", "wells", "deals", "incidents", "emissions", "rights"].filter(a => shown.has(a));
  for (let i = 0; i < rest.length; i += 3) {
    const row = rest.slice(i, i + 3);
    const span = 12 / row.length;
    rows.push(`"${row.map(a => `${a} `.repeat(span)).join("")}"`);
  }
  return rows.map(r => r.replace(/ "$/, "\"")).join(" ");
}

function MixBar({ shares }) {
  if (!shares) return <span style={s.dash}>—</span>;
  return (
    <span style={s.bar} title={MIX.map(([key, label]) => `${label} ${shares[key].toFixed(1)}%`).join(" · ")}>
      {MIX.filter(([key]) => shares[key] > 0).map(([key, , colour]) => (
        <span key={key} {...swatch({ width: `${shares[key]}%` }, colour)} />
      ))}
    </span>
  );
}

const s = {
  nameLink: { padding: 0, border: "none", background: "none", color: C.link, font: "inherit", cursor: "pointer" },
  board: { display: "grid", gridTemplateColumns: "repeat(12, minmax(0, 1fr))", gap: 12 },
  boardPhone: { display: "flex", flexDirection: "column", gap: 12 },
  panel: { display: "flex", flexDirection: "column", gap: 8, padding: "12px 14px", background: C.surface,
           border: `1px solid ${C.line}`, borderRadius: R.panel, minWidth: 0, boxSizing: "border-box",
           breakInside: "avoid" },
  title: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 14px", fontSize: 12, color: C.textSoft },
  mixLegend: { display: "flex", gap: 14, fontSize: 12, color: C.textSoft },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6 },
  swatch: { display: "inline-block", width: 10, height: 10, borderRadius: 2, flex: "none", marginRight: 2 },
  mixRow: { display: "flex", flexDirection: "column", gap: 4, fontSize: 12.5, color: C.text },
  mixName: { display: "flex", alignItems: "center", gap: 4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  bar: { display: "flex", height: 12, borderRadius: 3, overflow: "hidden", background: C.raised },
  dash: { color: C.muted },
  tableWrap: { overflowX: "auto" },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 12.5, fontVariantNumeric: "tabular-nums" },
  th: { padding: "4px", textAlign: "left" },
  thNum: { padding: "4px", textAlign: "right" },
  label: { padding: "4px", color: C.textSoft, whiteSpace: "nowrap" },
  num: { padding: "4px", textAlign: "right", color: C.text, whiteSpace: "nowrap" },
  text: { padding: "4px", textAlign: "right", color: C.textSoft, maxWidth: 140, overflow: "hidden", textOverflow: "ellipsis",
          whiteSpace: "nowrap" },
  best: { fontWeight: 700, color: C.good }
};
