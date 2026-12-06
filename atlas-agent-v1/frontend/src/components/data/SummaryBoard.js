import React, { useCallback, useMemo, useRef, useState } from "react";
import { ChartArea, ChartColumnStacked, ChartLine, Search } from "lucide-react";
import Sparkline from "./Sparkline";
import TimeSeriesChart, { monthLabel } from "./TimeSeriesChart";
import { areaStats } from "./AreasBoard";
import Icon from "../common/Icon";
import { C, R, styleIf } from "../../styles/theme";
import { whole, compact, signedPct, changeColor, changeGlyph, BLUE, ORANGE, AQUA } from "./units";

// The Operators page's Summary for an operator (BarrelTrace's company overview as the model, user 2026-12-04):
//   History (production over the months shown, split by product, asset type or area; line, area or stacked) beside
//   This month (each product's latest rate with a sparkline, MoM and YoY, the per-well figures, then the month's
//   transfers); under them Top assets (the largest facilities, by asset type, searchable), By area and By location
//   (township and range). Every split comes from /data/breakdowns (facility volumes); the products from the page's rows.
// Wide (a height given): two rows filling it, the lower panels' tables scrolling inside. Phone: stacked.

const KIND_ICONS = { line: ChartLine, area: ChartArea, stack: ChartColumnStacked };
const KIND_NAMES = { line: "Line", area: "Area", stack: "Stacked" };
const SPLITS = [["product", "Product"], ["type", "Type"], ["area", "Area"]];
const TOP_SERIES = 5;  // a split by area draws the 5 largest areas, the rest as Other
const SERIES_COLOURS = [BLUE, ORANGE, AQUA, "var(--series-4)", "var(--series-5)"];
const OTHER_COLOUR = "var(--muted)";
// each asset type keeps its colour in the chart, the chips and the table
const TYPE_COLOURS = { Thermal: "var(--series-5)", Bitumen: "var(--series-4)", Heavy: ORANGE, Crude: BLUE, Gas: AQUA,
                       Other: OTHER_COLOUR };
const TYPE_ORDER = ["Thermal", "Bitumen", "Heavy", "Crude", "Gas", "Other"];
const TOP_SHARE = 0.56;  // the upper row's share of the height on a wide screen

export default function SummaryBoard({ ctx, height, products, wellRows, unit }) {
  const [split, setSplit] = useState("product");
  const [kind, setKind] = useState("stack");
  const wide = !!height;
  const { rows, end, startAt, province, rate } = ctx;
  const months = ctx.shown.map(r => r.month);
  const sources = { type: ctx.typeRows, area: ctx.areaRows };
  const assets = useMemo(() => areaStats(ctx.assetRows, rows, end, startAt, province, rate),
    [ctx.assetRows, rows, end, startAt, province, rate]);
  const areaList = useMemo(() => areaStats(ctx.areaRows, rows, end, startAt, province, rate),
    [ctx.areaRows, rows, end, startAt, province, rate]);
  const places = useMemo(() => areaStats(ctx.locationRows, rows, end, startAt, province, rate),
    [ctx.locationRows, rows, end, startAt, province, rate]);
  // the splits offered: product always, type and area once their data is in (no data, no option)
  const splits = SPLITS.filter(([key]) => key === "product" || sources[key]?.rows?.length);
  let shownSplit = "product";
  if (splits.some(([key]) => key === split)) shownSplit = split;
  let series = products;
  if (shownSplit !== "product") series = splitSeries(sources[shownSplit], ctx.shown, province, rate, shownSplit);
  const both = new Set(areaList.list.map(a => a.province)).size > 1;

  let topHeight = 0, bottomHeight = 0;
  if (wide) {
    topHeight = Math.round((height - 12) * TOP_SHARE);
    bottomHeight = height - 12 - topHeight;
  }
  let boardStyle = s.boardPhone, topStyle = s.rowPhone, bottomStyle = s.rowPhone;
  if (wide) {
    boardStyle = { ...s.board, height };
    topStyle = { ...s.top, height: topHeight };
    bottomStyle = { ...s.bottom, height: bottomHeight };
  }
  return (
    <div style={boardStyle}>
      <div style={topStyle}>
        <section style={styleIf(s.panel, wide, s.historyPanel)} aria-label="History">
          <div style={s.head}>
            <h3 style={s.title}>History</h3>
            {splits.length > 1 && <Segmented label="Split" options={splits} value={shownSplit} onChange={setSplit} />}
            <span style={s.spacer} />
            <div style={s.mini} role="group" aria-label="Chart">
              {["line", "area", "stack"].map(k => (
                <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)} title={KIND_NAMES[k]}
                  aria-label={KIND_NAMES[k]} style={styleIf(s.miniIcon, kind === k, s.miniOn)}>
                  <Icon as={KIND_ICONS[k]} size={15} />
                </button>
              ))}
            </div>
          </div>
          <Legend series={series} />
          <Fill fixed={!wide} draw={h => (
            <TimeSeriesChart months={months} series={series} unit={unit} formatValue={whole} formatEnd={compact}
              yTitle={`Prod. (${unit})`} height={h} kind={kind} marks={ctx.marks || []} />
          )} />
        </section>
        <ThisMonth wide={wide} month={monthLabel(rows[end].month)} products={wellRows.products}
          extra={wellRows.extra} transfers={wellRows.transfers} />
      </div>
      <div style={bottomStyle}>
        <TopAssets wide={wide} stats={assets} source={ctx.assetRows} unit={unit} both={both}
          loading={ctx.areasLoading} />
        <RankPanel wide={wide} title="By area" noun="Area" stats={areaList} unit={unit} both={both}
          loading={ctx.areasLoading} onOpen={ctx.showArea} allHref="#/areas" />
        <RankPanel wide={wide} title="By location" noun="Location" stats={places} unit={unit} both={both}
          loading={ctx.areasLoading} />
      </div>
    </div>
  );
}

// The months shown summed per name (every province, or the one picked): by type every asset type in its colour; by
// area the TOP_SERIES largest in the last month shown, the rest as Other
function splitSeries(source, shown, province, rate, split) {
  const at = new Map(shown.map((r, i) => [r.month, i]));
  const byName = new Map();
  for (const [month, p, a, boe] of source.rows) {
    const i = at.get(month);
    if (i === undefined || (province !== "All" && p !== province)) continue;
    const name = source.areas[a];
    if (!byName.has(name)) byName.set(name, shown.map(() => 0));
    let value = boe;
    if (rate === "day") value = boe / shown[i].days;
    byName.get(name)[i] += value;
  }
  const last = shown.length - 1;
  if (split === "type") {
    return TYPE_ORDER.filter(t => byName.has(t) && byName.get(t).some(v => v > 0))
      .map(t => ({ key: t, label: t, color: TYPE_COLOURS[t], values: byName.get(t) }));
  }
  const ranked = [...byName.entries()].sort((a, b) => b[1][last] - a[1][last] || total(b[1]) - total(a[1]));
  const out = ranked.slice(0, TOP_SERIES).map(([name, values], k) => ({ key: name, label: name, color: SERIES_COLOURS[k], values }));
  const rest = ranked.slice(TOP_SERIES);
  if (rest.length) {
    const values = shown.map((_, i) => rest.reduce((t, [, v]) => t + v[i], 0));
    out.push({ key: "other", label: `Other (${rest.length})`, color: OTHER_COLOUR, values });
  }
  return out;
}
function total(values) {
  return values.reduce((t, v) => t + v, 0);
}

function Legend({ series }) {
  return (
    <div style={s.legend}>
      {series.map(x => (
        <span key={x.key} style={s.legendItem}>
          <span style={{ ...s.swatch, background: x.color }} />{x.label}
        </span>
      ))}
    </div>
  );
}

// A box as tall as its flex share (`draw(height)`); a fixed 260 px on a phone
function Fill({ fixed, draw }) {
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

function Segmented({ label, options, value, onChange }) {
  return (
    <div style={s.mini} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          style={styleIf(s.miniBtn, value === key, s.miniOn)}>{text}</button>
      ))}
    </div>
  );
}

// This month: one line per figure (name, sparkline, value and unit, MoM, YoY), then the month's transfers
function ThisMonth({ wide, month, products, extra, transfers }) {
  return (
    <aside style={styleIf(s.panel, wide, s.monthPanel)} aria-label="This month">
      <div style={s.head}>
        <h3 style={s.title}>This month</h3>
        <span style={s.spacer} />
        <span style={s.note}>{month}</span>
      </div>
      <div style={styleIf(s.monthBody, wide, s.scrollY)}>
        <div style={s.tableWrap}>
        <table className="atlas-table" style={s.table}>
          <thead>
            <tr>
              <th style={s.th} />
              <th style={s.th} aria-label="Trend" />
              <th style={s.thNum}>Value</th>
              <th style={s.thNum}>MoM</th>
              <th style={s.thNum}>YoY</th>
            </tr>
          </thead>
          <tbody>
            {[...products, ...extra].map(r => (
              <tr key={r.key}>
                <td style={s.tdName}>{r.label}</td>
                <td style={s.tdSpark}>{r.trend && <Sparkline values={r.trend} width={52} height={18} zero={false} />}</td>
                <td style={s.tdNum}>{r.value ?? "—"} <span style={s.unit}>{r.unit}</span></td>
                <td style={s.tdNum}><Change pct={r.mom} upIsGood={r.upIsGood} /></td>
                <td style={s.tdNum}><Change pct={r.yoy} upIsGood={r.upIsGood} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
        {transfers.rows.length > 0 && (
          <div style={s.transfers}>
            <div style={s.subHead}><span>Transfers</span><span style={s.note}>{transfers.month}</span></div>
            {transfers.rows.map(t => (
              <div key={t.key} style={s.transfer}>
                <span style={s.transferName} title={t.text}>{t.label}</span>
                <span style={s.unit}>{t.facilities} fac.</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </aside>
  );
}

function Change({ pct, upIsGood = true }) {
  if (pct == null) return <span style={s.dash}>—</span>;
  const color = changeColor(pct, upIsGood);
  return (
    <span style={{ ...s.change, ...(color && { color }) }}>
      <span aria-hidden="true" style={s.glyph}>{changeGlyph(pct)}</span>{signedPct(pct)}
    </span>
  );
}

// Top assets: the largest facilities, filtered by asset type (chips, only the types present) and by name
function TopAssets({ wide, stats, source, unit, both, loading }) {
  const [type, setType] = useState("All");
  const [query, setQuery] = useState("");
  const facts = useMemo(() => {
    const out = new Map();
    if (!source) return out;
    source.areas.forEach((name, i) => out.set(name, { type: source.types?.[i] || "Other", wells: source.wells?.[i] }));
    return out;
  }, [source]);
  const present = TYPE_ORDER.filter(t => stats.list.some(a => facts.get(a.name)?.type === t));
  let shownType = "All";
  if (present.includes(type)) shownType = type;
  const words = query.trim().toLowerCase();
  const list = stats.list.filter(a => (shownType === "All" || facts.get(a.name)?.type === shownType)
    && (!words || a.name.toLowerCase().includes(words)));
  const withWells = stats.list.some(a => facts.get(a.name)?.wells != null);
  const typeChips = [["All", "All"], ...present.map(t => [t, t])];
  return (
    <section style={styleIf(s.panel, wide, s.rankPanel)} aria-label="Top assets">
      <div style={s.head}>
        <h3 style={s.title}>Top assets</h3>
        <span style={s.note}>{stats.list.length}</span>
        <a href="#/facilities" style={s.allLink}>All ›</a>
        <span style={s.spacer} />
        <label style={s.search}>
          <Icon as={Search} size={13} />
          <input style={s.searchInput} value={query} onChange={e => setQuery(e.target.value)} placeholder="Filter"
            aria-label="Filter assets" />
        </label>
      </div>
      {present.length > 1 && (
        <div style={s.chips} role="group" aria-label="Asset type">
          {typeChips.map(([key, text]) => (
            <button key={key} type="button" aria-pressed={shownType === key} onClick={() => setType(key)}
              style={styleIf(s.chip, shownType === key, s.chipOn)}>
              {key !== "All" && <span style={{ ...s.dot, background: TYPE_COLOURS[key] }} />}{text}
            </button>
          ))}
        </div>
      )}
      <RankTable wide={wide} list={list} unit={unit} both={both} noun="Asset" loading={loading}
        dot={a => TYPE_COLOURS[facts.get(a.name)?.type || "Other"]}
        wells={withWells && (a => facts.get(a.name)?.wells)} />
    </section>
  );
}

// allHref: the cross-operator page with every operator's rows (By area: the Areas page)
function RankPanel({ wide, title, noun, stats, unit, both, loading, onOpen, allHref }) {
  return (
    <section style={styleIf(s.panel, wide, s.rankPanel)} aria-label={title}>
      <div style={s.head}>
        <h3 style={s.title}>{title}</h3>
        <span style={s.note}>{stats.list.length}</span>
        {allHref && <a href={allHref} style={s.allLink}>All ›</a>}
      </div>
      <RankTable wide={wide} list={stats.list} unit={unit} both={both} noun={noun} loading={loading}
        onOpen={onOpen} />
    </section>
  );
}

const PHONE_ROWS = 10;  // a phone lists the first 10 of a ranked table

// name (a dot and the province when given), 24-month sparkline, latest, share, YoY, linked wells (MoM is on the Areas view)
function RankTable({ wide, list, unit, both, noun, loading, dot, wells, onOpen }) {
  if (!list.length) {
    let text = "None in range.";
    if (loading) text = "Loading…";
    return <div style={s.empty}>{text}</div>;
  }
  let rows = list;
  if (!wide) rows = list.slice(0, PHONE_ROWS);
  return (
    <div style={styleIf(s.tableWrap, wide, s.scrollY)}>
      <table className="atlas-table" style={s.rankTable}>
        <colgroup>
          <col />
          <col style={{ width: 56 }} />
          <col style={{ width: 66 }} />
          <col style={{ width: 50 }} />
          <col style={{ width: 66 }} />
          {wells && <col style={{ width: 48 }} />}
        </colgroup>
        <thead>
          <tr>
            <th style={s.th}>{noun}</th>
            <th style={s.th}>24 mo</th>
            <th style={s.thNum}>{unit}</th>
            <th style={s.thNum}>Share</th>
            <th style={s.thNum}>YoY</th>
            {wells && <th style={s.thNum}>Wells</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map(a => (
            <tr key={a.key} style={styleIf(s.row, !!onOpen, s.rowLink)} onClick={() => onOpen && onOpen(a)}>
              <td style={s.tdRankName}>
                <span style={s.nameCell}>
                  {dot && <span style={{ ...s.dot, background: dot(a) }} />}
                  <span style={s.name} title={a.name}>{a.name}</span>
                  {both && <span style={s.prov}>{a.province}</span>}
                </span>
              </td>
              <td style={s.tdSpark}><Sparkline values={a.values} width={48} height={18} zero={false} /></td>
              <td style={s.tdNum}>{whole(a.latest)}</td>
              <td style={s.tdShare}>{a.share.toFixed(1)}%</td>
              <td style={s.tdNum}><Change pct={a.yoy} /></td>
              {wells && <td style={s.tdNum}>{formatWells(wells(a))}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function formatWells(n) {
  if (n == null) return "—";
  return whole(n);
}

const s = {
  board: { display: "flex", flexDirection: "column", gap: 12, minHeight: 0 },
  boardPhone: { display: "flex", flexDirection: "column", gap: 12 },
  top: { display: "flex", gap: 12, minHeight: 0 },
  bottom: { display: "grid", gridTemplateColumns: "minmax(0, 1.35fr) minmax(0, 1fr) minmax(0, 1fr)", gap: 12, minHeight: 0 },
  rowPhone: { display: "flex", flexDirection: "column", gap: 12 },
  panel: { display: "flex", flexDirection: "column", gap: 8, padding: "12px 14px", background: C.surface,
           border: `1px solid ${C.line}`, borderRadius: R.panel, minWidth: 0, boxSizing: "border-box" },
  historyPanel: { flex: 1, minHeight: 0 },
  monthPanel: { flex: "0 0 440px", minHeight: 0 },
  rankPanel: { minHeight: 0 },
  head: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", flex: "none" },
  title: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text },
  note: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" },
  spacer: { flex: 1 },
  allLink: { fontSize: 12, fontWeight: 500, color: C.link, textDecoration: "none" },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 14px", fontSize: 12, color: C.textSoft, flex: "none" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6 },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  fill: { flex: 1, minHeight: 0 },
  mini: { display: "inline-flex", gap: 2, padding: 2, border: `1px solid ${C.line}`, borderRadius: R.control },
  miniBtn: { padding: "3px 9px", border: "none", borderRadius: 4, background: "none", color: C.textSoft, fontSize: 12.5,
             fontWeight: 500, fontFamily: "inherit", cursor: "pointer" },
  miniIcon: { display: "inline-flex", padding: "3px 6px", border: "none", borderRadius: 4, background: "none",
              color: C.textSoft, cursor: "pointer" },
  miniOn: { background: C.raised, color: C.text },
  scrollY: { flex: 1, minHeight: 0, overflow: "auto" },
  monthBody: { display: "flex", flexDirection: "column", gap: 10 },
  tableWrap: { overflowX: "auto" },
  rankTable: { width: "100%", tableLayout: "fixed", borderCollapse: "collapse", fontSize: 12.5,
               fontVariantNumeric: "tabular-nums" },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 12.5, fontVariantNumeric: "tabular-nums" },
  th: { position: "sticky", top: 0, zIndex: 1, textAlign: "left", fontWeight: 500, fontSize: 12, padding: "5px 4px",
        whiteSpace: "nowrap" },
  thNum: { position: "sticky", top: 0, zIndex: 1, textAlign: "right", fontWeight: 500, fontSize: 12, padding: "5px 4px",
           whiteSpace: "nowrap" },
  row: { borderTop: `1px solid ${C.line}` },
  rowLink: { cursor: "pointer" },
  tdName: { padding: "5px 4px", color: C.text, fontWeight: 500, maxWidth: 170 },
  // a ranked table's figures have fixed widths (its colgroup); the name takes the rest and is cut with "…"
  tdRankName: { padding: "5px 4px", color: C.text, fontWeight: 500, overflow: "hidden" },
  nameCell: { display: "flex", alignItems: "center", gap: 6, minWidth: 0 },
  name: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  prov: { fontSize: 11, color: C.muted, flex: "none" },
  dot: { width: 8, height: 8, borderRadius: 2, flex: "none", display: "inline-block" },
  tdSpark: { padding: "3px 4px", width: 52 },
  tdNum: { padding: "5px 4px", textAlign: "right", whiteSpace: "nowrap", color: C.text },
  tdShare: { padding: "5px 4px", textAlign: "right", whiteSpace: "nowrap", color: C.textSoft },
  unit: { fontSize: 11.5, color: C.muted, fontWeight: 400 },
  change: { fontWeight: 500 },
  glyph: { fontSize: 9, marginRight: 2 },
  dash: { color: C.muted },
  transfers: { display: "flex", flexDirection: "column", gap: 4, borderTop: `1px solid ${C.line}`, paddingTop: 8 },
  subHead: { display: "flex", justifyContent: "space-between", fontSize: 13, fontWeight: 600, color: C.text },
  transfer: { display: "flex", justifyContent: "space-between", gap: 10, fontSize: 12.5, color: C.textSoft },
  transferName: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  chips: { display: "flex", flexWrap: "wrap", gap: 4, flex: "none" },
  chip: { display: "inline-flex", alignItems: "center", gap: 4, padding: "1px 6px", border: `1px solid ${C.line}`,
          borderRadius: R.chip, background: "none", color: C.textSoft, fontSize: 11.5, fontFamily: "inherit",
          cursor: "pointer" },
  chipOn: { background: C.raised, color: C.text, border: `1px solid ${C.line}` },
  search: { display: "inline-flex", alignItems: "center", gap: 5, padding: "2px 8px", border: `1px solid ${C.line}`,
            borderRadius: R.control, color: C.muted, background: C.input },
  searchInput: { width: 90, border: "none", outline: "none", background: "none", color: C.text, fontSize: 12.5,
                 fontFamily: "inherit" },
  empty: { fontSize: 12.5, color: C.muted, padding: "8px 2px" }
};
