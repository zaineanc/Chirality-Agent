import React, { useEffect, useMemo, useState } from "react";
import Card from "../components/common/Card";
import Button from "../components/common/Button";
import DownloadIcon from "../components/common/DownloadIcon";
import TimeSeriesChart, { monthLabel, tickLabel } from "../components/data/TimeSeriesChart";
import OverviewHeader from "../components/data/OverviewHeader";
import KeyFigures, { MixBars } from "../components/data/KeyFigures";
import { AreaPanel, WaterPanel, FlaringPanel, ActivityPanel } from "../components/data/OverviewPanels";
import { BBL_PER_M3, MCF_PER_E3M3, BOE_PER_E3M3, BLUE, AQUA, ORANGE, TOTAL, whole, signed, signedPct, pctChange, boeOf,
         perRate, rangeRate, unitFor } from "../components/data/units";
import { getProduction, getAreas, downloadMonthly } from "../api/client";
import { C, ui } from "../styles/theme";

// Data overview: a target operator's monthly production from the Petrinex volumetric data, for its whole company
// group (as in the reports and the monthly export). Pick the operator, the province, what to plot and the range; drag
// across the chart to zoom into a few months. Top to bottom: who it is and its headline figure, the key figures as a
// table with trend lines and the production mix, the production chart, then where it produces, water, activity and
// flaring. Everything follows the picks.
const MEASURES = [
  { key: "production", label: "Production (boe)" },
  { key: "oil", label: "Oil (bbl)" },
  { key: "gas", label: "Gas (10³m³)" },
  { key: "water", label: "Water produced (m³)" }
];
// Every measure per day or per month. Petrinex reports monthly totals only, so per day is the month's average daily
// rate (its total ÷ its days, so months compare evenly), not a daily reading
const RATES = [["day", "Per day (average)"], ["month", "Per month (total)"]];
// Range presets: how many of the latest months to show (null = all)
const RANGES = [["all", "All", null], ["36", "3 years", 36], ["24", "2 years", 24], ["12", "1 year", 12], ["6", "6 months", 6],
                ["3", "3 months", 3]];
// What the chart plots: the values, or each month compared with the month before
const COMPARE = [["value", "Values"], ["change", "Change vs last month"], ["pct", "% change vs last month"]];
const PROVINCES = { All: "All", AB: "Alberta", SK: "Saskatchewan" };
// Said wherever Total production (boe) is shown
const BOE_NOTE = " Total production = oil and condensate in barrels plus gas at 6 Mcf per barrel (boe): an energy equivalence, not a value equivalence.";
const GAS_NOTE = "Gas as Petrinex reports it, in thousand cubic metres (10³m³); under it the same gas in million cubic feet (1 10³m³ = 35.3147 Mcf) and in barrels of oil equivalent (6 Mcf = 1 boe): an energy equivalence, not barrels of oil. Raw gas as each facility reports it: it can differ widely from the gas companies report, so don't quote it as a company's gas production.";

// The key figures' rows: each product's monthly total from a row
const waterCut = rows => {  // water ÷ (water + oil + condensate), by volume, over the given months
  const w = rows.reduce((s, r) => s + r.water_produced_m3, 0), l = rows.reduce((s, r) => s + r.oil_m3 + r.condensate_m3, 0);
  return w + l > 0 ? `water cut ${((w / (w + l)) * 100).toFixed(0)}%` : null;
};
// The key figures' rows: each product's monthly total from a row. Liquids sit next to the boe total so a liquids decline
// can't hide inside a gas-led boe figure; water is in barrels like oil, with its water cut, so the two compare directly.
const PRODUCTS = [
  { key: "total", label: "Total production", unit: "boe", of: boeOf, info: `Oil and condensate plus gas, all in barrels of oil equivalent.${BOE_NOTE}` },
  { key: "liquids", label: "Liquids (oil + condensate)", unit: "bbl", of: r => (r.oil_m3 + r.condensate_m3) * BBL_PER_M3, cond: true,
    info: "Oil and condensate together, in barrels: the part of production a boe total can hide when gas grows." },
  { key: "oil", label: "Oil", unit: "bbl", of: r => r.oil_m3 * BBL_PER_M3, info: "Crude oil and in-situ bitumen (Petrinex's OIL), in barrels: m³ × 6.2898." },
  { key: "cond", label: "Condensate", unit: "bbl", of: r => r.condensate_m3 * BBL_PER_M3, cond: true, info: "Condensate, in barrels: m³ × 6.2898." },
  { key: "gas", label: "Gas", unit: "10³m³", of: r => r.gas_e3m3, info: GAS_NOTE,
    sub: (v, rate) => `≈ ${whole(v * MCF_PER_E3M3 / 1000)} MMcf/${rate} · ${whole(v * BOE_PER_E3M3)} boe/${rate}` },
  { key: "water", label: "Water produced", unit: "bbl", of: r => r.water_produced_m3 * BBL_PER_M3, upIsGood: false,
    sub: (v, rate, months) => waterCut(months),
    info: "Water the group's facilities report as produced, in barrels (m³ × 6.2898) so it compares with oil; water cut = water ÷ (water + oil + condensate). More water is more to handle, treat and dispose of, so an increase shows red." }
];

// Each month against the month before (the first month of the data has none)
const vsLastMonth = (values, mode) => values.map((v, i) => {
  if (i === 0 || v == null || values[i - 1] == null) return null;
  if (mode === "change") return v - values[i - 1];
  return values[i - 1] ? ((v - values[i - 1]) / values[i - 1]) * 100 : null;
});

// Saves rows (header first) as a CSV file; text with a comma, quote or line break is quoted
function saveCsv(name, rows) {
  const cell = v => (v == null ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replaceAll('"', '""')}"` : String(v));
  const blob = new Blob([rows.map(r => r.map(cell).join(",")).join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

// The chart's title, unit and lines for a measure, per day or per month
function chartFor(measure, rows, rate) {
  const per = rate === "month" ? "month" : "day";
  const scale = (v, r) => perRate(v, r.days, per);
  // Per day is always an average (Petrinex reports monthly totals), so every per-day unit says so: "average bbl/day"
  const u = unit => unitFor(unit, per);
  const one = (title, unit, label, value) => ({
    title: `${title} (${u(unit)})`, unit: u(unit), short: u(unit), name: title,
    series: [{ key: measure, label, color: BLUE, values: rows.map(r => scale(value(r), r)) }]
  });
  switch (measure) {
    case "oil":  // barrels: Petrinex reports m³; 1 m³ = 6.2898 bbl
      return one("Oil", "bbl", "Oil", r => r.oil_m3 * BBL_PER_M3);
    case "gas":
      return one("Gas", "10³m³", "Gas", r => r.gas_e3m3);
    case "water":
      return one("Water produced", "m³", "Water produced", r => r.water_produced_m3);
    default: {
      const oil = r => r.oil_m3 * BBL_PER_M3, cond = r => r.condensate_m3 * BBL_PER_M3, gas = r => r.gas_e3m3 * BOE_PER_E3M3;
      return { title: `Production (${u("boe")})`, unit: `per ${per}`, short: u("boe"), name: "Total production", series: [
        { key: "total", label: `Total (${u("boe")})`, color: TOTAL, values: rows.map(r => scale(oil(r) + cond(r) + gas(r), r)) },
        { key: "oil", label: `Oil (${u("bbl")})`, color: BLUE, values: rows.map(r => scale(oil(r), r)) },
        { key: "cond", label: `Condensate (${u("bbl")})`, color: AQUA, values: rows.map(r => scale(cond(r), r)) },
        { key: "gas", label: `Gas as oil equivalent (${u("boe")})`, color: ORANGE, values: rows.map(r => scale(gas(r), r)) }
      ] };
    }
  }
}

export default function DataPage({ status }) {
  const targets = useMemo(() => status?.target_operators || [], [status]);
  const [target, setTarget] = useState("");
  const [province, setProvince] = useState("All");
  const [measure, setMeasure] = useState("production");
  const [rate, setRate] = useState("day");
  const [range, setRange] = useState({ preset: "all" });  // a preset, or {first, last} months picked by dragging
  const [compare, setCompare] = useState("value");
  const [data, setData] = useState(null);
  const [areas, setAreas] = useState(null);
  const [areasLoading, setAreasLoading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [showTable, setShowTable] = useState(false);
  const [exporting, setExporting] = useState(false);  // the operator's full monthly files are downloading
  const [exportError, setExportError] = useState(null);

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
    // Areas take a few seconds the first time (facility-level volumes): loaded on their own, so the page doesn't wait
    setAreas(null);
    setAreasLoading(true);
    getAreas(target)
      .then(a => { if (current) setAreas(a); })
      .catch(() => { if (current) setAreas({ areas: [], rows: [] }); })
      .finally(() => { if (current) setAreasLoading(false); });
    return () => { current = false; };
  }, [target]);  // eslint-disable-line react-hooks/exhaustive-deps

  const rows = useMemo(() => (data?.rows || []).filter(r => r.province === province), [data, province]);
  // The months on show: a preset (the latest N), or the months picked by dragging (kept across operators by month)
  const shown = useMemo(() => {
    if (range.first) return rows.filter(r => r.month >= range.first && r.month <= range.last);
    const count = RANGES.find(([key]) => key === range.preset)?.[2];
    return count ? rows.slice(-count) : rows;
  }, [rows, range]);
  // Worked out on every month, then cut to the range, so the first month shown still has its previous month
  const full = useMemo(() => chartFor(measure, rows, rate), [measure, rows, rate]);
  const startAt = shown.length ? rows.indexOf(shown[0]) : 0;
  const cut = values => values.slice(startAt, startAt + shown.length);
  const chart = useMemo(() => ({
    ...full,
    series: full.series.map(x => ({ ...x, values: cut(compare === "value" ? x.values : vsLastMonth(x.values, compare)) }))
  }), [full, compare, startAt, shown.length]);  // eslint-disable-line react-hooks/exhaustive-deps
  const changes = useMemo(() => Object.fromEntries(full.series.map(x => [x.key, {
    values: cut(x.values), pct: cut(vsLastMonth(x.values, "pct"))
  }])), [full, startAt, shown.length]);  // eslint-disable-line react-hooks/exhaustive-deps
  const format = compare === "value" ? whole : compare === "change" ? signed : signedPct;
  const tickFormat = compare === "pct" ? (v, step) => `${v > 0 ? "+" : ""}${v.toFixed(step < 1 ? 1 : 0)}%`
    : compare === "change" ? (v, step) => `${v > 0 ? "+" : ""}${tickLabel(v, step)}` : undefined;
  // The tooltip's extra column: the change vs last month next to a value, or the value next to a change
  const detail = (key, i) => {
    const c = changes[key];
    if (!c) return null;
    if (compare === "value") return c.pct[i] == null ? null : `${signedPct(c.pct[i])} vs last month`;
    return c.values[i] == null ? null : `of ${whole(c.values[i])}`;
  };
  const months = shown.map(r => r.month);

  // The figures follow the picks (operator, province, rate, range): the last month shown, against the month before and
  // the same month a year earlier (looked up in every month, so they work at the start of a range), and the range's
  // average (its total ÷ its days per day, ÷ its months per month)
  const end = shown.length ? startAt + shown.length - 1 : -1;  // the last month shown, as an index into rows
  const endRow = rows[end], prevRow = rows[end - 1];
  const isLatest = end === rows.length - 1;
  // A window of months (indexes into rows) at the chosen rate: its total ÷ its days (per day) or ÷ its months
  const windowRows = (from, to) => (from >= 0 && to < rows.length ? rows.slice(from, to + 1) : []);
  const preliminary = end >= rows.length - 2;  // the latest month or two: operators still amend them
  const hasCond = shown.some(r => r.condensate_m3 > 0);
  const figures = PRODUCTS.filter(p => !p.cond || hasCond).map(p => {
    const series = rows.map(r => perRate(p.of(r), r.days, rate));
    const at = i => (i >= 0 && i < series.length ? series[i] : null);
    const over = win => (win.length ? rangeRate(win.reduce((t, r) => t + p.of(r), 0), win, rate) : null);
    const change = (a, b) => (a != null && b != null ? { pct: pctChange(a, b), abs: a - b } : null);
    const last3Rows = windowRows(end - 2, end), year3Rows = windowRows(end - 14, end - 12);
    const last3 = over(last3Rows), year3 = over(year3Rows), range = over(shown);
    const sub = (v, win) => (p.sub && v != null ? p.sub(v, rate, win) : null);
    return {
      key: p.key, label: p.label, unit: unitFor(p.unit, rate), short: `${p.unit}/${rate}`, info: p.info,
      latest: at(end), latestSub: sub(at(end), endRow ? [endRow] : []), vsMonth: change(at(end), at(end - 1)),
      last3, last3Sub: sub(last3, last3Rows), vsYear: change(last3, year3),
      range, rangeSub: sub(range, shown), trend: cut(series), trendMonths: months, upIsGood: p.upIsGood !== false
    };
  });
  const total = figures[0];
  const mixOf = (label, oil, cond, gas) => ({ label, parts: [
    { key: "oil", label: "Oil", value: oil, color: BLUE }, { key: "cond", label: "Condensate", value: cond, color: AQUA },
    { key: "gas", label: "Gas (as boe)", value: gas, color: ORANGE }] });
  const sumOf = f => shown.reduce((t, r) => t + f(r), 0);
  const mix = endRow ? [
    mixOf(monthLabel(endRow.month), endRow.oil_m3 * BBL_PER_M3, endRow.condensate_m3 * BBL_PER_M3, endRow.gas_e3m3 * BOE_PER_E3M3),
    mixOf("Over the range", sumOf(r => r.oil_m3) * BBL_PER_M3, sumOf(r => r.condensate_m3) * BBL_PER_M3, sumOf(r => r.gas_e3m3) * BOE_PER_E3M3)
  ] : [];
  const rangeText = shown.length ? `${monthLabel(shown[0].month)} – ${monthLabel(endRow.month)}` : "";
  const absText = c => (c ? ` (${signed(c.abs)} ${total.short})` : "");
  const hero = endRow ? {
    caption: `Total production${province === "All" ? "" : ` · ${PROVINCES[province]}`} · ${isLatest ? "latest month" : "last month shown"}, ${monthLabel(endRow.month)}${preliminary ? " · preliminary" : ""}`,
    value: total.latest, unit: unitFor("boe", rate),
    changes: [{ label: `vs ${prevRow ? monthLabel(prevRow.month) : "last month"}${absText(total.vsMonth)}`, value: total.vsMonth?.pct },
              { label: `last 3 months vs a year earlier${absText(total.vsYear)}`, value: total.vsYear?.pct }],
    trend: rows.slice(Math.max(0, end - 11), end + 1).map(r => perRate(boeOf(r), r.days, rate)),
    info: `${rate === "day" ? "The month's total ÷ its days: Petrinex reports monthly totals, so this is the month's average daily rate." : "The month's total."} ${preliminary ? "Preliminary: operators amend recent months, so it can still change. " : ""}The second change compares the last 3 months with the same 3 months a year earlier (steadier than one month).${BOE_NOTE}`
  } : null;
  const hasData = shown.some(r => r.boe_per_day || r.water_produced_m3);
  const zoom = (first, lastIndex) => setRange({ first: months[first], last: months[lastIndex] });

  // The table as shown (the months in range, the measure and comparison picked), oldest month first, unformatted
  const exportTable = () => {
    const suffix = compare === "value" ? "" : compare === "change" ? " change vs last month" : " % change vs last month";
    const header = ["month", "province", ...chart.series.map(x => `${x.label}${chart.series.length === 1 ? ` (${chart.unit})` : ""}${suffix}`)];
    const round = v => (v == null ? null : Number(v.toFixed(compare === "pct" ? 2 : 1)));
    const body = shown.map((r, i) => [r.month, PROVINCES[province], ...chart.series.map(x => round(x.values[i]))]);
    const slug = target.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    const parts = [slug, measure, `per_${rate}`, compare === "value" ? null : compare, province === "All" ? null : province, months[0], months[months.length - 1]];
    saveCsv(`${parts.filter(Boolean).join("_")}.csv`, [header, ...body]);
  };
  // The selected operator's whole monthly series as a CSV, from the rows already loaded (no backend call): every month
  // since 2022-01, one row for all provinces together plus one per province, volumes as Petrinex reports them and the
  // same in barrels / MMcf / boe, oldest month first
  const exportMonthly = () => {
    const all = data?.rows || [];
    if (!all.length) return;
    const round = (v, d = 1) => (v == null ? null : Number(v.toFixed(d)));
    const header = ["month", "province", "days", "oil_m3", "oil_bbl", "condensate_m3", "condensate_bbl", "gas_e3m3",
      "gas_mmcf", "gas_boe", "total_boe", "average_boe_per_day", "liquids_share", "water_produced_m3", "water_injected_m3",
      "source_water_m3", "steam_injected_m3", "flared_e3m3", "vented_e3m3", "fuel_e3m3", "wellbores_spudded",
      "facilities_bought", "facilities_sold", "aer_releases"];
    const order = { All: 0, AB: 1, SK: 2 };
    const body = [...all].sort((a, b) => a.month.localeCompare(b.month) || order[a.province] - order[b.province]).map(r => [
      r.month, PROVINCES[r.province] || r.province, r.days, round(r.oil_m3), round(r.oil_m3 * BBL_PER_M3),
      round(r.condensate_m3), round(r.condensate_m3 * BBL_PER_M3), round(r.gas_e3m3), round(r.gas_e3m3 * MCF_PER_E3M3 / 1000, 3),
      round(r.gas_e3m3 * BOE_PER_E3M3), round(boeOf(r)), round(boeOf(r) / r.days), round(r.liquids_share, 4),
      round(r.water_produced_m3), round(r.water_injected_m3), round(r.source_water_m3), round(r.steam_injected_m3),
      round(r.flared_e3m3), round(r.vented_e3m3), round(r.fuel_e3m3), r.wells_spudded, r.facilities_acquired,
      r.facilities_divested, r.releases]);
    const slug = target.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    const months = all.map(r => r.month).sort();
    saveCsv(`${slug}_monthly_production_${months[0]}_${months[months.length - 1]}.csv`, [header, ...body]);
  };
  const exportAll = async () => {
    setExportError(null);
    setExporting(true);
    try {
      await downloadMonthly(target);
    } catch (err) {
      setExportError(err.message);
    } finally {
      setExporting(false);
    }
  };

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;
  if (!targets.length) {
    return <div style={ui.page}><Card title="Data overview"><div style={ui.statusLine}>No target list yet: add
      business_context/target_operators.csv (see its README).</div></Card></div>;
  }

  return (
    <>
      {/* The page's filters as a sticky bar under the top bar (like the control panel's section bar): they stay in
          reach while scrolling the panels. On phones each filter is one scrolling row with no label (global.css). */}
      <div className="section-nav data-filters" style={s.filterBar} role="region" aria-label="Filters">
      <div style={s.controls}>
        <label style={s.control}>
          <span className="filter-label" style={ui.label}>Operator</span>
          <select style={s.select} value={target} onChange={e => setTarget(e.target.value)} aria-label="Target operator">
            {targets.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}
          </select>
        </label>
        {data && (
          // Every province Atlas covers is always listed; one the operator has no data in is greyed out, and the line
          // under the chips says which provinces it does have
          <div style={s.control}>
            <span className="filter-label" style={ui.label}>Province</span>
            <Chips options={["All", "AB", "SK"].map(p => [p, PROVINCES[p]])} value={province} onChange={setProvince}
              disabled={["AB", "SK"].filter(p => !data.provinces.includes(p))}
              disabledTitle={key => `No ${PROVINCES[key]} production data for this operator`} />
            <span className="filter-note" style={s.controlNote}>
              {data.provinces.length
                ? `Data in ${data.provinces.map(p => PROVINCES[p]).join(" and ")}${data.provinces.length < 2
                  ? ` only (none in ${["AB", "SK"].filter(p => !data.provinces.includes(p)).map(p => PROVINCES[p]).join(", ")})` : ""}`
                : "No production data in Alberta or Saskatchewan"}
            </span>
          </div>
        )}
        <div style={s.control}>
          <span className="filter-label" style={ui.label}>Rate</span>
          <Chips options={RATES} value={rate} onChange={setRate} />
        </div>
        <div style={s.control}>
          <span className="filter-label" style={ui.label}>Range</span>
          <Chips options={RANGES.map(([key, label]) => [key, label])} value={range.first ? null : range.preset}
            onChange={preset => setRange({ preset })} />
        </div>
      </div>
      </div>

      <div style={ui.page}>
      {error && <div style={ui.alert}>{error}</div>}

      {data && (
        <div style={{ ...s.body, opacity: loading ? 0.5 : 1 }}>
          <OverviewHeader name={target} groupName={data.group_name} codes={data.ba_codes || []} provinces={data.provinces}
            firstMonth={rows.length ? monthLabel(rows[0].month) : null} lastMonth={rows.length ? monthLabel(rows[rows.length - 1].month) : null}
            hero={hero}
            action={<Button variant="secondary" style={s.exportButton} onClick={exportMonthly} disabled={!data.rows?.length}
              title="Every month since 2022-01 for this operator's company group: all provinces together plus each province">
              <DownloadIcon />Export CSV
            </Button>} />

          {endRow && (
            <Card title="Key figures" aside={<span style={ui.muted}>{rangeText} · {shown.length} months · {province === "All" ? data.provinces.map(p => PROVINCES[p]).join(" + ") : PROVINCES[province]}</span>}
              info={<>
                <div>{rate === "day" ? "Average per day = each month's total ÷ its days (Petrinex reports monthly totals); averages over several months = their total ÷ their days."
                  : "Monthly totals: short months (February) dip; switch to per day to compare months evenly. Averages over several months = their total ÷ their months."}</div>
                <div style={{ marginTop: 4 }}>The latest month or two are preliminary: operators amend recent months, so every update
                  re-downloads the last 12. "vs a year earlier" compares the last 3 months with the same 3 months a year before.</div>
                <div style={{ marginTop: 4 }}>Green is a change in the operator's favour, red against it: more production is
                  favourable, more water isn't. Grey: about unchanged.</div>
                <div style={{ marginTop: 4 }}>Trend lines start at zero, so their heights compare across rows; the faint line is the
                  range average. Gross operated volumes (100% of the facilities the group operates); companies merged into the
                  group are counted for the whole period (pro forma).</div>
              </>}>
              <KeyFigures rows={figures} columns={{
                latest: `${isLatest ? "Latest month" : "Last month shown"} · ${monthLabel(endRow.month)}`, preliminary,
                last3: "Last 3 months", range: "Range average" }} />
              <MixBars title="Production mix by energy content (boe)" bars={mix}
                info="Shares of energy, not value: 6 Mcf of gas counts as 1 barrel, an energy equivalence that says nothing about price. Atlas has no prices, so there's no value split; the Liquids row above shows the oil and condensate trend." />
            </Card>
          )}

          <Card title={chart.title + (compare === "value" ? "" : ` · ${COMPARE.find(c => c[0] === compare)[1].toLowerCase()}`)}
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
              can still be revised by Petrinex. Drag across the chart to zoom into those months. Petrinex reports monthly
              totals only: per day is the month's average daily rate (its total ÷ its days, so months compare evenly), not
              a daily reading; per month is the total, which also changes with the month's length (February dips).</>}>
            <div style={s.chartControls}>
              <div style={s.control}>
                <span style={ui.label}>Show</span>
                <Chips options={MEASURES.map(m => [m.key, m.label])} value={measure} onChange={setMeasure} />
              </div>
              <div style={s.control}>
                <span style={ui.label}>Compare</span>
                <Chips options={COMPARE} value={compare} onChange={setCompare} />
              </div>
            </div>
            {chart.series.length > 1 && (
              <div style={s.legend}>
                {chart.series.map(x => (
                  <span key={x.key} style={s.legendItem}><span style={{ ...s.lineKey, background: x.color }} />{x.label}</span>
                ))}
              </div>
            )}
            {hasData ? (
              <TimeSeriesChart months={months} series={chart.series} unit={compare === "pct" ? "" : chart.unit}
                formatValue={format} onZoom={months.length > 2 ? zoom : null} includeZero={compare !== "value"}
                tickFormat={tickFormat} detail={detail} />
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
                          {chart.series.map(x => <td key={x.key} style={s.tdNum}>{x.values[i] == null ? "—" : format(x.values[i])}</td>)}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            {showTable && (
              <div style={s.exportBar}>
                <span style={ui.muted}>CSV: the {shown.length} months shown, oldest first</span>
                <span style={s.exportActions}>
                  <button type="button" style={ui.linkBtn} disabled={exporting} onClick={exportAll}
                    title="Every monthly column for this operator, plus production by facility type and by area (a zip)">
                    {exporting ? "Exporting…" : "All monthly columns (zip)"}
                  </button>
                  <Button variant="secondary" style={s.exportButton} disabled={!shown.length} onClick={exportTable}>
                    <DownloadIcon />Export table (CSV)
                  </Button>
                </span>
              </div>
            )}
            {exportError && <div style={{ ...ui.alert, marginTop: 10 }}>{exportError}</div>}
          </Card>

          {shown.length > 0 && (
            // Two columns of about equal height on a wide screen (areas + activity, water + flaring), one on a phone
            <div style={s.panels}>
              <div style={s.panelColumn}>
                <AreaPanel areas={areas} loading={areasLoading} shown={shown} province={province} rate={rate} />
                <ActivityPanel shown={shown} province={province} />
              </div>
              <div style={s.panelColumn}>
                <WaterPanel shown={shown} rate={rate} />
                <FlaringPanel shown={shown} rate={rate} />
              </div>
            </div>
          )}
        </div>
      )}
      {!data && loading && <div style={ui.muted}>Loading…</div>}
      </div>
    </>
  );
}

// A row of toggle buttons (one selected, or none)
// disabled: keys shown but not selectable (greyed out, with disabledTitle(key) as their tooltip)
function Chips({ options, value, onChange, disabled = [], disabledTitle }) {
  return (
    <div className="filter-chips" style={s.chips} role="group">
      {options.map(([key, label]) => {
        const off = disabled.includes(key);
        return (
          <button key={key} type="button" onClick={() => !off && onChange(key)} aria-pressed={value === key}
            disabled={off} title={off && disabledTitle ? disabledTitle(key) : undefined}
            style={{ ...s.chip, ...(value === key ? s.chipOn : {}), ...(off ? s.chipOff : {}) }}>{label}</button>
        );
      })}
    </div>
  );
}

const s = {
  filterBar: { zIndex: 9, background: C.nav, borderBottom: `1px solid ${C.border}`, boxShadow: "0 2px 6px rgba(0,0,0,0.25)" },
  controls: { maxWidth: 1320, margin: "0 auto", padding: "8px 24px 10px", display: "flex", flexWrap: "wrap",
              gap: "8px 24px", alignItems: "flex-start" },
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  chartControls: { display: "flex", flexWrap: "wrap", gap: "10px 24px", marginBottom: 12 },
  select: { ...ui.input, minWidth: 260, maxWidth: "100%", padding: "5px 8px" },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  chip: {
    background: "transparent", color: C.textSoft, border: `1px solid ${C.border}`, borderRadius: 2, padding: "5px 10px",
    fontFamily: "inherit", fontSize: 13, cursor: "pointer", whiteSpace: "nowrap", flex: "none"
  },
  chipOn: { color: C.black, background: C.gold, border: `1px solid ${C.gold}`, fontWeight: 700 },
  chipOff: { color: C.muted, border: `1px dashed ${C.border}`, textDecoration: "line-through", cursor: "not-allowed", opacity: 0.7 },
  controlNote: { ...ui.muted, fontSize: 12 },
  body: { display: "flex", flexDirection: "column", gap: 16, transition: "opacity 120ms" },
  panels: { display: "flex", flexWrap: "wrap", gap: 16, alignItems: "flex-start" },
  panelColumn: { flex: "1 1 520px", minWidth: 0, display: "flex", flexDirection: "column", gap: 16 },
  aside: { display: "inline-flex", alignItems: "center", gap: 14 },
  legend: { display: "flex", flexWrap: "wrap", gap: "6px 18px", marginBottom: 10 },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: C.textSoft },
  lineKey: { width: 16, height: 3, borderRadius: 2, flex: "none" },
  footer: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 10 },
  tableWrap: { maxHeight: 360, overflow: "auto", marginTop: 10, border: `1px solid ${C.border}` },
  exportBar: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 10 },
  exportActions: { display: "inline-flex", alignItems: "center", gap: 16, flexWrap: "wrap" },
  exportButton: { padding: "7px 12px" },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { position: "sticky", top: 0, background: C.nav, color: C.gold, textAlign: "left", padding: "6px 10px", fontWeight: 700 },
  thNum: { position: "sticky", top: 0, background: C.nav, color: C.gold, textAlign: "right", padding: "6px 10px", fontWeight: 700 },
  td: { padding: "4px 10px", color: C.textSoft, borderTop: `1px solid ${C.panelAlt}` },
  tdNum: { padding: "4px 10px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums", borderTop: `1px solid ${C.panelAlt}` }
};
