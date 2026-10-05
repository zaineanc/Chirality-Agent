import React, { useEffect, useMemo, useState } from "react";
import Card from "../components/common/Card";
import Tile from "../components/status/Tile";
import TimeSeriesChart, { monthLabel } from "../components/data/TimeSeriesChart";
import { getProduction } from "../api/client";
import { C, ui } from "../styles/theme";

// Data: a target operator's monthly production from the Petrinex volumetric data, for its whole company group
// (as in the reports and the monthly export). Pick the operator, the province, what to plot and the range; drag
// across the chart to zoom into a few months.
const BBL_PER_M3 = 6.2898;
const BOE_PER_E3M3 = 35.3147 / 6;   // gas: 6 Mcf = 1 boe, as in the summaries and reports
// Series colours: the validated categorical order (blue, aqua, orange), all >= 3:1 on the chart's surface; the total
// is a neutral line, so it never looks like a fourth product
const BLUE = "#3987e5", AQUA = "#199e70", ORANGE = "#d95926", TOTAL = "#d9d9d9";

const MEASURES = [
  { key: "production", label: "Production (boe/d)" },
  { key: "oil", label: "Oil (bbl/month)" },
  { key: "gas", label: "Gas" },
  { key: "water", label: "Water produced" }
];
// Range presets: how many of the latest months to show (null = all)
const RANGES = [["all", "All", null], ["36", "3 years", 36], ["24", "2 years", 24], ["12", "12 months", 12], ["6", "6 months", 6]];
const PROVINCES = { All: "All", AB: "Alberta", SK: "Saskatchewan" };
const whole = v => Math.round(v).toLocaleString();

function chartFor(measure, rows) {
  const perDay = (v, r) => v / r.days;
  switch (measure) {
    case "oil":  // barrels: Petrinex reports m³; 1 m³ = 6.2898 bbl
      return { unit: "bbl / month", series: [{ key: "oil", label: "Oil", color: BLUE, values: rows.map(r => r.oil_m3 * BBL_PER_M3) }] };
    case "gas":
      return { unit: "10³m³ / month", series: [{ key: "gas", label: "Gas", color: BLUE, values: rows.map(r => r.gas_e3m3) }] };
    case "water":
      return { unit: "m³ / month", series: [{ key: "water", label: "Water produced", color: BLUE, values: rows.map(r => r.water_produced_m3) }] };
    default:
      return { unit: "per day", series: [
        { key: "total", label: "Total (boe/d)", color: TOTAL, values: rows.map(r => r.boe_per_day || 0) },
        { key: "oil", label: "Oil (bbl/d)", color: BLUE, values: rows.map(r => perDay(r.oil_m3 * BBL_PER_M3, r)) },
        { key: "cond", label: "Condensate (bbl/d)", color: AQUA, values: rows.map(r => perDay(r.condensate_m3 * BBL_PER_M3, r)) },
        { key: "gas", label: "Gas (boe/d)", color: ORANGE, values: rows.map(r => perDay(r.gas_e3m3 * BOE_PER_E3M3, r)) }
      ] };
  }
}

export default function DataPage({ status }) {
  const targets = useMemo(() => status?.target_operators || [], [status]);
  const [target, setTarget] = useState("");
  const [province, setProvince] = useState("All");
  const [measure, setMeasure] = useState("production");
  const [range, setRange] = useState({ preset: "all" });  // a preset, or {first, last} months picked by dragging
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [showTable, setShowTable] = useState(false);

  useEffect(() => {  // start on the first target
    if (!target && targets.length) setTarget(targets[0].name);
  }, [targets, target]);

  useEffect(() => {
    if (!target) return;
    let current = true;
    setLoading(true);
    setError(null);
    getProduction(target)
      .then(d => { if (current) { setData(d); if (!d.provinces.includes(province) && province !== "All") setProvince("All"); } })
      .catch(err => { if (current) setError(err.message); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [target]);  // eslint-disable-line react-hooks/exhaustive-deps

  const rows = useMemo(() => (data?.rows || []).filter(r => r.province === province), [data, province]);
  // The months on show: a preset (the latest N), or the months picked by dragging (kept across operators by month)
  const shown = useMemo(() => {
    if (range.first) return rows.filter(r => r.month >= range.first && r.month <= range.last);
    const count = RANGES.find(([key]) => key === range.preset)?.[2];
    return count ? rows.slice(-count) : rows;
  }, [rows, range]);
  const chart = useMemo(() => chartFor(measure, shown), [measure, shown]);
  const months = shown.map(r => r.month);
  const last = rows[rows.length - 1];
  const yearAgo = rows.length > 12 ? rows[rows.length - 13] : null;
  const change = last && yearAgo && yearAgo.boe_per_day ? last.boe_per_day / yearAgo.boe_per_day - 1 : null;
  const hasData = shown.some(r => r.boe_per_day || r.water_produced_m3);
  const zoom = (first, lastIndex) => setRange({ first: months[first], last: months[lastIndex] });

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;
  if (!targets.length) {
    return <div style={ui.page}><Card title="Data"><div style={ui.statusLine}>No target list yet: add
      business_context/target_operators.csv (see its README).</div></Card></div>;
  }

  return (
    <div style={ui.page}>
      <div style={s.controls}>
        <label style={s.control}>
          <span style={ui.label}>Operator</span>
          <select style={s.select} value={target} onChange={e => setTarget(e.target.value)} aria-label="Target operator">
            {targets.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}
          </select>
        </label>
        {data?.provinces?.length > 1 && (
          <div style={s.control}>
            <span style={ui.label}>Province</span>
            <Chips options={["All", ...data.provinces].map(p => [p, PROVINCES[p] || p])} value={province} onChange={setProvince} />
          </div>
        )}
        <div style={s.control}>
          <span style={ui.label}>Show</span>
          <Chips options={MEASURES.map(m => [m.key, m.label])} value={measure} onChange={setMeasure} />
        </div>
        <div style={s.control}>
          <span style={ui.label}>Range</span>
          <Chips options={RANGES.map(([key, label]) => [key, label])} value={range.first ? null : range.preset}
            onChange={preset => setRange({ preset })} />
        </div>
      </div>

      {error && <div style={ui.alert}>{error}</div>}

      {data && (
        <div style={{ ...s.body, opacity: loading ? 0.5 : 1 }}>
          <div style={s.tiles}>
            <Tile label="Latest month" value={last ? `${whole(last.boe_per_day)} boe/d` : "—"}
              sub={last ? monthLabel(last.month) : null}
              info="Oil and condensate in barrels plus gas at 6 Mcf per barrel, per day of the month." />
            <Tile label="vs a year earlier" value={change === null ? "—" : `${change >= 0 ? "+" : ""}${(change * 100).toFixed(0)}%`}
              sub={yearAgo ? `${monthLabel(yearAgo.month)}: ${whole(yearAgo.boe_per_day)} boe/d` : null}
              info="The latest month's boe/d against the same month a year before. Includes companies merged into the group (pro forma)." />
            <Tile label="Liquids share" value={last?.liquids_share == null ? "—" : `${(last.liquids_share * 100).toFixed(0)}%`}
              sub="of the latest month's boe"
              info="Oil and condensate as a share of all production in boe: the oil vs. gas weighting." />
          </div>

          <Card title={MEASURES.find(m => m.key === measure).label}
            aside={
              <span style={s.aside}>
                {months.length > 0 && <span style={ui.muted}>{monthLabel(months[0])} – {monthLabel(months[months.length - 1])}</span>}
                {range.first && (
                  <button type="button" style={ui.linkBtn} onClick={() => setRange({ preset: "all" })}>Reset zoom</button>
                )}
              </span>
            }
            info={<>Monthly volumes from Petrinex for the operator's whole company group ({(data.ba_codes || []).join(", ")}),
              including companies merged into it (pro forma). {PROVINCES[province] === "All" ? "Alberta and Saskatchewan together." : `${PROVINCES[province]} only.`}
              {" "}Petrinex reports liquids in m³: barrels are m³ × 6.2898, and gas counts as 6 Mcf per boe. Gross operated
              volumes (100% of the facilities the group operates), not its working-interest share. The latest month or two
              can still be revised by Petrinex. Drag across the chart to zoom into those months.</>}>
            {chart.series.length > 1 && (
              <div style={s.legend}>
                {chart.series.map(x => (
                  <span key={x.key} style={s.legendItem}><span style={{ ...s.lineKey, background: x.color }} />{x.label}</span>
                ))}
              </div>
            )}
            {hasData ? (
              <TimeSeriesChart months={months} series={chart.series} unit={chart.unit} formatValue={whole}
                onZoom={months.length > 2 ? zoom : null} />
            ) : (
              <div style={ui.statusLine}>No production reported {province === "All" ? "" : `in ${PROVINCES[province]} `}in these months.</div>
            )}
            <div style={s.footer}>
              <span style={ui.muted}>{data.group_name} · Petrinex volumetric data · drag across the chart to zoom in</span>
              <button type="button" style={ui.linkBtn} onClick={() => setShowTable(v => !v)} aria-expanded={showTable}>
                {showTable ? "▾ Hide table" : "▸ Show as table"}
              </button>
            </div>
            {showTable && (
              <div style={s.tableWrap}>
                <table style={s.table}>
                  <thead>
                    <tr><th style={s.th}>Month</th>
                      {chart.series.map(x => <th key={x.key} style={s.thNum}>{x.label}{chart.series.length === 1 ? ` (${chart.unit})` : ""}</th>)}</tr>
                  </thead>
                  <tbody>
                    {[...shown].reverse().map((r, idx) => {
                      const i = shown.length - 1 - idx;
                      return (
                        <tr key={r.month}>
                          <td style={s.td}>{monthLabel(r.month)}</td>
                          {chart.series.map(x => <td key={x.key} style={s.tdNum}>{whole(x.values[i] || 0)}</td>)}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}
      {!data && loading && <div style={ui.muted}>Loading…</div>}
    </div>
  );
}

// A row of toggle buttons (one selected, or none)
function Chips({ options, value, onChange }) {
  return (
    <div style={s.chips} role="group">
      {options.map(([key, label]) => (
        <button key={key} type="button" onClick={() => onChange(key)} aria-pressed={value === key}
          style={{ ...s.chip, ...(value === key ? s.chipOn : {}) }}>{label}</button>
      ))}
    </div>
  );
}

const s = {
  controls: { display: "flex", flexWrap: "wrap", gap: "12px 24px", alignItems: "flex-end" },
  control: { display: "flex", flexDirection: "column", gap: 6 },
  select: { ...ui.input, minWidth: 260, maxWidth: "100%" },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  chip: {
    background: "transparent", color: C.textSoft, border: `1px solid ${C.border}`, borderRadius: 2, padding: "6px 12px",
    fontFamily: "inherit", fontSize: 13, cursor: "pointer"
  },
  chipOn: { color: C.black, background: C.gold, border: `1px solid ${C.gold}`, fontWeight: 700 },
  body: { display: "flex", flexDirection: "column", gap: 16, transition: "opacity 120ms" },
  tiles: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12 },
  aside: { display: "inline-flex", alignItems: "center", gap: 14 },
  legend: { display: "flex", flexWrap: "wrap", gap: "6px 18px", marginBottom: 10 },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: C.textSoft },
  lineKey: { width: 16, height: 3, borderRadius: 2, flex: "none" },
  footer: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 10 },
  tableWrap: { maxHeight: 360, overflow: "auto", marginTop: 10, border: `1px solid ${C.border}` },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { position: "sticky", top: 0, background: C.nav, color: C.gold, textAlign: "left", padding: "6px 10px", fontWeight: 700 },
  thNum: { position: "sticky", top: 0, background: C.nav, color: C.gold, textAlign: "right", padding: "6px 10px", fontWeight: 700 },
  td: { padding: "4px 10px", color: C.textSoft, borderTop: `1px solid ${C.panelAlt}` },
  tdNum: { padding: "4px 10px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums", borderTop: `1px solid ${C.panelAlt}` }
};
