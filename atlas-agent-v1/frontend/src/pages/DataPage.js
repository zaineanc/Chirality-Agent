import React, { useEffect, useMemo, useState } from "react";
import Card from "../components/common/Card";
import Tile from "../components/status/Tile";
import Button from "../components/common/Button";
import DownloadIcon from "../components/common/DownloadIcon";
import CoverageNote from "../components/data/CoverageNote";
import TimeSeriesChart, { monthLabel, tickLabel } from "../components/data/TimeSeriesChart";
import { getProduction, downloadMonthly } from "../api/client";
import { C, ui } from "../styles/theme";

// Data: a target operator's monthly production from the Petrinex volumetric data, for its whole company group
// (as in the reports and the monthly export). Pick the operator, the province, what to plot and the range; drag
// across the chart to zoom into a few months.
const BBL_PER_M3 = 6.2898;
const MCF_PER_E3M3 = 35.3147;       // 1 10³m³ of gas = 35.3147 thousand cubic feet
const BOE_PER_E3M3 = MCF_PER_E3M3 / 6;  // gas: 6 Mcf = 1 boe, as in the summaries and reports
// Series colours: the validated categorical order (blue, aqua, orange), all >= 3:1 on the chart's surface; the total
// is a neutral line, so it never looks like a fourth product
const BLUE = "#3987e5", AQUA = "#199e70", ORANGE = "#d95926", TOTAL = "#d9d9d9";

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
const whole = v => Math.round(v).toLocaleString();
// The sign follows the rounded value, so a tiny drop shows as 0.0%, not −0.0%
const sign = r => (r > 0 ? "+" : r < 0 ? "−" : "");
const signed = v => { const r = Math.round(v); return `${sign(r)}${Math.abs(r).toLocaleString()}`; };
const signedPct = v => { const r = Number(v.toFixed(1)); return `${sign(r)}${Math.abs(r).toFixed(1)}%`; };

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
  const scale = (v, r) => (per === "day" ? v / r.days : v);
  // Per day is always an average (Petrinex reports monthly totals), so every per-day unit says so: "average bbl/day"
  const u = unit => (per === "day" ? `average ${unit}/day` : `${unit}/month`);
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
        { key: "gas", label: `Gas (${u("boe")})`, color: ORANGE, values: rows.map(r => scale(gas(r), r)) }
      ] };
    }
  }
}

// The last tile: a ratio that goes with the measure, for one month (shares on a boe basis; water per barrel of oil)
function ratioFor(measure, r) {
  const oil = r.oil_m3 * BBL_PER_M3, cond = r.condensate_m3 * BBL_PER_M3, gas = r.gas_e3m3 * BOE_PER_E3M3;
  const boe = oil + cond + gas;
  const share = v => (boe > 0 ? `${((v / boe) * 100).toFixed(0)}%` : "—");
  switch (measure) {
    case "oil":
      return { label: "Oil share", value: share(oil), sub: "of production (boe)",
               info: "Oil as a share of all production in boe (oil and condensate in barrels, gas at 6 Mcf per barrel)." };
    case "gas":
      return { label: "Gas share", value: share(gas), sub: "of production (boe)",
               info: "Gas (at 6 Mcf per barrel) as a share of all production in boe: the gas weighting." };
    case "water":
      return { label: "Water-oil ratio", value: r.oil_m3 > 0 ? `${(r.water_produced_m3 / r.oil_m3).toFixed(1)} : 1` : "—",
               sub: "water produced per unit of oil",
               info: "Produced water ÷ oil (same unit, so also barrels per barrel). A higher ratio means more water to handle, treat or dispose of per barrel." };
    default:
      return { label: "Liquids share", value: share(oil + cond), sub: "of production (boe)",
               info: "Oil and condensate as a share of all production in boe: the oil vs. gas weighting." };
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

  // The tiles follow the picks (operator, province, measure, rate, range), in four groups: the last month shown (the
  // main line, Total for production, and a companion: oil in bbl, or total boe when oil is the measure), its change
  // (vs the month before and the same month a year earlier, looked up in every month so it works at the start of a
  // range), the range's average (the same two lines) and the mix (the measure's ratio, for the month and the range)
  const companion = chartFor(measure === "oil" ? "production" : "oil", rows, rate);
  const gasLine = chartFor("gas", rows, rate);  // the latest month's gas tile (left out when gas is the measure)
  const end = shown.length ? startAt + shown.length - 1 : -1;  // the last month shown, as an index into rows
  const valueAt = (line, i) => (i >= 0 && line.series[0].values[i] != null ? line.series[0].values[i] : null);
  const at = i => valueAt(full, i);
  const vs = (a, b) => (a != null && b ? (a / b - 1) * 100 : null);
  const endRow = rows[end], prevRow = rows[end - 1], yearRow = rows[end - 12];
  // The range's average: its total ÷ its days (per day) or ÷ its months (per month)
  const days = shown.reduce((sum, r) => sum + r.days, 0);
  const rangeAverage = key => {
    if (!shown.length) return null;
    const total = chartFor(key, shown, "month").series[0].values.reduce((sum, v) => sum + v, 0);
    return rate === "day" ? total / days : total / shown.length;
  };
  const companionKey = measure === "oil" ? "production" : "oil";
  const gasRangeBoe = rangeAverage("gas") == null ? null : rangeAverage("gas") * BOE_PER_E3M3;  // gas in boe
  const amount = v => (v == null ? "—" : `${whole(v)} ${chart.short}`);
  // A tile's headline: the number, then its unit in smaller type
  const headline = (v, unit = chart.short) => (v == null ? "—" : <>{whole(v)} <span style={s.tileUnit}>{unit}</span></>);
  const rangeSums = ["oil_m3", "condensate_m3", "gas_e3m3", "water_produced_m3"]
    .reduce((sum, k) => ({ ...sum, [k]: shown.reduce((t, r) => t + (r[k] || 0), 0) }), {});
  const ratioMonth = endRow && ratioFor(measure, endRow);
  const ratioRange = shown.length ? ratioFor(measure, rangeSums) : null;
  const rangeText = shown.length ? `${monthLabel(shown[0].month)} – ${monthLabel(endRow.month)} · ${shown.length} months` : "";
  const monthText = rate === "day" ? "averaged over the month's days" : "the month's total";
  const rangeAvgText = rate === "day" ? "averaged over the range's days" : "average monthly total";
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
    <div style={ui.page}>
      <div style={s.controls}>
        <label style={s.control}>
          <span style={ui.label}>Operator</span>
          <select style={s.select} value={target} onChange={e => setTarget(e.target.value)} aria-label="Target operator">
            {targets.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}
          </select>
        </label>
        {data && (
          // Every province Atlas covers is always listed; one the operator has no data in is greyed out, and the line
          // under the chips says which provinces it does have
          <div style={s.control}>
            <span style={ui.label}>Province</span>
            <Chips options={["All", "AB", "SK"].map(p => [p, PROVINCES[p]])} value={province} onChange={setProvince}
              disabled={["AB", "SK"].filter(p => !data.provinces.includes(p))}
              disabledTitle={key => `No ${PROVINCES[key]} production data for this operator`} />
            <span style={s.controlNote}>
              {data.provinces.length
                ? `Data in ${data.provinces.map(p => PROVINCES[p]).join(" and ")}${data.provinces.length < 2
                  ? ` only (none in ${["AB", "SK"].filter(p => !data.provinces.includes(p)).map(p => PROVINCES[p]).join(", ")})` : ""}`
                : "No production data in Alberta or Saskatchewan"}
            </span>
          </div>
        )}
        <div style={s.control}>
          <span style={ui.label}>Show</span>
          <Chips options={MEASURES.map(m => [m.key, m.label])} value={measure} onChange={setMeasure} />
        </div>
        <div style={s.control}>
          <span style={ui.label}>Rate</span>
          <Chips options={RATES} value={rate} onChange={setRate} />
        </div>
        <div style={s.control}>
          <span style={ui.label}>Compare</span>
          <Chips options={COMPARE} value={compare} onChange={setCompare} />
        </div>
        <div style={s.control}>
          <span style={ui.label}>Range</span>
          <Chips options={RANGES.map(([key, label]) => [key, label])} value={range.first ? null : range.preset}
            onChange={preset => setRange({ preset })} />
        </div>
      </div>

      {error && <div style={ui.alert}>{error}</div>}

      <CoverageNote />

      {data && (
        <div style={{ ...s.body, opacity: loading ? 0.5 : 1 }}>
          {endRow && (
            <div style={s.groups}>
              <TileGroup title={`Range average · ${rangeText}`}>
                <Tile label={chart.name} value={headline(rangeAverage(measure))} sub={rangeAvgText}
                  info={rate === "day" ? "The range's total ÷ its days: the average daily rate over the months shown."
                    : "The range's total ÷ its months: the average monthly total over the months shown."} />
                <Tile label={companion.name} value={headline(rangeAverage(companionKey), companion.short)} sub={rangeAvgText}
                  info={rate === "day" ? "The range's total ÷ its days, for the same months." : "The range's total ÷ its months, for the same months."} />
                {measure !== "gas" && (
                  <Tile label="Gas" value={headline(gasRangeBoe, rate === "day" ? "average boe/day" : "boe/month")}
                    sub={gasRangeBoe == null ? rangeAvgText
                      : `${whole(rangeAverage("gas"))} ${gasLine.short} ≈ ${whole(rangeAverage("gas") * MCF_PER_E3M3 / 1000)} MMcf/${rate}`}
                    info={<>Gas over the months shown, in barrels of oil equivalent (6 Mcf of gas = 1 boe, the same conversion as
                      Total production): gas isn't measured in barrels. The line under it is the same gas in thousand cubic metres
                      (as Petrinex reports it) and million cubic feet. Raw gas as each facility reports it: it can differ widely
                      from the gas companies report, so don't quote it as a company's gas production.</>} />
                )}
              </TileGroup>
              <TileGroup title={`${end === rows.length - 1 ? "Latest month" : "Last month shown"} · ${monthLabel(endRow.month)}`}>
                <Tile label={chart.name} value={headline(at(end))} sub={monthText}
                  info={<>{chart.name} in {monthLabel(endRow.month)}{rate === "day"
                    ? ", averaged over the month's days (Petrinex reports monthly totals)." : ", the month's total."}
                    {measure === "production" && " Oil and condensate in barrels plus gas at 6 Mcf per barrel."}</>} />
                <Tile label={companion.name} value={headline(valueAt(companion, end), companion.short)} sub={monthText}
                  info={companionKey === "oil" ? "Oil alone, in barrels (m³ × 6.2898), for the same month."
                    : "All production for the same month: oil and condensate in barrels plus gas at 6 Mcf per barrel."} />
                {measure !== "gas" && (
                  <Tile label="Gas" value={headline(valueAt(gasLine, end), gasLine.short)}
                    sub={valueAt(gasLine, end) == null ? monthText : `≈ ${whole(valueAt(gasLine, end) * MCF_PER_E3M3 / 1000)} MMcf/${rate}`}
                    info={<>Gas produced in {monthLabel(endRow.month)}{rate === "day" ? ", averaged over the month's days" : ", the month's total"},
                      in thousand cubic metres (10³m³) as Petrinex reports it; the line under it is the same in million cubic
                      feet (1 10³m³ = 35.3147 Mcf). Raw gas as each facility reports it: it can differ widely from the gas companies
                      report (see What these numbers cover), so don't quote it as a company's gas production.</>} />
                )}
              </TileGroup>
              <TileGroup title={`Change · ${chart.name}`}>
                <Tile label="vs last month" value={vs(at(end), at(end - 1)) == null ? "—" : signedPct(vs(at(end), at(end - 1)))}
                  sub={prevRow ? `${monthLabel(prevRow.month)}: ${amount(at(end - 1))}` : null}
                  info={rate === "day" ? "Against the month before. Average daily rates, so a short month doesn't look like a drop."
                    : "Against the month before. Monthly totals also change with the month's length (February dips): switch to per day to compare evenly."} />
                <Tile label="vs a year earlier" value={vs(at(end), at(end - 12)) == null ? "—" : signedPct(vs(at(end), at(end - 12)))}
                  sub={yearRow ? `${monthLabel(yearRow.month)}: ${amount(at(end - 12))}` : null}
                  info="Against the same month a year before. Includes companies merged into the group (pro forma)." />
              </TileGroup>
              <TileGroup title={`Mix · ${ratioMonth.label.toLowerCase()}`}>
                <Tile label={monthLabel(endRow.month)} value={ratioMonth.value} sub={ratioMonth.sub} info={ratioMonth.info} />
                <Tile label="Over the range" value={ratioRange.value} sub={ratioRange.sub}
                  info={`${ratioRange.info} Worked out on the range's totals.`} />
              </TileGroup>
            </div>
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
        </div>
      )}
      {!data && loading && <div style={ui.muted}>Loading…</div>}
    </div>
  );
}

// A titled group of related tiles, side by side
// A group of more than two tiles takes a whole row (its tiles wrap on a phone)
function TileGroup({ title, children }) {
  const wide = React.Children.toArray(children).length > 2;
  return (
    <div style={{ ...s.group, ...(wide ? s.groupWide : {}) }}>
      <div style={s.groupTitle}>{title}</div>
      <div style={wide ? s.groupTilesWide : s.groupTiles}>{children}</div>
    </div>
  );
}

// A row of toggle buttons (one selected, or none)
// disabled: keys shown but not selectable (greyed out, with disabledTitle(key) as their tooltip)
function Chips({ options, value, onChange, disabled = [], disabledTitle }) {
  return (
    <div style={s.chips} role="group">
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
  controls: { display: "flex", flexWrap: "wrap", gap: "12px 24px", alignItems: "flex-start" },
  control: { display: "flex", flexDirection: "column", gap: 6 },
  select: { ...ui.input, minWidth: 260, maxWidth: "100%" },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  chip: {
    background: "transparent", color: C.textSoft, border: `1px solid ${C.border}`, borderRadius: 2, padding: "6px 12px",
    fontFamily: "inherit", fontSize: 13, cursor: "pointer"
  },
  chipOn: { color: C.black, background: C.gold, border: `1px solid ${C.gold}`, fontWeight: 700 },
  chipOff: { color: C.muted, border: `1px dashed ${C.border}`, textDecoration: "line-through", cursor: "not-allowed", opacity: 0.7 },
  controlNote: { ...ui.muted, fontSize: 12 },
  body: { display: "flex", flexDirection: "column", gap: 16, transition: "opacity 120ms" },
  tileUnit: { fontSize: 14, fontWeight: 400, color: C.textSoft, whiteSpace: "nowrap" },
  // Two groups per row on a wide screen, one on a phone; each group's two tiles side by side
  groups: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(440px, 100%), 1fr))", gap: "14px 20px" },
  group: { display: "flex", flexDirection: "column", gap: 6, minWidth: 0 },
  groupTitle: { ...ui.label, color: C.gold },
  groupTiles: { display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 12 },
  groupWide: { gridColumn: "1 / -1" },
  groupTilesWide: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(190px, 100%), 1fr))", gap: 12 },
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
