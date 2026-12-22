import React, { useEffect, useState } from "react";
import TimeSeriesChart, { monthLabel } from "../../charts/TimeSeriesChart";
import ColumnChart from "../../charts/ColumnChart";
import BarList from "../../charts/BarList";
import StatTiles from "../../charts/StatTiles";
import RangeBrush from "../../charts/RangeBrush";
import { BLUE, AQUA, ORANGE, TOTAL, BBL_PER_M3, BOE_PER_E3M3, whole, compact } from "../../../utils/units";
import { STATUS, PIPELINE_STATUS, markStyle } from "../../../constants/map";
import { BOE_D } from "../../../utils/rate";
import WellFiles, { useWellFiles } from "../WellFiles";
import { C, ui, styleIf } from "../../../styles/theme";
import { ChevronLeft, ChevronRight, RotateCcw } from "lucide-react";
import Icon from "../../common/Icon";
import { num } from "../format";
import { s } from "./styles";

// The More details window's (MoreDetails.js) building blocks: the rate switch, the pages' layouts, charts, lists and bars
export const daysIn = m => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();
// a month's total from its per-day average (a missing month stays missing)
const monthTotal = (v, month) => {
  if (v == null) return null;
  return v * daysIn(month);
};
export const statusLabel = Object.fromEntries(STATUS.map(([k, label]) => [k, label]));
export const NARROW = 700;  // px: under this the window stacks (one column, the facts on their own page)
// The charts' rate: average per day (as the charts are kept) or the month's total (the average × the month's days);
// it applies to every chart whose unit is a ".../d", on Overview and Charts alike (remembered)
const RATES = [["day", "Daily"], ["month", "Monthly"]];
export const perDay = chart => /\/d$/.test(chart.unit || "");
function atRate(chart, rate) {
  if (!chart || rate !== "month" || !perDay(chart)) return chart;
  return { ...chart, unit: chart.unit.replace(/^avg /, "").replace(/\/d$/, "/mo"),
           series: chart.series.map(x => ({ ...x, values: x.values.map((v, i) => monthTotal(v, chart.months[i])) })) };
}
function RateSwitch({ chart, rate, onRate }) {
  if (!perDay(chart)) return null;
  return (
    <div style={s.chips} role="group" aria-label="Rate">
      {RATES.map(([k, label]) => (
        <button key={k} type="button" aria-pressed={rate === k} onClick={() => onRate(k)}
          style={styleIf(ui.chip, rate === k, ui.chipOn)}>{label}</button>
      ))}
    </div>
  );
}

// an element's size as it changes (a callback ref, so an element that appears later is measured too)
export function useSize() {
  const [el, setEl] = useState(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    if (!el) return undefined;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [el]);
  return [setEl, size];
}
// a value there and not zero in any month (a chart or tile with nothing to show)
export const anyValue = values => (values || []).some(v => v != null && Number(v) !== 0);
// Overview: the tiles, then the first chart (its lines only) beside the facts; on a narrow screen the tiles only (the
// chart has the Charts page, where it gets the room)
export function Overview({ view, facts, narrow, rate, onRate }) {
  const [setPlot, plot] = useSize();
  let chart = null;
  if (!narrow) chart = atRate(view.charts[0], rate);
  const marks = view.marks || [];
  // the chart beside the facts (two thirds, one third), or a single column
  let columns = "minmax(0, 1fr)";
  if (facts) columns = "minmax(0, 2fr) minmax(0, 1fr)";
  return (
    <div style={s.overview}>
      <StatTiles tiles={view.kpis} />
      <div style={{ ...s.overviewMain, gridTemplateColumns: columns }}>
        {chart && (
          <section style={s.chartCard}>
            <div style={s.chartHead}>
              <span style={s.sectionTitle}>{chart.label}</span>
              <span style={s.headRight}><RateSwitch chart={view.charts[0]} rate={rate} onRate={onRate} />
                <span style={ui.muted}>{chart.unit}</span></span>
            </div>
            <Legend series={chart.series} marks={marks} />
            <div ref={setPlot} style={s.plot}>
              {plot.h > 60 && <PlotOf chart={chart} months={chart.months} series={chart.series} marks={marks} height={plot.h} />}
            </div>
          </section>
        )}
        {facts && <Sections list={[facts]} />}
      </div>
    </div>
  );
}

// Sections side by side (stacked when narrow), each filling its share of the page
export function Sections({ list, narrow, onOpen }) {
  let layout = { gridTemplateColumns: `repeat(${list.length}, minmax(0, 1fr))` };
  if (narrow) layout = s.sectionsStacked;
  return (
    <div style={{ ...s.sections, ...layout }}>
      {list.map(sec => {
        // a bare section draws its own panels (the Chemicals page, laid out like the Operators page)
        if (sec.bare) return <div key={sec.title} style={s.bare}><SectionBody sec={sec} onOpen={onOpen} /></div>;
        return (
        <section key={sec.title} style={s.section}>
          <h3 style={s.sectionTitle}>{sec.title}</h3>
          <div style={s.sectionBody}><SectionBody sec={sec} onOpen={onOpen} /></div>
        </section>
        );
      })}
    </div>
  );
}

// a section's contents, or its `empty` text when it has no rows
function SectionBody({ sec, onOpen }) {
  if (sec.size === 0 && sec.empty) return <NoData text={sec.empty} />;
  return sec.render(onOpen);
}

export function NoData({ text }) {
  return <div style={{ ...ui.muted, padding: "8px 0" }}>{text}</div>;
}

// the files shared on a well (WellFiles' rows), or a line saying there are none
export function FilesSection({ wellId }) {
  const files = useWellFiles(wellId);
  if (!files.length) return <NoData text="No shared files for this well." />;
  return <WellFiles files={files} />;
}

// a series' key in the legend: its map mark (Compare's operators) or a short line in its colour
function keyStyle(x) {
  if (x.shape) return markStyle(x.shape, x.color, 10);
  return { ...s.lineKey, background: x.color };
}

function Legend({ series, marks }) {
  if (series.length < 2 && !marks.length) return null;
  return (
    <div style={s.legend}>
      {series.length > 1 && series.map(x => (
        <span key={x.key} style={s.legendItem}>
          <span style={keyStyle(x)} />{x.label}</span>
      ))}
      {marks.length > 0 && (
        <span style={s.legendItem}><span style={{ ...s.lineKey, background: "none", borderTop: `2px dashed ${C.textSoft}`, height: 0 }} />
          Op. change</span>
      )}
    </div>
  );
}

// a chart's y-axis title: its measure and unit ("Production (avg boe/d)"; a count's unit is its name: "Wells reporting")
const axisTitle = chart => {
  if (!chart.unit || chart.unit === "wells") return chart.label;
  return `${chart.label} (${chart.unit})`;
};

function PlotOf({ chart, months, series, marks, height }) {
  if (chart.columns) {
    return (
      <ColumnChart months={months} height={height} series={series} marks={marks} formatValue={chart.format || whole}
        yTitle={axisTitle(chart)} />
    );
  }
  // the unit goes to the chart only for a single line
  let unit = "";
  if (series.length === 1) unit = chart.unit;
  return (
    <TimeSeriesChart months={months} height={height} series={series} unit={unit} yTitle={axisTitle(chart)}
      formatValue={chart.format || whole} formatEnd={chart.formatEnd || compact} marks={marks} />
  );
}

// The chart: one of the view's charts at a time (chips), the range brush under it, operator changes marked
//   charts: [{ key, label, unit, months, series, columns? (a ColumnChart), format }]
export function ChartCard({ charts, marks, rate, onRate }) {
  const [key, setKey] = useState(charts[0].key);
  const picked = charts.find(c => c.key === key) || charts[0];
  const chart = atRate(picked, rate);
  const n = chart.months.length;
  const [range, setRange] = useState(null);   // [from, to] indexes, null = every month
  // every month, unless a range is picked that fits this chart's months
  let from = 0;
  let to = n - 1;
  if (range && range[1] < n) [from, to] = range;
  const cut = v => v.slice(from, to + 1);
  const months = cut(chart.months);
  const series = chart.series.map(x => ({ ...x, values: cut(x.values) }));
  const shownMarks = marks.filter(m => m.i >= from && m.i <= to).map(m => ({ ...m, i: m.i - from }));
  const total = chart.series[0].values;
  const [setPlot, plot] = useSize();
  // the brush over every month means no range
  const onBrush = (a, b) => {
    if (a === 0 && b === n - 1) setRange(null);
    else setRange([a, b]);
  };
  return (
    <section style={{ ...s.chartCard, height: "100%" }}>
      <div style={s.chartHead}>
        <div style={s.chips} role="group" aria-label="Chart">
          {charts.map(c => (
            <button key={c.key} type="button" aria-pressed={c.key === chart.key} onClick={() => setKey(c.key)}
              style={styleIf(ui.chip, c.key === chart.key, ui.chipOn)}>{c.label}</button>
          ))}
        </div>
        <span style={s.headRight}><RateSwitch chart={picked} rate={rate} onRate={onRate} />
          <span style={ui.muted}>{chart.unit}</span></span>
      </div>
      <Legend series={series} marks={shownMarks} />
      <div ref={setPlot} style={s.plot}>
        {plot.h > 60 && <PlotOf chart={chart} months={months} series={series} marks={shownMarks} height={plot.h} />}
      </div>
      {n > 2 && (
        <div style={s.rangeRow}>
          <RangeBrush months={chart.months} values={total} from={from} to={to}
            onChange={onBrush} />
          <span style={s.rangeText}>{monthLabel(months[0])} – {monthLabel(months[months.length - 1])}</span>
          {range && <button type="button" style={ui.linkBtn} onClick={() => setRange(null)}><Icon as={RotateCcw} />All</button>}
        </div>
      )}
    </section>
  );
}

// Per-day production charts from monthly volumes: { months, oil, cond, gas (10³m³), water } (totals, any may be absent)
export function productionCharts({ months, oil = [], cond = [], gas = [], water = [], boe }) {
  const perDay = (v, f = 1) => v.map((x, i) => {
    if (x == null) return null;
    return (x * f) / daysIn(months[i]);
  });
  const any = v => v.some(x => x > 0);
  const total = boe || months.map((m, i) => ((oil[i] || 0) + (cond[i] || 0)) * BBL_PER_M3 / daysIn(m) + (gas[i] || 0) * BOE_PER_E3M3 / daysIn(m));
  // the Total line, then each product with any volume
  const products = [{ key: "total", label: "Total", color: TOTAL, values: total }];
  if (any(oil)) products.push({ key: "oil", label: "Oil", color: BLUE, values: perDay(oil, BBL_PER_M3) });
  if (any(cond)) products.push({ key: "cond", label: "Condensate", color: AQUA, values: perDay(cond, BBL_PER_M3) });
  if (any(gas)) products.push({ key: "gas", label: "Gas (boe)", color: ORANGE, values: perDay(gas, BOE_PER_E3M3) });
  const charts = [{ key: "boe", label: "Production", unit: BOE_D, months, series: onlyOne(products) }];
  if (any(gas)) charts.push({ key: "gas", label: "Gas", unit: "10³m³/d", months, format: v => num(v, 1),
    series: [{ key: "gas", label: "Gas", color: BLUE, values: perDay(gas) }] });
  if (any(water)) charts.push({ key: "water", label: "Water", unit: "m³/d", months, format: v => num(v, 1),
    series: [{ key: "water", label: "Water", color: BLUE, values: perDay(water) }] });
  return charts;
}

// A Total line that only repeats the one product under it is left out
export const onlyOne = series => {
  if (series.length === 2 && series[0].key === "total") return series.slice(1);
  return series;
};
export const sum = v => (v || []).reduce((t, x) => t + (x || 0), 0);
export const peak = (values, months) => {
  let at = -1;
  values.forEach((v, i) => { if (v != null && (at < 0 || v > values[at])) at = i; });
  if (at < 0) return null;  // no value in any month
  return { value: values[at], month: months[at] };
};

export function Rows({ rows }) {
  return (
    <dl style={s.rows}>
      {rows.filter(([, v]) => v != null && v !== "").map(([k, v]) => (
        <React.Fragment key={k}><dt style={s.dt}>{k}</dt><dd style={s.dd}>{v}</dd></React.Fragment>
      ))}
    </dl>
  );
}

// A list that fills its space and pages (‹ ›) instead of scrolling: as many rows as fit (`rowHeight` px each)
export function List({ items, empty = "None.", rowHeight = 30 }) {
  const [setBox, box] = useSize();
  const [at, setAt] = useState(0);
  // when the rows don't all fit, the pager takes 34 px of the box
  let pagerHeight = 0;
  if (items.length * rowHeight > box.h) pagerHeight = 34;
  const per = Math.max(1, Math.floor((box.h - pagerHeight) / rowHeight) || 1);
  const pages = Math.max(1, Math.ceil(items.length / per));
  const first = Math.min(at, pages - 1) * per;
  if (!items.length) {
    return <div ref={setBox} style={s.listBox}><div style={ui.muted}>{empty}</div></div>;
  }
  return (
    <div ref={setBox} style={s.listBox}>
      <div style={s.list}>
        {box.h > 0 && items.slice(first, first + per).map((it, k) => (
          <div key={first + k} style={{ ...s.listRow, height: rowHeight }}>{it}</div>
        ))}
      </div>
      {pages > 1 && (
        <div style={s.pager}>
          <span style={s.pagerText}>
            {num(first + 1)}–{num(Math.min(first + per, items.length))} of {num(items.length)}</span>
          <button type="button" style={s.pageButton} aria-label="Previous rows" disabled={first === 0}
            onClick={() => setAt(Math.max(0, Math.min(at, pages - 1) - 1))}><Icon as={ChevronLeft} size={15} /></button>
          <button type="button" style={s.pageButton} aria-label="Next rows" disabled={first + per >= items.length}
            onClick={() => setAt(Math.min(pages - 1, Math.min(at, pages - 1) + 1))}>
            <Icon as={ChevronRight} size={15} /></button>
        </div>
      )}
    </div>
  );
}

// Shares as bars, paged like a list: [{ key, label, share (a fraction, 0–1) }]
// A breakdown ([[label, value]], largest first, "Other" last) as ranked bars with each value and its share
export const PIPELINE_STATUS_NAME = Object.fromEntries(PIPELINE_STATUS);
const MAX_BARS = 12;  // a longer list folds its smallest into "Other" (the backend's own breakdowns already do)
export function Bars({ list, unit = "", digits = 0, names = {} }) {
  const total = list.reduce((sum, [, v]) => sum + v, 0) || 1;
  if (list.length > MAX_BARS + 1) {
    const rest = list.slice(MAX_BARS).reduce((sum, [, v]) => sum + v, 0);
    list = [...list.slice(0, MAX_BARS).filter(([label]) => label !== "Other"), ["Other", rest]];
  }
  return (
    <BarList color={BLUE} unit={unit} formatValue={v => num(v, digits)} shareOf={`of ${unit}`}
      items={list.map(([label, v]) => ({ key: label, label: names[label] || label, value: v, share: v / total,
                                         muted: label === "Other" }))} />
  );
}

export function Shares({ items, empty }) {
  return <List empty={empty} rowHeight={30} items={items.map(it => {
    const pct = it.share * 100;
    let shown = pct.toFixed(0);
    if (pct < 1) shown = "<1";
    return (
      <>
        <span style={s.shareLabel} title={it.label}>{it.label}</span>
        <span style={s.shareTrack}><span style={{ ...s.shareBar, width: `${Math.max(1, Math.min(100, pct))}%` }} /></span>
        <span style={s.value}>{shown}%</span>
      </>
    );
  })} />;
}
