import React, { useCallback, useRef, useState } from "react";
import TimeSeriesChart, { monthLabel, niceStep, tickLabel, AxisTitles, Y_TITLE, X_TITLE } from "../charts/TimeSeriesChart";
import Sparkline from "../charts/Sparkline";
import InfoTip from "../common/InfoTip";
import { C, R, ui, styleIf, FONT_DISPLAY } from "../../styles/theme";
import { BBL_PER_M3, BOE_PER_E3M3, BLUE, AQUA, ORANGE, TOTAL, whole, compact, signedPct, pctChange, boeOf, perRate,
         rangeRate, unitFor, changeColor, changeGlyph } from "../../utils/units";

// The Operators page's Quarters and Outlook views. Both are laid out the same way: the view's headline figures over its
// chart on the left, a column of figure rows (label, value, change) on the right; a phone stacks them.
//
// Quarters: the operator's production by calendar quarter from the page's own months (so it agrees with Summary and
// Production), the latest quarter marked "Part" while not all of its months are reported.
// Outlook: where the production of the wells the group holds today is heading (/data/outlook, backend
// app/pages/operator_outlook.py: each well's own decline fitted in Python, a P90-P10 range), and what new wells at a
// pace the user picks would add, from the group's own average new-well curve. ctx.outlook, ctx.outlookLoading,
// ctx.setOpt(key, value) (the slider and horizon are view picks like the others).

// --- shared pieces ------------------------------------------------------------------------------------------------

// A change as "▲ +2.4% QoQ", coloured by direction; nothing without a value
function Change({ pct, label }) {
  if (pct == null || !Number.isFinite(pct)) return null;
  const color = changeColor(pct) || C.muted;
  return (
    <span style={{ ...s.change, color }}>
      <span aria-hidden="true">{changeGlyph(pct)}</span> {signedPct(pct)}{label && <span style={s.changeLabel}> {label}</span>}
    </span>
  );
}

// "Est." beside an estimated figure
const Est = () => <span style={s.est}>Est.</span>;

// A headline figure: a small label over a large value with its unit, changes beside it
function Headline({ label, value, unit, est, children }) {
  return (
    <div style={s.headline}>
      <span style={s.headLabel}>{label}</span>
      <span style={s.headValueRow}>
        <span style={s.headValue}>{value}</span>
        {unit && <span style={s.headUnit}>{unit}</span>}
        {est && <Est />}
        {children}
      </span>
    </div>
  );
}

// One figure row of the side panel: label (optionally a trend line), value, unit, change
function FigureRow({ label, value, unit, est, pct, trend, strong }) {
  return (
    <div style={styleIf(s.row, strong, s.rowStrong)}>
      <span style={s.rowLabel}>{label}</span>
      <span style={s.rowTrend}>{trend && trend.length > 1 && <Sparkline values={trend} width={64} height={18} zero={false} />}</span>
      <span style={s.rowValue}>{value}{unit && <span style={s.rowUnit}> {unit}</span>}{est && <> <Est /></>}</span>
      <span style={s.rowChange}><Change pct={pct} /></span>
    </div>
  );
}

function PanelSection({ title, note, children }) {
  return (
    <section style={s.section}>
      <div style={s.sectionHead}>
        <h3 style={s.sectionTitle}>{title}</h3>
        {note && <span style={s.sectionNote}>{note}</span>}
      </div>
      {children}
    </section>
  );
}

// The view's frame: main (headline + chart) beside the side panel; a phone stacks them at their own heights
function Layout({ height, head, chart, side }) {
  let style = s.layout;
  if (height) style = { ...s.layout, height };
  else style = s.layoutPhone;
  return (
    <div style={style} className="outlook-layout">
      <div style={s.main}>
        <div style={s.heads}>{head}</div>
        <Fill fixed={!height} draw={chart} />
      </div>
      <aside style={styleIf(s.side, !height, s.sidePhone)}>{side}</aside>
    </div>
  );
}

// A chart as tall as the room its box leaves; 280 px when the page takes its own height (phone)
function Fill({ fixed, draw }) {
  const [box, setBox] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBox(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  if (fixed) return draw(280);
  return <div ref={ref} style={s.fill}>{box > 140 && draw(box)}</div>;
}

// --- Quarters -----------------------------------------------------------------------------------------------------

const PRODUCTS = [
  { key: "oil", label: "Oil", color: BLUE, of: r => r.oil_m3 * BBL_PER_M3 },
  { key: "cond", label: "Condensate", color: AQUA, of: r => r.condensate_m3 * BBL_PER_M3 },
  { key: "gas", label: "Gas (boe)", color: ORANGE, of: r => r.gas_e3m3 * BOE_PER_E3M3 }
];

// "2026-08" → "2026-Q3"
const quarterOf = month => `${month.slice(0, 4)}-Q${Math.floor((Number(month.slice(5, 7)) - 1) / 3) + 1}`;
// "2026-Q3" → "Q3 26"
const quarterLabel = q => `${q.slice(5)} ${q.slice(2, 4)}`;

// The months grouped by calendar quarter, oldest first: each with its rows, how many of its 3 months are reported, and
// its average rate (total and per product) over the months it has
function quarterRows(rows, rate) {
  const byQuarter = new Map();
  for (const r of rows) {
    const q = quarterOf(r.month);
    if (!byQuarter.has(q)) byQuarter.set(q, []);
    byQuarter.get(q).push(r);
  }
  return [...byQuarter.entries()].map(([q, list]) => {
    const products = {};
    for (const p of PRODUCTS) products[p.key] = rangeRate(list.reduce((t, r) => t + p.of(r), 0), list, rate);
    return { quarter: q, months: list.length, rows: list, total: rangeRate(list.reduce((t, r) => t + boeOf(r), 0), list, rate),
             products };
  });
}

// The quarters' columns, stacked by product (or one total column), the part quarter faded; both axes titled; hovering a
// column lists its numbers
function QuarterBars({ quarters, byProduct, height, unit }) {
  const wrap = useRef(null);
  const [width, setWidth] = useState(640);
  const [hover, setHover] = useState(null);
  const measure = useCallback(node => {
    wrap.current = node;
    if (!node) return;
    const watch = new ResizeObserver(([e]) => setWidth(Math.max(280, Math.floor(e.contentRect.width))));
    watch.observe(node);
  }, []);
  const left = 56 + Y_TITLE, right = 12, top = 12, foot = 28 + X_TITLE;
  const innerW = width - left - right, innerH = height - top - foot;
  const max = Math.max(1, ...quarters.map(q => q.total || 0));
  const step = niceStep(max, 4);
  const yMax = Math.ceil(max / step) * step;
  const y = v => top + innerH - (v / yMax) * innerH;
  const slot = innerW / Math.max(quarters.length, 1);
  const barW = Math.min(40, slot * 0.66);
  const ticks = [];
  for (let t = 0; t <= yMax + 1e-9; t += step) ticks.push(t);
  // every quarter labelled while they fit, else every 2nd / 4th
  let every = 1;
  while (slot * every < 38) every *= 2;
  const parts = q => {
    if (byProduct) return PRODUCTS.map(p => ({ key: p.key, color: p.color, value: q.products[p.key] || 0 }));
    return [{ key: "total", color: TOTAL, value: q.total || 0 }];
  };
  let tip = null;
  if (hover !== null) {
    const q = quarters[hover];
    const cx = left + hover * slot + slot / 2;
    let side = { left: cx + 14 };
    if (cx > width - 220) side = { right: width - cx + 14 };
    let part = null;
    if (q.months < 3) part = ` · ${q.months} of 3 mo`;
    tip = (
      <div style={{ ...s.tip, top, ...side }}>
        <div style={s.tipTitle}>{quarterLabel(q.quarter)}{part}</div>
        <div style={s.tipRow}><span style={s.tipValue}>{whole(q.total)}</span> {unit}</div>
        {byProduct && PRODUCTS.filter(p => q.products[p.key] > 0).map(p => (
          <div key={p.key} style={s.tipRow}>
            <span style={{ ...s.key, background: p.color }} /><span style={s.tipValue}>{whole(q.products[p.key])}</span> {p.label}
          </div>
        ))}
      </div>
    );
  }
  return (
    <div ref={measure} style={s.chartWrap} onPointerLeave={() => setHover(null)}>
      <svg width={width} height={height} role="img" style={s.svg}
        aria-label={`Production by quarter, ${quarters.length} quarters`}>
        {ticks.map(t => (
          <g key={t}>
            <line x1={left} x2={width - right} y1={y(t)} y2={y(t)} stroke={C.grid} />
            <text x={left - 8} y={y(t)} dy="0.32em" textAnchor="end" style={s.tick}>{tickLabel(t, step)}</text>
          </g>
        ))}
        {quarters.map((q, i) => {
          const cx = left + i * slot + slot / 2;
          let base = 0;
          let opacity = 1;
          if (q.months < 3) opacity = 0.45;
          return (
            <g key={q.quarter} onPointerEnter={() => setHover(i)}>
              <rect x={left + i * slot} y={top} width={slot} height={innerH} fill="transparent" />
              {parts(q).map(part => {
                const y0 = y(base), y1 = y(base + part.value);
                base += part.value;
                return <rect key={part.key} x={cx - barW / 2} y={y1} width={barW} height={Math.max(0, y0 - y1)}
                  fill={part.color} opacity={opacity} />;
              })}
              {hover === i && <rect x={cx - barW / 2 - 2} y={y(q.total || 0) - 2} width={barW + 4}
                height={y(0) - y(q.total || 0) + 2} fill="none" stroke={C.text} strokeWidth={1} />}
              {i % every === 0 && (
                <text x={cx} y={top + innerH + 16} textAnchor="middle" style={s.tick}>{quarterLabel(q.quarter)}</text>
              )}
            </g>
          );
        })}
        <AxisTitles left={left} right={width - right} top={top} bottom={top + innerH} height={height} x="Quarter"
          y={`Prod. (${unit})`} />
      </svg>
      {tip}
    </div>
  );
}

export function quarters(ctx) {
  const { rows, shown, rate, opts } = ctx;
  const unit = unitFor("boe", rate);
  const all = quarterRows(rows, rate);
  const first = quarterOf(shown[0].month), last = quarterOf(shown[shown.length - 1].month);
  const list = all.filter(q => q.quarter >= first && q.quarter <= last);
  const at = all.findIndex(q => q.quarter === last);
  const now = all[at], prior = all[at - 1], yearAgo = all[at - 4];
  const vs = other => {
    if (!now || !other) return null;
    return pctChange(now.total, other.total);
  };
  let show = "product";
  if (opts.quarters === "total") show = "total";
  const part = now && now.months < 3;
  const trend = all.slice(Math.max(0, at - 7), at + 1).map(q => q.total);
  const mixTotal = PRODUCTS.reduce((t, p) => t + (now?.products[p.key] || 0), 0) || 1;
  const head = now && (
    <>
      <Headline label={`${quarterLabel(now.quarter)} · ${now.months} of 3 mo`} value={whole(now.total)} unit={unit}>
        {part && <span style={s.partTag}>Part</span>}
        <Change pct={vs(prior)} label="QoQ" />
        <Change pct={vs(yearAgo)} label="YoY" />
      </Headline>
    </>
  );
  const side = now && (
    <>
      <PanelSection title="This quarter" note={unit}>
        <FigureRow strong label={quarterLabel(now.quarter)} value={whole(now.total)} trend={trend} />
        {prior && <FigureRow label="Prior quarter" value={whole(prior.total)} pct={vs(prior)} />}
        {yearAgo && <FigureRow label="Year earlier" value={whole(yearAgo.total)} pct={vs(yearAgo)} />}
      </PanelSection>
      <PanelSection title="Mix" note={quarterLabel(now.quarter)}>
        <div style={s.mixBar} aria-hidden="true">
          {PRODUCTS.filter(p => now.products[p.key] > 0).map(p => (
            <span key={p.key} style={{ ...s.mixPart, flexGrow: now.products[p.key], background: p.color }} />
          ))}
        </div>
        {PRODUCTS.filter(p => now.products[p.key] > 0).map(p => {
          const before = prior?.products[p.key];
          let pct = null;
          if (before) pct = pctChange(now.products[p.key], before);
          return (
            <FigureRow key={p.key} label={<><span style={{ ...s.key, background: p.color }} />{p.label}</>}
              value={compact(now.products[p.key])} unit={`${Math.round((now.products[p.key] / mixTotal) * 100)}%`} pct={pct} />
          );
        })}
      </PanelSection>
      <PanelSection title="Quarters" note="avg, QoQ">
        {all.slice(Math.max(0, at - 5), at).reverse().map(q => {
          const before = all[all.indexOf(q) - 1];
          let pct = null;
          if (before) pct = pctChange(q.total, before.total);
          return <FigureRow key={q.quarter} label={quarterLabel(q.quarter)} value={whole(q.total)} pct={pct} />;
        })}
      </PanelSection>
    </>
  );
  const tableRows = list.map(q => {
    const k = all.indexOf(q);
    return { ...q, qoq: pctOr(q, all[k - 1]), yoy: pctOr(q, all[k - 4]) };
  });
  return {
    key: "quarters", label: "Quarters",
    rail: { value: formatOr(now?.total, whole), sub: `${unit} · ${formatOr(now?.quarter, quarterLabel)}` },
    has: rows.some(r => boeOf(r) > 0),
    kpis: [],
    flow: true,
    controls: [{ key: "quarters", label: "Show", value: show, options: [["product", "Product"], ["total", "Total"]] }],
    render: height => (
      <Layout height={height} head={head} side={side}
        chart={h => <QuarterBars quarters={list} byProduct={show === "product"} height={h} unit={unit} />} />
    ),
    table: {
      file: ctx.fileFor("quarters", false), rows: tableRows, newestFirst: true,
      columns: [
        { key: "quarter", label: "Quarter", value: q => q.quarter },
        { key: "months", label: "Months", value: q => q.months, format: whole, digits: 0 },
        { key: "total", label: `Total (${unit})`, value: q => q.total, format: whole },
        ...PRODUCTS.map(p => ({ key: p.key, label: `${p.label} (${unit})`, value: q => q.products[p.key], format: whole })),
        { key: "qoq", label: "QoQ", value: q => q.qoq, format: signedPct, digits: 2 },
        { key: "yoy", label: "YoY", value: q => q.yoy, format: signedPct, digits: 2 }
      ]
    }
  };
}

const pctOr = (q, other) => {
  if (!other) return null;
  return pctChange(q.total, other.total);
};
const formatOr = (v, format) => {
  if (v == null) return null;
  return format(v);
};

// --- Outlook ------------------------------------------------------------------------------------------------------

const HORIZONS = [["12", "1Y"], ["24", "2Y"]];

// the new wells' boe/d in each forecast month: `perMonth` wells start every month from the first forecast month, each
// following `curve` (boe/d by month on production), so month j has wells aged 1..j
function newWellRates(curve, perMonth, months) {
  const out = [];
  let running = 0;
  for (let j = 0; j < months; j++) {
    running += curve[j] || 0;
    out.push(perMonth * running);
  }
  return out;
}

export function outlook(ctx) {
  const { shown, rate, province, opts } = ctx;
  const data = ctx.outlook;
  const scope = data?.scopes?.[province];
  const base = {
    key: "outlook", label: "Outlook",
    rail: { value: null, sub: "existing wells" },
    has: ctx.outlookLoading || !!scope,
    kpis: []
  };
  if (!scope) return { ...base, empty: "Loading…", render: () => null };

  const unit = unitFor("boe", rate);
  const horizon = Number(opts.outlookHorizon) || 24;
  const months = data.months, days = data.days;
  const lastAt = months.indexOf(scope.last);
  const startAt = Math.max(0, months.indexOf(shown[0].month));
  const endAt = Math.min(months.length - 1, lastAt + horizon);
  const cut = values => values.slice(startAt, endAt + 1);
  const asRate = values => values.map((v, i) => {
    if (v == null) return null;
    return perRate(v, days[i], rate);
  });

  const n = scope.new;
  const curve = n?.curve;
  const pace = n?.pace || 0;
  let perMonth = Math.round(pace * 10) / 10;
  if (opts.outlookWells != null) perMonth = opts.outlookWells;
  const ahead = endAt - lastAt;
  let added = [];
  if (curve) added = newWellRates(curve, perMonth, ahead);    // boe/d
  const withNew = scope.p50.map((v, i) => {
    if (i < lastAt || v == null) return null;
    if (i === lastAt) return v;
    return v + (added[i - lastAt - 1] || 0) * days[i];
  });

  const nowRate = scope.actual[lastAt] / days[lastAt];
  const endP50 = scope.p50[endAt] / days[endAt];
  const endWith = withNew[endAt] / days[endAt];
  const endLabel = monthLabel(months[endAt]);
  // new wells a month that would hold production flat at the horizon: the existing wells' decline made up by new wells
  let holdFlat = null;
  if (curve) {
    const perWell = newWellRates(curve, 1, ahead)[ahead - 1];
    if (perWell > 0) holdFlat = Math.max(0, (nowRate - endP50) / perWell);
  }
  const f = scope.figures;
  const shownMonths = cut(months);
  const series = [{ key: "actual", label: "Reported", color: TOTAL, values: cut(asRate(scope.actual)) },
                  { key: "p50", label: "Existing wells (P50)", color: BLUE, dashed: true, values: cut(asRate(scope.p50)) }];
  if (curve && perMonth > 0) {
    series.push({ key: "new", label: `+ ${perMonth} new wells/mo`, color: ORANGE, dashed: true, values: cut(asRate(withNew)) });
  }
  const bands = [{ key: "range", color: BLUE, low: cut(asRate(scope.p90)), high: cut(asRate(scope.p10)) }];
  const legend = [{ label: "Reported", color: TOTAL }, { label: "Existing wells (P50)", color: BLUE, dashed: true },
                  { label: "P90–P10", color: BLUE }];
  if (curve && perMonth > 0) legend.push({ label: `+ ${perMonth} new wells/mo`, color: ORANGE, dashed: true });
  const marks = [{ i: lastAt - startAt, kind: "change", lines: [`Est. from ${monthLabel(months[lastAt + 1])}`] }];
  const rateAt = (values, i) => values[i] / days[i];
  const ahead12 = Math.min(lastAt + 12, endAt);

  const head = (
    <>
      <Headline label={`Reported · ${monthLabel(scope.last)}`} value={whole(nowRate)} unit="avg boe/d" />
      <Headline label={`Est. · ${endLabel}`} value={whole(endWith)} unit="avg boe/d" est>
        <Change pct={pctChange(endWith, nowRate)} label={`${horizon / 12}Y`} />
      </Headline>
      {holdFlat != null && (
        <Headline label="To hold flat" value={holdFlat.toFixed(1)} unit={`wells/mo · pace ${pace.toFixed(1)}`} est />
      )}
    </>
  );

  let slider = null;
  if (curve) {
    const max = Math.max(10, Math.ceil(Math.max(pace, holdFlat || 0) * 2));
    slider = (
      <label style={s.slider}>
        <span style={s.sliderHead}>
          <span>New wells/mo</span>
          <span style={s.sliderValue}>{perMonth}</span>
        </span>
        <input type="range" min={0} max={max} step={0.5} value={perMonth} style={s.range}
          aria-label="New wells a month"
          onChange={e => ctx.setOpt("outlookWells", Number(e.target.value))} />
        <span style={s.sliderFoot}>
          <button type="button" style={ui.linkBtn} onClick={() => ctx.setOpt("outlookWells", null)}>
            Pace {pace.toFixed(1)}
          </button>
          {holdFlat != null && (
            <button type="button" style={ui.linkBtn}
              onClick={() => ctx.setOpt("outlookWells", Math.round(holdFlat * 2) / 2)}>Flat {holdFlat.toFixed(1)}</button>
          )}
        </span>
      </label>
    );
  }
  const firstYear = n && n.new_rate + n.base_rate > 0 && (n.new_rate / (n.new_rate + n.base_rate)) * 100;
  const side = (
    <>
      <PanelSection title="Settings">
        <div style={s.chips} role="group" aria-label="Horizon">
          {HORIZONS.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={String(horizon) === key}
              style={styleIf(ui.chip, String(horizon) === key, ui.chipOn)}
              onClick={() => ctx.setOpt("outlookHorizon", key)}>{label}</button>
          ))}
        </div>
        {slider}
      </PanelSection>
      <PanelSection title="Result" note="avg boe/d">
        <FigureRow strong label={`Reported, ${monthLabel(scope.last)}`} value={whole(nowRate)} />
        <FigureRow label={`Est., ${monthLabel(months[ahead12])}`} value={whole(rateAt(withNew, ahead12))} est
          pct={pctChange(rateAt(withNew, ahead12), nowRate)} />
        {endAt !== ahead12 && (
          <FigureRow label={`Est., ${endLabel}`} value={whole(endWith)} est pct={pctChange(endWith, nowRate)} />
        )}
        <FigureRow label="Existing only" value={whole(endP50)} est pct={pctChange(endP50, nowRate)} />
        <FigureRow label="P90 – P10" value={`${compact(rateAt(scope.p90, endAt))} – ${compact(rateAt(scope.p10, endAt))}`} />
      </PanelSection>
      <PanelSection title="Inputs" note={<InfoTip label="About the outlook">
        Each producing well's own decline, fitted to its last 12 months, from its last-3-month average. Under 6 months of
        history: the group's typical decline. P90–P10: every well at its fit's low / high end, at least ±1.5% a month
        ahead. New wells follow the group's average well since 2023.</InfoTip>}>
        {f.decline != null && <FigureRow label="Base decline" value={`${(f.decline * 100).toFixed(1)}%`} unit="/yr" />}
        <FigureRow label="Wells forecast" value={whole(f.wells)} />
        {n && <FigureRow label="First-year wells" value={whole(n.new_rate)} unit={formatOr(firstYear, v => `${v.toFixed(0)}%`)} />}
        {n && <FigureRow label="New wells, 12-mo" value={whole(n.wells_12)} />}
        {curve && <FigureRow label="New well, mo 3" value={whole(curve[2])} unit="boe/d" trend={curve.slice(0, 24)} />}
        {curve && <FigureRow label="New well, mo 12" value={whole(curve[11])} unit="boe/d" />}
      </PanelSection>
    </>
  );
  const table = {
    file: ctx.fileFor("outlook", false), newestFirst: false,
    rows: shownMonths.map((m, k) => ({ m, i: startAt + k })),
    columns: [
      { key: "month", label: "Month", value: r => r.m, format: monthLabel },
      { key: "actual", label: `Reported (${unit})`, value: r => perOr(scope.actual[r.i], days[r.i], rate), format: whole },
      { key: "p90", label: `P90 (${unit})`, value: r => perOr(rangeOnly(scope.p90, r.i, lastAt), days[r.i], rate), format: whole },
      { key: "p50", label: `P50 (${unit})`, value: r => perOr(rangeOnly(scope.p50, r.i, lastAt), days[r.i], rate), format: whole },
      { key: "p10", label: `P10 (${unit})`, value: r => perOr(rangeOnly(scope.p10, r.i, lastAt), days[r.i], rate), format: whole },
      { key: "new", label: `With new wells (${unit})`, value: r => perOr(rangeOnly(withNew, r.i, lastAt), days[r.i], rate), format: whole }
    ]
  };
  return {
    ...base,
    rail: { value: formatOr(pctChange(endWith, nowRate), signedPct), sub: `est. to ${endLabel}` },
    flow: true,
    legend,
    render: height => (
      <Layout height={height} head={head} side={side}
        chart={h => (
          <TimeSeriesChart months={shownMonths} series={series} bands={bands} unit={unit} formatValue={whole}
            formatEnd={compact} yTitle={`Prod. (${unit})`} height={h} marks={marks} />
        )} />
    ),
    table
  };
}

// a forecast's value only after the last reported month (its first point repeats that month's actual)
const rangeOnly = (values, i, lastAt) => {
  if (i <= lastAt) return null;
  return values[i];
};
const perOr = (v, days, rate) => {
  if (v == null) return null;
  return perRate(v, days, rate);
};

const s = {
  layout: { display: "flex", gap: 16, minHeight: 0, minWidth: 0 },
  layoutPhone: { display: "flex", flexDirection: "column", gap: 16, minWidth: 0 },
  // the chart and the figures each a panel (the panel dashboard look)
  main: { flex: 1, minWidth: 0, minHeight: 0, display: "flex", flexDirection: "column", gap: 10, padding: "14px 16px",
          background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.panel },
  heads: { display: "flex", flexWrap: "wrap", gap: "8px 32px", alignItems: "flex-end", flex: "none" },
  fill: { flex: 1, minHeight: 0, minWidth: 0, overflow: "hidden" },
  side: { flex: "0 0 320px", minHeight: 0, overflowY: "auto", display: "flex", flexDirection: "column", padding: "4px 16px",
          background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.panel },
  sidePhone: { flex: "none", overflowY: "visible" },
  headline: { display: "flex", flexDirection: "column", gap: 2 },
  headLabel: { fontSize: 12, color: C.muted },
  headValueRow: { display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: 8 },
  headValue: { fontFamily: FONT_DISPLAY, fontSize: 30, fontWeight: 600, color: C.text, lineHeight: 1.1,
               fontVariantNumeric: "tabular-nums" },
  headUnit: { fontSize: 13, color: C.textSoft },
  change: { fontSize: 12, fontWeight: 600, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" },
  changeLabel: { fontWeight: 400, color: C.muted },
  est: { fontSize: 10, color: C.muted, border: `1px dashed ${C.line}`, borderRadius: R.chip, padding: "0 4px",
         lineHeight: "15px", whiteSpace: "nowrap" },
  partTag: { fontSize: 11, fontWeight: 600, color: C.text, border: `1px solid ${C.line}`, borderRadius: R.chip,
             padding: "0 6px", lineHeight: "18px" },
  section: { display: "flex", flexDirection: "column", gap: 2, padding: "10px 0", borderBottom: `1px solid ${C.line}` },
  sectionHead: { display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8, marginBottom: 4 },
  sectionTitle: { margin: 0, fontSize: 13, fontWeight: 600, color: C.text },
  sectionNote: { fontSize: 11, color: C.muted },
  row: { display: "grid", gridTemplateColumns: "minmax(0, 1fr) auto auto 60px", alignItems: "center", columnGap: 8,
         fontSize: 12.5, color: C.textSoft, minHeight: 24 },
  rowStrong: { color: C.text, fontWeight: 600 },
  rowLabel: { display: "flex", alignItems: "center", gap: 6, minWidth: 0 },
  rowTrend: { display: "flex", justifyContent: "flex-end" },
  rowValue: { textAlign: "right", color: C.text, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  rowUnit: { color: C.muted, fontWeight: 400 },
  rowChange: { textAlign: "right" },
  key: { display: "inline-block", width: 8, height: 8, borderRadius: 1, flex: "none" },
  mixBar: { display: "flex", height: 6, gap: 2, margin: "2px 0 6px" },
  mixPart: { flexBasis: 0, minWidth: 2 },
  chips: { display: "flex", gap: 6, marginBottom: 8 },
  slider: { display: "flex", flexDirection: "column", gap: 4, fontSize: 12.5, color: C.textSoft },
  sliderHead: { display: "flex", justifyContent: "space-between" },
  sliderValue: { color: C.text, fontWeight: 600, fontVariantNumeric: "tabular-nums" },
  range: { width: "100%", accentColor: C.text },
  sliderFoot: { display: "flex", justifyContent: "space-between" },
  chartWrap: { position: "relative", width: "100%" },
  svg: { display: "block" },
  tick: { fill: C.muted, fontSize: 11 },
  tip: { position: "absolute", pointerEvents: "none", background: C.surface, border: `1px solid ${C.line}`,
         borderRadius: R.float, boxShadow: C.shadowFloat, padding: "8px 10px", fontSize: 12, color: C.textSoft, zIndex: 2,
         minWidth: 150 },
  tipTitle: { fontWeight: 600, color: C.text, marginBottom: 4 },
  tipRow: { display: "flex", alignItems: "center", gap: 6 },
  tipValue: { color: C.text, fontWeight: 600, fontVariantNumeric: "tabular-nums" }
};
