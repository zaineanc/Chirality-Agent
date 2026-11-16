import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import TimeSeriesChart, { monthLabel } from "../data/TimeSeriesChart";
import ColumnChart from "../data/ColumnChart";
import StatTiles from "../data/StatTiles";
import RangeBrush from "../data/RangeBrush";
import { BLUE, AQUA, ORANGE, TOTAL, BBL_PER_M3, BOE_PER_E3M3, whole, compact, pctChange } from "../data/units";
import { STATUS, markStyle } from "../../constants/map";
import { postMapSelectionDetails, postMapCompare } from "../../api/client";
import { DEAL_FACILITIES } from "../../utils/deals";
import { C, FONT_DISPLAY, R, ui } from "../../styles/theme";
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
const num = (v, digits = 0) => (v == null ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits }));
const daysIn = m => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();
const statusLabel = Object.fromEntries(STATUS.map(([k, label]) => [k, label]));
const NARROW = 700;  // px: under this the window stacks (one column, the facts on their own page)
// The charts' rate: average per day (as the charts are kept) or the month's total (the average × the month's days);
// it applies to every chart whose unit is an "average .../day", on Overview and Charts alike (remembered)
const RATES = [["day", "Avg per day"], ["month", "Per month"]];
const perDay = chart => /^average .*\/day$/.test(chart.unit || "");
function atRate(chart, rate) {
  if (!chart || rate !== "month" || !perDay(chart)) return chart;
  return { ...chart, unit: chart.unit.replace(/^average /, "").replace(/\/day$/, "/month"),
           series: chart.series.map(x => ({ ...x, values: x.values.map((v, i) => (v == null ? null : v * daysIn(chart.months[i]))) })) };
}
function RateSwitch({ chart, rate, onRate }) {
  if (!perDay(chart)) return null;
  return (
    <div style={s.chips} role="group" aria-label="Rate">
      {RATES.map(([k, label]) => (
        <button key={k} type="button" aria-pressed={rate === k} onClick={() => onRate(k)}
          style={{ ...ui.chip, ...(rate === k ? ui.chipOn : {}) }}>{label}</button>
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

// rate / onRate: Home's production rate (its switch in Layers); without them the window keeps its own
export default function MoreDetails({ kind, detail, body, result, operators, onOpen, onClose, rate: homeRate, onRate }) {
  const box = useRef(null);
  const [extra, setExtra] = useState({ data: null, error: null });
  const [pageKey, setPageKey] = useRemembered("atlas.more.page", "overview");
  const [ownRate, setOwnRate] = useRemembered("atlas.more.rate", "day");
  const rate = homeRate || ownRate, setRate = onRate || setOwnRate;
  const [setStage, stage] = useSize();
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    box.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    if (kind !== "selection" && kind !== "compare") return;
    let current = true;
    const ask = kind === "compare" ? postMapCompare({ ...body, details: true }) : postMapSelectionDetails(body);
    ask.then(d => { if (current) setExtra({ data: d, error: null }); })
      .catch(e => { if (current) setExtra({ data: null, error: e.message }); });
    return () => { current = false; };
  }, [kind, JSON.stringify(body)]);  // eslint-disable-line react-hooks/exhaustive-deps

  const view = withData(kind === "well" ? wellView(detail) : kind === "facility" ? facilityView(detail)
    : extra.data ? (kind === "compare" ? compareView(extra.data, operators) : selectionView(result, extra.data)) : null);
  const title = kind === "selection" ? "Selection" : kind === "compare" ? "Compare" : detail?.name || detail?.id;
  const sub = kind === "well" ? `${detail.label || `WA ${detail.id}`} · ${detail.operator_name || detail.operator || "No operator"}`
    : kind === "facility" ? `${detail.id} · ${detail.type || ""} · ${detail.operator_name || detail.operator || "No operator"}`
    : view?.sub;
  const narrow = stage.w > 0 && stage.w < NARROW;
  const pages = view ? buildPages(view, narrow, rate, setRate) : [];
  const page = pages.find(pg => pg.key === pageKey) || pages[0];
  const onTabKey = e => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const k = pages.indexOf(page) + (e.key === "ArrowRight" ? 1 : -1);
    if (pages[k]) { setPageKey(pages[k].key); e.currentTarget.querySelectorAll("[role=tab]")[k]?.focus(); }
  };

  // on the page's body, so no panel's stacking (Home's layout) can put the top bar over it
  return createPortal(
    <div style={s.backdrop} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label={`More details: ${title}`} tabIndex={-1} style={s.dialog}>
        <div style={s.head}>
          <div style={{ minWidth: 0 }}>
            <h2 style={s.title}>{title}</h2>
            {sub && <div style={s.sub}>{sub}</div>}
          </div>
          <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={20} /></button>
        </div>
        {pages.length > 1 && (
          <div style={s.tabs} role="tablist" aria-label="Pages" onKeyDown={onTabKey}>
            {pages.map(pg => (
              <button key={pg.key} type="button" role="tab" aria-selected={pg === page} tabIndex={pg === page ? 0 : -1}
                onClick={() => setPageKey(pg.key)} style={{ ...s.tab, ...(pg === page ? s.tabOn : {}) }}>{pg.label}</button>
            ))}
          </div>
        )}
        <div ref={setStage} style={s.stage} role={page ? "tabpanel" : undefined} aria-label={page?.label}>
          {extra.error && <div style={ui.alert}>{extra.error}</div>}
          {!view && !extra.error && <div style={ui.muted}>Loading…</div>}
          {page && page.render({ onOpen, narrow })}
        </div>
      </div>
    </div>,
    document.body
  );
}

// Only what has data: a chart with no volume in any month, a tile marked `hide` (a total of nothing) and a list section
// with no rows (`size` 0) are left out, so a page whose lists are all empty has no tab
const anyValue = values => (values || []).some(v => v != null && Number(v) !== 0);
const hasData = chart => chart.series.some(x => anyValue(x.values));
function withData(view) {
  if (!view) return null;
  return { ...view, charts: view.charts.filter(hasData), kpis: view.kpis.filter(k => !k.hide),
           sections: view.sections.filter(sec => sec && sec.size !== 0) };
}

// The view's pages: Overview, Charts, then one page per `page` named by its sections (two side by side, stacked when
// narrow). The view's first section without a page = its facts: on Overview, or on its own page when narrow.
function buildPages(view, narrow, rate, onRate) {
  const sections = view.sections.filter(Boolean);
  const facts = sections.find(sec => !sec.page);
  const pages = [{ key: "overview", label: "Overview",
                   render: () => <Overview view={view} facts={narrow ? null : facts} narrow={narrow} rate={rate} onRate={onRate} /> }];
  if (facts && narrow) pages.push({ key: "facts", label: facts.title, render: ({ onOpen }) => <Sections list={[facts]} narrow onOpen={onOpen} /> });
  if (view.charts.length) pages.push({ key: "charts", label: "Charts", render: () => <ChartCard charts={view.charts} marks={view.marks || []} rate={rate} onRate={onRate} /> });
  const groups = [];
  sections.filter(sec => sec.page).forEach(sec => {
    const g = groups.find(x => x.label === sec.page);
    if (g) g.list.push(sec);
    else groups.push({ label: sec.page, list: [sec] });
  });
  groups.forEach(g => pages.push({ key: g.label, label: g.label,
                                   render: ({ onOpen }) => <Sections list={g.list} narrow={narrow} onOpen={onOpen} /> }));
  return pages;
}

// Overview: the tiles, then the first chart (its lines only) beside the facts; on a narrow screen the tiles only (the
// chart has the Charts page, where it gets the room)
function Overview({ view, facts, narrow, rate, onRate }) {
  const [setPlot, plot] = useSize();
  const chart = narrow ? null : atRate(view.charts[0], rate);
  const marks = view.marks || [];
  return (
    <div style={s.overview}>
      <StatTiles tiles={view.kpis} />
      <div style={{ ...s.overviewMain, gridTemplateColumns: facts ? "minmax(0, 2fr) minmax(0, 1fr)" : "minmax(0, 1fr)" }}>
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
  return (
    <div style={{ ...s.sections, ...(narrow ? s.sectionsStacked : { gridTemplateColumns: `repeat(${list.length}, minmax(0, 1fr))` }) }}>
      {list.map(sec => (
        <section key={sec.title} style={s.section}>
          <h3 style={s.sectionTitle}>{sec.title}</h3>
          <div style={s.sectionBody}>{sec.render(onOpen)}</div>
        </section>
      ))}
    </div>
  );
}

function Legend({ series, marks }) {
  if (series.length < 2 && !marks.length) return null;
  return (
    <div style={s.legend}>
      {series.length > 1 && series.map(x => (
        <span key={x.key} style={s.legendItem}>
          <span style={x.shape ? markStyle(x.shape, x.color, 10) : { ...s.lineKey, background: x.color }} />{x.label}</span>
      ))}
      {marks.length > 0 && (
        <span style={s.legendItem}><span style={{ ...s.lineKey, background: "none", borderTop: `2px dashed ${C.gold}`, height: 0 }} />
          Operator change</span>
      )}
    </div>
  );
}

function PlotOf({ chart, months, series, marks, height }) {
  return chart.columns ? (
    <ColumnChart months={months} height={height} series={series} marks={marks} formatValue={chart.format || whole} />
  ) : (
    <TimeSeriesChart months={months} height={height} series={series} unit={series.length === 1 ? chart.unit : ""}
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
  const [from, to] = range && range[1] < n ? range : [0, n - 1];
  const cut = v => v.slice(from, to + 1);
  const months = cut(chart.months);
  const series = chart.series.map(x => ({ ...x, values: cut(x.values) }));
  const shownMarks = marks.filter(m => m.i >= from && m.i <= to).map(m => ({ ...m, i: m.i - from }));
  const total = chart.series[0].values;
  const [setPlot, plot] = useSize();
  return (
    <section style={{ ...s.chartCard, height: "100%" }}>
      <div style={s.chartHead}>
        <div style={s.chips} role="group" aria-label="Chart">
          {charts.map(c => (
            <button key={c.key} type="button" aria-pressed={c.key === chart.key} onClick={() => setKey(c.key)}
              style={{ ...ui.chip, ...(c.key === chart.key ? ui.chipOn : {}) }}>{c.label}</button>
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
            onChange={(a, b) => setRange(a === 0 && b === n - 1 ? null : [a, b])} />
          <span style={s.rangeText}>{monthLabel(months[0])} – {monthLabel(months[months.length - 1])}</span>
          {range && <button type="button" style={ui.linkBtn} onClick={() => setRange(null)}><Icon as={RotateCcw} />All months</button>}
        </div>
      )}
    </section>
  );
}

// Per-day production charts from monthly volumes: { months, oil, cond, gas (10³m³), water } (totals, any may be absent)
function productionCharts({ months, oil = [], cond = [], gas = [], water = [], boe }) {
  const perDay = (v, f = 1) => v.map((x, i) => (x == null ? null : (x * f) / daysIn(months[i])));
  const any = v => v.some(x => x > 0);
  const total = boe || months.map((m, i) => ((oil[i] || 0) + (cond[i] || 0)) * BBL_PER_M3 / daysIn(m) + (gas[i] || 0) * BOE_PER_E3M3 / daysIn(m));
  const charts = [{ key: "boe", label: "Production", unit: "average boe/day", months, series: onlyOne([
    { key: "total", label: "Total", color: TOTAL, values: total },
    ...(any(oil) ? [{ key: "oil", label: "Oil", color: BLUE, values: perDay(oil, BBL_PER_M3) }] : []),
    ...(any(cond) ? [{ key: "cond", label: "Condensate", color: AQUA, values: perDay(cond, BBL_PER_M3) }] : []),
    ...(any(gas) ? [{ key: "gas", label: "Gas (BOE)", color: ORANGE, values: perDay(gas, BOE_PER_E3M3) }] : [])]) }];
  if (any(gas)) charts.push({ key: "gas", label: "Gas", unit: "average 10³m³/day", months, format: v => num(v, 1),
    series: [{ key: "gas", label: "Gas", color: BLUE, values: perDay(gas) }] });
  if (any(water)) charts.push({ key: "water", label: "Water", unit: "average m³/day", months, format: v => num(v, 1),
    series: [{ key: "water", label: "Water produced", color: BLUE, values: perDay(water) }] });
  return charts;
}

// A Total line that only repeats the one product under it is left out
const onlyOne = series => (series.length === 2 && series[0].key === "total" ? series.slice(1) : series);
const sum = v => (v || []).reduce((t, x) => t + (x || 0), 0);
const peak = (values, months) => {
  let at = -1;
  values.forEach((v, i) => { if (v != null && (at < 0 || v > values[at])) at = i; });
  return at < 0 ? null : { value: values[at], month: months[at] };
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
  const per = Math.max(1, Math.floor((box.h - (items.length * rowHeight > box.h ? 34 : 0)) / rowHeight) || 1);
  const pages = Math.max(1, Math.ceil(items.length / per));
  const first = Math.min(at, pages - 1) * per;
  return (
    <div ref={setBox} style={s.listBox}>
      {!items.length ? <div style={ui.muted}>{empty}</div> : (
        <>
          <div style={s.list}>
            {box.h > 0 && items.slice(first, first + per).map((it, k) => (
              <div key={first + k} style={{ ...s.listRow, height: rowHeight }}>{it}</div>
            ))}
          </div>
          {pages > 1 && (
            <div style={s.pager}>
              <span style={s.pagerText}>{num(first + 1)}–{num(Math.min(first + per, items.length))} of {num(items.length)}</span>
              <button type="button" style={s.pageButton} aria-label="Previous rows" disabled={first === 0}
                onClick={() => setAt(Math.max(0, Math.min(at, pages - 1) - 1))}><Icon as={ChevronLeft} size={15} /></button>
              <button type="button" style={s.pageButton} aria-label="Next rows" disabled={first + per >= items.length}
                onClick={() => setAt(Math.min(pages - 1, Math.min(at, pages - 1) + 1))}><Icon as={ChevronRight} size={15} /></button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

// Shares as bars, paged like a list: [{ key, label, share (a fraction, 0–1) }]
function Shares({ items, empty }) {
  return <List empty={empty} rowHeight={30} items={items.map(it => {
    const pct = it.share * 100;
    return (
      <>
        <span style={s.shareLabel} title={it.label}>{it.label}</span>
        <span style={s.shareTrack}><span style={{ ...s.shareBar, width: `${Math.max(1, Math.min(100, pct))}%` }} /></span>
        <span style={s.value}>{pct < 1 ? "<1" : pct.toFixed(0)}%</span>
      </>
    );
  })} />;
}

function wellView(d) {
  const p = d.production || {};
  const months = p.months || [];
  const charts = months.length ? productionCharts({ months, oil: p.oil_m3, cond: p.cond_m3, gas: p.gas_e3m3,
                                                    water: p.water_m3, boe: p.boe_day }) : [];
  const boe = p.boe_day || [];
  const top = peak(boe, months);
  const producing = anyValue(boe);
  const liquids = (sum(p.oil_m3) + sum(p.cond_m3)) * BBL_PER_M3;
  return {
    kpis: [
      { key: "latest", label: months.length ? `Production · ${monthLabel(months[months.length - 1])}` : "Production",
        value: boe.length ? num(boe[boe.length - 1], 1) : null, unit: "average boe/day", hide: !producing },
      { key: "avg", label: "Last 12 months", value: num(d.boe_day_12m, 1), unit: "average boe/day",
        hide: !producing || d.boe_day_12m == null },
      { key: "peak", label: "Peak month", value: top ? num(top.value, 1) : null,
        sub: top ? `boe/day · ${monthLabel(top.month)}` : null, hide: !producing },
      { key: "gas", label: "Gas since 2022", value: num(sum(p.gas_e3m3)), unit: "10³m³", hide: !sum(p.gas_e3m3) },
      { key: "liquids", label: "Oil + condensate since 2022", value: num(liquids), unit: "bbl", hide: !liquids },
      { key: "water", label: "Water since 2022", value: num(sum(p.water_m3)), unit: "m³", hide: !sum(p.water_m3) }
    ],
    charts,
    sections: [
      { title: "Well", render: () => <Rows rows={[
        ["Status", `${statusLabel[d.status] || d.status}${d.fluid ? ` (${d.fluid})` : ""}`], ["Field", d.field],
        ["Formations", d.formations?.join(", ")], ["Location", d.location], ["Company group", d.group],
        ["Spud", d.spud_dates?.join(", ")], [d.dormant?.kind === "AB inactive" ? "Inactive since" : "Dormant since", d.dormant?.dormancy_date],
        ["Fractured", d.fracs ? `${d.fracs} operation${d.fracs > 1 ? "s" : ""} since 2022` : null],
        ...Object.entries(d.injection || {}).map(([k, v]) => [k.replace("_", " "), num(v)])]} /> },
      { title: "Facilities at this site", page: "Nearby", size: d.facilities.length, render: onOpen => <List items={d.facilities.map(f => (
        <button type="button" style={s.link} onClick={() => onOpen("facility", f.id)}>{f.name || f.id} ({f.id})</button>))} /> },
      { title: "Incidents within 1 km", page: "Nearby", size: d.incidents_nearby.length, render: onOpen => <List items={d.incidents_nearby.map(i => (
        <button type="button" style={s.link} onClick={() => onOpen("incident", i.id)}>
          {i.date} · {i.product || "Incident"} · {i.km} km</button>))} /> }
    ]
  };
}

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
      charts.push({ key: "flare", label: "Flared and vented", unit: "average 10³m³/day", months, format: v => num(v, 2),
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
  return {
    kpis: [
      { key: "gas", label: months.length ? `Gas · ${monthLabel(months[last])}` : "Gas",
        value: gas.length ? num(gas[last] / daysIn(months[last]), 1) : null, unit: "average 10³m³/day", hide: !anyValue(gas) },
      { key: "gasyear", label: "Gas vs a year earlier", change: { pct: gas.length > 12 ? pctChange(gas[last], gas[last - 12]) : null },
        hide: !anyValue(gas) },
      { key: "flare", label: "Flared since 2022", value: num(sum(p.flare_gas), 1), unit: "10³m³", hide: !sum(p.flare_gas) },
      { key: "ops", label: "Operators", value: num(ops.length), sub: ops.length ? `since ${ops[0].start}` : null, hide: !ops.length }
    ],
    charts, marks,
    sections: [
      { title: "Facility", render: () => <Rows rows={[["Type", d.type], ["Status", d.status], ["Location", d.location],
                                                      ["Location from", d.precision]]} /> },
      { title: "Operator history", page: "History and wells", size: ops.length, render: () => <List items={ops.slice().reverse().map(o => (
        <><span style={s.grow}>{o.name || o.operator}</span><span style={ui.muted}>{o.start}{o.end ? ` – ${o.end}` : " – now"}</span></>))} /> },
      { title: "Wells at this site", page: "History and wells", size: d.wells.length, render: onOpen => <List items={d.wells.map(w => (
        <button type="button" style={s.link} onClick={() => onOpen("well", w.id)}>{w.name || w.id} (WA {w.id})</button>))} /> }
    ]
  };
}

function selectionView(result, x) {
  const t = result?.totals || {};
  const m = x.monthly;
  const months = m.months;
  const last = months.length - 1;
  const liquids = (m.oil_bbl_day[last] || 0) + (m.cond_bbl_day[last] || 0);
  const water = (m.water_m3_day[last] || 0) * BBL_PER_M3;
  const producing = anyValue(m.boe_day);
  const byStatus = STATUS.filter(([k]) => t.by_status?.[k]);
  const charts = months.length ? [
    { key: "boe", label: "Production", unit: "average boe/day", months, series: onlyOne([
      { key: "total", label: "Total", color: TOTAL, values: m.boe_day },
      { key: "oil", label: "Oil", color: BLUE, values: m.oil_bbl_day },
      { key: "cond", label: "Condensate", color: AQUA, values: m.cond_bbl_day },
      { key: "gas", label: "Gas (BOE)", color: ORANGE, values: m.gas_e3m3_day.map(v => v * BOE_PER_E3M3) }
    ].filter(s => s.key === "total" || s.values.some(v => v > 0.5))) },
    ...(x.operators_monthly.length > 1 ? [operatorChart(x.operators_monthly, m)] : []),
    { key: "water", label: "Water", unit: "average m³/day", months, format: v => num(v, 1),
      series: [{ key: "water", label: "Water produced", color: BLUE, values: m.water_m3_day }] },
    { key: "wells", label: "Wells reporting", unit: "wells", months, columns: true,
      series: [{ key: "wells", label: "Wells reporting", color: BLUE, values: m.wells_reporting }] }
  ] : [];
  // operator changes on the chart: those of 10+ facilities (all of them when there are none), listed per month
  const at = new Map(months.map((mo, i) => [mo, i]));
  const byMonth = new Map();
  const big = x.moves.filter(mv => mv.facilities >= DEAL_FACILITIES);
  for (const mv of big.length ? big : x.moves) {
    if (!at.has(mv.month)) continue;
    const mark = byMonth.get(mv.month) || { i: at.get(mv.month), kind: "change", lines: [] };
    mark.lines.push(`${mv.from_name || mv.from} → ${mv.to_name || mv.to}: ${num(mv.facilities)} facilit${mv.facilities === 1 ? "y" : "ies"}`);
    byMonth.set(mv.month, mark);
  }
  return {
    sub: [t.wells != null && `${num(t.wells)} wells`, t.facilities != null && `${num(t.facilities)} facilities`]
      .filter(Boolean).join(" · "),
    kpis: [
      { key: "boe", label: months.length ? `Production · ${monthLabel(months[last])}` : "Production",
        value: num(m.boe_day[last]), unit: "average boe/day", hide: !producing },
      { key: "year", label: "vs a year earlier", change: { pct: last >= 12 ? pctChange(m.boe_day[last], m.boe_day[last - 12]) : null },
        sub: last >= 12 ? `${num(m.boe_day[last - 12])} boe/day in ${monthLabel(months[last - 12])}` : null, hide: !producing },
      { key: "wells", label: "Wells", value: num(t.wells), sub: `${num(t.by_status?.producing || 0)} producing`, hide: !t.wells },
      { key: "cut", label: "Water cut", value: water + liquids > 0 ? `${((water / (water + liquids)) * 100).toFixed(0)}%` : null,
        sub: "water ÷ (water + liquids)", hide: !(water + liquids > 0) },
      { key: "inc", label: "Incidents, 5 years", value: num(t.incidents_5y), hide: !t.incidents_5y },
      { key: "moves", label: "Operator changes since 2022", value: num(t.moves_since_2022), hide: !t.moves_since_2022 }
    ],
    charts, marks: [...byMonth.values()],
    sections: [
      { title: "Operators, share of boe (last 12 months)", page: "Operators and formations", size: (result?.operators || []).length, render: () => (
        <Shares items={(result?.operators || []).map(([ba, name, share]) => ({ key: ba, label: name, share }))} />) },
      { title: "Formations (last 12 months)", page: "Operators and formations", size: x.formations.length, render: () => (
        <Shares empty="No formation recorded." items={x.formations.map(([name, share]) => ({ key: name, label: name, share }))} />) },
      { title: "Largest wells", page: "Wells", size: x.top_wells.length, render: onOpen => <List rowHeight={40} items={x.top_wells.map(([id, name, op, status, boe]) => (
        <><span style={s.stackCell}>
            <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
            <span style={s.subLine}>{op} · {statusLabel[status] || status}</span>
          </span>
          <span style={s.value}>{num(boe, 1)} boe/day</span></>))} /> },
      { title: "Wells by status", page: "Wells", size: byStatus.length, render: () => <List items={byStatus.map(([k, label, c]) => (
        <><span style={{ ...s.dot, background: c }} aria-hidden="true" /><span style={s.grow}>{label}</span>
          <span style={s.value}>{num(t.by_status[k])}</span></>))} /> },
      { title: "Facilities by type", page: "Facilities and incidents", size: x.facilities_by_type.length, render: () => <List items={x.facilities_by_type.map(([type, n]) => (
        <><span style={s.grow}>{type}</span><span style={s.value}>{num(n)}</span></>))} /> },
      { title: "Incidents (5 years)", page: "Facilities and incidents", size: x.incidents.length, render: onOpen => <List items={x.incidents.map(i => (
        <><button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("incident", i.id)}>
          {i.date} · {i.product || "Incident"}</button>
          <span style={ui.muted}>{i.volume_m3 != null ? `${num(i.volume_m3, 1)} m³` : ""}</span></>))} /> },
      { title: "Operator changes since 2022", page: "Operator changes", size: x.moves.length, render: () => <List items={x.moves.slice().reverse().map(mv => (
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
  const perWell = m => m.boe_day.map((v, i) => (m.wells_reporting[i] ? v / m.wells_reporting[i] : null));
  const charts = months.length ? [
    { key: "boe", label: "Production", unit: "average boe/day", months, series: both(m => m.boe_day) },
    { key: "perwell", label: "Per reporting well", unit: "average boe/day", months, format: v => num(v, 1), series: both(perWell) },
    { key: "liquids", label: "Liquids", unit: "average bbl/day", months,
      series: both(m => m.oil_bbl_day.map((v, i) => v + m.cond_bbl_day[i])) },
    { key: "gas", label: "Gas", unit: "average 10³m³/day", months, format: v => num(v, 1), series: both(m => m.gas_e3m3_day) },
    { key: "water", label: "Water", unit: "average m³/day", months, format: v => num(v, 1), series: both(m => m.water_m3_day) },
    { key: "wells", label: "Wells reporting", unit: "wells", months, series: both(m => m.wells_reporting) }
  ] : [];
  const last = months.length - 1, year = last - 12;
  // the last 12 months: shares from totals (per day × days), so months of different lengths weigh right
  const recent = months.map((mo, i) => [i, daysIn(mo)]).slice(-12);
  const total = (m, f) => recent.reduce((t, [i, days]) => t + f(m, i) * days, 0);
  const figures = ops.map(o => {
    const m = o.m;
    const boe = total(m, (mm, i) => mm.boe_day[i]), liquids = total(m, (mm, i) => mm.oil_bbl_day[i] + mm.cond_bbl_day[i]);
    const water = total(m, (mm, i) => mm.water_m3_day[i]);
    return {
      latest: last >= 0 ? m.boe_day[last] : null,
      year: year >= 0 ? pctChange(m.boe_day[last], m.boe_day[year]) : null,
      avg: recent.length ? boe / recent.reduce((t, [, days]) => t + days, 0) : null,
      perWell: last >= 0 && m.wells_reporting[last] ? m.boe_day[last] / m.wells_reporting[last] : null,
      liquids: boe > 0 ? (liquids / boe) * 100 : null,
      cut: water + liquids / BBL_PER_M3 > 0 ? (water / (water + liquids / BBL_PER_M3)) * 100 : null,
      wells: o.d.wells, reporting: last >= 0 ? m.wells_reporting[last] : null
    };
  });
  const pct = v => (v == null ? "—" : `${v.toFixed(v < 10 ? 1 : 0)}%`);
  const change = v => (v == null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(1)}%`);
  const at = last >= 0 ? monthLabel(months[last]) : "";
  const rows = [
    [`Production · ${at}`, "boe/day", f => num(f.latest)], ["vs a year earlier", null, f => change(f.year)],
    ["Last 12 months", "average boe/day", f => num(f.avg)], [`Per reporting well · ${at}`, "boe/day", f => num(f.perWell, 1)],
    ...(ops.some(o => anyValue(o.m.oil_bbl_day) || anyValue(o.m.cond_bbl_day))
      ? [["Liquids share", "of boe, last 12 months", f => pct(f.liquids)]] : []),
    ...(ops.some(o => anyValue(o.m.water_m3_day)) ? [["Water cut", "of liquids, last 12 months", f => pct(f.cut)]] : []),
    ["Wells on the map", null, f => num(f.wells)], [`Wells reporting · ${at}`, null, f => num(f.reporting)]
  ];
  // one section per operator; `size` = its rows (an operator with none has no section there)
  const each = (title, page, size, render) => ops.map(o => ({ title: `${title} · ${o.name}`, page, size: size(o),
                                                              render: onOpen => render(o, onOpen) }));
  return {
    sub: `${ops.map(o => o.name).join(" and ")} · the wells the map shows`,
    kpis: ops.flatMap((o, k) => [
      { key: `boe${k}`, label: `${o.name} · ${at}`, value: num(figures[k].latest), unit: "average boe/day" },
      { key: `year${k}`, label: "vs a year earlier", change: { pct: figures[k].year } }
    ]),
    charts,
    sections: [
      { title: "Side by side", render: () => (
        <table style={s.compare}>
          <thead><tr><th style={s.compareTh} />{ops.map(o => (
            <th key={o.name} style={{ ...s.compareTh, textAlign: "right" }} aria-label={o.name}>
              <span style={markStyle(o.shape, o.colour, 10)} /></th>))}</tr></thead>
          <tbody>{rows.map(([label, sub, f]) => (
            <tr key={label}>
              <td style={s.compareTd}><span style={{ display: "block" }}>{label}</span>{sub && <span style={s.subLine}>{sub}</span>}</td>
              {figures.map((fig, k) => <td key={k} style={{ ...s.compareTd, ...s.value }}>{f(fig)}</td>)}
            </tr>))}</tbody>
        </table>) },
      ...each("Wells by status", "Wells by status", o => STATUS.filter(([k]) => o.d.by_status?.[k]).length, o => <List items={STATUS.filter(([k]) => o.d.by_status?.[k]).map(([k, label, c]) => (
        <><span style={{ ...s.dot, background: c }} aria-hidden="true" /><span style={s.grow}>{label}</span>
          <span style={s.value}>{num(o.d.by_status[k])}</span></>))} />),
      ...each("Largest wells", "Largest wells", o => (o.d.top_wells || []).length, (o, onOpen) => <List rowHeight={40} items={(o.d.top_wells || []).map(([id, name, status, boe]) => (
        <><span style={s.stackCell}>
            <button type="button" style={{ ...s.link, ...s.grow }} onClick={() => onOpen("well", id)}>{name || id}</button>
            <span style={s.subLine}>{statusLabel[status] || status}</span>
          </span>
          <span style={s.value}>{num(boe, 1)} boe/day</span></>))} />),
      ...each("Formations, last 12 months", "Formations", o => (o.d.formations || []).length, o => (
        <Shares empty="No formation recorded." items={(o.d.formations || []).map(([name, share]) => ({ key: name, label: name, share }))} />))
    ]
  };
}

// The largest operators' boe/day: the top 3 in the validated colours, everyone else together as "Other"
function operatorChart(ops, m) {
  const colours = [BLUE, AQUA, ORANGE];
  const top = ops.slice(0, 3);
  const other = m.boe_day.map((v, i) => Math.max(0, v - top.reduce((t, o) => t + o.boe_day[i], 0)));
  return { key: "operators", label: "By operator", unit: "average boe/day", months: m.months, series: [
    ...top.map((o, k) => ({ key: o.operator, label: o.name, color: colours[k], values: o.boe_day })),
    ...(other.some(v => v > 0.5) ? [{ key: "other", label: "Other", color: TOTAL, values: other }] : [])] };
}

const s = {
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: "rgba(8, 12, 18, 0.66)", display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  // a fixed size: the pages fit it, nothing scrolls
  dialog: { width: "min(1180px, 100%)", height: "min(760px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: "0 18px 48px rgba(0,0,0,0.5)", display: "flex", flexDirection: "column", outline: "none", minWidth: 0,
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
  tabOn: { color: C.text, borderBottom: `2px solid ${C.gold}`, fontWeight: 600 },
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
  sectionBody: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden" },
  rows: { display: "grid", gridTemplateColumns: "auto 1fr", gap: "5px 12px", margin: 0, fontSize: 13, alignContent: "start" },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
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
  shareBar: { display: "block", height: "100%", background: BLUE, borderRadius: 5 },
  grow: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", textAlign: "left" },
  value: { color: C.text, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", minWidth: 42, textAlign: "right" },
  stackCell: { flex: 1, minWidth: 0, display: "flex", flexDirection: "column" },
  subLine: { fontSize: 12, color: C.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  dot: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  compare: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  compareTh: { padding: "4px 6px", borderBottom: `1px solid ${C.line}` },
  compareTd: { padding: "5px 6px", borderBottom: `1px solid ${C.line}`, verticalAlign: "top", color: C.textSoft },
  link: { background: "none", border: "none", color: C.cyanText, fontFamily: "inherit", fontSize: 13, textAlign: "left",
          padding: 0, cursor: "pointer", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 }
};
