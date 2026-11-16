import React, { useEffect, useMemo, useState } from "react";
import OperatorSelect from "../components/common/OperatorSelect";
import ViewList from "../components/data/ViewList";
import StatTiles from "../components/data/StatTiles";
import DataTable, { fileName } from "../components/data/DataTable";
import { OperatorRanges, YearLines, WellBars, Histogram, CrossPlot, CountBars } from "../components/benchmark/BenchmarkCharts";
import MetricsTable, { LeagueTable } from "../components/benchmark/Scorecard";
import { QUARTILES } from "../components/benchmark/quartiles";
import SearchSelect from "../components/benchmark/SearchSelect";
import InfoTip from "../components/common/InfoTip";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { getBcBenchmark } from "../api/client";
import { C, FONT_DISPLAY, R, ui } from "../styles/theme";

// Benchmarks: an operator's BC horizontal wells against a peer group on drilling, completion and first-year production
// metrics (docs/research/2026-11-13-bc-drilling-completions-benchmark.md; every number from /data/bc-benchmark).
// The comparison reads in three steps:
//   1. the peer group (the bar): the operator, then its formations, its fields there and its spud years (every list only
//      offers what the operator drilled), peers anonymous or named; the line under the bar says who it is compared with;
//   2. the overview (Rushmore's metrics table): every metric at once: the operator's P50, quartile and rank, then the
//      peer wells' P10-P90 in performance order, min, mean, max, wells; the Ranking view ranks every operator on all the
//      ranked metrics together;
//   3. one metric (the rail): its tiles, then Rushmore's charts: box by operator, histogram, cross-plot against any
//      other metric, history by spud year, the operator's wells, and wells per operator.
// One ranking language throughout: Rushmore's top / 2nd / 3rd / bottom quartile (components/benchmark/quartiles.js).
// A metric, chart or option with no data for the operator is left out (the app's rule).
const OVERVIEW = "overview", LEAGUE = "league";
const CHARTS = [["box", "Box"], ["histogram", "Histogram"], ["cross", "Cross-plot"], ["years", "History"], ["wells", "Wells"],
                ["count", "Count"]];  // one word each (user's rule)
const PERF = ["p10", "p25", "p50", "p75", "p90"];
const PHONE = "(max-width: 860px)";

export default function BenchmarkPage({ status, dataVersion }) {
  const phone = useMediaQuery(PHONE);
  const all = useMemo(() => status?.target_operators || [], [status]);
  const targets = useMemo(() => all.filter(t => (t.provinces || []).includes("BC")), [all]);
  const [target, setTarget] = useRemembered("atlas.data.operator", "");
  const [metric, setMetric] = useRemembered("atlas.bench.view", OVERVIEW);
  const [chart, setChart] = useRemembered("atlas.bench.chart", "box");
  const [xKey, setXKey] = useRemembered("atlas.bench.x", "treated_m");  // the cross-plot's other metric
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
  const league = data?.league;
  const hasLeague = league?.rows.length > 1;
  const mode = meta ? "metric" : metric === LEAGUE && hasLeague ? LEAGUE : OVERVIEW;
  const overview = mode === OVERVIEW;
  const me = league?.rows.find(r => r.mine);
  const stat = meta && data.stats[meta.key];
  const digits = meta?.digits ?? 0;
  const format = v => formatWith(v, digits);
  const t = stat?.target, peer = stat?.peer;

  const cards = metrics.map(m => {
    const x = data.stats[m.key];
    return { key: m.key, label: m.label, group: m.group, unit: m.unit, better: m.better, n: x.target.n,
             mine: formatWith(x.target.median, m.digits), peer: formatWith(x.peer.p50, m.digits),
             percentile: x.target.percentile, quartile: x.target.quartile, rank: x.target.rank, ranked: x.target.ranked,
             perf: PERF.map(k => formatWith(x.peer.perf[k], m.digits)), min: formatWith(x.peer.min, m.digits),
             mean: formatWith(x.peer.mean, m.digits), max: formatWith(x.peer.max, m.digits), wells: x.peer.n.toLocaleString() };
  });
  const tally = q => cards.filter(c => c.quartile === q).length;
  const rankedCount = cards.filter(c => c.quartile).length;
  const rail = [
    { key: OVERVIEW, label: "Overview", group: null, value: `${tally(1) + tally(2)}/${rankedCount} top half`,
      sub: [1, 2, 3, 4].map(q => `${QUARTILES[q].short} ${tally(q)}`).join(" · ") },
    ...(hasLeague ? [{ key: LEAGUE, label: "Ranking", group: null,
      value: me ? `#${me.rank}/${league.rows.length}` : `${league.rows.length} ops`,
      sub: me ? `${QUARTILES[me.quartile].name} · score ${me.overall}` : null }] : []),
    ...cards.map(c => ({ key: c.key, label: c.label, group: c.group, value: `${c.mine} ${c.unit}`,
                         sub: c.quartile ? `${QUARTILES[c.quartile].name}${c.rank ? ` · #${c.rank}/${c.ranked}` : ""}`
                           : `Peer P50 ${c.peer}`,
                         trend: data.trend[c.key].target.filter(v => v != null).length > 1 ? data.trend[c.key].target : null }))
  ];

  const wells = data && meta ? data.wells.rows.map(r => {
    const row = Object.fromEntries(data.wells.fields.map((f, i) => [f, r[i]]));
    return { key: row.wa_num, label: row.well_name || `WA ${row.wa_num}`, sub: `WA ${row.wa_num} · spud ${row.spud_date || "—"}`,
             value: row[meta.key], row };
  }) : [];
  // the charts with something to draw for this metric
  const trend = meta && data.trend[meta.key];
  const hist = meta && data.histograms[meta.key];
  const charts = !meta ? [] : CHARTS.filter(([key]) => key === "box" ? stat.operators.length >= 2
    : key === "histogram" ? hist.edges.length > 0 && peer.n >= 5
    : key === "cross" ? metrics.length >= 2
    : key === "years" ? trend.years.length >= 2 && trend.target.some(v => v != null)
    : key === "count" ? data.counts.length >= 2
    : wells.some(w => w.value != null));
  const view = charts.some(([key]) => key === chart) ? chart : charts[0]?.[0];
  // the cross-plot: this metric (y) against another the operator has (x); every peer well a point
  const xMetas = metrics.filter(m => m.key !== meta?.key);
  const xMeta = xMetas.find(m => m.key === xKey) || xMetas[0];
  const points = view === "cross" && xMeta ? data.points.rows.map((r, i) => {
    const at = k => r[2 + data.points.fields.indexOf(k)];
    return { key: i, x: at(xMeta.key), y: at(meta.key), mine: r[1], label: r[1] ? shown : data.points.operators[r[0]] };
  }) : [];

  const tiles = stat ? [
    { key: "mine", label: "P50", value: format(t.median), sub: `${meta.unit} · ${t.n.toLocaleString()} wells` },
    { key: "peer", label: "Peer P50", value: format(peer.p50), sub: `${meta.unit} · ${peer.n.toLocaleString()} wells` },
    ...(meta.better ? [{ key: "q", label: "Quartile", value: t.quartile ? QUARTILES[t.quartile].name : "—", text: true },
                       { key: "rank", label: "Rank", value: t.rank ? `${t.rank}/${t.ranked}` : "—", sub: t.rank ? null : "<5 wells" }]
      : [{ key: "range", label: "Peer P10–P90", value: `${format(peer.p10)}–${format(peer.p90)}`, sub: meta.unit }])
  ] : [];

  const table = !stat ? null : view === "histogram" ? {
    rows: hist.peer.map((n, i) => ({ lo: hist.edges[i], hi: hist.edges[i + 1], peer: n, own: hist.own[i] })),
    file: fileName(shown, "bc_histogram", meta.key),
    columns: [{ key: "lo", label: `From (${meta.unit})`, value: r => r.lo, format }, { key: "hi", label: `To (${meta.unit})`, value: r => r.hi, format },
              { key: "peer", label: "Peer wells", value: r => r.peer, digits: 0 }, { key: "own", label: "Own wells", value: r => r.own, digits: 0 }]
  } : view === "cross" ? {
    rows: points.filter(p => p.x != null && p.y != null), file: fileName(shown, "bc_crossplot", `${xMeta.key}_${meta.key}`),
    columns: [{ key: "op", label: "Operator", value: r => r.label }, { key: "x", label: `${xMeta.label} (${xMeta.unit})`, value: r => r.x },
              { key: "y", label: `${meta.label} (${meta.unit})`, value: r => r.y }]
  } : view === "count" ? {
    rows: data.counts, file: fileName(shown, "bc_well_count", "all"),
    columns: [{ key: "op", label: "Operator", value: r => (r[2] ? shown : r[0]) }, { key: "n", label: "Wells", value: r => r[1], digits: 0 }]
  } : view === "wells" ? {
    rows: wells.map(w => w.row), file: fileName(shown, "bc_wells", meta.key),
    columns: [{ key: "well", label: "Well", value: r => r.well_name || r.wa_num },
              { key: "wa", label: "WA", value: r => r.wa_num }, { key: "spud", label: "Spud", value: r => r.spud_date },
              ...metrics.map(m => ({ key: m.key, label: `${m.label} (${m.unit})`, value: r => r[m.key],
                                     format: v => formatWith(v, m.digits), digits: m.digits }))]
  } : view === "years" ? {
    rows: trend.years.map((y, i) => ({ y, mine: trend.target[i], peer: trend.peer[i], low: trend.peer_p25[i], high: trend.peer_p75[i] })),
    file: fileName(shown, "bc_by_year", meta.key),
    columns: [{ key: "y", label: "Spud year", value: r => r.y }, { key: "mine", label: `P50 (${meta.unit})`, value: r => r.mine, format },
              { key: "low", label: `Peer P25 (${meta.unit})`, value: r => r.low, format },
              { key: "peer", label: `Peer P50 (${meta.unit})`, value: r => r.peer, format },
              { key: "high", label: `Peer P75 (${meta.unit})`, value: r => r.high, format }]
  } : {
    rows: stat.operators, file: fileName(shown, "bc_operators", meta.key),
    columns: [...(meta.better ? [{ key: "rank", label: "Rank", value: o => stat.operators.indexOf(o) + 1, digits: 0 }] : []),
              { key: "op", label: "Operator", value: o => (o[5] ? shown : o[0]) }, { key: "n", label: "Wells", value: o => o[1], digits: 0 },
              { key: "p25", label: `P25 (${meta.unit})`, value: o => o[2], format }, { key: "med", label: `P50 (${meta.unit})`, value: o => o[3], format },
              { key: "p75", label: `P75 (${meta.unit})`, value: o => o[4], format },
              { key: "p10", label: `P10 (${meta.unit})`, value: o => o[8], format }, { key: "p90", label: `P90 (${meta.unit})`, value: o => o[9], format },
              ...(meta.better ? [{ key: "pct", label: "Pctl", value: o => o[6], digits: 0 },
                                 { key: "q", label: "Q", value: o => (o[7] ? QUARTILES[o[7]].short : "") }] : [])]
  };
  const scoreTable = {
    rows: cards, file: fileName(shown, "bc_scorecard", "all"),
    columns: [{ key: "group", label: "Group", value: c => c.group }, { key: "metric", label: "Metric", value: c => `${c.label} (${c.unit})` },
              { key: "mine", label: "Own P50", value: c => c.mine },
              { key: "quartile", label: "Quartile", value: c => (c.quartile ? QUARTILES[c.quartile].name : "Design") },
              { key: "rank", label: "Rank", value: c => (c.rank ? `${c.rank}/${c.ranked}` : "") },
              ...PERF.map((k, i) => ({ key: k, label: k.toUpperCase(), value: c => c.perf[i] })),
              { key: "min", label: "Min", value: c => c.min }, { key: "mean", label: "Mean", value: c => c.mean },
              { key: "max", label: "Max", value: c => c.max }, { key: "wells", label: "Wells", value: c => c.wells }]
  };

  const leagueTable = hasLeague && {
    rows: league.rows, file: fileName(shown, "bc_league", "all"),
    columns: [{ key: "rank", label: "Rank", value: r => r.rank, digits: 0 }, { key: "op", label: "Operator", value: r => (r.mine ? shown : r.operator) },
              { key: "wells", label: "Wells", value: r => r.wells, digits: 0 },
              ...league.groups.map((g, k) => ({ key: g, label: g, value: r => r.scores[k], digits: 0 })),
              { key: "overall", label: "Overall", value: r => r.overall, digits: 0 },
              { key: "q", label: "Q", value: r => QUARTILES[r.quartile].short },
              { key: "metrics", label: "Metrics", value: r => r.metrics, digits: 0 }]
  };

  const span = data?.years;
  const yearOptions = span ? Array.from({ length: span[1] - span[0] + 1 }, (_, k) => span[0] + k) : [];
  const fieldTotal = (data?.fields || []).reduce((n, f) => n + f[1], 0);

  return (
    <div style={phone ? s.pagePhone : s.page}>
      <div className="data-filters" style={s.bar} role="region" aria-label="Peer group">
        <div style={s.barInner}>
          <OperatorSelect targets={targets} value={shown} onChange={setTarget} labelClassName="filter-label" />
          <SearchSelect label="Formation" placeholder="Search" value={g?.formation ?? formation}
            options={(data?.formations || []).map(([c, n, w]) => [c, n, w])}
            onChange={v => { setFormation(v); setField(""); setYears([null, null]); }} />
          {(data?.fields || []).length > 1 && (
            <SearchSelect label="Field" placeholder="Search" value={g?.field ?? ""} width={220}
              options={[["", "All fields", fieldTotal], ...data.fields.map(([f, w]) => [f, titleCase(f), w])]} onChange={setField} />
          )}
          {yearOptions.length > 1 && (
            <div style={s.control}>
              <span className="filter-label" style={ui.label}>Years</span>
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
            <span style={s.groupStep}>Peers</span>
            <b style={{ color: C.text }}>{g.wells.toLocaleString()}</b> Hz {g.formation_name} wells
            {" "}· <b style={{ color: C.text }}>{g.operators}</b> ops · {g.field ? titleCase(g.field) : "all fields"}
            {" "}· {g.first_year === g.last_year ? g.first_year : `${g.first_year}–${g.last_year}`}
            {" "}· own <b style={{ color: C.text }}>{g.target_wells.toLocaleString()}</b>
            {g.operators < 5 && <span style={{ color: C.gold }}> · &lt;5 ops</span>}
            <InfoTip label="About the peer group">{PEER_HELP}</InfoTip>
          </div>
        )}
      </div>

      {error && <div style={{ ...ui.alert, margin: "12px 24px 0" }}>{error}</div>}
      {!data && loading && <div style={{ ...ui.muted, padding: 24 }}>Loading…</div>}
      {data && !metrics.length && (
        <div style={{ ...ui.statusLine, padding: "16px 24px" }}>No Hz wells in this group.</div>
      )}

      {data && metrics.length > 0 && (
        <div style={{ ...(phone ? s.bodyPhone : s.body), opacity: loading ? 0.5 : 1 }}>
          {phone ? <ViewList horizontal views={rail.map(v => ({ key: v.key, label: v.label }))} value={meta ? meta.key : mode}
            onChange={setMetric} controls="bench-stage" label="Metrics" /> : (
            <aside style={s.rail}>
              <ViewList views={rail.filter(v => !v.group)} value={meta ? meta.key : mode} onChange={setMetric}
                controls="bench-stage" label="Overview" />
              {["Drilling", "Completions", "Results"].filter(group => rail.some(v => v.group === group)).map(group => (
                <div key={group} style={s.railGroup}>
                  <span style={s.railHead}>{group}</span>
                  <ViewList views={rail.filter(v => v.group === group)} value={meta ? meta.key : mode} onChange={setMetric}
                    controls="bench-stage" label={group} />
                </div>
              ))}
            </aside>
          )}

          <section id="bench-stage" role="tabpanel" aria-label={meta ? meta.label : mode === LEAGUE ? "Ranking" : "Overview"} style={s.stage}>
            <div style={s.stageHead}>
              <div style={{ minWidth: 0 }}>
                <h1 style={s.title}>{meta ? meta.label : mode === LEAGUE ? "Ranking" : "Overview"}</h1>
                <span style={ui.muted}>
                  {meta ? meta.unit
                    : mode === LEAGUE ? <InfoTip label="About the ranking">{LEAGUE_HELP}</InfoTip>
                    : <InfoTip label="About the table">{TABLE_HELP}</InfoTip>}
                </span>
              </div>
              <div style={s.headRight}>
                {!overview && charts.length > 1 && <Chips options={charts} value={view} onChange={setChart} label="Chart" />}
                {view === "cross" && meta && !asTable && (
                  <label style={s.xPick}><span style={ui.label}>X</span>
                    <select style={s.select} value={xMeta.key} onChange={e => setXKey(e.target.value)} aria-label="X axis">
                      {xMetas.map(m => <option key={m.key} value={m.key}>{m.label}</option>)}
                    </select>
                  </label>
                )}
                {(!meta || charts.length > 0) && (
                  <Chips options={[[false, meta || mode === LEAGUE ? "Chart" : "Summary"], [true, "Table"]]}
                    value={asTable} onChange={setAsTable} label="Show as" />
                )}
              </div>
            </div>

            {mode === LEAGUE ? (
              asTable ? <DataTable key="league" collapsible={false} columns={leagueTable.columns} rows={leagueTable.rows}
                file={leagueTable.file} height={420} />
                : <LeagueTable league={league} phone={phone} name={shown} />
            ) : overview ? (
              asTable ? <DataTable key="scorecard" collapsible={false} columns={scoreTable.columns} rows={scoreTable.rows}
                file={scoreTable.file} height={420} />
                : <MetricsTable rows={cards} operator={shown} onOpen={setMetric} phone={phone} />
            ) : (
              <>
                <StatTiles tiles={tiles} />
                {view && !asTable && (
                  <div style={s.legend}>
                    <span style={s.legendItem}><span style={{ ...s.key, background: "#3987e5" }} />{shown}</span>
                    {["box", "count", "cross"].includes(view) && <span style={s.legendItem}><span style={{ ...s.key, background: "#6b7686" }} />
                      {view === "cross" ? "Peer wells" : "Other ops"}</span>}
                    {view !== "count" && <span style={s.legendItem}><span style={s.dash} />{view === "cross" ? "P50" : "Peer P50"}</span>}
                    {(view === "years" || (!meta.better && ["box", "wells"].includes(view))) && <span style={s.legendItem}><span style={s.band} />Peer P25–P75</span>}
                    {["box", "histogram", "wells"].includes(view) && meta.better && [1, 2, 3, 4].map(q => (
                      <span key={q} style={s.legendItem}><span style={{ ...s.swatch, background: QUARTILES[q].colour }} />
                        {QUARTILES[q].short}</span>))}
                  </div>
                )}
                {view && (
                  <div style={s.canvas}>
                    {asTable ? <DataTable key={`${view}${meta.key}`} collapsible={false} columns={table.columns} rows={table.rows}
                      file={table.file} height={420} />
                      : view === "box" ? <OperatorRanges rows={stat.operators} peer={peer} format={format} unit={meta.unit} name={shown}
                        better={meta.better} />
                      : view === "years" ? <YearLines years={trend.years} target={trend.target} peer={trend.peer} format={format}
                        peerLow={trend.peer_p25} peerHigh={trend.peer_p75}
                        unit={meta.unit} label={shown} />
                      : view === "histogram" ? <Histogram edges={hist.edges} peerCounts={hist.peer} ownCounts={hist.own} peer={peer}
                        better={meta.better} format={format} unit={meta.unit} name={shown} />
                      : view === "cross" ? <CrossPlot points={points} height={phone ? 280 : 360}
                        xMeta={{ label: xMeta.label, unit: xMeta.unit, format: v => formatWith(v, xMeta.digits) }}
                        yMeta={{ label: meta.label, unit: meta.unit, format }}
                        medians={{ peerX: data.stats[xMeta.key].peer.p50, peerY: peer.p50, ownX: data.stats[xMeta.key].target.median, ownY: t.median }} />
                      : view === "count" ? <CountBars rows={data.counts} name={shown} />
                      : <WellBars wells={wells} peer={peer} format={format} unit={meta.unit} better={meta.better} />}
                  </div>
                )}
              </>
            )}
            <div style={s.note}>Source: BCER</div>
          </section>
        </div>
      )}
    </div>
  );
}

// The info tips: what isn't obvious from the page (how Atlas builds the comparison)
const PEER_HELP = "Horizontal wells in the target formation, field and spud years. Wells count for their current operator "
  + "(BCER renames wells when sold). Peers are anonymous unless Named; ranks need 5+ wells.";
const TABLE_HELP = "Peer columns in performance order, as Rushmore: P10 = best 10% of peer wells. Quartile = where the "
  + "operator's P50 falls among peer wells; rank needs 5+ wells.";
const LEAGUE_HELP = "Score = avg Pctl over the ranked metrics, per group and overall. Ops need 5+ wells on at least half "
  + "of them. Quartile = place in the table.";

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
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  xPick: { display: "inline-flex", alignItems: "center", gap: 6 },
  canvas: { minHeight: 200, minWidth: 0 },
  note: { fontSize: 12, color: C.muted, paddingTop: 10, borderTop: `1px solid ${C.line}` }
};
