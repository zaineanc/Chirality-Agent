import React, { useCallback, useRef, useState } from "react";
import TimeSeriesChart, { monthLabel } from "../charts/TimeSeriesChart";
import { KpiCards, MixBars } from "./KeyFigures";
import StatTiles from "../charts/StatTiles";
import { dealMarks } from "../../utils/deals";
import { C, R, ui } from "../../styles/theme";
import { BBL_PER_M3, MCF_PER_E3M3, BOE_PER_E3M3, BLUE, AQUA, ORANGE, whole, compact, pctChange, perRate, rangeRate, unitFor } from "../../utils/units";
import InfoTip from "../common/InfoTip";
import SummaryBoard from "./SummaryBoard";
import { PROVINCES } from "../../constants/provinces";
import { at, formatOrNull, lastMonth } from "./viewHelpers";
import { PRODUCTS, productFigures, wellFigures } from "./productFigures";
import { productionLines } from "./productionView";

// --- Summary: every product's key figures and the production mix

export function summary(ctx) {
  const { rows, shown, end, rate, startAt } = ctx;
  const endRow = rows[end];
  const months = shown.map(r => r.month);
  const figures = PRODUCTS.filter(p => p.key === "total" || rows.some(r => p.of(r) > 0)).map(p => {
    const series = rows.map(r => perRate(p.of(r), r.days, rate));
    const change = (a, b) => {
      if (a == null || b == null) return null;
      return { pct: pctChange(a, b), abs: a - b };
    };
    let latestSub = null;
    if (p.sub) latestSub = p.sub(at(series, end), rate, endRow);
    return {
      key: p.key, label: p.label, unit: unitFor(p.unit, rate),
      latest: at(series, end), latestSub,
      vsMonth: change(at(series, end), at(series, end - 1)), vsYear: change(at(series, end), at(series, end - 12)),
      range: rangeRate(shown.reduce((t, r) => t + p.of(r), 0), shown, rate),
      trend: series.slice(startAt, end + 1), trendMonths: months, upIsGood: p.upIsGood !== false
    };
  });
  const mixOf = (label, oil, cond, gas) => ({ label, parts: [
    { key: "oil", label: "Oil", value: oil, color: BLUE }, { key: "cond", label: "Condensate", value: cond, color: AQUA },
    { key: "gas", label: "Gas (boe)", value: gas, color: ORANGE }] });
  const sumOf = f => shown.reduce((t, r) => t + f(r), 0);
  const mix = [
    mixOf(monthLabel(endRow.month), endRow.oil_m3 * BBL_PER_M3, endRow.condensate_m3 * BBL_PER_M3, endRow.gas_e3m3 * BOE_PER_E3M3),
    mixOf("Range", sumOf(r => r.oil_m3) * BBL_PER_M3, sumOf(r => r.condensate_m3) * BBL_PER_M3, sumOf(r => r.gas_e3m3) * BOE_PER_E3M3)
  ];
  // The mix as numbers: each product's boe in the last month shown and over the range, and its share (of the Total
  // row, the last one; no share when that total is zero)
  const mixRows = [
    ...mix[0].parts.map((part, k) => ({ label: part.label, values: mix.map(bar => bar.parts[k].value) })),
    { label: "Total", values: mix.map(bar => bar.parts.reduce((t, p) => t + p.value, 0)) }
  ].filter(row => row.values.some(v => v > 0)).map((row, _, all) => ({
    ...row, shares: row.values.map((v, b) => {
      const sum = all[all.length - 1].values[b];
      if (sum > 0) return (v / sum) * 100;
      return null;
    })
  }));
  const total = figures[0];
  // Active wells = producing + injection / disposal, by current status (one per licence, as on the map): "…" while they
  // load, nothing when they couldn't be loaded (an empty object)
  const w = ctx.wells, n = k => (w && w[k]) || 0;
  let wellsValue = null, wellsSub = null;
  if (w == null) {
    wellsValue = "…";
  } else if (Object.keys(w).length) {
    wellsValue = whole(n("producing") + n("injection"));
    wellsSub = `${whole(n("producing"))} prod. · ${whole(n("injection"))} inj./disp.`;
  }
  const wellTiles = [{
    key: "wells", label: <>Active wells<InfoTip label="About active wells">Producing + injection/disposal, by current status; one per licence, as on the map.</InfoTip></>,
    value: wellsValue,
    sub: wellsSub
  }, ...wellFigures(ctx)];
  // one well or facility: its own tiles over the cards; the operator's active wells are a segment under them
  let kpis = [];
  if (ctx.item) kpis = itemTiles(ctx.item);
  // the production lines over the range shown, under the cards
  const lines = productionLines("production", rows, rate);
  const trendSeries = lines.series.map(x => ({ ...x, values: x.values.slice(startAt, end + 1) }));
  const trend = boxHeight => (
    <TimeSeriesChart months={months} series={trendSeries} unit={lines.unit} formatValue={whole} formatEnd={compact}
      yTitle={`Prod. (${lines.unit})`} height={boxHeight} />
  );
  const liquids = mix[0].parts.slice(0, 2).reduce((t, p) => t + p.value, 0) / (mix[0].parts.reduce((t, p) => t + p.value, 0) || 1);
  return {
    key: "summary", label: "Summary",
    rail: { value: formatOrNull(total.latest, whole), sub: `${total.unit} · ${lastMonth(ctx)}` },
    kpis, flow: true,
    render: height => {
      // an operator: the overview board (SummaryBoard.js); one well or facility keeps its cards, mix and trend
      if (!ctx.item) {
        return <SummaryBoard ctx={{ ...ctx, marks: summaryMarks(ctx, months) }} height={height}
          products={productSeries(ctx)} wellRows={summaryMonth(ctx)} unit={unitFor("boe", rate)} />;
      }
      // the product cards fill the height given, the active wells and the mix in their own segments under them; on a
      // phone (no height) it takes its own
      let style = s.summary;
      if (height) style = { ...s.summary, height };
      return (
        <div style={style}>
          <KpiCards rows={figures} month={lastMonth(ctx)} phone={!height} />
          <div style={s.summaryFoot}>
            {!ctx.item && <section style={s.wellsSegment} aria-label="Active wells"><StatTiles segmented tiles={wellTiles} /></section>}
            <section style={{ ...s.segment, ...s.segmentWide }} aria-label="Mix">
              <MixBars plain title={`Mix (boe) · liquids ${(liquids * 100).toFixed(0)}% · ${lastMonth(ctx)}`} bars={mix} />
            </section>
          </div>
          <section style={{ ...s.segment, ...s.trendSegment }} aria-label="Production">
            <div style={s.trendHead}>
              <span style={ui.label}>Production</span>
              <span style={s.trendLegend}>
                {trendSeries.map(x => (
                  <span key={x.key} style={s.trendKey}><span style={{ ...s.trendSwatch, background: x.color }} />{x.label}</span>
                ))}
              </span>
            </div>
            <FillHeight fixed={!height} draw={trend} />
          </section>
        </div>
      );
    },
    table: {
      file: ctx.fileFor("production_mix", false), rows: mixRows,
      columns: [
        { key: "product", label: "Product", value: row => row.label },
        ...mix.flatMap((bar, b) => [
          { key: `boe${b}`, label: `${bar.label} (boe)`, value: row => row.values[b], format: whole },
          { key: `share${b}`, label: `${bar.label} share`, value: row => row.shares[b], format: v => `${v.toFixed(1)}%`, digits: 2 }
        ])
      ]
    }
  };
}

// The Summary board's History by product: oil, condensate and gas (as boe) over the months shown, at the page's rate
function productSeries(ctx) {
  const { shown, rate } = ctx;
  return [
    { key: "oil", label: "Oil", color: BLUE, of: r => r.oil_m3 * BBL_PER_M3 },
    { key: "cond", label: "Condensate", color: AQUA, of: r => r.condensate_m3 * BBL_PER_M3 },
    { key: "gas", label: "Gas", color: ORANGE, of: r => r.gas_e3m3 * BOE_PER_E3M3 }
  ].filter(p => ctx.rows.some(r => p.of(r) > 0))
    .map(p => ({ key: p.key, label: p.label, color: p.color, values: shown.map(r => perRate(p.of(r), r.days, rate)) }));
}

// the deal flags on the Summary's History (when Deals is on): only the months with the most facilities moved, so the
// overview chart stays readable (Production shows every one)
const SUMMARY_MARKS = 6;
function summaryMarks(ctx, months) {
  if (ctx.opts.deals !== "on" || !ctx.deals) return [];
  const largest = dealMarks(ctx.deals, months).sort((a, b) => b.size - a.size).slice(0, SUMMARY_MARKS);
  return largest.sort((a, b) => a.i - b.i);
}

// The Summary board's This month: each product (productFigures), then the condensate yield (with its own trend), the
// producing wells and avg boe/d per well and the share from new wells (the outlook's latest month), then the latest
// month with transfers (up to the last month shown)
function summaryMonth(ctx) {
  const { rows, end, startAt } = ctx;
  const extra = [];
  const yieldOf = r => {
    const mmcf = r.gas_e3m3 * MCF_PER_E3M3 / 1000;
    if (r.condensate_m3 > 0 && mmcf > 0) return (r.condensate_m3 * BBL_PER_M3) / mmcf;
    return null;
  };
  const yields = rows.map(yieldOf);
  const latestYield = at(yields, end);
  if (latestYield != null) {
    const change = b => {
      if (b == null || !b) return null;
      return pctChange(latestYield, b);
    };
    extra.push({ key: "yield", label: "Cond. yield", unit: "bbl/MMcf", value: latestYield.toFixed(1),
                 trend: yields.slice(startAt, end + 1).map(v => v || 0), mom: change(at(yields, end - 1)),
                 yoy: change(at(yields, end - 12)) });
  }
  const scope = ctx.outlook?.scopes?.[ctx.province];
  const n = scope?.new;
  if (n && n.producing > 0) {
    const total = n.new_rate + n.base_rate;
    extra.push({ key: "producing", label: "Prod. wells", unit: monthLabel(scope.last), value: whole(n.producing) });
    extra.push({ key: "perwell", label: "Per well", unit: "avg boe/d", value: whole(total / n.producing) });
    if (total > 0) {
      extra.push({ key: "newshare", label: "New wells", unit: "first 12 mo", value: `${((n.new_rate / total) * 100).toFixed(0)}%` });
    }
  }
  return { products: productFigures(ctx), extra, transfers: lastTransfers(ctx.deals || [], rows[end].month) };
}

const TRANSFERS_SHOWN = 4;
// The latest month (up to `last`) in which the operator's facilities changed hands: each move as "From seller" (bought)
// or "To buyer" (sold), largest first; internal moves and moves within the group left out
function lastTransfers(moves, last) {
  const real = moves.filter(r => r.get("kind") !== "internal" && r.get("side") !== "Within the group"
    && r.get("month") <= last);
  if (!real.length) return { month: null, rows: [] };
  const month = real.reduce((m, r) => {
    if (r.get("month") > m) return r.get("month");
    return m;
  }, real[0].get("month"));
  const rows = real.filter(r => r.get("month") === month).map((r, k) => {
    const seller = r.get("from_name") || r.get("from_ba"), buyer = r.get("to_name") || r.get("to_ba");
    let label = `${seller} → ${buyer}`;
    if (r.get("side") === "Sold") label = `To ${buyer}`;
    else if (r.get("side")) label = `From ${seller}`;
    return { key: k, label, text: `${seller} → ${buyer}`, facilities: r.get("facilities") || 0 };
  }).sort((a, b) => b.facilities - a.facilities).slice(0, TRANSFERS_SHOWN);
  return { month: monthLabel(month), rows };
}

// A chart as tall as the room its box leaves (`draw(height)`); a fixed 260 px when the page takes its own height (phone)
function FillHeight({ fixed, draw }) {
  const [boxHeight, setBoxHeight] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBoxHeight(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  if (fixed) return draw(260);
  return (
    <div ref={ref} style={s.fill}>
      {boxHeight > 120 && draw(boxHeight)}
    </div>
  );
}

// A well's or facility's own tiles on the Summary: its status, its operator, and where it produces from (a well) or what
// it is (a facility)
export function itemTiles(d) {
  const tile = (key, label, value, sub) => ({ key, label, value: value || "—", sub, text: true });
  let provinceName = null;
  if (d.province) provinceName = PROVINCES[d.province];
  const status = tile("status", "Status", d.status && d.status[0].toUpperCase() + d.status.slice(1), provinceName);
  // the operator's name over its code; the code alone when there is no name
  let operatorCode = null;
  if (d.operator_name) operatorCode = d.operator;
  const operator = tile("operator", "Operator", d.operator_name || d.operator, operatorCode);
  if (d.kind === "facility") {
    let wellCount = null;
    if (d.wells?.length) wellCount = whole(d.wells.length);
    return [status, operator, tile("type", "Type", d.type, d.id),
            { ...tile("wells", "Wells", wellCount, d.location), text: false }];
  }
  const spud = d.spud_dates?.[0];
  let formations = null;
  if (d.formations?.length) formations = d.formations.join(", ");
  return [status, operator, tile("field", "Field", d.field, formations),
          tile("spud", "Spud", spud, d.location)];
}

const s = {
  summary: { display: "flex", flexDirection: "column", gap: 12, minHeight: 0, color: C.textSoft },
  summaryFoot: { display: "flex", flexWrap: "wrap", gap: 12, flex: "none" },
  segment: { padding: "12px 14px", border: `1px solid ${C.line}`, borderRadius: R.panel, background: C.surface, minWidth: 200 },
  // the figures strip draws its own frame and rules (StatTiles segmented)
  wellsSegment: { minWidth: 200 },
  segmentWide: { flex: "1 1 420px", minWidth: 0 },
  // the production chart takes whatever height the cards and segments leave
  trendSegment: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 6 },
  trendHead: { display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "4px 16px" },
  trendLegend: { display: "flex", flexWrap: "wrap", gap: "2px 14px" },
  trendKey: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  trendSwatch: { width: 14, height: 2, flex: "none" },
  fill: { flex: 1, minHeight: 0, minWidth: 0, overflow: "hidden" }
};
