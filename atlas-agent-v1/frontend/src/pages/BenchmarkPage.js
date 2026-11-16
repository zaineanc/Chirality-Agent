import React, { useEffect, useMemo, useState } from "react";
import OperatorSelect from "../components/common/OperatorSelect";
import ViewList from "../components/data/ViewList";
import StatTiles from "../components/data/StatTiles";
import DataTable, { fileName } from "../components/data/DataTable";
import { OperatorRanges, YearLines, WellBars } from "../components/benchmark/BenchmarkCharts";
import Scorecard, { STANDING } from "../components/benchmark/Scorecard";
import SearchSelect from "../components/benchmark/SearchSelect";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { getBcBenchmark } from "../api/client";
import { C, FONT_DISPLAY, R, ui } from "../styles/theme";

// Benchmarks: an operator's BC horizontal wells against a peer group on drilling, completion and first-year production
// metrics (docs/research/2026-11-13-bc-drilling-completions-benchmark.md; every number from /data/bc-benchmark).
// The comparison reads in three steps:
//   1. the peer group (the bar): the operator, then its formations, its fields there and its spud years (every list only
//      offers what the operator drilled), peers anonymous or named; the line under the bar says who it is compared with;
//   2. the overview (Scorecard): every metric at once: its median, the peers', where it sits among peer wells, its
//      standing (ahead, in line, behind) and rank;
//   3. one metric (the rail): its tiles, then where it ranks among operators, how it moved by spud year, or its wells.
// A metric, chart or option with no data for the operator is left out (the app's rule).
const OVERVIEW = "overview";
const CHARTS = [["operators", "Where it ranks"], ["years", "Over time"], ["wells", "Its wells"]];
const PHONE = "(max-width: 860px)";
const BETTER = { low: "lower is better", high: "higher is better" };

export default function BenchmarkPage({ status, dataVersion }) {
  const phone = useMediaQuery(PHONE);
  const all = useMemo(() => status?.target_operators || [], [status]);
  const targets = useMemo(() => all.filter(t => (t.provinces || []).includes("BC")), [all]);
  const [target, setTarget] = useRemembered("atlas.data.operator", "");
  const [metric, setMetric] = useRemembered("atlas.bench.view", OVERVIEW);
  const [chart, setChart] = useRemembered("atlas.bench.chart", "operators");
  const [asTable, setAsTable] = useState(false);
  const [formation, setFormation] = useState(null);  // null = the operator's own most common one
  const [field, setField] = useState("");
  const [years, setYears] = useState([null, null]);   // null = the backend's defaults (the operator's span)
  const [names, setNames] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  const shown = targets.some(t => t.name === target) ? target : targets[0]?.name;
  useEffect(() => { setFormation(null); setField(""); setYears([null, null]); }, [shown]);  // its own options
  useEffect(() => {
    if (!shown) return;
    let current = true;
    setLoading(true);
    setError(null);
    getBcBenchmark({ target: shown, formation, field, first_year: years[0], last_year: years[1], names })
      .then(d => { if (current) setData(d); })
      .catch(e => { if (current) setError(e.message); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [shown, formation, field, years[0], years[1], names, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;
  if (!targets.length) return <div style={ui.page}><div style={ui.statusLine}>No operator on the target list has BC wells.</div></div>;

  const g = data?.group;
  // only the metrics the operator has wells for
  const metrics = data ? data.metrics.filter(m => data.stats[m.key].target.n > 0) : [];
  const meta = metrics.find(m => m.key === metric);
  const overview = !meta;
  const stat = meta && data.stats[meta.key];
  const digits = meta?.digits ?? 0;
  const format = v => formatWith(v, digits);
  const t = stat?.target, peer = stat?.peer;

  const cards = metrics.map(m => {
    const x = data.stats[m.key];
    return { key: m.key, label: m.label, group: m.group, unit: m.unit, better: m.better, n: x.target.n,
             mine: formatWith(x.target.median, m.digits), peer: formatWith(x.peer.p50, m.digits),
             percentile: x.target.percentile, standing: x.target.standing, rank: x.target.rank, ranked: x.target.ranked };
  });
  const tally = s => cards.filter(c => c.standing === s).length;
  const rail = [
    { key: OVERVIEW, label: "Overview", group: null, value: `${tally("ahead")} ahead · ${tally("behind")} behind`,
      sub: `${tally("in line")} in line · ${cards.filter(c => !c.better).length} design` },
    ...cards.map(c => ({ key: c.key, label: c.label, group: c.group, value: `${c.mine} ${c.unit}`,
                         sub: c.standing ? `${STANDING[c.standing].glyph} ${STANDING[c.standing].text} · P${c.percentile}`
                           : `peers ${c.peer} ${c.unit}`,
                         trend: data.trend[c.key].target.filter(v => v != null).length > 1 ? data.trend[c.key].target : null }))
  ];

  const wells = data && meta ? data.wells.rows.map(r => {
    const row = Object.fromEntries(data.wells.fields.map((f, i) => [f, r[i]]));
    return { key: row.wa_num, label: row.well_name || `WA ${row.wa_num}`, sub: `WA ${row.wa_num} · spud ${row.spud_date || "—"}`,
             value: row[meta.key], row };
  }) : [];
  // the charts with something to draw for this metric
  const trend = meta && data.trend[meta.key];
  const charts = !meta ? [] : CHARTS.filter(([key]) => key === "operators" ? stat.operators.length >= 2
    : key === "years" ? trend.years.length >= 2 && trend.target.some(v => v != null)
    : wells.some(w => w.value != null));
  const view = charts.some(([key]) => key === chart) ? chart : charts[0]?.[0];

  const comparedTo = t?.percentile == null ? "—" : `P${t.percentile}`;
  const tiles = stat ? [
    { key: "mine", label: `${shown} · median`, value: format(t.median), sub: `${meta.unit} · ${t.n.toLocaleString()} wells` },
    { key: "peer", label: "Peers · median", value: format(peer.p50), sub: `${meta.unit} · ${peer.n.toLocaleString()} wells` },
    { key: "pct", label: "Among peer wells", value: comparedTo,
      sub: t.percentile == null ? "no wells" : meta.better ? `${STANDING[t.standing].text} · better than ${t.percentile}%`
        : `above ${t.percentile}% · a design choice` },
    ...(meta.better ? [{ key: "rank", label: "Rank", value: t.rank ? `${t.rank} of ${t.ranked}` : "—",
                         sub: t.rank ? "operators with 5+ wells" : "fewer than 5 wells" }] : [])
  ] : [];

  const table = !stat ? null : view === "wells" ? {
    rows: wells.map(w => w.row), file: fileName(shown, "bc_wells", meta.key),
    columns: [{ key: "well", label: "Well", value: r => r.well_name || r.wa_num },
              { key: "wa", label: "WA", value: r => r.wa_num }, { key: "spud", label: "Spud", value: r => r.spud_date },
              ...metrics.map(m => ({ key: m.key, label: `${m.label} (${m.unit})`, value: r => r[m.key],
                                     format: v => formatWith(v, m.digits), digits: m.digits }))]
  } : view === "years" ? {
    rows: trend.years.map((y, i) => ({ y, mine: trend.target[i], peer: trend.peer[i] })),
    file: fileName(shown, "bc_by_year", meta.key),
    columns: [{ key: "y", label: "Spud year", value: r => r.y }, { key: "mine", label: `${shown} median (${meta.unit})`, value: r => r.mine, format },
              { key: "peer", label: `Peers median (${meta.unit})`, value: r => r.peer, format }]
  } : {
    rows: stat.operators, file: fileName(shown, "bc_operators", meta.key),
    columns: [{ key: "op", label: "Operator", value: o => o[0] }, { key: "n", label: "Wells", value: o => o[1], digits: 0 },
              { key: "p25", label: `P25 (${meta.unit})`, value: o => o[2], format }, { key: "med", label: `Median (${meta.unit})`, value: o => o[3], format },
              { key: "p75", label: `P75 (${meta.unit})`, value: o => o[4], format }]
  };
  const scoreTable = {
    rows: cards, file: fileName(shown, "bc_scorecard", "all"),
    columns: [{ key: "group", label: "Group", value: c => c.group }, { key: "metric", label: "Metric", value: c => `${c.label} (${c.unit})` },
              { key: "mine", label: `${shown} median`, value: c => c.mine }, { key: "peer", label: "Peers median", value: c => c.peer },
              { key: "pct", label: "Percentile", value: c => c.percentile, digits: 0 },
              { key: "standing", label: "Standing", value: c => (c.standing ? STANDING[c.standing].text : "Design") },
              { key: "rank", label: "Rank", value: c => (c.rank ? `${c.rank} of ${c.ranked}` : "") }]
  };

  const span = data?.years;
  const yearOptions = span ? Array.from({ length: span[1] - span[0] + 1 }, (_, k) => span[0] + k) : [];
  const fieldTotal = (data?.fields || []).reduce((n, f) => n + f[1], 0);

  return (
    <div style={phone ? s.pagePhone : s.page}>
      <div className="data-filters" style={s.bar} role="region" aria-label="Peer group">
        <div style={s.barInner}>
          <OperatorSelect targets={targets} value={shown} onChange={setTarget} labelClassName="filter-label" />
          <SearchSelect label="Formation" placeholder="Search formations" value={g?.formation ?? formation}
            options={(data?.formations || []).map(([c, n, w]) => [c, n, w])}
            onChange={v => { setFormation(v); setField(""); setYears([null, null]); }} />
          {(data?.fields || []).length > 1 && (
            <SearchSelect label="Field" placeholder="Search fields" value={g?.field ?? ""} width={220}
              options={[["", "All fields", fieldTotal], ...data.fields.map(([f, w]) => [f, titleCase(f), w])]} onChange={setField} />
          )}
          {yearOptions.length > 1 && (
            <div style={s.control}>
              <span className="filter-label" style={ui.label}>Spud years</span>
              <span style={s.row}>
                <select style={s.select} aria-label="First spud year" value={g?.first_year ?? ""}
                  onChange={e => setYears([Number(e.target.value), years[1] ?? g?.last_year])}>
                  {yearOptions.filter(y => y <= (g?.last_year ?? y)).map(y => <option key={y} value={y}>{y}</option>)}
                </select>
                <span style={ui.muted}>–</span>
                <select style={s.select} aria-label="Last spud year" value={g?.last_year ?? ""}
                  onChange={e => setYears([years[0] ?? g?.first_year, Number(e.target.value)])}>
                  {yearOptions.filter(y => y >= (g?.first_year ?? y)).map(y => <option key={y} value={y}>{y}</option>)}
                </select>
              </span>
            </div>
          )}
          <div style={s.control}>
            <span className="filter-label" style={ui.label}>Peers</span>
            <Chips options={[[false, "Anonymous"], [true, "Named"]]} value={names} onChange={setNames} label="Peers" />
          </div>
        </div>
        {g && (
          <div style={s.groupLine}>
            <span style={s.groupStep}>Compared with</span>
            <b style={{ color: C.text }}>{g.wells.toLocaleString()}</b> horizontal {g.formation_name} wells
            {" "}from <b style={{ color: C.text }}>{g.operators}</b> operators · {g.field ? titleCase(g.field) : "all fields"}
            {" "}· spud {g.first_year === g.last_year ? g.first_year : `${g.first_year}–${g.last_year}`}
            {" "}· {shown}: <b style={{ color: C.text }}>{g.target_wells.toLocaleString()}</b> wells
            {g.operators < 5 && <span style={{ color: C.gold }}> · fewer than 5 operators</span>}
          </div>
        )}
      </div>

      {error && <div style={{ ...ui.alert, margin: "12px 24px 0" }}>{error}</div>}
      {!data && loading && <div style={{ ...ui.muted, padding: 24 }}>Loading…</div>}
      {data && !metrics.length && (
        <div style={{ ...ui.statusLine, padding: "16px 24px" }}>No horizontal wells for {shown} in this group.</div>
      )}

      {data && metrics.length > 0 && (
        <div style={{ ...(phone ? s.bodyPhone : s.body), opacity: loading ? 0.5 : 1 }}>
          {phone ? <ViewList horizontal views={rail.map(v => ({ key: v.key, label: v.label }))} value={overview ? OVERVIEW : meta.key}
            onChange={setMetric} controls="bench-stage" label="Metrics" /> : (
            <aside style={s.rail}>
              <ViewList views={rail.slice(0, 1)} value={overview ? OVERVIEW : meta.key} onChange={setMetric}
                controls="bench-stage" label="Overview" />
              {["Drilling", "Completions", "Results"].filter(group => rail.some(v => v.group === group)).map(group => (
                <div key={group} style={s.railGroup}>
                  <span style={s.railHead}>{group}</span>
                  <ViewList views={rail.filter(v => v.group === group)} value={overview ? OVERVIEW : meta.key} onChange={setMetric}
                    controls="bench-stage" label={group} />
                </div>
              ))}
            </aside>
          )}

          <section id="bench-stage" role="tabpanel" aria-label={overview ? "Overview" : meta.label} style={s.stage}>
            <div style={s.stageHead}>
              <div style={{ minWidth: 0 }}>
                <h1 style={s.title}>{overview ? `${shown} against its peers` : meta.label}</h1>
                <span style={ui.muted}>
                  {overview ? "Medians of each operator's wells · percentile among peer wells"
                    : `${meta.unit}${meta.better ? ` · ${BETTER[meta.better]}` : " · a design choice, not ranked"}`}
                </span>
              </div>
              <div style={s.headRight}>
                {!overview && charts.length > 1 && <Chips options={charts} value={view} onChange={setChart} label="Chart" />}
                {(overview || charts.length > 0) && (
                  <Chips options={[[false, overview ? "Scorecard" : "Chart"], [true, "Table"]]} value={asTable} onChange={setAsTable} label="Show as" />
                )}
              </div>
            </div>

            {overview ? (
              asTable ? <DataTable key="scorecard" collapsible={false} columns={scoreTable.columns} rows={scoreTable.rows}
                file={scoreTable.file} height={420} />
                : <Scorecard rows={cards} operator={shown} onOpen={setMetric} phone={phone} />
            ) : (
              <>
                <StatTiles tiles={tiles} />
                {view && !asTable && (
                  <div style={s.legend}>
                    <span style={s.legendItem}><span style={{ ...s.key, background: "#3987e5" }} />{shown}</span>
                    {view === "operators" && <span style={s.legendItem}><span style={{ ...s.key, background: "#6b7686" }} />Other operators</span>}
                    <span style={s.legendItem}><span style={s.dash} />Peers' median</span>
                    {view !== "years" && <span style={s.legendItem}><span style={s.band} />Peers' middle half</span>}
                  </div>
                )}
                {view && (
                  <div style={s.canvas}>
                    {asTable ? <DataTable key={`${view}${meta.key}`} collapsible={false} columns={table.columns} rows={table.rows}
                      file={table.file} height={420} />
                      : view === "operators" ? <OperatorRanges rows={stat.operators} peer={peer} format={format} unit={meta.unit}
                        better={meta.better} />
                      : view === "years" ? <YearLines years={trend.years} target={trend.target} peer={trend.peer} format={format}
                        unit={meta.unit} label={shown} />
                      : <WellBars wells={wells} peer={peer} format={format} unit={meta.unit} />}
                  </div>
                )}
              </>
            )}
            <div style={s.note}>Wells by their current operator · BC Energy Regulator</div>
          </section>
        </div>
      )}
    </div>
  );
}

const formatWith = (v, digits) => (v == null ? "—" : Number(v).toLocaleString(undefined, {
  minimumFractionDigits: digits > 2 ? digits : 0, maximumFractionDigits: digits }));
const titleCase = text => String(text).toLowerCase().replace(/\b\w/g, c => c.toUpperCase());

function Chips({ options, value, onChange, label }) {
  return (
    <div style={s.chips} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={String(key)} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          style={{ ...ui.chip, padding: "4px 11px", ...(value === key ? { ...ui.chipOn, fontWeight: 600 } : {}) }}>{text}</button>
      ))}
    </div>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column" },
  pagePhone: { display: "flex", flexDirection: "column" },
  bar: { background: C.bg, borderBottom: `1px solid ${C.line}` },
  barInner: { maxWidth: 1480, margin: "0 auto", padding: "8px 24px 8px", display: "flex", flexWrap: "wrap", gap: "8px 24px",
              alignItems: "flex-end" },
  groupLine: { maxWidth: 1480, margin: "0 auto", padding: "0 24px 10px", fontSize: 13, color: C.textSoft, lineHeight: 1.5,
               boxSizing: "border-box" },
  groupStep: { color: C.muted, marginRight: 6 },
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  row: { display: "flex", alignItems: "center", gap: 6 },
  select: { ...ui.input, minWidth: 0, padding: "6px 10px", cursor: "pointer", maxWidth: "100%" },
  body: { width: "100%", maxWidth: 1480, margin: "0 auto", padding: "16px 24px 24px", display: "grid",
          gridTemplateColumns: "268px minmax(0, 1fr)", gap: 16, boxSizing: "border-box", transition: "opacity 120ms" },
  bodyPhone: { padding: "12px 12px 20px", display: "flex", flexDirection: "column", gap: 12 },
  rail: { display: "flex", flexDirection: "column", gap: 14 },
  railGroup: { display: "flex", flexDirection: "column", gap: 4 },
  railHead: { fontSize: 12, fontWeight: 600, color: C.muted, padding: "0 12px" },
  stage: { background: C.surface, borderRadius: R.panel, padding: "16px 20px 14px", minWidth: 0, display: "flex",
           flexDirection: "column", gap: 12 },
  stageHead: { display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "8px 16px", flexWrap: "wrap" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text, overflowWrap: "anywhere" },
  headRight: { display: "flex", flexWrap: "wrap", gap: "8px 14px", alignItems: "center" },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 18px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  key: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  dash: { width: 16, height: 0, borderTop: "2px dashed #d3dbe4", flex: "none" },
  band: { width: 16, height: 10, background: "rgba(211, 219, 228, 0.16)", flex: "none" },
  canvas: { minHeight: 200, minWidth: 0 },
  note: { fontSize: 12, color: C.muted, paddingTop: 10, borderTop: `1px solid ${C.line}` }
};
