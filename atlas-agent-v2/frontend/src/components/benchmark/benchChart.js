import React from "react";
import { OperatorRanges, YearLines, WellBars, Histogram, CrossPlot, CountBars } from "./BenchmarkCharts";

// One metric's benchmark chart from /data/bc-benchmark's answer, shared by the Benchmarks page's stage and its
// Dashboard tiles (components/benchmark/Dashboard.js), so a tile is the same chart as the full view.
//   data: the benchmark answer; meta: the metric; view: a CHARTS key; xMeta: the cross-plot's X metric;
//   W: the picked well (data.well) or null; shown: the operator's name; height: the chart's height in px.
export const CHARTS = [["box", "Box"], ["histogram", "Histogram"], ["cross", "Cross-plot"], ["years", "History"],
                       ["wells", "Wells"], ["count", "Count"]];

// a number with at most `d` decimals (all `d` of them shown when more than 2); a dash when missing
export function fmt(v, d) {
  if (v == null) return "—";
  let minDigits = 0;
  if (d > 2) minDigits = d;
  return Number(v).toLocaleString(undefined, { minimumFractionDigits: minDigits, maximumFractionDigits: d });
}

// one shape for "own" (the picked well, or the operator's P50) per metric
export function ownOf(data, W, m) {
  if (W) {
    const x = W.metrics[m.key];
    return { value: x.value, percentile: x.percentile, quartile: x.quartile, rank: x.rank, of: x.of, peerP50: x.peer_p50 };
  }
  const x = data.stats[m.key];
  return { value: x.target.median, percentile: x.target.percentile, quartile: x.target.quartile, rank: x.target.rank,
           of: x.target.ranked, peerP50: x.peer.p50 };
}

// the metrics with data: the well's own when one is picked, else the operator's
export function metricsOf(data) {
  if (!data) return [];
  return data.metrics.filter(m => {
    if (data.well) return data.well.metrics[m.key];
    return data.stats[m.key].target.n > 0;
  });
}

// the operator's wells in the group (the Well menu, the Wells chart); value = the metric's (null without one)
export function ownWellsOf(data, meta) {
  return data.wells.rows.map(r => {
    const row = Object.fromEntries(data.wells.fields.map((f, i) => [f, r[i]]));
    let value = null;
    if (meta) value = row[meta.key];
    return { key: row.wa_num, label: row.well_name || `WA ${row.wa_num}`,
             sub: `WA ${row.wa_num} · spud ${row.spud_date || "—"}`, value, row };
  });
}

// the charts a metric has data for (no data, no option)
export function chartsOf(data, metrics, meta) {
  const stat = data.stats[meta.key], hist = data.histograms[meta.key], trend = data.trend[meta.key];
  const has = key => {
    if (key === "box") return stat.operators.length >= 2;
    if (key === "histogram") return hist.edges.length > 0 && stat.peer.n >= 5;
    if (key === "cross") return metrics.length >= 2;
    if (key === "years") return trend.years.length >= 2;
    if (key === "count") return data.counts.length >= 2;
    return ownWellsOf(data, meta).some(w => w.value != null);   // wells
  };
  return CHARTS.filter(([key]) => has(key));
}

// the cross-plot's X metric: the one asked for when it has data and isn't the Y metric, else the first other
export function xMetaOf(metrics, meta, xKey) {
  const others = metrics.filter(m => m.key !== meta.key);
  return others.find(m => m.key === xKey) || others[0];
}

// the cross-plot's wells; a row is [operator index, mine, the metrics in `fields` order…, WA number]
export function crossPoints(data, meta, xMeta, shown) {
  return data.points.rows.map((r, i) => {
    const at = k => r[2 + data.points.fields.indexOf(k)];
    const wa = r[r.length - 1];
    let label = data.points.operators[r[0]];
    if (r[1]) label = `${shown} · WA ${wa}`;
    return { key: i, x: at(xMeta.key), y: at(meta.key), mine: r[1], wa, label };
  });
}

// The chart. With a well picked it is marked on every chart and the operator's own series are left out.
export function BenchChart({ data, metrics, meta, view, xMeta, shown, height }) {
  const W = data.well;
  const stat = data.stats[meta.key], peer = stat.peer;
  const format = v => fmt(v, meta.digits ?? 0);
  const o = ownOf(data, W, meta);
  const axis = `${meta.label} (${meta.unit})`;     // the value axis's title
  let tag = null, mark = null;   // the picked well's value and label on every chart
  if (W) {
    tag = `Well ${format(o.value)}`;
    mark = o.value;
  }
  if (view === "box") {
    return <OperatorRanges rows={stat.operators} peer={peer} format={format} unit={meta.unit} name={shown}
      better={meta.better} height={height} mark={mark} markLabel={tag} xTitle={axis} />;
  }
  if (view === "histogram") {
    const hist = data.histograms[meta.key];
    let ownCounts = hist.own;
    if (W) ownCounts = hist.own.map(() => 0);
    return <Histogram edges={hist.edges} peerCounts={hist.peer} ownCounts={ownCounts} peer={peer}
      better={meta.better} format={format} unit={meta.unit} name={shown} height={height} mark={mark} markLabel={tag}
      xTitle={axis} />;
  }
  if (view === "cross") {
    if (!xMeta) return null;
    let ownX = null, ownY = null;
    if (!W) {
      ownX = data.stats[xMeta.key].target.median;
      ownY = o.value;
    }
    return <CrossPlot points={crossPoints(data, meta, xMeta, shown)} height={height} focus={W?.wa_num}
      xMeta={{ label: xMeta.label, unit: xMeta.unit, format: v => fmt(v, xMeta.digits) }}
      yMeta={{ label: meta.label, unit: meta.unit, format }}
      medians={{ peerX: data.stats[xMeta.key].peer.p50, peerY: peer.p50, ownX, ownY }} />;
  }
  if (view === "years") {
    const trend = data.trend[meta.key];
    let target = trend.target, label = shown, point = null;
    if (W) {
      let spudYear = null;
      if (W.spud_date) spudYear = Number(String(W.spud_date).slice(0, 4));
      target = [];
      label = "Well";
      point = { i: trend.years.indexOf(spudYear), v: o.value };
    }
    return <YearLines years={trend.years} target={target} peer={trend.peer} peerLow={trend.peer_p25}
      peerHigh={trend.peer_p75} format={format} unit={meta.unit} label={label} height={height} yTitle={axis}
      point={point} markLabel={tag} />;
  }
  if (view === "count") return <CountBars rows={data.counts} name={shown} height={height} />;
  return <WellBars wells={ownWellsOf(data, meta)} peer={peer} format={format} unit={meta.unit} better={meta.better}
    height={height} focus={W?.wa_num} markLabel={tag} xTitle="Own wells, sorted" yTitle={axis} />;
}
