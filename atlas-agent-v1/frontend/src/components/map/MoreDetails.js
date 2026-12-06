import React, { useEffect, useRef, useState } from "react";
import { useDarkClass } from "./darkZone";
import { createPortal } from "react-dom";
import TimeSeriesChart, { monthLabel } from "../data/TimeSeriesChart";
import ColumnChart from "../data/ColumnChart";
import BarList from "../data/BarList";
import StatTiles from "../data/StatTiles";
import RangeBrush from "../data/RangeBrush";
import { BLUE, AQUA, ORANGE, TOTAL, BBL_PER_M3, BOE_PER_E3M3, whole, compact, pctChange } from "../data/units";
import { STATUS, PIPELINE_STATUS, markStyle } from "../../constants/map";
import { postMapSelectionDetails, postMapCompare } from "../../api/client";
import { DEAL_FACILITIES } from "../../utils/deals";
import { BOE_D } from "../../utils/rate";
import { drillingRows, completionRows, fluidRows, casingRows } from "../../utils/wellFacts";
import AlignedChart from "../home/AlignedChart";
import WellChemicals from "./WellChemicals";
import WellFiles, { useWellFiles } from "./WellFiles";
import { FigureTable, PlaceLine, Legend as SideLegend, figureRows, alignedMeasures, alignedSides, alignedUnit, sideTitle,
         MEASURES } from "../home/compareFigures";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../../styles/theme";
import { ChevronLeft, ChevronRight, RotateCcw, X } from "lucide-react";
import Icon from "../common/Icon";
import useRemembered from "../../hooks/useRemembered";

// "More details" on Home: a window over the map for the clicked well or facility (from its /map/detail, already loaded)
// or the selection (POST /map/selection/details). It never scrolls: a fixed-size window with pages (tabs, ← → when
// they have focus; the last page picked is remembered). Overview = the key figures, a production chart and the facts;
// Charts = every chart with its picks and a range brush (operator changes marked on their months); then pages of lists
// (each section's `page`), each list filling its space and paged with ‹ › instead of scrolling. On a narrow screen the
// facts get a page of their own. Esc, the × or a click outside closes it.
//   kind: "well" | "facility" | "selection" | "compare"; detail: the point's details; body: the selection's request
//   (compare: the map's filters, /map/compare); result: its combined numbers (/map/selection); operators: compare's two
//   ({ name, colour, shape }); onOpen(kind, id) opens a listed point's details (and closes this)
// a number with up to `digits` decimals, or a dash when it's missing
const num = (v, digits = 0) => {
  if (v == null) return "—";
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: digits });
};
const daysIn = m => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();
// a month's total from its per-day average (a missing month stays missing)
const monthTotal = (v, month) => {
  if (v == null) return null;
  return v * daysIn(month);
};
const statusLabel = Object.fromEntries(STATUS.map(([k, label]) => [k, label]));
const NARROW = 700;  // px: under this the window stacks (one column, the facts on their own page)
// The charts' rate: average per day (as the charts are kept) or the month's total (the average × the month's days);
// it applies to every chart whose unit is a ".../d", on Overview and Charts alike (remembered)
const RATES = [["day", "Daily"], ["month", "Monthly"]];
const perDay = chart => /\/d$/.test(chart.unit || "");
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
function useSize() {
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

// rate / onRate: Home's production rate (its switch in Layers); without them the window keeps its own. startPage: the
// page to open on ("Wells:<operator>" = Compare's Wells page, that operator's own page when narrow)
export default function MoreDetails({ kind, detail, body, result, operators, onOpen, onClose, rate: homeRate, onRate,
                                      startPage }) {
  const darkClass = useDarkClass();
  const box = useRef(null);
  const [extra, setExtra] = useState({ data: null, error: null });
  const [pageKey, setPageKey] = useRemembered("atlas.more.page", "overview");
  const [ownRate, setOwnRate] = useRemembered("atlas.more.rate", "day");
  const rate = homeRate || ownRate, setRate = onRate || setOwnRate;
  const [setStage, stage] = useSize();
  useEffect(() => {
    if (startPage) setPageKey(startPage);
  }, [startPage]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    box.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    if (kind !== "selection" && kind !== "compare") return;
    let current = true;
    let ask;
    if (kind === "compare") ask = postMapCompare({ ...body, details: true });
    else ask = postMapSelectionDetails(body);
    ask.then(d => { if (current) setExtra({ data: d, error: null }); })
      .catch(e => { if (current) setExtra({ data: null, error: e.message }); });
    return () => { current = false; };
  }, [kind, JSON.stringify(body)]);  // eslint-disable-line react-hooks/exhaustive-deps

  const view = withData(viewFor(kind, detail, result, extra.data, operators));
  let title = detail?.name || detail?.id;
  if (kind === "selection") title = "Selection";
  else if (kind === "compare") title = "Compare";
  // a point: its code, (type) and operator; a selection or compare: the view's own line
  let sub = view?.sub;
  if (kind === "well") {
    sub = `${detail.label || `WA ${detail.id}`} · ${detail.operator_name || detail.operator || "No operator"}`;
  } else if (kind === "facility") {
    sub = `${detail.id} · ${detail.type || ""} · ${detail.operator_name || detail.operator || "No operator"}`;
  }
  const narrow = stage.w > 0 && stage.w < NARROW;
  let pages = [];
  if (view) pages = buildPages(view, narrow, rate, setRate);
  // the page asked for; "Wells:<operator>" falls back to the one Wells page when the operators share it (wide)
  const asked = String(pageKey || "");
  const page = pages.find(pg => pg.key === asked) || pages.find(pg => asked.startsWith(`${pg.key}:`)) || pages[0];
  let stageRole;
  if (page) stageRole = "tabpanel";
  const onTabKey = e => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    let step = -1;
    if (e.key === "ArrowRight") step = 1;
    const k = pages.indexOf(page) + step;
    if (pages[k]) { setPageKey(pages[k].key); e.currentTarget.querySelectorAll("[role=tab]")[k]?.focus(); }
  };

  // on the page's body, so no panel's stacking (Home's layout) can put the top bar over it
  return createPortal(
    <div style={s.backdrop} className={darkClass} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label={`More details: ${title}`} tabIndex={-1}
        style={styleIf(s.dialog, kind === "compare", s.dialogCompact)}>
        <div style={s.head}>
          <div style={{ minWidth: 0 }}>
            <h2 style={s.title}>{title}</h2>
            {sub && <div style={s.sub}>{sub}</div>}
          </div>
          <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={20} /></button>
        </div>
        {pages.length > 1 && (
          <div style={s.tabs} role="tablist" aria-label="Pages" onKeyDown={onTabKey}>
            {pages.map(pg => {
              // only the open tab is in the Tab order (← → move between tabs)
              let tabIndex = -1;
              let style = { ...s.tab };
              if (pg === page) {
                tabIndex = 0;
                style = { ...s.tab, ...s.tabOn };
              }
              return (
                <button key={pg.key} type="button" role="tab" aria-selected={pg === page} tabIndex={tabIndex}
                  onClick={() => setPageKey(pg.key)} style={style}>{pg.label}</button>
              );
            })}
          </div>
        )}
        <div ref={setStage} style={s.stage} role={stageRole} aria-label={page?.label}>
          {extra.error && <div style={ui.alert}>{extra.error}</div>}
          {!view && !extra.error && <div style={ui.muted}>Loading…</div>}
          {page && page.render({ onOpen, narrow })}
        </div>
      </div>
    </div>,
    document.body
  );
}

// the window's content for its kind (null while a selection's or compare's numbers load)
function viewFor(kind, detail, result, extra, operators) {
  if (kind === "well") return wellView(detail);
  if (kind === "facility") return facilityView(detail);
  if (!extra) return null;
  if (kind === "compare") return compareView(extra, operators);
  return selectionView(result, extra);
}

// Only what has data: a chart with no volume in any month, a tile marked `hide` (a total of nothing) and a list section
// with no rows (`size` 0) are left out, so a page whose lists are all empty has no tab. A section with an `empty` text
// stays and says it (the well window: every page always there, the user's choice 2026-12-02, for consistency)
const anyValue = values => (values || []).some(v => v != null && Number(v) !== 0);
const hasData = chart => chart.series.some(x => anyValue(x.values));
function withData(view) {
  if (!view) return null;
  return { ...view, charts: view.charts.filter(hasData), kpis: view.kpis.filter(k => !k.hide),
           sections: view.sections.filter(sec => sec && (sec.size !== 0 || sec.empty)) };
}

// The view's pages: Overview, Charts, then one page per `page` named by its sections (two side by side, stacked when
// narrow). The view's first section without a page = its facts: on Overview, or on its own page when narrow.
function buildPages(view, narrow, rate, onRate) {
  const sections = view.sections.filter(Boolean);
  const facts = sections.find(sec => !sec.page);
  let overviewFacts = facts;
  if (narrow) overviewFacts = null;
  const pages = [{ key: "overview", label: "Overview",
                   render: () => (
                     <Overview view={view} facts={overviewFacts} narrow={narrow} rate={rate} onRate={onRate} />) }];
  if (facts && narrow) pages.push({ key: "facts", label: facts.title, render: ({ onOpen }) => <Sections list={[facts]} narrow onOpen={onOpen} /> });
  // pages a view puts before its charts (Compare's Aligned)
  (view.pages || []).forEach(page => pages.push(page));
  if (view.charts.length) pages.push({ key: "charts", label: view.chartsLabel || "Charts", render: () => <ChartCard charts={view.charts} marks={view.marks || []} rate={rate} onRate={onRate} /> });
  else if (view.chartsEmpty) pages.push({ key: "charts", label: view.chartsLabel || "Charts", render: () => <NoData text={view.chartsEmpty} /> });
  const groups = [];
  sections.filter(sec => sec.page).forEach(sec => {
    const g = groups.find(x => x.label === sec.page);
    if (g) g.list.push(sec);
    else groups.push({ label: sec.page, list: [sec] });
  });
  groups.forEach(g => {
    // a page whose sections are marked `split` (Compare's operators) gets a page per section when narrow: stacked,
    // each would be too short for its list
    if (narrow && g.list.length > 1 && g.list.every(sec => sec.split)) {
      g.list.forEach(sec => pages.push({ key: `${g.label}:${sec.title}`, label: sec.split,
                                         render: ({ onOpen }) => <Sections list={[sec]} narrow onOpen={onOpen} /> }));
      return;
    }
    pages.push({ key: g.label, label: g.label,
                 render: ({ onOpen }) => <Sections list={g.list} narrow={narrow} onOpen={onOpen} /> });
  });
  return pages;
}

// Overview: the tiles, then the first chart (its lines only) beside the facts; on a narrow screen the tiles only (the
// chart has the Charts page, where it gets the room)
function Overview({ view, facts, narrow, rate, onRate }) {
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
function Sections({ list, narrow, onOpen }) {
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

function NoData({ text }) {
  return <div style={{ ...ui.muted, padding: "8px 0" }}>{text}</div>;
}

// the files shared on a well (WellFiles' rows), or a line saying there are none
function FilesSection({ wellId }) {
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
function ChartCard({ charts, marks, rate, onRate }) {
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
function productionCharts({ months, oil = [], cond = [], gas = [], water = [], boe }) {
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
const onlyOne = series => {
  if (series.length === 2 && series[0].key === "total") return series.slice(1);
  return series;
};
const sum = v => (v || []).reduce((t, x) => t + (x || 0), 0);
const peak = (values, months) => {
  let at = -1;
  values.forEach((v, i) => { if (v != null && (at < 0 || v > values[at])) at = i; });
  if (at < 0) return null;  // no value in any month
  return { value: values[at], month: months[at] };
};

function Rows({ rows }) {
  return (
    <dl style={s.rows}>
      {rows.filter(([, v]) => v != null && v !== "").map(([k, v]) => (
        <React.Fragment key={k}><dt style={s.dt}>{k}</dt><dd style={s.dd}>{v}</dd></React.Fragment>
      ))}
    </dl>
  );
}

// A list that fills its space and pages (‹ ›) instead of scrolling: as many rows as fit (`rowHeight` px each)
function List({ items, empty = "None.", rowHeight = 30 }) {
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
const PIPELINE_STATUS_NAME = Object.fromEntries(PIPELINE_STATUS);
const MAX_BARS = 12;  // a longer list folds its smallest into "Other" (the backend's own breakdowns already do)
function Bars({ list, unit = "", digits = 0, names = {} }) {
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

function Shares({ items, empty }) {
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

function wellView(d) {
  const p = d.production || {};
  const months = p.months || [];
  let charts = [];
  if (months.length) {
    charts = productionCharts({ months, oil: p.oil_m3, cond: p.cond_m3, gas: p.gas_e3m3, water: p.water_m3,
                                boe: p.boe_day });
  }
  const boe = p.boe_day || [];
  const top = peak(boe, months);
  const producing = anyValue(boe);
  const liquids = (sum(p.oil_m3) + sum(p.cond_m3)) * BBL_PER_M3;
  let latestLabel = "Prod.";
  if (months.length) latestLabel = `Prod. · ${monthLabel(months[months.length - 1])}`;
  let latest = null;
  if (boe.length) latest = num(boe[boe.length - 1], 1);
  let peakValue = null;
  let peakSub = null;
  if (top) {
    peakValue = num(top.value, 1);
    peakSub = `${BOE_D} · ${monthLabel(top.month)}`;
  }
  // the facts: the status with its fluid, Alberta's "inactive" or BC's "dormant" date, the fracs
  let status = String(statusLabel[d.status] || d.status);
  if (d.fluid) status = `${status} (${d.fluid})`;
  let dormantLabel = "Dormant since";
  if (d.dormant?.kind === "AB inactive") dormantLabel = "Inactive since";
  let fractured = null;
  if (d.fracs) {
    let noun = "frac";
    if (d.fracs > 1) noun = "fracs";
    fractured = `${d.fracs} ${noun} since 2022`;
  }
  return {
    kpis: [
      { key: "latest", label: latestLabel, value: latest, unit: BOE_D, hide: !producing },
      { key: "avg", label: "12-mo", value: num(d.boe_day_12m, 1), unit: BOE_D,
        hide: !producing || d.boe_day_12m == null },
      { key: "peak", label: "Peak", value: peakValue, sub: peakSub, hide: !producing },
      { key: "gas", label: "Gas since 2022", value: num(sum(p.gas_e3m3)), unit: "10³m³", hide: !sum(p.gas_e3m3) },
      { key: "liquids", label: "Oil+cond. since 2022", value: num(liquids), unit: "bbl", hide: !liquids },
      { key: "water", label: "Water since 2022", value: num(sum(p.water_m3)), unit: "m³", hide: !sum(p.water_m3) }
    ],
    charts,
    chartsEmpty: "No production reported for this well since 2022.",
    sections: [
      { title: "Well", render: () => <Rows rows={[
        ["Status", status], ["Field", d.field],
        ["Formations", d.formations?.join(", ")], ["Location", d.location], ["Group", d.group],
        ["Spud", d.spud_dates?.join(", ")], [dormantLabel, d.dormant?.dormancy_date],
        ["Fractured", fractured],
        ...Object.entries(d.injection || {}).map(([k, v]) => [k.replace("_", " "), num(v)])]} /> },
      // BC's drilling and completion facts; every page of a well's window is always there, saying when it has nothing
      // (the user's choice, 2026-12-02, an exception to "no data, no option")
      { title: "Drilling", page: "Drilling", size: drillingRows(d.drilling).length,
        empty: "No drilling data for this well.", render: () => <Rows rows={drillingRows(d.drilling)} /> },
      { title: "Casing", page: "Drilling", size: casingRows(d.casings).length,
        empty: "No casing data for this well.", render: () => <Rows rows={casingRows(d.casings)} /> },
      { title: "Completion & results", page: "Drilling", size: completionRows(d.drilling).length + fluidRows(d.frac_fluids).length,
        empty: "No completion data for this well.",
        render: () => <Rows rows={[...completionRows(d.drilling), ...fluidRows(d.frac_fluids)]} /> },
      // every ingredient of its frac disclosures (AB and BC); always there for a well, saying so when it has none (the
      // user's choice, 2026-11-30, an exception to "no data, no option")
      { title: "Frac chemicals", page: "Chemicals", size: 1, bare: true,
        render: () => <WellChemicals rows={d.chemicals} licence={d.licence} jobs={d.frac_jobs} /> },
      { title: "Site facilities", page: "Nearby", size: d.facilities.length, empty: "No facilities at this well's site.",
        render: onOpen => <List items={d.facilities.map(f => (
        <button type="button" style={s.link} onClick={() => onOpen("facility", f.id)}>{f.name || f.id} ({f.id})</button>))} /> },
      { title: "Incidents ≤1 km", page: "Nearby", size: d.incidents_nearby.length, empty: "No incidents within 1 km.",
        render: onOpen => <List items={d.incidents_nearby.map(i => (
        <button type="button" style={s.link} onClick={() => onOpen("incident", i.id)}>
          {i.date} · {i.product || "Incident"} · {i.km} km</button>))} /> },
      { title: "Shared files", page: "Files", size: 1, render: () => <FilesSection wellId={d.id} /> }
    ]
  };
}

// an operator period's end (" – 2024-05"), or " – now" while it lasts
const periodEnd = o => {
  if (o.end) return ` – ${o.end}`;
  return " – now";
};

function facilityView(d) {
  const p = d.production || {};
  const months = p.months || [];
  const charts = [];
  if (months.length) {
    const prod = productionCharts({ months, oil: p.prod_oil, cond: p.prod_cond, gas: p.prod_gas, water: p.prod_water });
    charts.push(...prod);
    if (p.flare_gas || p.vent_gas) {
      const perDay = v => (v || months.map(() => 0)).map((x, i) => x / daysIn(months[i]));
      // a line with nothing in any month (no venting reported, say) is left out
      charts.push({ key: "flare", label: "Flared+vented", unit: "10³m³/d", months, format: v => num(v, 2),
        series: [{ key: "flare", label: "Flared", color: BLUE, values: perDay(p.flare_gas) },
                 { key: "vent", label: "Vented", color: ORANGE, values: perDay(p.vent_gas) }].filter(x => anyValue(x.values)) });
    }
  }
  // operator changes on the chart: each period after the first starts with a new operator
  const at = new Map(months.map((m, i) => [m, i]));
  const ops = d.operators || [];
  const marks = ops.slice(1).filter(o => at.has(o.start)).map((o, k) => ({ i: at.get(o.start), kind: "change",
    lines: [`${ops[k].name || ops[k].operator} → ${o.name || o.operator}`] }));
  const gas = p.prod_gas || [];
  const last = months.length - 1;
  let gasLabel = "Gas";
  if (months.length) gasLabel = `Gas · ${monthLabel(months[last])}`;
  let gasLatest = null;
  if (gas.length) gasLatest = num(gas[last] / daysIn(months[last]), 1);
  // YoY needs a month a year before the last
  let gasYear = null;
  if (gas.length > 12) gasYear = pctChange(gas[last], gas[last - 12]);
  let opsSince = null;
  if (ops.length) opsSince = `since ${ops[0].start}`;
  return {
    kpis: [
      { key: "gas", label: gasLabel, value: gasLatest, unit: "10³m³/d", hide: !anyValue(gas) },
      { key: "gasyear", label: "Gas YoY", change: { pct: gasYear }, hide: !anyValue(gas) },
      { key: "flare", label: "Flared since 2022", value: num(sum(p.flare_gas), 1), unit: "10³m³", hide: !sum(p.flare_gas) },
      { key: "ops", label: "Operators", value: num(ops.length), sub: opsSince, hide: !ops.length }
    ],
    charts, marks,
    sections: [
      { title: "Facility", render: () => <Rows rows={[["Type", d.type], ["Status", d.status], ["Location", d.location],
                                                      ["Precision", d.precision]]} /> },
      { title: "Op. history", page: "History", size: ops.length, render: () => <List items={ops.slice().reverse().map(o => (
        <><span style={s.grow}>{o.name || o.operator}</span><span style={ui.muted}>{o.start}{periodEnd(o)}</span></>))} /> },
      { title: "Site wells", page: "History", size: d.wells.length, render: onOpen => <List items={d.wells.map(w => (
        <button type="button" style={s.link} onClick={() => onOpen("well", w.id)}>{w.name || w.id} (WA {w.id})</button>))} /> }
    ]
  };
}

// an incident's volume ("12.5 m³"), or nothing when none is reported
const volumeText = i => {
  if (i.volume_m3 == null) return "";
  return `${num(i.volume_m3, 1)} m³`;
};

function selectionView(result, x) {
  const t = result?.totals || {};
  // older answers (a backend before the liability block) have none: an empty one hides the page
  const liability = x.liability || { wells: 0, by_operator: [], oldest: [] };
  const m = x.monthly;
  const months = m.months;
  const last = months.length - 1;
  const liquids = (m.oil_bbl_day[last] || 0) + (m.cond_bbl_day[last] || 0);
  const water = (m.water_m3_day[last] || 0) * BBL_PER_M3;
  const producing = anyValue(m.boe_day);
  const byStatus = STATUS.filter(([k]) => t.by_status?.[k]);
  const charts = [];
  if (months.length) {
    charts.push({ key: "boe", label: "Production", unit: BOE_D, months, series: onlyOne([
      { key: "total", label: "Total", color: TOTAL, values: m.boe_day },
      { key: "oil", label: "Oil", color: BLUE, values: m.oil_bbl_day },
      { key: "cond", label: "Condensate", color: AQUA, values: m.cond_bbl_day },
      { key: "gas", label: "Gas (boe)", color: ORANGE, values: m.gas_e3m3_day.map(v => v * BOE_PER_E3M3) }
    ].filter(s => s.key === "total" || s.values.some(v => v > 0.5))) });
    // the operators' shares only when the selection has more than one
    if (x.operators_monthly.length > 1) charts.push(operatorChart(x.operators_monthly, m));
    charts.push(
      { key: "water", label: "Water", unit: "m³/d", months, format: v => num(v, 1),
        series: [{ key: "water", label: "Water", color: BLUE, values: m.water_m3_day }] },
      { key: "wells", label: "Wells reporting", unit: "wells", months, columns: true,
        series: [{ key: "wells", label: "Wells reporting", color: BLUE, values: m.wells_reporting }] }
    );
  }
  // operator changes on the chart: those of 10+ facilities (all of them when there are none), listed per month
  const at = new Map(months.map((mo, i) => [mo, i]));
  const byMonth = new Map();
  const big = x.moves.filter(mv => mv.facilities >= DEAL_FACILITIES);
  let marked = x.moves;
  if (big.length) marked = big;
  for (const mv of marked) {
    if (!at.has(mv.month)) continue;
    const mark = byMonth.get(mv.month) || { i: at.get(mv.month), kind: "change", lines: [] };
    let noun = "facilities";
    if (mv.facilities === 1) noun = "facility";
    mark.lines.push(`${mv.from_name || mv.from} → ${mv.to_name || mv.to}: ${num(mv.facilities)} ${noun}`);
    byMonth.set(mv.month, mark);
  }
  let latestLabel = "Prod.";
  if (months.length) latestLabel = `Prod. · ${monthLabel(months[last])}`;
  // YoY needs a month a year before the last
  let yearPct = null;
  let yearSub = null;
  if (last >= 12) {
    yearPct = pctChange(m.boe_day[last], m.boe_day[last - 12]);
    yearSub = `${num(m.boe_day[last - 12])} ${BOE_D} · ${monthLabel(months[last - 12])}`;
  }
  let cut = null;
  if (water + liquids > 0) cut = `${((water / (water + liquids)) * 100).toFixed(0)}%`;
  return {
    sub: [t.wells != null && `${num(t.wells)} wells`, t.facilities != null && `${num(t.facilities)} facilities`]
      .filter(Boolean).join(" · "),
    kpis: [
      { key: "boe", label: latestLabel, value: num(m.boe_day[last]), unit: BOE_D, hide: !producing },
      { key: "year", label: "YoY", change: { pct: yearPct }, sub: yearSub, hide: !producing },
      { key: "wells", label: "Wells", value: num(t.wells), sub: `${num(t.by_status?.producing || 0)} producing`, hide: !t.wells },
      { key: "cut", label: "WC", value: cut, hide: !(water + liquids > 0) },
      { key: "inc", label: "Incidents 5-yr", value: num(t.incidents_5y), hide: !t.incidents_5y },
      { key: "moves", label: "Op. changes", value: num(t.moves_since_2022), hide: !t.moves_since_2022 }
    ],
    charts, marks: [...byMonth.values()],
    sections: [
      // the breakdowns as charts: the wells (formation, fluid, direction), then the facilities and pipelines
      { title: "Wells by formation", page: "Mix", size: (x.wells_by_formation || []).length,
        render: () => <Bars list={x.wells_by_formation} unit="wells" /> },
      { title: "Wells by fluid", page: "Mix", size: (x.wells_by_fluid || []).length,
        render: () => <Bars list={x.wells_by_fluid} unit="wells" /> },
      { title: "Wells by direction", page: "Mix", size: (x.wells_by_direction || []).length,
        render: () => <Bars list={x.wells_by_direction} unit="wells" /> },
      { title: "Fac. by type", page: "Fac./pipelines", size: x.facilities_by_type.length,
        render: () => <Bars list={x.facilities_by_type} unit="fac." /> },
      { title: "Pipelines by type, km", page: "Fac./pipelines", size: (result?.pipelines || []).length,
        render: () => <Bars list={result.pipelines} unit="km" digits={1} /> },
      { title: "Pipelines by status, km", page: "Fac./pipelines", size: (x.pipelines_by_status || []).length,
        render: () => <Bars list={x.pipelines_by_status} unit="km" digits={1} names={PIPELINE_STATUS_NAME} /> },
      { title: "Ops · boe share, 12-mo", page: "Ops/formations", size: (result?.operators || []).length, render: () => (
        <Shares items={(result?.operators || []).map(([ba, name, share]) => ({ key: ba, label: name, share }))} />) },
      { title: "Formations, 12-mo", page: "Ops/formations", size: x.formations.length, render: () => (
        <Shares empty="No formation." items={x.formations.map(([name, share]) => ({ key: name, label: name, share }))} />) },
      { title: "Top wells", page: "Wells", size: x.top_wells.length, render: onOpen => <List rowHeight={40} items={x.top_wells.map(([id, name, op, status, boe]) => (
        <><span style={s.stackCell}>
            <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
            <span style={s.subLine}>{op} · {statusLabel[status] || status}</span>
          </span>
          <span style={s.value}>{num(boe, 1)} {BOE_D}</span></>))} /> },
      { title: "Wells by status", page: "Wells", size: byStatus.length, render: () => <List items={byStatus.map(([k, label, c]) => (
        <><span style={{ ...s.dot, background: c }} aria-hidden="true" /><span style={s.grow}>{label}</span>
          <span style={s.value}>{num(t.by_status[k])}</span></>))} /> },
      { title: "Incidents 5-yr", page: "Incidents", size: x.incidents.length, render: onOpen => <List items={x.incidents.map(i => (
        <><button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("incident", i.id)}>
          {i.date} · {i.product || "Incident"}</button>
          <span style={ui.muted}>{volumeText(i)}</span></>))} /> },
      // inactive (AB) and dormant (BC) wells in the selection: the liability side of an acquisition
      { title: "Inactive & dormant", page: "Liability", size: liability.wells, render: () => <Rows rows={liabilityRows(liability)} /> },
      { title: "Held by", page: "Liability", size: liability.by_operator.length, render: () => <List items={liability.by_operator.map(([name, n]) => (
        <><span style={s.grow}>{name}</span><span style={s.value}>{num(n)}</span></>))} /> },
      { title: "Longest inactive", page: "Liability", size: liability.oldest.length, render: onOpen => <List rowHeight={40} items={liability.oldest.map(([id, name, op, since, kind, status]) => (
        <><span style={s.stackCell}>
            <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name}</button>
            <span style={s.subLine}>{op}</span>
          </span>
          <span style={{ ...s.stackCell, alignItems: "flex-end" }}>
            <span style={s.value}>{since || "—"}</span>
            <span style={s.subLine}>{inactiveNote(kind, status)}</span>
          </span></>))} /> },
      { title: "Op. changes since 2022", page: "Op. changes", size: x.moves.length, render: () => <List items={x.moves.slice().reverse().map(mv => (
        <><span style={s.grow}>{mv.from_name || mv.from} → {mv.to_name || mv.to}</span>
          <span style={ui.muted}>{monthLabel(mv.month)} · {num(mv.facilities)}</span></>))} /> }
    ]
  };
}

// Compare's window: the two operators' wells as the map shows them (/map/compare with details), side by side: each
// measure's chart with both lines, a table of figures beside it, then each one's wells by status, largest wells and
// formations. The months end at the last one either reported (BC's newest month can still be all zeros).
function compareView(x, operators) {
  const g = x.groups;
  const reported = i => g.some(o => o.monthly.boe_day[i] > 0 || o.monthly.water_m3_day[i] > 0);
  let end = x.months.length - 1;
  while (end >= 0 && !reported(end)) end--;
  const months = x.months.slice(0, end + 1);
  const cut = v => v.slice(0, end + 1);
  const ops = operators.map((o, k) => ({ ...o, m: g[k].monthly, d: g[k] }));
  const line = (o, values) => ({ key: o.name, label: o.name, color: o.colour, shape: o.shape, values: cut(values) });
  const both = f => ops.map(o => line(o, f(o.m)));
  // boe/d per reporting well (none in a month without one)
  const perWell = m => m.boe_day.map((v, i) => {
    if (m.wells_reporting[i]) return v / m.wells_reporting[i];
    return null;
  });
  let charts = [];
  if (months.length) {
    charts = [
      { key: "boe", label: "Production", unit: BOE_D, months, series: both(m => m.boe_day) },
      { key: "perwell", label: "Per well", unit: BOE_D, months, format: v => num(v, 1), series: both(perWell) },
      { key: "liquids", label: "Liquids", unit: "bbl/d", months,
        series: both(m => m.oil_bbl_day.map((v, i) => v + m.cond_bbl_day[i])) },
      { key: "gas", label: "Gas", unit: "10³m³/d", months, format: v => num(v, 1),
        series: both(m => m.gas_e3m3_day) },
      { key: "water", label: "Water", unit: "m³/d", months, format: v => num(v, 1),
        series: both(m => m.water_m3_day) },
      { key: "wells", label: "Wells reporting", unit: "wells", months, series: both(m => m.wells_reporting) }
    ];
  }
  const last = months.length - 1, year = last - 12;
  // the last 12 months: shares from totals (per day × days), so months of different lengths weigh right
  const recent = months.map((mo, i) => [i, daysIn(mo)]).slice(-12);
  const total = (m, f) => recent.reduce((t, [i, days]) => t + f(m, i) * days, 0);
  const figures = ops.map(o => {
    const m = o.m;
    const boe = total(m, (mm, i) => mm.boe_day[i]), liquids = total(m, (mm, i) => mm.oil_bbl_day[i] + mm.cond_bbl_day[i]);
    const water = total(m, (mm, i) => mm.water_m3_day[i]);
    // each figure stays null without the months it needs
    const figure = { latest: null, year: null, avg: null, perWell: null, liquids: null, cut: null,
                     wells: o.d.wells, reporting: null };
    if (last >= 0) {
      figure.latest = m.boe_day[last];
      figure.reporting = m.wells_reporting[last];
      if (m.wells_reporting[last]) figure.perWell = m.boe_day[last] / m.wells_reporting[last];
    }
    if (year >= 0) figure.year = pctChange(m.boe_day[last], m.boe_day[year]);
    if (recent.length) figure.avg = boe / recent.reduce((t, [, days]) => t + days, 0);
    if (boe > 0) figure.liquids = (liquids / boe) * 100;
    // water cut on volumes: liquids back to m³
    const liquidsM3 = liquids / BBL_PER_M3;
    if (water + liquidsM3 > 0) figure.cut = (water / (water + liquidsM3)) * 100;
    return figure;
  });
  // a missing figure shows as a dash; a share has one decimal under 10 %
  const pct = v => {
    if (v == null) return "—";
    if (v < 10) return `${v.toFixed(1)}%`;
    return `${v.toFixed(0)}%`;
  };
  const change = v => {
    if (v == null) return "—";
    let sign = "";
    if (v > 0) sign = "+";
    return `${sign}${v.toFixed(1)}%`;
  };
  let at = "";
  if (last >= 0) at = monthLabel(months[last]);
  const rows = [
    [`Prod. · ${at}`, BOE_D, f => num(f.latest)], ["YoY", null, f => change(f.year)],
    ["12-mo", BOE_D, f => num(f.avg)], [`Per well · ${at}`, BOE_D, f => num(f.perWell, 1)]
  ];
  // the liquids and water rows only when either operator has some
  if (ops.some(o => anyValue(o.m.oil_bbl_day) || anyValue(o.m.cond_bbl_day))) {
    rows.push(["Liquids", "% of boe, 12-mo", f => pct(f.liquids)]);
  }
  if (ops.some(o => anyValue(o.m.water_m3_day))) rows.push(["WC", "12-mo", f => pct(f.cut)]);
  rows.push(["Wells", null, f => num(f.wells)], [`Reporting · ${at}`, null, f => num(f.reporting)]);
  // a side compared on its picked wells lists them with their own figures (Wells page)
  const pickedList = o => {
    if (o.d.scope !== "picked") return [];
    return o.d.list || [];
  };
  let scopeNote = "map wells";
  if (ops.some(o => o.d.scope === "picked")) scopeNote = "picked wells";
  // Aligned (by producing month) only when either side has wells with a known start
  const pages = [];
  if (g.some(o => o.aligned)) {
    pages.push({ key: "aligned", label: "Aligned", render: () => <AlignedPage x={x} operators={operators} /> });
  }
  return {
    sub: `${ops.map(o => o.name).join(" vs ")} · ${scopeNote}`,
    pages,
    chartsLabel: "Calendar",
    kpis: ops.flatMap((o, k) => [
      { key: `boe${k}`, label: `${o.name} · ${at}`, value: num(figures[k].latest), unit: BOE_D },
      { key: `year${k}`, label: "YoY", change: { pct: figures[k].year } }
    ]),
    charts,
    sections: [
      { title: "Side by side", render: () => (
        <table className="atlas-table" style={s.compare}>
          <thead><tr><th style={s.compareTh} />{ops.map(o => (
            <th key={o.name} style={{ ...s.compareTh, textAlign: "right" }} aria-label={o.name}>
              <span style={markStyle(o.shape, o.colour, 10)} /></th>))}</tr></thead>
          <tbody>{rows.map(([label, sub, f]) => (
            <tr key={label}>
              <td style={s.compareTd}><span style={{ display: "block" }}>{label}</span>{sub && <span style={s.subLine}>{sub}</span>}</td>
              {figures.map((fig, k) => <td key={k} style={{ ...s.compareTd, ...s.value }}>{f(fig)}</td>)}
            </tr>))}</tbody>
        </table>) },
      // one Wells page: a compact column per operator (statuses, formations, then its picked or largest wells)
      ...ops.map(o => ({ title: o.name, page: "Wells", size: 1, split: o.name.split(" ")[0],
                         render: onOpen => <OperatorWells o={o} picked={pickedList(o)} onOpen={onOpen} /> }))
    ]
  };
}

// Compare's Aligned page: by producing month, each side's median well and P10-P90 band (or its wells' lines) filling
// the page, beside the per-well figures with B's difference from A and a single well's place among the other side
function AlignedPage({ x, operators }) {
  const [chosen, setMeasure] = useState("boe");
  const [setPlot, plot] = useSize();
  const [setPage, pageSize] = useSize();
  const groups = x.groups;
  // a narrow window stacks the chart over the figures, and the page scrolls
  let layout = s.alignedPage;
  if (pageSize.w > 0 && pageSize.w < NARROW) layout = { ...s.alignedPage, ...s.alignedStacked };
  const has = alignedMeasures(groups);
  let measure = "boe";
  if (has.includes(chosen)) measure = chosen;
  const unit = alignedUnit(measure);
  return (
    <div ref={setPage} style={layout}>
      <section style={s.chartCard}>
        <div style={s.chartHead}>
          <span style={s.sectionTitle}>Producing month</span>
          {has.length > 1 && (
            <span style={s.headRight} role="group" aria-label="Show">
              {MEASURES.filter(([k]) => has.includes(k)).map(([k, label]) => (
                <button key={k} type="button" aria-pressed={measure === k} onClick={() => setMeasure(k)}
                  style={styleIf({ ...ui.chip, padding: "3px 10px" }, measure === k, ui.chipOn)}>{label}</button>
              ))}
            </span>
          )}
        </div>
        <SideLegend sides={operators.map((op, i) => ({ ...op, title: sideTitle(op, groups[i]) }))} />
        <div ref={setPlot} style={s.plot}>
          {plot.h > 80 && <AlignedChart sides={alignedSides(groups, operators, measure)} unit={unit}
            yTitle={`Prod. (${unit})`} height={plot.h} />}
        </div>
      </section>
      <section style={s.section}>
        <h3 style={s.sectionTitle}>Per well · P50</h3>
        <div style={s.alignedSide}>
          <FigureTable operators={operators} rows={figureRows(groups)} delta />
          <PlaceLine place={x.place} operators={operators} groups={groups} />
        </div>
      </section>
    </div>
  );
}

// One operator's column on Compare's Wells page: its wells by status in one line, its formations (12-mo boe share,
// top FORMATIONS_SHOWN), then its picked wells (with their own figures) or else its largest wells, paged to fit
const FORMATIONS_SHOWN = 4;
function OperatorWells({ o, picked, onOpen }) {
  const statuses = STATUS.filter(([k]) => o.d.by_status?.[k]);
  const formations = (o.d.formations || []).slice(0, FORMATIONS_SHOWN);
  let wells = <List rowHeight={40} empty="No prod." items={(o.d.top_wells || []).map(([id, name, status, boe]) => (
    <><span style={s.stackCell}>
        <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
        <span style={s.subLine}>{statusLabel[status] || status}</span>
      </span>
      <span style={s.value}>{num(boe, 1)} {BOE_D}</span></>))} />;
  let wellsTitle = "Top wells";
  if (picked.length) {
    wellsTitle = `Picked · ${num(picked.length)}`;
    wells = <List rowHeight={40} items={picked.map(([id, name, status, first, , ip3, cum12]) => (
      <><span style={s.stackCell}>
          <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
          <span style={s.subLine}>{wellLine(status, first)}</span>
        </span>
        <span style={{ ...s.stackCell, alignItems: "flex-end" }}>
          <span style={s.value}>{wellFigure(ip3, v => `${num(v)} ${BOE_D}`, "3-mo")}</span>
          <span style={s.subLine}>{wellFigure(cum12, v => `${(v / 1000).toFixed(1)} Mboe`, "12-mo")}</span>
        </span></>))} />;
  }
  return (
    <div style={s.opWells}>
      {statuses.length > 0 && (
        <div style={s.statusLine}>
          {statuses.map(([k, label, c]) => (
            <span key={k} style={s.statusItem}><span style={{ ...s.dot, background: c }} aria-hidden="true" />{label}
              <b style={s.statusCount}>{num(o.d.by_status[k])}</b></span>
          ))}
        </div>
      )}
      {formations.length > 0 && (
        <div style={s.miniBlock}>
          <span style={s.miniTitle}>Formations · 12-mo</span>
          {formations.map(([name, share]) => {
            let shown = (share * 100).toFixed(0);
            if (share < 0.01) shown = "<1";
            return (
              <div key={name} style={s.miniRow}>
                <span style={s.shareLabel} title={name}>{name}</span>
                <span style={s.shareTrack}><span style={{ ...s.shareBar, width: `${Math.max(1, Math.min(100, share * 100))}%` }} /></span>
                <span style={s.value}>{shown}%</span>
              </div>
            );
          })}
        </div>
      )}
      <span style={s.miniTitle}>{wellsTitle}</span>
      {wells}
    </div>
  );
}

// The selection's inactive and dormant wells in figures: how many (Alberta's, its non-compliant ones, BC's), and how
// long they have been inactive
function liabilityRows(l) {
  const rows = [["Wells", num(l.wells)]];
  if (l.ab_inactive) rows.push(["AB inactive", num(l.ab_inactive)]);
  if (l.ab_non_compliant) rows.push(["AB non-compliant", num(l.ab_non_compliant)]);
  if (l.bc_dormant) rows.push(["BC dormant", num(l.bc_dormant)]);
  if (l.median_years != null) rows.push(["Median years inactive", num(l.median_years, 1)]);
  if (l.over_10_years) rows.push(["Inactive 10+ yrs", num(l.over_10_years)]);
  return rows;
}

// "AB · Non Compliant" / "BC dormant": a listed well's kind, with Alberta's compliance
function inactiveNote(kind, status) {
  if (kind === "AB inactive") {
    if (status) return `AB · ${status}`;
    return "AB inactive";
  }
  return kind;
}

// A picked well's status and first producing month ("Producing · on Mar 2024"; older wells: no month)
function wellLine(status, first) {
  const parts = [statusLabel[status] || status];
  if (first) parts.push(`on ${monthLabel(first)}`);
  return parts.filter(Boolean).join(" · ");
}

// "3-mo 412 avg boe/d", or "3-mo —" without it
function wellFigure(value, format, label) {
  if (value == null) return `${label} —`;
  return `${label} ${format(value)}`;
}

// The largest operators' boe/day: the top 3 in the validated colours, everyone else together as "Other"
function operatorChart(ops, m) {
  const colours = [BLUE, AQUA, ORANGE];
  const top = ops.slice(0, 3);
  const other = m.boe_day.map((v, i) => Math.max(0, v - top.reduce((t, o) => t + o.boe_day[i], 0)));
  const series = top.map((o, k) => ({ key: o.operator, label: o.name, color: colours[k], values: o.boe_day }));
  if (other.some(v => v > 0.5)) series.push({ key: "other", label: "Other", color: TOTAL, values: other });
  return { key: "operators", label: "By operator", unit: BOE_D, months: m.months, series };
}

const s = {
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: C.scrim, display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  // a fixed size: the pages fit it, nothing scrolls
  dialog: { width: "min(1560px, 100%)", height: "min(960px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: C.shadowDialog, display: "flex", flexDirection: "column", outline: "none", minWidth: 0,
            overflow: "hidden" },
  head: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, padding: "16px 22px 4px" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 24, color: C.text, overflow: "hidden", textOverflow: "ellipsis",
           whiteSpace: "nowrap" },
  sub: { fontSize: 13, color: C.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  close: { background: "none", border: "none", color: C.muted, fontSize: 26, lineHeight: 1, cursor: "pointer", padding: 0 },
  tabs: { display: "flex", flexWrap: "wrap", gap: "0 4px", padding: "6px 22px 0", borderBottom: `1px solid ${C.line}`,
          flex: "none" },
  tab: { background: "none", border: "none", borderBottom: "2px solid transparent", color: C.muted, cursor: "pointer",
         fontFamily: "inherit", fontSize: 14, padding: "6px 12px 8px", whiteSpace: "nowrap" },
  tabOn: { color: C.text, borderBottom: `2px solid ${C.text}`, fontWeight: 600 },
  stage: { flex: 1, minHeight: 0, overflow: "hidden", padding: "14px 22px 18px", display: "flex", flexDirection: "column" },
  overview: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 },
  overviewMain: { flex: 1, minHeight: 0, display: "grid", gap: 12 },
  chartCard: { background: C.bg, borderRadius: R.panel, padding: "12px 14px", display: "flex", flexDirection: "column", gap: 8,
               minWidth: 0, minHeight: 0 },
  headRight: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" },
  chartHead: { display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  plot: { flex: 1, minHeight: 0, minWidth: 0 },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 18px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  lineKey: { width: 14, height: 3, borderRadius: 8, flex: "none" },
  rangeRow: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 14px" },
  rangeText: { fontSize: 13, color: C.text, whiteSpace: "nowrap" },
  sections: { flex: 1, minHeight: 0, display: "grid", gap: 12 },
  sectionsStacked: { gridTemplateColumns: "minmax(0, 1fr)", gridAutoRows: "minmax(0, 1fr)" },
  section: { background: C.raised, borderRadius: R.panel, padding: "12px 14px", display: "flex", flexDirection: "column",
             gap: 8, minWidth: 0, minHeight: 0 },
  sectionTitle: { margin: 0, fontSize: 13, fontWeight: 600, color: C.text },
  bare: { display: "flex", flexDirection: "column", minWidth: 0, minHeight: 0 },
  sectionBody: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden" },
  rows: { display: "grid", gridTemplateColumns: "auto 1fr", gap: "5px 12px", margin: 0, fontSize: 13, alignContent: "start" },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
  alignedPage: { flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "minmax(0, 2fr) minmax(260px, 1fr)", gap: 14 },
  alignedStacked: { gridTemplateColumns: "minmax(0, 1fr)", gridTemplateRows: "300px auto", overflowY: "auto" },
  alignedSide: { flex: 1, minHeight: 0, overflow: "auto", display: "flex", flexDirection: "column", gap: 10 },
  // Compare's window is smaller: its pages hold less
  dialogCompact: { width: "min(1000px, 100%)", height: "min(640px, 100%)" },
  opWells: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 10 },
  statusLine: { display: "flex", flexWrap: "wrap", gap: "4px 14px", fontSize: 13, color: C.textSoft },
  statusItem: { display: "inline-flex", alignItems: "center", gap: 6, whiteSpace: "nowrap" },
  statusCount: { color: C.text, fontVariantNumeric: "tabular-nums" },
  miniBlock: { display: "flex", flexDirection: "column", gap: 4 },
  miniTitle: { fontSize: 12, fontWeight: 500, color: C.muted },
  miniRow: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, minWidth: 0 },
  listBox: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column" },
  list: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden" },
  listRow: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, minWidth: 0, flex: "none",
             borderBottom: `1px solid ${C.line}` },
  pager: { display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 4, height: 30, flex: "none", paddingTop: 4 },
  pagerText: { fontSize: 12, color: C.muted, marginRight: 6, fontVariantNumeric: "tabular-nums" },
  pageButton: { display: "flex", alignItems: "center", justifyContent: "center", width: 28, height: 26, borderRadius: R.control,
                border: `1px solid ${C.line}`, background: C.surface, color: C.text, cursor: "pointer" },
  shareLabel: { width: "38%", flex: "none", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  shareTrack: { flex: 1, height: 10, borderRadius: 5, background: C.surface, overflow: "hidden" },
  shareBar: { display: "block", height: "100%", background: BLUE, borderRadius: 2 },
  grow: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", textAlign: "left" },
  value: { color: C.text, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", minWidth: 42, textAlign: "right" },
  stackCell: { flex: 1, minWidth: 0, display: "flex", flexDirection: "column" },
  subLine: { fontSize: 12, color: C.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  dot: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  compare: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  compareTh: { padding: "4px 6px", borderBottom: `1px solid ${C.line}` },
  compareTd: { padding: "5px 6px", borderBottom: `1px solid ${C.line}`, verticalAlign: "top", color: C.textSoft },
  link: { background: "none", border: "none", color: C.link, fontFamily: "inherit", fontSize: 13, textAlign: "left",
          padding: 0, cursor: "pointer", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 }
};
