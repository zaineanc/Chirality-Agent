import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, MapPin } from "lucide-react";
import Button from "../common/Button";
import DownloadIcon from "../common/DownloadIcon";
import Icon from "../common/Icon";
import StatTiles from "../data/StatTiles";
import TimeSeriesChart from "../data/TimeSeriesChart";
import { fileName } from "../data/DataTable";
import { whole, compact, pctChange, BLUE, ORANGE, AQUA } from "../data/units";
import { getIndustryArea } from "../../api/client";
import { C, R, ui } from "../../styles/theme";
import RankedTable, { ChangeText, OperatorName, saveTable } from "./RankedTable";
import { atRate, monthBefore } from "./areaRates";

// One area on the Areas page: its figures, production by operator over the months (the TOP_SERIES largest in the
// latest month stacked, the rest as Other), its operators and its largest facilities; Show on map when the area is a
// field the map can pick. Opened from the list in the same frame ("‹ Areas" goes back).
const TOP_SERIES = 5;
const SERIES_COLOURS = [BLUE, ORANGE, AQUA, "var(--series-4)", "var(--series-5)"];
const OTHER_COLOUR = "var(--muted)";

export default function AreaDetail({ area, rate, unit, wide, dataVersion, onBack, onOperator, onShowOnMap }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    getIndustryArea({ name: area.name, province: area.province })
      .then(d => { if (live) setData(d); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [area.name, area.province, dataVersion]);

  const view = useMemo(() => data && areaView(data, rate), [data, rate]);

  let body = <div style={ui.muted}>Loading…</div>;
  if (error) body = <div style={ui.alert}>{error}</div>;
  if (view) body = <Body view={view} data={data} unit={unit} wide={wide} onOperator={onOperator} />;
  return (
    <div style={wideOr(wide, s.page, s.pagePhone)}>
      <div style={s.head}>
        <button type="button" style={ui.linkBtn} onClick={onBack}><Icon as={ChevronLeft} />Areas</button>
        <h2 style={s.name}>{area.name}</h2>
        <span style={s.prov}>{area.province}</span>
        <span style={s.spacer} />
        {data?.map && onShowOnMap && (
          <Button variant="secondary" style={s.button}
            onClick={() => onShowOnMap({ targets: [], province: area.province, area: data.name })}>
            <Icon as={MapPin} />Map
          </Button>
        )}
      </div>
      {body}
    </div>
  );
}

function wideOr(wide, wideStyle, phoneStyle) {
  if (wide) return wideStyle;
  return phoneStyle;
}

// The area's months at the rate shown: its total, each operator's (with MoM, YoY and share) and its facilities'
function areaView(data, rate) {
  const months = data.months;
  const last = months.length - 1;
  const at = values => values.map((v, i) => atRate(v, months[i], rate));
  const operators = data.operators.map((o, k) => {
    const values = at(o.values);
    return { key: o.name, rank: k + 1, name: o.name, target: o.target, values, facilities: o.facilities,
             latest: values[last], mom: changeAt(values, last, 1), yoy: changeAt(values, last, 12) };
  });
  const total = months.map((_, i) => operators.reduce((t, o) => t + o.values[i], 0));
  const latest = total[last];
  for (const o of operators) {
    o.share = 0;
    if (latest > 0) o.share = (Math.max(0, o.latest) / latest) * 100;
  }
  const producing = operators.filter(o => o.latest > 0);
  const prevMonth = monthBefore(data.latest, 1), yearMonth = monthBefore(data.latest, 12);
  const facilities = data.facilities.map((f, k) => {
    const now = atRate(f.latest, data.latest, rate);
    let prev = null, year = null;
    if (f.prev != null) prev = atRate(f.prev, prevMonth, rate);
    if (f.year != null) year = atRate(f.year, yearMonth, rate);
    return { ...f, key: f.id, rank: k + 1, now, mom: changeOf(now, prev), yoy: changeOf(now, year) };
  });
  return { months, operators, producing, facilities, total, latest,
           mom: changeAt(total, last, 1), yoy: changeAt(total, last, 12),
           reporting: operators.reduce((t, o) => t + o.facilities, 0) };
}

// the change in % from `back` months before i; none before the area's first month or from a zero month
function changeAt(values, i, back) {
  if (i - back < 0) return null;
  return changeOf(values[i], values[i - back]);
}
function changeOf(a, b) {
  if (a == null || !b) return null;
  return pctChange(a, b);
}

function Body({ view, data, unit, wide, onOperator }) {
  const top = view.operators.slice(0, TOP_SERIES);
  const series = top.map((o, k) => ({ key: o.key, label: o.name, color: SERIES_COLOURS[k], values: o.values }));
  const rest = view.operators.slice(TOP_SERIES);
  if (rest.length) {
    const values = view.months.map((_, i) => rest.reduce((t, o) => t + o.values[i], 0));
    series.push({ key: "other", label: `Other (${rest.length})`, color: OTHER_COLOUR, values });
  }
  const operatorColumns = [
    { key: "name", label: "Operator", csv: o => o.name,
      render: o => <OperatorName name={o.name} target={o.target} onOperator={onOperator} /> },
    { key: "rate", label: unit, num: true, width: 96, sort: o => o.latest, csv: o => Math.round(o.latest),
      render: o => whole(o.latest) },
    { key: "share", label: "Share", num: true, width: 64, sort: o => o.share, csv: o => o.share.toFixed(1),
      csvLabel: "Share (%)", render: o => `${o.share.toFixed(1)}%` },
    { key: "mom", optional: true, label: "MoM", num: true, width: 74, sort: o => o.mom, csv: o => roundPct(o.mom), csvLabel: "MoM (%)",
      render: o => <ChangeText pct={o.mom} /> },
    { key: "yoy", label: "YoY", num: true, width: 74, sort: o => o.yoy, csv: o => roundPct(o.yoy), csvLabel: "YoY (%)",
      render: o => <ChangeText pct={o.yoy} /> },
    { key: "fac", optional: true, label: "Fac.", num: true, width: 48, sort: o => o.facilities, csv: o => o.facilities,
      render: o => o.facilities || "—" }
  ];
  const facilityColumns = [
    { key: "label", label: "Facility", csv: f => f.label, render: f => <span title={`${f.label} · ${f.id}`}>{f.label}</span> },
    { key: "id", optional: true, label: "ID", width: 112, csv: f => f.id, render: f => f.id },
    { key: "type", optional: true, label: "Type", width: 190, csv: f => f.type, render: f => f.type || "—" },
    { key: "operator", label: "Operator", csv: f => f.operator,
      render: f => <OperatorName name={f.operator} target={f.target} onOperator={onOperator} /> },
    { key: "location", optional: true, label: "Location", width: 130, csv: f => f.location, render: f => f.location || "—" },
    { key: "wells", label: "Wells", num: true, width: 56, sort: f => f.wells, csv: f => f.wells, render: f => f.wells ?? "—" },
    { key: "rate", label: unit, num: true, width: 96, sort: f => f.now, csv: f => Math.round(f.now), render: f => whole(f.now) },
    { key: "mom", optional: true, label: "MoM", num: true, width: 74, sort: f => f.mom, csv: f => roundPct(f.mom), csvLabel: "MoM (%)",
      render: f => <ChangeText pct={f.mom} /> },
    { key: "yoy", label: "YoY", num: true, width: 74, sort: f => f.yoy, csv: f => roundPct(f.yoy), csvLabel: "YoY (%)",
      render: f => <ChangeText pct={f.yoy} /> }
  ];
  const file = part => fileName("area", data.name, data.province, part, data.latest);
  const tiles = [
    { key: "rate", label: "Prod.", value: whole(view.latest), sub: unit },
    { key: "mom", label: "MoM", change: { pct: view.mom } },
    { key: "yoy", label: "YoY", change: { pct: view.yoy } },
    { key: "ops", label: "Operators", value: whole(view.producing.length) },
    { key: "fac", label: "Fac.", value: whole(view.reporting) },
    { key: "top", label: "Top op.", value: view.producing[0]?.name, text: true,
      sub: topSub(view.producing[0]) }
  ];
  return (
    <>
      <StatTiles segmented tiles={tiles} />
      <div style={wideOr(wide, s.upper, s.stack)}>
        <section style={wideOr(wide, { ...s.panel, ...s.chartPanel }, s.panel)} aria-label="By operator">
          <div style={s.panelHead}><h3 style={s.title}>By operator</h3></div>
          <Legend series={series} />
          <Fill fixed={!wide} draw={h => (
            <TimeSeriesChart months={view.months} series={series} unit={unit} formatValue={whole} formatEnd={compact}
              yTitle={`Prod. (${unit})`} height={h} kind="stack" />
          )} />
        </section>
        <section style={wideOr(wide, { ...s.panel, ...s.sidePanel }, s.panel)} aria-label="Operators">
          <PanelHead title="Operators" count={view.operators.length.toLocaleString()}
            onSave={() => saveTable(file("operators"), operatorColumns, view.operators)} />
          <RankedTable columns={operatorColumns} rows={view.operators} fill={wide} step={wideOr(wide, 200, 15)} />
        </section>
      </div>
      <section style={wideOr(wide, { ...s.panel, ...s.lower }, s.panel)} aria-label="Facilities">
        <PanelHead title="Facilities" count={view.facilities.length.toLocaleString()}
          onSave={() => saveTable(file("facilities"), facilityColumns, view.facilities)} />
        <RankedTable columns={facilityColumns} rows={view.facilities} fill={wide} step={wideOr(wide, 200, 15)} />
      </section>
    </>
  );
}

function roundPct(pct) {
  if (pct == null) return null;
  return pct.toFixed(1);
}
function topSub(o) {
  if (!o) return undefined;
  return `${o.share.toFixed(0)}% share`;
}

export function PanelHead({ title, count, onSave }) {
  return (
    <div style={s.panelHead}>
      <h3 style={s.title}>{title}</h3>
      {count != null && <span style={s.count}>{count}</span>}
      <span style={s.spacer} />
      {onSave && (
        <Button variant="secondary" style={s.csv} onClick={onSave}><DownloadIcon />CSV</Button>
      )}
    </div>
  );
}

function Legend({ series }) {
  return (
    <div style={s.legend}>
      {series.map(x => (
        <span key={x.key} style={s.legendItem} title={x.label}>
          <span style={{ ...s.swatch, background: x.color }} /><span style={s.legendText}>{x.label}</span>
        </span>
      ))}
    </div>
  );
}

// A box as tall as its flex share (`draw(height)`); a fixed 260 px on a phone
export function Fill({ fixed, draw }) {
  const [boxHeight, setBoxHeight] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBoxHeight(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  if (fixed) return draw(260);
  return <div ref={ref} style={s.fill}>{boxHeight > 100 && draw(boxHeight)}</div>;
}

export const panelStyle = { display: "flex", flexDirection: "column", gap: 8, padding: "12px 14px", background: C.surface,
                            border: `1px solid ${C.line}`, borderRadius: R.panel, minWidth: 0, boxSizing: "border-box" };

const s = {
  page: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  head: { display: "flex", alignItems: "baseline", gap: 12, flexWrap: "wrap", flex: "none" },
  name: { margin: 0, fontSize: 18, fontWeight: 600, color: C.text },
  prov: { fontSize: 12.5, color: C.muted },
  spacer: { flex: 1 },
  button: { padding: "5px 12px" },
  upper: { flex: "1 1 55%", minHeight: 0, display: "flex", gap: 12 },
  stack: { display: "flex", flexDirection: "column", gap: 12 },
  panel: panelStyle,
  chartPanel: { flex: "1 1 50%", minHeight: 0 },
  sidePanel: { flex: "1 1 50%", minHeight: 0 },
  lower: { flex: "1 1 45%", minHeight: 0 },
  panelHead: { display: "flex", alignItems: "center", gap: 10, flex: "none", minHeight: 28 },
  title: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text },
  count: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" },
  csv: { padding: "3px 10px", fontSize: 12.5 },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 14px", fontSize: 12, color: C.textSoft, flex: "none" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, maxWidth: 240, minWidth: 0 },
  legendText: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  fill: { flex: 1, minHeight: 0 }
};
