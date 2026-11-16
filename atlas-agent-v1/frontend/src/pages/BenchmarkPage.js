import React, { useEffect, useMemo, useState } from "react";
import OperatorSelect from "../components/common/OperatorSelect";
import ViewList from "../components/data/ViewList";
import StatTiles from "../components/data/StatTiles";
import DataTable, { fileName } from "../components/data/DataTable";
import { OperatorRanges, YearLines, WellBars } from "../components/benchmark/BenchmarkCharts";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { getBcBenchmark } from "../api/client";
import { C, FONT_DISPLAY, R, ui } from "../styles/theme";

// Benchmarks: an operator's BC horizontal wells against a peer group on drilling, completion and first-year production
// metrics (docs/research/2026-11-13-bc-drilling-completions-benchmark.md; every number from /data/bc-benchmark). The bar
// picks the operator (shared with Operator Data), the peer group (target formation, field, spud years) and whether peers
// are named; the rail lists the metrics with the operator's median and percentile; the stage shows the picked metric:
// tiles, then the operators compared, the medians by spud year, or the operator's own wells (or any of them as a table).
const CHARTS = [["operators", "Operators"], ["years", "By spud year"], ["wells", "Wells"]];
const PHONE = "(max-width: 860px)";
const BETTER = { low: "lower is better", high: "higher is better" };

export default function BenchmarkPage({ status, dataVersion }) {
  const phone = useMediaQuery(PHONE);
  const all = useMemo(() => status?.target_operators || [], [status]);
  const targets = useMemo(() => all.filter(t => (t.provinces || []).includes("BC")), [all]);
  const [target, setTarget] = useRemembered("atlas.data.operator", "");
  const [metric, setMetric] = useRemembered("atlas.bench.metric", "days_per_well");
  const [chart, setChart] = useRemembered("atlas.bench.chart", "operators");
  const [asTable, setAsTable] = useState(false);
  const [formation, setFormation] = useState(null);  // null = the operator's own most common one
  const [field, setField] = useState("");
  const [years, setYears] = useState([null, null]);   // null = the backend's defaults
  const [names, setNames] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  const shown = targets.some(t => t.name === target) ? target : targets[0]?.name;
  useEffect(() => { setFormation(null); setField(""); }, [shown]);  // another operator: its own formation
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

  const meta = data?.metrics.find(m => m.key === metric) || data?.metrics[0];
  const stat = meta && data.stats[meta.key];
  const digits = meta?.digits ?? 0;
  const format = v => (v == null ? "—" : Number(v).toLocaleString(undefined, { minimumFractionDigits: digits > 2 ? digits : 0,
                                                                                 maximumFractionDigits: digits }));
  const g = data?.group;
  const rail = data ? data.metrics.map(m => {
    const t = data.stats[m.key].target;
    return { key: m.key, label: m.label, group: m.group, value: t.median == null ? null : `${formatWith(t.median, m.digits)} ${m.unit}`,
             sub: t.percentile == null ? `${t.n} wells` : m.better ? `P${t.percentile} · ${t.n} wells` : `${t.n} wells`,
             trend: data.trend[m.key].target.some(v => v != null) ? data.trend[m.key].target : null };
  }) : [];
  const t = stat?.target, peer = stat?.peer;
  const tiles = stat ? [
    { key: "mine", label: `${shown} · median`, value: format(t.median), sub: `${meta.unit} · ${t.n} wells` },
    { key: "peer", label: "Peers · median", value: format(peer.p50), sub: `${meta.unit} · ${peer.n} wells` },
    { key: "pct", label: "Percentile", value: meta.better && t.percentile != null ? `P${t.percentile}` : "—",
      sub: meta.better ? (t.percentile != null ? `better than ${t.percentile}% of peer wells` : "no wells") : "a design choice, not ranked" },
    { key: "rank", label: "Rank", value: t.rank ? `${t.rank} of ${t.ranked}` : "—", sub: "operators with 5+ wells" }
  ] : [];
  const wells = data ? data.wells.rows.map(r => {
    const row = Object.fromEntries(data.wells.fields.map((f, i) => [f, r[i]]));
    return { key: row.wa_num, label: row.well_name || `WA ${row.wa_num}`, sub: `WA ${row.wa_num} · spud ${row.spud_date || "—"}`,
             value: row[meta.key], row };
  }) : [];
  const yearOptions = data?.years ? Array.from({ length: data.years[1] - data.years[0] + 1 }, (_, k) => data.years[0] + k) : [];

  const table = !stat ? null : chart === "wells" ? {
    rows: wells.map(w => w.row), file: fileName(shown, "bc_wells", meta.key),
    columns: [{ key: "well", label: "Well", value: r => r.well_name || r.wa_num },
              { key: "wa", label: "WA", value: r => r.wa_num }, { key: "spud", label: "Spud", value: r => r.spud_date },
              ...data.metrics.map(m => ({ key: m.key, label: `${m.label} (${m.unit})`, value: r => r[m.key],
                                          format: v => formatWith(v, m.digits), digits: m.digits }))]
  } : chart === "years" ? {
    rows: data.trend[meta.key].years.map((y, i) => ({ y, mine: data.trend[meta.key].target[i], peer: data.trend[meta.key].peer[i] })),
    file: fileName(shown, "bc_by_year", meta.key),
    columns: [{ key: "y", label: "Spud year", value: r => r.y }, { key: "mine", label: `${shown} median (${meta.unit})`, value: r => r.mine, format },
              { key: "peer", label: `Peers median (${meta.unit})`, value: r => r.peer, format }]
  } : {
    rows: stat.operators, file: fileName(shown, "bc_operators", meta.key),
    columns: [{ key: "op", label: "Operator", value: o => o[0] }, { key: "n", label: "Wells", value: o => o[1], digits: 0 },
              { key: "p25", label: `P25 (${meta.unit})`, value: o => o[2], format }, { key: "med", label: `Median (${meta.unit})`, value: o => o[3], format },
              { key: "p75", label: `P75 (${meta.unit})`, value: o => o[4], format }]
  };

  return (
    <div style={phone ? s.pagePhone : s.page}>
      <div className="data-filters" style={s.bar} role="region" aria-label="Filters">
        <div style={s.barInner}>
          <OperatorSelect targets={targets} value={shown} onChange={setTarget} labelClassName="filter-label" />
          <Select label="Formation" value={g?.formation ?? formation ?? ""} onChange={v => { setFormation(v); setField(""); }}
            options={(data?.formations || []).map(([c, n, w]) => [c, `${n} (${w.toLocaleString()})`])} />
          <Select label="Field" value={field} onChange={setField}
            options={[["", "All fields"], ...(data?.fields || []).map(([f, w]) => [f, `${titleCase(f)} (${w.toLocaleString()})`])]} />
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
          <div style={s.control}>
            <span className="filter-label" style={ui.label}>Peers</span>
            <Chips options={[[false, "Anonymous"], [true, "Named"]]} value={names} onChange={setNames} label="Peers" />
          </div>
        </div>
      </div>

      {error && <div style={{ ...ui.alert, margin: "12px 24px 0" }}>{error}</div>}
      {!data && loading && <div style={{ ...ui.muted, padding: 24 }}>Loading…</div>}
      {data && !g.target_wells && (
        <div style={{ ...ui.statusLine, padding: "16px 24px" }}>No horizontal wells for {shown} in this group.</div>
      )}

      {data && stat && (
        <div style={{ ...(phone ? s.bodyPhone : s.body), opacity: loading ? 0.5 : 1 }}>
          {phone ? <ViewList horizontal views={rail.map(v => ({ key: v.key, label: v.label }))} value={meta.key} onChange={setMetric}
            controls="bench-stage" label="Metrics" /> : (
            <aside style={s.rail}>
              {["Drilling", "Completions", "Results"].map(group => (
                <div key={group} style={s.railGroup}>
                  <span style={s.railHead}>{group}</span>
                  <ViewList views={rail.filter(v => v.group === group)} value={meta.key} onChange={setMetric}
                    controls="bench-stage" label={group} />
                </div>
              ))}
            </aside>
          )}

          <section id="bench-stage" role="tabpanel" aria-label={meta.label} style={s.stage}>
            <div style={s.stageHead}>
              <div style={{ minWidth: 0 }}>
                <h1 style={s.title}>{meta.label}</h1>
                <span style={ui.muted}>{meta.unit}{meta.better ? ` · ${BETTER[meta.better]}` : ""}</span>
              </div>
              <div style={s.headRight}>
                <Chips options={CHARTS} value={chart} onChange={setChart} label="Chart" />
                <Chips options={[[false, "Chart"], [true, "Table"]]} value={asTable} onChange={setAsTable} label="Show as" />
              </div>
            </div>
            <StatTiles tiles={tiles} />
            <div style={s.legend}>
              <span style={s.legendItem}><span style={{ ...s.key, background: "#3987e5" }} />{shown}</span>
              {chart === "operators" && <span style={s.legendItem}><span style={{ ...s.key, background: "#6b7686" }} />Peers</span>}
              <span style={s.legendItem}><span style={s.dash} />Peers' median</span>
              {chart !== "years" && <span style={s.legendItem}><span style={s.band} />Peers' middle half</span>}
            </div>
            <div style={s.canvas}>
              {asTable ? <DataTable key={`${chart}${meta.key}`} collapsible={false} columns={table.columns} rows={table.rows}
                file={table.file} height={420} />
                : chart === "operators" ? (stat.operators.length
                  ? <OperatorRanges rows={stat.operators} peer={peer} format={format} unit={meta.unit} />
                  : <span style={ui.muted}>No operator has 5+ wells with this metric here.</span>)
                : chart === "years" ? <YearLines years={data.trend[meta.key].years} target={data.trend[meta.key].target}
                  peer={data.trend[meta.key].peer} format={format} unit={meta.unit} label={shown} />
                : <WellBars wells={wells} peer={peer} format={format} unit={meta.unit} />}
            </div>
            <div style={s.note}>
              {g.formation_name} · {g.field ? titleCase(g.field) : "all fields"} · spud {g.first_year}–{g.last_year} ·
              {" "}{g.wells.toLocaleString()} horizontal wells · {g.operators} operators{g.operators < 5 ? " (fewer than 5)" : ""}
              {" "}· wells by their current operator · BC Energy Regulator
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

const formatWith = (v, digits) => (v == null ? "—" : Number(v).toLocaleString(undefined, {
  minimumFractionDigits: digits > 2 ? digits : 0, maximumFractionDigits: digits }));
const titleCase = text => String(text).toLowerCase().replace(/\b\w/g, c => c.toUpperCase());

function Select({ label, value, onChange, options }) {
  return (
    <label style={s.control}>
      <span className="filter-label" style={ui.label}>{label}</span>
      <select style={s.select} value={value} onChange={e => onChange(e.target.value)} aria-label={label}>
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </label>
  );
}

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
  barInner: { maxWidth: 1480, margin: "0 auto", padding: "8px 24px 10px", display: "flex", flexWrap: "wrap", gap: "8px 24px",
              alignItems: "flex-end" },
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  row: { display: "flex", alignItems: "center", gap: 6 },
  select: { ...ui.input, padding: "6px 10px", cursor: "pointer", maxWidth: "100%" },
  body: { width: "100%", maxWidth: 1480, margin: "0 auto", padding: "16px 24px 24px", display: "grid",
          gridTemplateColumns: "268px minmax(0, 1fr)", gap: 16, boxSizing: "border-box", transition: "opacity 120ms" },
  bodyPhone: { padding: "12px 12px 20px", display: "flex", flexDirection: "column", gap: 12 },
  rail: { display: "flex", flexDirection: "column", gap: 14 },
  railGroup: { display: "flex", flexDirection: "column", gap: 4 },
  railHead: { fontSize: 12, fontWeight: 600, color: C.muted, padding: "0 12px" },
  stage: { background: C.surface, borderRadius: R.panel, padding: "16px 20px 14px", minWidth: 0, display: "flex",
           flexDirection: "column", gap: 12 },
  stageHead: { display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "8px 16px", flexWrap: "wrap" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text },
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
