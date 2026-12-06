import React, { useCallback, useRef, useState } from "react";
import Sparkline from "./Sparkline";
import TimeSeriesChart from "./TimeSeriesChart";
import { C, R, tint, styleIf } from "../../styles/theme";
import { whole, signed, signedPct, pctChange, changeColor, changeGlyph, BLUE, ORANGE, AQUA } from "./units";

// The Operators page's Areas view (BarrelTrace's area pages as the model, user 2026-12-04): every area the operator
// produced from (Alberta field, Saskatchewan pool, else township-range; from facility volumes) ranked by its latest
// month, with a sparkline over up to 24 months, MoM, YoY, its share and its reporting facilities; beside it, Movers
// (the largest gains and declines against the same month a year earlier) and the top 5 areas over the months shown.

const SPARK_MONTHS = 24;
const MOVERS = 5;   // gains and declines listed in Movers
const TOP_LINES = 5;
const TOP_COLOURS = [BLUE, ORANGE, AQUA, "var(--series-4)", "var(--series-5)"];  // as the Areas pie had them

// Each area's months up to the last one shown (`end`, an index into rows): its latest rate, the month before, the same
// month a year earlier, a sparkline over up to 24 months, the facilities reporting in the latest month; plus the
// months shown, for the top 5 chart. rows: the page's months (with their days); areaRows: /data/breakdowns' area split ({ areas, rows:
// [month, province, area index, boe in the month, facilities] }). Rates: avg boe/d (the month's boe ÷ its days) or boe/mo.
export function areaStats(areaRows, rows, end, startAt, province, rate) {
  if (!areaRows || !rows.length) return { list: [], total: 0 };
  const first = Math.max(0, end - SPARK_MONTHS + 1);
  const window = rows.slice(first, end + 1);
  const at = new Map(window.map((r, i) => [r.month, i]));
  const last = window.length - 1;
  const byKey = new Map();
  for (const [month, p, a, boe, facilities] of areaRows.rows) {
    const i = at.get(month);
    if (i === undefined || (province !== "All" && p !== province)) continue;
    const key = `${areaRows.areas[a]}|${p}`;
    let area = byKey.get(key);
    if (!area) {
      area = { key, name: areaRows.areas[a], province: p, values: window.map(() => 0), facilities: 0 };
      byKey.set(key, area);
    }
    let value = boe;
    if (rate === "day") value = boe / window[i].days;
    area.values[i] += value;
    if (i === last) area.facilities = facilities;
  }
  const list = [...byKey.values()].filter(a => a.values.some(v => v > 0));
  let total = 0;
  for (const a of list) {
    a.latest = a.values[last];
    a.prev = valueAt(a.values, last - 1);
    a.year = valueAt(a.values, last - 12);
    a.mom = changeOf(a.latest, a.prev);
    a.yoy = changeOf(a.latest, a.year);
    if (a.year != null) a.delta = a.latest - a.year;
    a.shownValues = a.values.slice(Math.max(0, startAt - first));
    total += Math.max(0, a.latest);
  }
  for (const a of list) {
    a.share = 0;
    if (total > 0) a.share = (Math.max(0, a.latest) / total) * 100;
  }
  list.sort((a, b) => b.latest - a.latest || sum(b.values) - sum(a.values));
  list.forEach((a, k) => { a.rank = k + 1; });
  const moved = list.filter(a => a.delta != null && a.delta !== 0);
  const gains = moved.filter(a => a.delta > 0).sort((a, b) => b.delta - a.delta).slice(0, MOVERS);
  const declines = moved.filter(a => a.delta < 0).sort((a, b) => a.delta - b.delta).slice(0, MOVERS);
  return { list, total, gains, declines, months: window.slice(Math.max(0, startAt - first)).map(r => r.month),
           latestMonth: window[last].month };
}

// values[i], or null outside the months kept
function valueAt(values, i) {
  if (i < 0 || i >= values.length) return null;
  return values[i];
}
// the change in % from b to a; none from a zero month
function changeOf(a, b) {
  if (a == null || !b) return null;
  return pctChange(a, b);
}
function sum(values) {
  return values.reduce((t, v) => t + v, 0);
}

// The table's sortable columns: what each sorts by (largest first; a second click the other way)
const SORTS = {
  rate: a => a.latest, mom: a => a.mom, yoy: a => a.yoy, share: a => a.share, fac: a => a.facilities
};

// noun: what a row is ("Area", or "Facility" for the operator's largest facilities, which leave out the Fac. column:
// a facility is always one)
export default function AreasBoard({ stats, unit, height, both, onOpen, noun = "Area" }) {
  const perFacility = noun === "Facility";
  const plural = `${noun.toLowerCase().replace(/y$/, "ie")}s`;
  const [sort, setSort] = useState({ key: "rate", dir: -1 });
  const wide = !!height;
  const rows = [...stats.list];
  if (sort.key !== "rate" || sort.dir !== -1) {
    const of = SORTS[sort.key];
    rows.sort((a, b) => {
      const x = of(a), y = of(b);
      if (x == null && y == null) return 0;
      if (x == null) return 1;   // blanks last either way
      if (y == null) return -1;
      return (x - y) * sort.dir;  // dir -1: largest first
    });
  }
  const sortBy = key => {
    if (sort.key === key) setSort({ key, dir: -sort.dir });
    else setSort({ key, dir: -1 });
  };
  const topShare = Math.max(...stats.list.map(a => a.share), 1);
  const sparkMonths = stats.list[0]?.values.length || 0;  // the sparklines' months (up to 24, to the last one shown)
  let boardStyle = s.boardPhone;
  if (wide) boardStyle = { ...s.board, height };
  return (
    <div style={boardStyle}>
      <section style={styleIf(s.panel, wide, s.tablePanel)} aria-label={`All ${plural}`}>
        <h3 style={s.title}>All {plural} <span style={s.titleNote}>{stats.list.length} · {unit}</span></h3>
        <div style={styleIf(s.tableWrap, wide, s.tableScroll)}>
          <table className="atlas-table" style={s.table}>
            <thead>
              <tr>
                <th style={s.thNum}>#</th>
                <th style={s.th}>{noun}</th>
                <th style={s.th}>{sparkMonths} mo</th>
                <SortHead label={unit} k="rate" sort={sort} onSort={sortBy} />
                <SortHead label="MoM" k="mom" sort={sort} onSort={sortBy} />
                <SortHead label="YoY" k="yoy" sort={sort} onSort={sortBy} />
                <SortHead label="Share" k="share" sort={sort} onSort={sortBy} />
                {!perFacility && <SortHead label="Fac." k="fac" sort={sort} onSort={sortBy} />}
              </tr>
            </thead>
            <tbody>
              {rows.map(a => (
                <tr key={a.key} style={styleIf(s.row, !!onOpen, s.rowLink)} onClick={() => onOpen && onOpen(a)}
                  title={openTitle(onOpen, a)}>
                  <td style={s.tdRank}>{a.rank}</td>
                  <td style={s.tdName}>
                    <span style={s.name}>{a.name}</span>
                    {both && <span style={s.prov}>{a.province}</span>}
                  </td>
                  <td style={s.tdSpark}><Sparkline values={a.values} width={88} height={20} zero={false} /></td>
                  <td style={s.tdNum}>{whole(a.latest)}</td>
                  <td style={s.tdNum}><ChangeText pct={a.mom} /></td>
                  <td style={s.tdNum}><ChangeText pct={a.yoy} /></td>
                  <td style={s.tdShare}>
                    <span style={s.shareTrack} aria-hidden="true">
                      <span style={{ ...s.shareBar, width: `${(a.share / topShare) * 100}%` }} />
                    </span>
                    <span style={s.shareText}>{a.share.toFixed(1)}%</span>
                  </td>
                  {!perFacility && <td style={s.tdNum}>{factText(a.facilities)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <aside style={styleIf(s.panel, wide, s.sidePanel)} aria-label="Movers">
        {stats.months.length > 1 && <TopAreas stats={stats} unit={unit} fixed={!wide} both={both} />}
        <h3 style={s.title}>Movers <span style={s.titleNote}>YoY · {unit}</span></h3>
        <div style={styleIf(s.moversList, wide, s.moversScroll)}>
          <Movers label="Gains" items={stats.gains} />
          <Movers label="Declines" items={stats.declines} />
        </div>
      </aside>
    </div>
  );
}

// a row's tooltip: what a click does, when it can
function openTitle(onOpen, a) {
  if (!onOpen) return undefined;
  return `Show ${a.name} on the map`;
}
// the facilities reporting in the latest month, or a dash
function factText(n) {
  if (!n) return "—";
  return whole(n);
}

function SortHead({ label, k, sort, onSort }) {
  const on = sort.key === k;
  let arrow = "";
  if (on && sort.dir === -1) arrow = " ↓";
  if (on && sort.dir === 1) arrow = " ↑";
  let ariaSort = "none";
  if (on && sort.dir === -1) ariaSort = "descending";
  if (on && sort.dir === 1) ariaSort = "ascending";
  return (
    <th style={s.thNum} aria-sort={ariaSort}>
      <button type="button" style={styleIf(s.sortBtn, on, s.sortOn)} onClick={() => onSort(k)}>{label}{arrow}</button>
    </th>
  );
}

// A change in %, green or red, with its arrow; a dash when there is none
function ChangeText({ pct }) {
  if (pct == null) return <span style={s.none}>—</span>;
  const color = changeColor(pct, true);
  return (
    <span style={{ ...s.change, ...(color && { color }) }}>
      <span aria-hidden="true" style={s.glyph}>{changeGlyph(pct)}</span>{signedPct(pct)}
    </span>
  );
}

function Movers({ label, items }) {
  if (!items.length) return null;
  return (
    <div style={s.movers}>
      <div style={s.moversHead}>{label}</div>
      {items.map(a => {
        const color = changeColor(a.delta, true);
        return (
          <div key={a.key} style={s.mover}>
            <span style={s.moverName}>{a.name} <span style={s.prov}>{a.province}</span></span>
            <span style={{ ...s.moverDelta, ...(color && { color }) }}>{signed(a.delta)}</span>
            <span style={{ ...s.moverPct, ...(color && { color }) }}>{pctOrDash(a.yoy)}</span>
          </div>
        );
      })}
    </div>
  );
}
function pctOrDash(pct) {
  if (pct == null) return "new";
  return signedPct(pct);
}

// The five largest areas (in the latest month) month by month, stacked, over the months shown; on a wide screen only
// when the panel leaves room for a readable chart (TOP_MIN px), else left out
const TOP_MIN = 170;
function TopAreas({ stats, unit, fixed, both }) {
  const [box, setBox] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBox(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  const top = stats.list.slice(0, TOP_LINES);
  const series = top.map((a, k) => {
    let label = a.name;
    if (both) label = `${a.name} (${a.province})`;
    return { key: a.key, label, color: TOP_COLOURS[k], values: a.shownValues };
  });
  const block = chartHeight => (
    <>
      <div style={s.moversHead}>Top {top.length}</div>
      <div style={s.topKeys}>
        {series.map(x => <span key={x.key} style={s.topKey}><span style={{ ...s.swatch, background: x.color }} />{x.label}</span>)}
      </div>
      <TimeSeriesChart months={stats.months} series={series} unit={unit} formatValue={whole} labelEnds={false}
        yTitle={`Prod. (${unit})`} xTitle="" height={chartHeight} kind="stack" />
    </>
  );
  if (fixed) return <div style={s.topPhone}>{block(220)}</div>;
  return (
    <div ref={ref} style={s.top}>
      {box >= TOP_MIN && block(box - TOP_CHROME)}
    </div>
  );
}
const TOP_CHROME = 64;  // the block's heading, legend and padding above the chart

const s = {
  board: { display: "flex", gap: 16, minHeight: 0, minWidth: 0 },
  boardPhone: { display: "flex", flexDirection: "column", gap: 16, minWidth: 0 },
  panel: { display: "flex", flexDirection: "column", gap: 8, minWidth: 0, padding: "14px 16px", background: C.surface,
           border: `1px solid ${C.line}`, borderRadius: R.panel },
  tablePanel: { flex: 1, minHeight: 0 },
  sidePanel: { flex: "0 0 380px", minHeight: 0, overflow: "hidden" },
  title: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text },
  titleNote: { fontSize: 12, fontWeight: 400, color: C.muted, marginLeft: 6 },
  tableWrap: { overflowX: "auto", minWidth: 0 },
  tableScroll: { flex: 1, minHeight: 0, overflow: "auto" },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13, fontVariantNumeric: "tabular-nums" },
  th: { position: "sticky", top: 0, zIndex: 1, textAlign: "left", padding: "6px 8px", whiteSpace: "nowrap" },
  thNum: { position: "sticky", top: 0, zIndex: 1, textAlign: "right", padding: "6px 8px", whiteSpace: "nowrap" },
  sortBtn: { border: "none", background: "none", padding: 0, font: "inherit", color: "inherit", cursor: "pointer" },
  sortOn: { color: C.text },
  row: { borderBottom: `1px solid ${C.line}` },
  rowLink: { cursor: "pointer" },
  tdRank: { padding: "5px 8px", textAlign: "right", color: C.muted, width: 28 },
  tdName: { padding: "5px 8px", maxWidth: 220 },
  name: { fontWeight: 600, color: C.text },
  prov: { fontSize: 11, color: C.muted, marginLeft: 6 },
  tdSpark: { padding: "3px 8px", width: 96 },
  tdNum: { padding: "5px 8px", textAlign: "right", color: C.text, whiteSpace: "nowrap" },
  tdShare: { padding: "5px 8px", whiteSpace: "nowrap", width: 130 },
  shareTrack: { display: "inline-block", width: 70, height: 6, borderRadius: 3, background: C.raised, marginRight: 8,
                verticalAlign: "middle", overflow: "hidden" },
  shareBar: { display: "block", height: "100%", background: tint(C.subject, 75), borderRadius: 3 },
  shareText: { display: "inline-block", minWidth: 40, textAlign: "right", color: C.textSoft },
  change: { fontWeight: 600 },
  glyph: { fontSize: 10, marginRight: 3 },
  none: { color: C.muted },
  movers: { display: "flex", flexDirection: "column", gap: 2, paddingTop: 4, flex: "none" },
  moversHead: { fontSize: 12.5, fontWeight: 600, color: C.text, padding: "2px 0 4px" },
  mover: { display: "grid", gridTemplateColumns: "minmax(0, 1fr) auto 64px", gap: 10, alignItems: "baseline",
           fontSize: 12.5, padding: "2px 0" },
  moverName: { color: C.textSoft, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  moverDelta: { fontWeight: 600, textAlign: "right", fontVariantNumeric: "tabular-nums" },
  moverPct: { textAlign: "right", fontVariantNumeric: "tabular-nums" },
  // the top 5 chart first, with half the panel (user: its tip was cut off at the foot), then the movers under a rule
  top: { flex: "0 0 50%", minHeight: 0, display: "flex", flexDirection: "column", gap: 4,
         paddingBottom: 8, borderBottom: `1px solid ${C.line}` },
  topPhone: { display: "flex", flexDirection: "column", gap: 4, paddingBottom: 8, borderBottom: `1px solid ${C.line}` },
  moversList: { display: "flex", flexDirection: "column", gap: 8 },
  moversScroll: { flex: 1, minHeight: 0, overflowY: "auto" },
  topKeys: { display: "flex", flexWrap: "wrap", gap: "2px 10px" },
  topKey: { display: "inline-flex", alignItems: "center", gap: 5, fontSize: 11.5, color: C.textSoft, whiteSpace: "nowrap" },
  swatch: { width: 8, height: 8, borderRadius: 2, flex: "none" },
};
