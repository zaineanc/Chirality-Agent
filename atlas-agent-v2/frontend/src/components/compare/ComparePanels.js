import React from "react";
import Fill from "../common/Fill";
import TimeSeriesChart, { monthLabel } from "../charts/TimeSeriesChart";
import { whole, compact, signedPct, BLUE, ORANGE, AQUA } from "../../utils/units";
import { PROVINCES } from "../../constants/provinces";
import PublicTag from "../common/PublicTag";
import { C, R } from "../../styles/theme";

// The Compare page's dashboard (pages/ComparePage.js) from GET /compare: one panel per part, each left out when none
// of the picked operators has data for it (no data, no option). Each operator keeps its colour (COLOURS, by position)
// on every panel. The side-by-side table is split into the section panels; the best value of a row is marked where
// better is clear (the backend's `best`). The panels come in two pages (VIEWS) so each fits the window on a desktop:
// Overview (the chart fills what the tables under it leave) and Details; `view="all"` lays out both, for paper.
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
// The pages and their panels, in order (a page with none of its panels is left out: compareViews)
const VIEWS = [["overview", "Overview", ["chart", "mix", "provinces", "production", "deals"]],
               ["details", "Details", ["wells", "incidents", "emissions", "rights"]]];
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

function Panel({ title, span, wide, children }) {
  let style = s.panel;
  if (wide) style = { ...s.panel, gridColumn: `span ${span}` };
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

// The panels with data, by key: { key: (span, fill) => <Panel> } (`fill`: the chart takes its panel's height)
function panelsOf(data, wide, onOperator) {
  const names = data.operators.map(o => o.name);
  const byKey = Object.fromEntries(data.table.map(r => [r.key, r]));
  const out = {};

  const series = data.production.series.map((x, i) => ({ key: x.name, label: x.name, color: COLOURS[i], values: x.values }));
  if (series.some(x => x.values.some(v => v != null))) {
    out.chart = (span, fill) => (
      <Panel key="chart" title="Production" span={span} wide={wide}>
        <Legend operators={data.operators} onOperator={onOperator} />
        <Fill fixed={!fill} draw={h => (
          <TimeSeriesChart months={data.production.months} series={series} unit="avg boe/d" formatValue={whole}
            formatEnd={compact} xTitle="Month" yTitle="avg boe/d" height={h} />
        )} />
      </Panel>
    );
  }
  if (data.mix.some(m => m.shares)) {
    out.mix = span => (
      <Panel key="mix" title="Mix" span={span} wide={wide}>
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
    out.provinces = span => (
      <Panel key="provinces" title="Provinces" span={span} wide={wide}><SectionTable names={names} rows={rows} /></Panel>
    );
  }
  const extras = {
    incidents: [{ label: "Top failure", values: data.incidents.map(x => x.top_failure) },
                { label: "Top cause", values: data.incidents.map(x => x.top_cause) }],
    emissions: [{ label: "GHGRP year", values: data.emissions.map(x => x.year && String(x.year)) }]
  };
  for (const [title, key, keys] of SECTIONS) {
    const rows = keys.map(k => byKey[k]).filter(Boolean);
    if (!rows.some(r => r.values.some(hasValue))) continue;
    const extra = (extras[key] || []).filter(r => r.values.some(Boolean));
    out[key] = span => (
      <Panel key={key} title={title} span={span} wide={wide}><SectionTable names={names} rows={rows} extra={extra} /></Panel>
    );
  }
  return out;
}

// The pages with at least one panel: [[key, name]]
export function compareViews(data) {
  const panels = panelsOf(data, false, null);
  return VIEWS.filter(([, , keys]) => keys.some(k => panels[k])).map(([key, name]) => [key, name]);
}

// Column spans on the 12-column grid: the chart beside the mix, then the tables three a row (four: two a row; a last
// row of two shares it, one alone fills it)
function spansFor(keys) {
  const out = {};
  let tables = keys;
  if (keys.includes("chart") && keys.includes("mix")) {
    out.chart = 8;
    out.mix = 4;
    tables = keys.filter(k => k !== "chart" && k !== "mix");
  }
  const count = tables.length;
  const lastRow = count % 3;
  tables.forEach((key, i) => {
    let span = 4;
    if (count === 4) span = 6;
    else if (count < 3) span = 12 / count;
    else if (lastRow && i >= count - lastRow) span = 12 / lastRow;
    out[key] = span;
  });
  return out;
}

// `view`: a page's key, or "all" (both pages, the chart at its own height: printing)
export default function ComparePanels({ data, wide, view, onOperator }) {
  const panels = panelsOf(data, wide, onOperator);
  let pages = VIEWS.filter(([key]) => key === view);
  if (view === "all") pages = VIEWS;
  const out = [];
  let filling = false;
  for (const [, , keys] of pages) {
    const shown = keys.filter(k => panels[k]);
    const spans = spansFor(shown);
    for (const key of shown) {
      // the chart fills its row on a desktop's Overview; on a phone or paper it keeps its own height
      const fill = key === "chart" && wide && view !== "all";
      if (fill) filling = true;
      out.push(panels[key](spans[key] || 12, fill));
    }
  }

  let boardStyle = s.boardPhone;
  if (wide && filling) boardStyle = { ...s.board, ...s.boardFill };
  else if (wide) boardStyle = s.board;
  return <div style={boardStyle} className="compare-print">{out}</div>;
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
  board: { display: "grid", gridTemplateColumns: "repeat(12, minmax(0, 1fr))", alignContent: "start", gap: 12 },
  // the Overview fills the window: the chart's row takes what the tables' rows under it leave
  boardFill: { flex: 1, minHeight: 0, gridTemplateRows: "minmax(0, 1fr)", alignContent: "stretch" },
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
