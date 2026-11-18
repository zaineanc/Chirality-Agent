import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import OperatorSelect from "../components/common/OperatorSelect";
import ViewList from "../components/data/ViewList";
import DataTable, { fileName } from "../components/data/DataTable";
import { OperatorRanges, YearLines, WellBars, Histogram, CrossPlot, CountBars } from "../components/benchmark/BenchmarkCharts";
import MetricsTable, { LeagueTable } from "../components/benchmark/Scorecard";
import { QUARTILES } from "../components/benchmark/quartiles";
import SearchSelect from "../components/benchmark/SearchSelect";
import { PEER_HELP, WELL_HELP, TABLE_HELP, LEAGUE_HELP, METRIC_HELP, scoreHelp, CHART_HELP } from "../components/benchmark/help";
import InfoTip from "../components/common/InfoTip";
import Icon from "../components/common/Icon";
import BenchmarkGuide from "../components/benchmark/BenchmarkGuide";
import { BookOpen, MapPin } from "lucide-react";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { getBcBenchmark, getMapSearch } from "../api/client";
import { C, FONT_DISPLAY, R, ui, tint } from "../styles/theme";

// Benchmarks (Rushmore-style, docs/research/2026-11-13-bc-drilling-completions-benchmark.md; every number from
// /data/bc-benchmark). One screen on a desktop, nothing to scroll:
//   bar   — operator, formation, field, years, well, peers (each list only offers what the chosen operator has: the
//           app's filter rules), the peer count with its info tip;
//   rail  — Overview (Rushmore's metrics table), Ranking (operators on every ranked metric), then each metric: value and
//           quartile at a glance;
//   stage — the view's name, one row of key figures, the chart (or table) filling the rest.
// With a well picked, every figure, table and chart is that well against the OTHER operators' wells (anonymous unless
// Named); otherwise the operator's P50. Quartiles worded as Rushmore (components/benchmark/quartiles.js).
const OVERVIEW = "overview", LEAGUE = "league";
const CHARTS = [["box", "Box"], ["histogram", "Histogram"], ["cross", "Cross-plot"], ["years", "History"], ["wells", "Wells"],
                ["count", "Count"]];
const PERF = ["p10", "p25", "p50", "p75", "p90"];
const PHONE = "(max-width: 860px)";
const BLUE = C.subject, GREY = C.peer, OWN = C.textSoft;  // the subject, other operators, the operator's own marks behind a picked well

// An element's size as it changes (the stage's chart fills what is left)
function useBox() {
  const [box, setBox] = useState({ width: 0, height: 0 });
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBox({ width: Math.floor(e.contentRect.width), height: Math.floor(e.contentRect.height) }));
    observer.current.observe(node);
  }, []);
  return [ref, box];
}

// tour: the guided demo's step here ({ view, chart, well, guide: a Guide tab }), null outside the demo
// onShowOnMap({ targets, province, formation, area, pick }): Home's map with the bar's filters (App). What it may show
// follows what the account sees by name: the operator's own wells (and the picked well) for everyone; the whole peer
// group (every operator in the formation and field) for the admin only, so an anonymous peer is never pointed out.
export default function BenchmarkPage({ status, dataVersion, account, tour = null, onShowOnMap }) {
  const member = account?.role !== "admin";   // a member's peers are always anonymous (the backend enforces it too)
  const phone = useMediaQuery(PHONE);
  const all = useMemo(() => status?.target_operators || [], [status]);
  const targets = useMemo(() => all.filter(t => (t.provinces || []).includes("BC")), [all]);
  const [target, setTarget] = useRemembered("atlas.data.operator", "");
  const [metric, setMetric] = useRemembered("atlas.bench.view", OVERVIEW);
  const [chart, setChart] = useRemembered("atlas.bench.chart", "box");
  const [xKey, setXKey] = useRemembered("atlas.bench.x", "treated_m");
  const [asTable, setAsTable] = useState(false);
  const [formation, setFormation] = useState(null);   // null = the operator's most common
  const [field, setField] = useState("");
  const [years, setYears] = useState([null, null]);    // null = the operator's span
  const [well, setWell] = useState("");               // a WA number: one well against the other operators
  const [names, setNames] = useState(false);
  const [guide, setGuide] = useState(false);          // the Guide popup
  const closeGuide = useCallback(() => setGuide(false), []);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [canvasRef, canvas] = useBox();

  // the remembered operator when it has BC wells, else the first that does
  let shown = targets[0]?.name;
  if (targets.some(t => t.name === target)) shown = target;
  useEffect(() => { setFormation(null); setField(""); setYears([null, null]); setWell(""); }, [shown]);
  // the guided demo sets the whole view for its step: the view, chart, the well picked, the Guide open on a tab
  useEffect(() => {
    if (!tour) return;
    setMetric(tour.view || OVERVIEW);
    if (tour.chart) setChart(tour.chart);
    setAsTable(false);
    setWell(tour.well || "");
    setGuide(tour.guide || false);
  }, [tour?.at, shown]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!shown) return;
    let current = true;
    setLoading(true);
    setError(null);
    getBcBenchmark({ target: shown, formation, field, first_year: years[0], last_year: years[1], names: names && !member, well })
      .then(d => { if (current) setData(d); })
      .catch(e => { if (current) setError(e.message); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [shown, formation, field, years[0], years[1], names, well, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;
  if (!targets.length) return <div style={ui.page}><div style={ui.statusLine}>No operator with BC wells.</div></div>;

  const g = data?.group;
  const W = data?.well;   // the picked well against the other operators, or null
  // the metrics with data: the well's own when one is picked, else the operator's
  let metrics = [];
  if (data) {
    metrics = data.metrics.filter(m => {
      if (W) return W.metrics[m.key];
      return data.stats[m.key].target.n > 0;
    });
  }
  // a number with at most `d` decimals (all `d` of them shown when more than 2); a dash when missing
  const fmt = (v, d) => {
    if (v == null) return "—";
    let minDigits = 0;
    if (d > 2) minDigits = d;
    return Number(v).toLocaleString(undefined, { minimumFractionDigits: minDigits, maximumFractionDigits: d });
  };
  // table cells: 100,000 and over in thousands ("123k")
  const short = (v, d) => {
    if (v != null && Math.abs(v) >= 1e5) return `${Math.round(v / 1e3).toLocaleString()}k`;
    return fmt(v, d);
  };
  // an operator's name in the tables: the chosen operator as the bar names it
  const operatorName = (raw, mine) => {
    if (mine) return shown;
    return raw;
  };
  // one shape for "own" (the well, or the operator's P50) per metric
  const own = m => {
    if (W) {
      const x = W.metrics[m.key];
      return { value: x.value, quartile: x.quartile, rank: x.rank, of: x.of, peerP50: x.peer_p50 };
    }
    const x = data.stats[m.key];
    return { value: x.target.median, quartile: x.target.quartile, rank: x.target.rank, of: x.target.ranked, peerP50: x.peer.p50 };
  };
  const meta = metrics.find(m => m.key === metric);
  const league = data?.league;
  const hasLeague = league?.rows.length > 1;
  // the open view: a metric, the Ranking (when there is one to show), else the Overview
  let mode = OVERVIEW;
  if (meta) mode = "metric";
  else if (metric === LEAGUE && hasLeague) mode = LEAGUE;
  const me = league?.rows.find(r => r.mine);
  const stat = meta && data.stats[meta.key];
  const digits = meta?.digits ?? 0;
  const format = v => fmt(v, digits);
  const o = meta && own(meta), peer = stat?.peer;

  // the rail: each view's name, value and quartile
  const rail = [];
  if (data) {
    rail.push({ key: OVERVIEW, label: "Overview", group: null });
    if (hasLeague) {
      let place = null;
      if (me) place = `${me.rank}/${league.rows.length}`;
      rail.push({ key: LEAGUE, label: "Ranking", group: null, value: place, quartile: me?.quartile });
    }
    rail.push(...metrics.map(m => {
      const x = own(m);
      return { key: m.key, label: m.label, group: m.group, value: fmt(x.value, m.digits), quartile: x.quartile };
    }));
  }
  const cards = metrics.map(m => {
    const x = data.stats[m.key], y = own(m);
    return { key: m.key, label: m.label, group: m.group, unit: m.unit, mine: short(y.value, m.digits), quartile: y.quartile,
             rank: y.rank?.toLocaleString(), ranked: y.of?.toLocaleString(), perf: PERF.map(k => short(x.peer.perf[k], m.digits)),
             min: short(x.peer.min, m.digits), mean: short(x.peer.mean, m.digits), max: short(x.peer.max, m.digits),
             wells: x.peer.n.toLocaleString(), raw: { mine: y.value, perf: PERF.map(k => x.peer.perf[k]), min: x.peer.min,
             mean: x.peer.mean, max: x.peer.max } };
  });

  // the operator's wells in the group (the Well menu, the Wells chart); value = the open metric's
  let ownWells = [];
  if (data) {
    ownWells = data.wells.rows.map(r => {
      const row = Object.fromEntries(data.wells.fields.map((f, i) => [f, r[i]]));
      let value = null;
      if (meta) value = row[meta.key];
      return { key: row.wa_num, label: row.well_name || `WA ${row.wa_num}`,
               sub: `WA ${row.wa_num} · spud ${row.spud_date || "—"}`, value, row };
    });
  }
  const trend = meta && data.trend[meta.key];
  const hist = meta && data.histograms[meta.key];
  // the charts the open metric has data for (no data, no option)
  const hasChart = key => {
    if (key === "box") return stat.operators.length >= 2;
    if (key === "histogram") return hist.edges.length > 0 && peer.n >= 5;
    if (key === "cross") return metrics.length >= 2;
    if (key === "years") return trend.years.length >= 2;
    if (key === "count") return data.counts.length >= 2;
    return ownWells.some(w => w.value != null);   // wells
  };
  let charts = [];
  if (meta) charts = CHARTS.filter(([key]) => hasChart(key));
  // the remembered chart when this metric has it, else its first
  let view = charts[0]?.[0];
  if (charts.some(([key]) => key === chart)) view = chart;
  const xMetas = metrics.filter(m => m.key !== meta?.key);
  const xMeta = xMetas.find(m => m.key === xKey) || xMetas[0];
  // the cross-plot's wells; a row is [operator index, mine, the metrics in `fields` order…, WA number]
  let points = [];
  if (view === "cross" && xMeta) {
    points = data.points.rows.map((r, i) => {
      const at = k => r[2 + data.points.fields.indexOf(k)];
      const wa = r[r.length - 1];
      let label = data.points.operators[r[0]];
      if (r[1]) label = `${shown} · WA ${wa}`;
      return { key: i, x: at(xMeta.key), y: at(meta.key), mine: r[1], wa, label };
    });
  }
  let spudYear = null;
  if (W?.spud_date) spudYear = Number(String(W.spud_date).slice(0, 4));

  // the key figures under a metric's name
  const figures = [];
  if (o) {
    let ownLabel = "P50";
    if (W) ownLabel = "Well";
    figures.push({ label: ownLabel, value: `${format(o.value)} ${meta.unit}` });
    figures.push({ label: "Peer P50", value: format(o.peerP50) });
    if (meta.better) {
      let rank = "—";
      if (o.rank) rank = `${o.rank.toLocaleString()}/${o.of.toLocaleString()}`;
      figures.push({ label: "Quartile", value: quartileName(o.quartile, "—"),
                     colour: o.quartile && QUARTILES[o.quartile].colour });
      figures.push({ label: "Rank", value: rank });
    } else {
      // a design choice is not scored: the peers' spread instead
      figures.push({ label: "Peer P10–P90", value: `${format(peer.p10)}–${format(peer.p90)}` });
    }
    let wells = peer.n;
    if (W) wells = W.peers;
    figures.push({ label: "Wells", value: wells.toLocaleString() });
  }

  // the open chart's numbers for Chart / Table (null without a metric)
  const chartTable = () => {
    if (!stat) return null;
    if (view === "histogram") {
      return {
        rows: hist.peer.map((n, i) => ({ lo: hist.edges[i], hi: hist.edges[i + 1], peer: n, own: hist.own[i] })),
        file: "bc_histogram",
        columns: [{ key: "lo", label: `From (${meta.unit})`, value: r => r.lo, format },
                  { key: "hi", label: `To (${meta.unit})`, value: r => r.hi, format },
                  { key: "peer", label: "Peer wells", value: r => r.peer, digits: 0 },
                  { key: "own", label: "Own wells", value: r => r.own, digits: 0 }]
      };
    }
    if (view === "cross") {
      return {
        rows: points.filter(p => p.x != null && p.y != null), file: `bc_crossplot_${xMeta.key}`,
        columns: [{ key: "op", label: "Operator", value: r => r.label },
                  { key: "x", label: `${xMeta.label} (${xMeta.unit})`, value: r => r.x },
                  { key: "y", label: `${meta.label} (${meta.unit})`, value: r => r.y }]
      };
    }
    if (view === "count") {
      // a row is [operator, wells, mine]
      return {
        rows: data.counts, file: "bc_well_count",
        columns: [{ key: "op", label: "Operator", value: r => operatorName(r[0], r[2]) },
                  { key: "n", label: "Wells", value: r => r[1], digits: 0 }]
      };
    }
    if (view === "wells") {
      return {
        rows: ownWells.map(w => w.row), file: "bc_wells",
        columns: [{ key: "well", label: "Well", value: r => r.well_name || r.wa_num },
                  { key: "wa", label: "WA", value: r => r.wa_num },
                  { key: "spud", label: "Spud", value: r => r.spud_date },
                  ...metrics.map(m => ({ key: m.key, label: `${m.label} (${m.unit})`, value: r => r[m.key],
                                         format: v => fmt(v, m.digits), digits: m.digits }))]
      };
    }
    if (view === "years") {
      return {
        rows: trend.years.map((y, i) => ({ y, mine: trend.target[i], peer: trend.peer[i], low: trend.peer_p25[i],
                                           high: trend.peer_p75[i] })),
        file: "bc_by_year",
        columns: [{ key: "y", label: "Spud year", value: r => r.y },
                  { key: "mine", label: `P50 (${meta.unit})`, value: r => r.mine, format },
                  { key: "low", label: "Peer P25", value: r => r.low, format },
                  { key: "peer", label: "Peer P50", value: r => r.peer, format },
                  { key: "high", label: "Peer P75", value: r => r.high, format }]
      };
    }
    // box: the operators, ranked; a row is [operator, wells, p25, median, p75, mine, percentile, quartile, p10, p90]
    return {
      rows: stat.operators, file: "bc_operators",
      columns: [{ key: "rank", label: "Rank", value: r => stat.operators.indexOf(r) + 1, digits: 0 },
                { key: "op", label: "Operator", value: r => operatorName(r[0], r[5]) },
                { key: "n", label: "Wells", value: r => r[1], digits: 0 },
                ...[["P10", 8], ["P25", 2], ["P50", 3], ["P75", 4], ["P90", 9]].map(([l, i]) => ({
                  key: l, label: `${l} (${meta.unit})`, value: r => r[i], format })),
                { key: "q", label: "Quartile", value: r => quartileName(r[7], "") }]
    };
  };
  const table = chartTable();
  let ownColumn = "Own P50";
  if (W) ownColumn = "Well";
  const overviewTable = {
    rows: cards, file: "bc_metrics",
    columns: [{ key: "metric", label: "Metric", value: c => `${c.label} (${c.unit})` },
              { key: "mine", label: ownColumn, value: c => c.raw.mine },
              { key: "q", label: "Quartile", value: c => quartileName(c.quartile, "Design") },
              { key: "rank", label: "Rank", value: c => rankText(c) },
              ...PERF.map((k, i) => ({ key: k, label: k.toUpperCase(), value: c => c.raw.perf[i] })),
              { key: "min", label: "Min", value: c => c.raw.min }, { key: "mean", label: "Mean", value: c => c.raw.mean },
              { key: "max", label: "Max", value: c => c.raw.max }, { key: "wells", label: "Wells", value: c => c.wells }]
  };
  const leagueTable = hasLeague && {
    rows: league.rows, file: "bc_ranking",
    columns: [{ key: "rank", label: "Rank", value: r => r.rank, digits: 0 },
              { key: "op", label: "Operator", value: r => operatorName(r.operator, r.mine) },
              { key: "wells", label: "Wells", value: r => r.wells, digits: 0 },
              ...league.groups.map((gr, k) => ({ key: gr, label: gr, value: r => r.scores[k], digits: 0 })),
              { key: "overall", label: "Score", value: r => r.overall, digits: 0 },
              { key: "q", label: "Quartile", value: r => QUARTILES[r.quartile].name }]
  };
  let tableFor = table;
  if (mode === LEAGUE) tableFor = leagueTable;
  else if (mode === OVERVIEW) tableFor = overviewTable;

  // Show on map: the bar's operator, BC, formation and field (Home has no spud-year filter), the picked well opened
  const showOnMap = async which => {
    const base = { province: "BC", formation: titleCase(g.formation_name || ""), area: g.field || null };
    if (which === "peers" && !member) return onShowOnMap({ ...base, targets: [] });
    let pick = null;
    if (well) {
      const found = await getMapSearch(String(well), [shown], "BC").catch(() => []);
      const hit = found.find(f => f.kind === "well" && String(f.id) === String(well));
      if (hit) pick = { kind: "well", id: hit.id, lat: hit.lat, lon: hit.lon };
    }
    return onShowOnMap({ ...base, targets: [shown], pick });
  };

  const span = data?.years;
  let yearOptions = [];
  if (span) yearOptions = Array.from({ length: span[1] - span[0] + 1 }, (_, k) => span[0] + k);
  const fieldTotal = (data?.fields || []).reduce((n, f) => n + f[1], 0);
  let h = Math.max(220, canvas.height);   // the chart fills the stage
  if (phone) h = 360;
  const axis = meta && `${meta.label} (${meta.unit})`;     // the value axis's title
  let tag = null;   // the picked well's label on every chart
  if (W && o) tag = `Well ${format(o.value)}`;

  // The open chart. With a well picked it is marked on every chart and the operator's own series are left out.
  const renderChart = () => {
    if (!meta || !view) return null;
    let mark = null;
    if (W) mark = o.value;
    if (view === "box") {
      return <OperatorRanges rows={stat.operators} peer={peer} format={format} unit={meta.unit} name={shown}
        better={meta.better} height={h} mark={mark} markLabel={tag} xTitle={axis} />;
    }
    if (view === "histogram") {
      let ownCounts = hist.own;
      if (W) ownCounts = hist.own.map(() => 0);
      return <Histogram edges={hist.edges} peerCounts={hist.peer} ownCounts={ownCounts} peer={peer}
        better={meta.better} format={format} unit={meta.unit} name={shown} height={h} mark={mark} markLabel={tag}
        xTitle={axis} />;
    }
    if (view === "cross") {
      let ownX = null, ownY = null;
      if (!W) {
        ownX = data.stats[xMeta.key].target.median;
        ownY = o.value;
      }
      return <CrossPlot points={points} height={h} focus={W?.wa_num}
        xMeta={{ label: xMeta.label, unit: xMeta.unit, format: v => fmt(v, xMeta.digits) }} yMeta={{ label: meta.label, unit: meta.unit, format }}
        medians={{ peerX: data.stats[xMeta.key].peer.p50, peerY: peer.p50, ownX, ownY }} />;
    }
    if (view === "years") {
      let target = trend.target, label = shown, point = null;
      if (W) {
        target = [];
        label = "Well";
        point = { i: trend.years.indexOf(spudYear), v: o.value };
      }
      return <YearLines years={trend.years} target={target} peer={trend.peer} peerLow={trend.peer_p25}
        peerHigh={trend.peer_p75} format={format} unit={meta.unit} label={label} height={h} yTitle={axis}
        point={point} markLabel={tag} />;
    }
    if (view === "count") return <CountBars rows={data.counts} name={shown} height={h} />;
    return <WellBars wells={ownWells} peer={peer} format={format} unit={meta.unit} better={meta.better} height={h}
      focus={W?.wa_num} markLabel={tag} xTitle="Own wells, sorted" yTitle={axis} />;
  };
  const chartEl = renderChart();

  // the open chart's legend: only the marks it draws
  const legend = [];
  if (meta && view && !asTable) {
    let subject = shown;
    if (W) subject = "Well";
    legend.push({ key: "own", label: subject, swatch: BLUE });
    // behind a picked well, its operator's own marks (light grey)
    if (W && ["box", "cross"].includes(view)) legend.push({ key: "op", label: shown, swatch: OWN });
    if (["box", "count", "cross"].includes(view)) {
      let peerLabel = "Other ops";
      if (view === "cross") peerLabel = "Peer wells";
      legend.push({ key: "peer", label: peerLabel, swatch: GREY });
    }
    if (view !== "count") legend.push({ key: "p50", label: "Peer P50", dash: true });
    // the peers' middle half: the yearly band, or the band a design choice has in place of the quartile zones
    if (view === "years" || (!meta.better && view !== "cross" && view !== "count")) {
      legend.push({ key: "band", label: "P25–P75", band: true });
    }
    if (["box", "histogram", "wells"].includes(view) && meta.better) {
      legend.push(...[1, 2, 3, 4].map(q => ({ key: `q${q}`, label: QUARTILES[q].short, swatch: QUARTILES[q].colour,
                                              square: true })));
    }
  }

  let pageStyle = s.page, bodyStyle = s.body, headRightStyle = s.headRight;
  if (phone) {
    pageStyle = s.pagePhone;
    bodyStyle = s.bodyPhone;
    headRightStyle = s.headRightPhone;
  }
  let bodyOpacity = 1;
  if (loading) bodyOpacity = 0.55;   // the last result stays, dimmed, while the next one loads
  // the open view's key (the rail's pick) and its name over the stage
  let viewKey = mode, viewName = "Overview";
  if (meta) {
    viewKey = meta.key;
    viewName = meta.label;
  } else if (mode === LEAGUE) {
    viewName = "Ranking";
  }
  let peerHelp = PEER_HELP;
  if (W) peerHelp = WELL_HELP;
  // the demo opens the Guide on a named tab (`guide` is then that tab's key); the bar's button opens the first
  let guideStart;
  if (typeof guide === "string") guideStart = guide;
  // a metric's info tip: what it measures, how it is scored and how to read the open chart
  const metricHelp = [];
  if (meta) {
    metricHelp.push([meta.label, METRIC_HELP[meta.key]], ["Score", scoreHelp(meta, !!W)]);
    if (view) {
      let which = 0;   // CHART_HELP: [the operator, a picked well]
      if (W) which = 1;
      metricHelp.push([CHARTS.find(c => c[0] === view)[1], CHART_HELP[view][which]]);
    }
  }
  let viewPicker;
  if (phone) {
    viewPicker = <ViewList horizontal views={rail.map(v => ({ key: v.key, label: v.label }))} value={viewKey}
      onChange={setMetric} controls="bench-stage" label="Views" />;
  } else {
    viewPicker = <Rail rows={rail} value={viewKey} onChange={setMetric} />;
  }
  // the stage: the open view as a table when asked (and it has one), else the Ranking, the Overview or the chart
  let stageContent = chartEl;
  if (asTable && tableFor) {
    let tableHeight = Math.max(240, canvas.height - 8);
    if (phone) tableHeight = 420;
    stageContent = <DataTable key={`${mode}${view}${meta?.key}`} collapsible={false} columns={tableFor.columns}
      rows={tableFor.rows} file={fileName(shown, tableFor.file, meta?.key)} height={tableHeight} />;
  } else if (mode === LEAGUE) {
    stageContent = <LeagueTable league={league} phone={phone} name={shown} />;
  } else if (mode === OVERVIEW) {
    let ownLabel = "Own";
    if (W) ownLabel = "Well";
    stageContent = <MetricsTable rows={cards} operator={shown} onOpen={setMetric} phone={phone} ownLabel={ownLabel} />;
  }

  return (
    <div style={pageStyle}>
      <div className="data-filters bench-filters" style={s.bar} role="region" aria-label="Peer group">
        <div style={s.barInner}>
          <OperatorSelect targets={targets} value={shown} onChange={setTarget} labelClassName="filter-label" />
          <SearchSelect label="Formation" value={g?.formation ?? formation} width={140}
            options={(data?.formations || []).map(([c, n, w]) => [c, n, w])}
            onChange={v => { setFormation(v); setField(""); setYears([null, null]); setWell(""); }} />
          {(data?.fields || []).length > 1 && (
            <SearchSelect label="Field" value={g?.field ?? ""} width={140}
              options={[["", "All", fieldTotal], ...data.fields.map(([f, w]) => [f, titleCase(f), w])]}
              onChange={v => { setField(v); setWell(""); }} />
          )}
          {yearOptions.length > 1 && (
            <div style={s.control}>
              <span className="filter-label" style={ui.label}>Years</span>
              <span style={s.row}>
                <select style={s.select} aria-label="First spud year" value={g?.first_year ?? ""}
                  onChange={e => { setYears([Number(e.target.value), years[1] ?? g?.last_year]); setWell(""); }}>
                  {yearOptions.filter(y => y <= (g?.last_year ?? y)).map(y => <option key={y} value={y}>{y}</option>)}
                </select>
                <span style={ui.muted}>–</span>
                <select style={s.select} aria-label="Last spud year" value={g?.last_year ?? ""}
                  onChange={e => { setYears([years[0] ?? g?.first_year, Number(e.target.value)]); setWell(""); }}>
                  {yearOptions.filter(y => y >= (g?.first_year ?? y)).map(y => <option key={y} value={y}>{y}</option>)}
                </select>
              </span>
            </div>
          )}
          {ownWells.length > 0 && (
            <SearchSelect label="Well" value={well} width={160}
              options={[["", "All", ownWells.length], ...ownWells.map(w => [w.key, `${w.key} · ${w.label}`, null])]} onChange={setWell} />
          )}
          <div className="bench-wide" style={s.control}>
            <span className="filter-label" style={ui.label}>Peers</span>
            <span style={s.row}>
              {member && <span style={s.anon}>Anonymous</span>}
              {!member && (
                <Chips options={[[false, "Anonymous"], [true, "Named"]]} value={names} onChange={setNames}
                  label="Peers" />
              )}
              {g?.operators < 5 && <span style={{ color: C.caution, fontSize: 12.5 }}>&lt;5 ops</span>}
              <InfoTip label="About the peer group">{peerHelp}</InfoTip>
              {data && <button type="button" style={s.guide} onClick={() => setGuide(true)}><Icon as={BookOpen} />Guide</button>}
              {data && g && onShowOnMap && <MapButton peers={!member} name={shown} onPick={showOnMap} />}
            </span>
          </div>
        </div>
      </div>

      {guide && data && (
        <BenchmarkGuide key={String(guide)} metrics={data.metrics} onClose={closeGuide} start={guideStart} />
      )}
      {error && <div style={{ ...ui.alert, margin: "10px 20px 0" }}>{error}</div>}
      {!data && loading && <div style={{ ...ui.muted, padding: 20 }}>Loading…</div>}
      {data && !metrics.length && <div style={{ ...ui.statusLine, padding: "14px 20px" }}>No Hz wells in this group.</div>}

      {data && metrics.length > 0 && (
        <div style={{ ...bodyStyle, opacity: bodyOpacity }}>
          {viewPicker}

          <section id="bench-stage" role="tabpanel" aria-label={viewName} style={s.stage}>
            <div style={s.head}>
              <h1 style={s.title}>{viewName}
                {meta && (
                  <InfoTip label={`About ${meta.label}`}>
                    <Help parts={metricHelp} />
                  </InfoTip>
                )}
                {mode === LEAGUE && <InfoTip label="About the ranking"><Help parts={LEAGUE_HELP} /></InfoTip>}
                {mode === OVERVIEW && <InfoTip label="About the table"><Help parts={TABLE_HELP} /></InfoTip>}
              </h1>
              {figures.length > 0 && (
                <div style={s.figures}>
                  {figures.map(f => {
                    // the quartile figure in its quartile's colour
                    let valueStyle = s.figValue;
                    if (f.colour) valueStyle = { ...s.figValue, color: f.colour };
                    return (
                      <span key={f.label} style={s.figure}><span style={s.figLabel}>{f.label}</span>
                        <b style={valueStyle}>{f.value}</b></span>
                    );
                  })}
                </div>
              )}
              <div style={headRightStyle}>
                {meta && charts.length > 1 && <Chips options={charts} value={view} onChange={setChart} label="Chart" scroll={phone} />}
                {view === "cross" && meta && !asTable && (
                  <label style={s.row}><span style={ui.label}>X</span>
                    <select style={s.select} value={xMeta.key} onChange={e => setXKey(e.target.value)} aria-label="X axis">
                      {xMetas.map(m => <option key={m.key} value={m.key}>{m.label}</option>)}
                    </select>
                  </label>
                )}
                {(!meta || charts.length > 0) && (
                  <Chips options={[[false, "Chart"], [true, "Table"]]} value={asTable} onChange={setAsTable} label="Show as" />
                )}
              </div>
            </div>
            {legend.length > 0 && (
              <div style={s.legend}>
                {legend.map(l => (
                  <span key={l.key} style={s.legendItem}><LegendKey item={l} />{l.label}</span>
                ))}
              </div>
            )}
            <div ref={canvasRef} style={s.canvas}>
              {stageContent}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

// The rail: one compact row per view: its name, the value and a quartile mark. ↑ ↓ move between rows.
function Rail({ rows, value, onChange }) {
  const refs = useRef({});
  const onKey = e => {
    let step = 0;
    if (e.key === "ArrowDown") step = 1;
    else if (e.key === "ArrowUp") step = -1;
    if (!step) return;
    e.preventDefault();
    const i = rows.findIndex(r => r.key === value);
    const next = rows[(i + step + rows.length) % rows.length];
    onChange(next.key);
    refs.current[next.key]?.focus();
  };
  let group = null;
  return (
    <nav role="tablist" aria-label="Views" aria-orientation="vertical" onKeyDown={onKey} style={s.rail}>
      {rows.map(r => {
        // a group's name above its first metric
        let head = null;
        if (r.group && r.group !== group) head = r.group;
        group = r.group || group;
        const on = r.key === value, q = r.quartile && QUARTILES[r.quartile];
        // only the open view is in the Tab order; ↑ ↓ move between views
        let tabIndex = -1, rowStyle = s.railRow, labelStyle = s.railLabel;
        if (on) {
          tabIndex = 0;
          rowStyle = { ...s.railRow, ...s.railOn };
          labelStyle = { ...s.railLabel, color: C.text };
        }
        // the quartile mark: empty for a design choice and for the Overview
        let quartileLabel, markColour = "transparent";
        if (q) {
          quartileLabel = q.name;
          markColour = q.colour;
        }
        return (
          <React.Fragment key={r.key}>
            {head && <span style={s.railHead}>{head}</span>}
            <button ref={el => { refs.current[r.key] = el; }} type="button" role="tab" aria-selected={on}
              tabIndex={tabIndex} aria-controls="bench-stage" onClick={() => onChange(r.key)} className="bench-row"
              style={rowStyle}>
              <span style={labelStyle}>{r.label}</span>
              {r.value != null && <span style={s.railValue}>{r.value}</span>}
              <span aria-label={quartileLabel} title={quartileLabel}
                style={{ ...s.railMark, background: markColour }} />
            </button>
          </React.Fragment>
        );
      })}
    </nav>
  );
}

const titleCase = text => String(text).toLowerCase().replace(/\b\w/g, c => c.toUpperCase());

// a quartile's name, or `none` without one (a design choice, or too few wells)
const quartileName = (q, none) => {
  if (q) return QUARTILES[q].name;
  return none;
};

// an Overview row's rank as "rank/ranked", blank when unranked
const rankText = c => {
  if (c.rank) return `${c.rank}/${c.ranked}`;
  return "";
};

// A legend entry's mark: a dashed line, a band, or a dot (a square for a quartile)
function LegendKey({ item }) {
  if (item.dash) return <span style={s.dash} />;
  if (item.band) return <span style={s.band} />;
  let radius = "50%";
  if (item.square) radius = 2;
  return <span style={{ ...s.key, background: item.swatch, borderRadius: radius }} />;
}

// An info tip's text: [[title, text]] one under the other
function Help({ parts }) {
  return (
    <span style={s.help}>
      {parts.map(([head, text]) => <span key={head}><b style={s.helpHead}>{head}</b>{text}</span>)}
    </span>
  );
}

// Map: the operator's wells on Home's map; for the admin a choice of the operator or the whole peer group
function MapButton({ peers, name, onPick }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", key); };
  }, [open]);
  const go = which => { setOpen(false); onPick(which); };
  // the admin's button opens the menu; a member's goes straight to its own wells
  let popup, expanded;
  if (peers) {
    popup = "menu";
    expanded = open;
  }
  const onClick = () => {
    if (peers) setOpen(o => !o);
    else go("own");
  };
  return (
    <span ref={box} style={s.mapWrap}>
      <button type="button" style={s.guide} aria-haspopup={popup} aria-expanded={expanded}
        title="Show on map" onClick={onClick}><Icon as={MapPin} />Map</button>
      {open && (
        <span role="menu" style={s.mapMenu}>
          <button type="button" role="menuitem" style={s.mapItem} className="bench-row" onClick={() => go("own")}>{name}</button>
          <button type="button" role="menuitem" style={s.mapItem} className="bench-row" onClick={() => go("peers")}>Peer group</button>
        </span>
      )}
    </span>
  );
}

function Chips({ options, value, onChange, label, scroll = false }) {
  let groupStyle = s.chips;
  if (scroll) groupStyle = s.chipsScroll;
  return (
    <div style={groupStyle} role="group" aria-label={label}>
      {options.map(([key, text]) => {
        let style = { ...ui.chip, padding: "3px 10px", fontSize: 12.5 };
        if (value === key) style = { ...style, ...ui.chipOn, fontWeight: 600 };
        return (
          <button key={String(key)} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
            style={style}>{text}</button>
        );
      })}
    </div>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden" },
  pagePhone: { display: "flex", flexDirection: "column" },
  bar: { background: C.bg, borderBottom: `1px solid ${C.line}`, flex: "none" },
  barInner: { maxWidth: 1480, margin: "0 auto", padding: "6px 20px 8px", display: "flex", flexWrap: "wrap", gap: "6px 12px",
              alignItems: "flex-end", boxSizing: "border-box" },
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  row: { display: "inline-flex", alignItems: "center", gap: 6 },
  guide: { ...ui.chip, padding: "3px 10px", fontSize: 12.5, marginLeft: 6 },
  mapWrap: { position: "relative", display: "inline-flex" },
  mapMenu: { position: "absolute", top: "calc(100% + 4px)", right: 0, zIndex: 40, minWidth: 180, padding: 4, display: "flex",
             flexDirection: "column", background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.control,
             boxShadow: C.shadowFloat },
  mapItem: { background: "none", border: "none", borderRadius: R.control - 2, padding: "7px 10px", textAlign: "left",
             color: C.textSoft, fontFamily: "inherit", fontSize: 13.5, cursor: "pointer", whiteSpace: "nowrap" },
  anon: { ...ui.chip, ...ui.chipOn, padding: "3px 10px", fontSize: 12.5, fontWeight: 600, cursor: "default" },
  select: { ...ui.input, minWidth: 0, padding: "6px 10px", cursor: "pointer", maxWidth: "100%" },
  body: { flex: 1, minHeight: 0, width: "100%", maxWidth: 1480, margin: "0 auto", padding: "12px 20px 14px", display: "grid",
          gridTemplateColumns: "232px minmax(0, 1fr)", gap: 14, boxSizing: "border-box", transition: "opacity 120ms" },
  bodyPhone: { padding: "10px 12px 18px", display: "flex", flexDirection: "column", gap: 10 },
  rail: { display: "flex", flexDirection: "column", gap: 1, minHeight: 0, overflowY: "auto" },
  railHead: { fontSize: 11.5, fontWeight: 600, color: C.muted, padding: "8px 10px 2px" },
  railRow: { display: "grid", gridTemplateColumns: "minmax(0, 1fr) auto 8px", alignItems: "center", gap: 8, minHeight: 30,
             padding: "0 10px", background: "transparent", border: "1px solid transparent", borderRadius: R.control,
             fontFamily: "inherit", textAlign: "left", cursor: "pointer", color: C.textSoft },
  railOn: { background: C.raised },
  railLabel: { fontSize: 13, fontWeight: 600, color: C.textSoft, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  railValue: { fontSize: 13, color: C.text, fontVariantNumeric: "tabular-nums" },
  railMark: { width: 8, height: 8, borderRadius: 2 },
  stage: { background: C.surface, borderRadius: R.panel, padding: "12px 16px", minWidth: 0, minHeight: 0, display: "flex",
           flexDirection: "column", gap: 8 },
  head: { display: "flex", alignItems: "center", gap: "8px 20px", flexWrap: "wrap" },
  title: { margin: 0, display: "inline-flex", alignItems: "center", gap: 6, fontFamily: FONT_DISPLAY, fontSize: 20, fontWeight: 700,
           color: C.text },
  figures: { display: "flex", flexWrap: "wrap", gap: "4px 18px" },
  figure: { display: "inline-flex", alignItems: "baseline", gap: 6 },
  figLabel: { fontSize: 12, color: C.muted },
  figValue: { fontSize: 15, color: C.text, fontVariantNumeric: "tabular-nums" },
  headRight: { marginLeft: "auto", display: "flex", flexWrap: "wrap", gap: "6px 12px", alignItems: "center" },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 5 },
  chipsScroll: { display: "flex", alignItems: "center", gap: 5, overflowX: "auto", flex: "1 1 100%", minWidth: 0,
                 scrollbarWidth: "none" },
  headRightPhone: { width: "100%", minWidth: 0, display: "flex", flexWrap: "wrap", gap: "6px 12px", alignItems: "center" },
  help: { display: "flex", flexDirection: "column", gap: 8, width: 300, maxWidth: "100%" },
  helpHead: { display: "block", color: C.text, fontWeight: 700, marginBottom: 1 },
  legend: { display: "flex", flexWrap: "wrap", gap: "2px 16px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  key: { width: 10, height: 10, flex: "none" },
  dash: { width: 16, height: 0, borderTop: "2px dashed var(--series-total)", flex: "none" },
  band: { width: 16, height: 10, background: tint(C.text, 12), flex: "none" },
  canvas: { flex: 1, minHeight: 0, minWidth: 0, overflowY: "auto", overflowX: "hidden" }
};
