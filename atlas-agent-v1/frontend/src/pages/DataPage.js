import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Card from "../components/common/Card";
import OperatorSelect from "../components/common/OperatorSelect";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import Button from "../components/common/Button";
import DownloadIcon from "../components/common/DownloadIcon";
import { monthLabel } from "../components/data/TimeSeriesChart";
import DataTable, { saveCsv, fileName } from "../components/data/DataTable";
import ViewList from "../components/data/ViewList";
import StatTiles from "../components/data/StatTiles";
import RangeBrush from "../components/data/RangeBrush";
import { VIEWS, ITEM_VIEWS, PROVINCES, areaTotals, itemTiles } from "../components/data/views";
import SearchBox from "../components/map/SearchBox";
import { itemRows } from "../utils/itemRows";
import { BBL_PER_M3, MCF_PER_E3M3, BOE_PER_E3M3, boeOf, perRate } from "../components/data/units";
import { getProduction, getAreas, getAcquisitions, getMapLayers, getMapDetail, downloadMonthly } from "../api/client";
import { namedRows } from "../utils/rows";
import { C, FONT_DISPLAY, R, ui } from "../styles/theme";
import { ChartLine, MapPin, Table2, X } from "lucide-react";
import Icon from "../components/common/Icon";
import InfoTip from "../components/common/InfoTip";

// Data overview: a target operator's monthly production and activity for its whole company group (as in the reports
// and the monthly export), on one screen that doesn't scroll. The bar on top picks the operator, province and rate; the
// list on the left picks a view (components/data/views.js), shown beside it with its KPIs, its chart (or its table) and
// the range: preset buttons and a brush over the whole series, shared by every view. On a phone the views are a row of
// tabs and the page scrolls. The search beside the operator opens one of its wells or facilities in the same views (its
// own months from /map/detail); "Show on map" then opens that point on Home.
// Every measure per day or per month. Petrinex reports monthly totals only, so per day is the month's average daily
// rate (its total ÷ its days, so months compare evenly), not a daily reading
const RATES = [["day", "Daily"], ["month", "Monthly"]];
// Range presets: how many of the latest months to show (null = all)
const RANGES = [["all", "All", null], ["36", "3-yr", 36], ["24", "2-yr", 24], ["12", "1-yr", 12], ["6", "6-mo", 6]];
const OPTIONS = { measure: "production", compare: "value", deals: "on", water: "volumes", flaring: "volumes", activity: "drilling" };
const PHONE = "(max-width: 860px)";
// The search's formats (what /map/search matches: any part of a name, licence, code or location, 2 characters or more)
const code = text => <span style={{ whiteSpace: "nowrap" }}>{text}</span>;
const SEARCH_HELP = (
  <>
    This operator's wells and fac.: 2+ characters of a name, number, code or location.
    <span style={{ display: "block", marginTop: 6 }}>Lic.: AB 7 digits ({code("0461198")}), SK 6 ({code("08D121")}),
      BC WA 5 digits ({code("22164")})</span>
    <span style={{ display: "block" }}>Fac.: {code("ABBT0047051")}, {code("SKBT0038138")}, {code("BC00025491")}</span>
    <span style={{ display: "block" }}>Location: {code("06-10-050-21W5")} (AB, SK), {code("02-08-082-19")} or
      {" "}{code("B-A077-J/094-H-06")} (BC), with zeros</span>
  </>
);
const PHONE_CHART = 320;

// The height of an element, following its size (the chart fills the room the stage leaves it)
function useHeight() {
  const [height, setHeight] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([entry]) => setHeight(Math.floor(entry.contentRect.height)));
    observer.current.observe(node);
  }, []);
  return [ref, height];
}

// onShowOnMap({ targets, province, area }): open Home's map filtered to this operator (App)
export default function DataPage({ status, dataVersion, onShowOnMap, demoTarget }) {
  const targets = useMemo(() => status?.target_operators || [], [status]);
  const phone = useMediaQuery(PHONE);
  const [target, setTarget] = useRemembered("atlas.data.operator", "");
  const [view, setView] = useRemembered("atlas.data.view", "summary");
  const [province, setProvince] = useState("All");
  const [rate, setRate] = useState("day");
  const [range, setRange] = useState({ preset: "all" });  // a preset, or {first, last} months picked with the brush
  const [opts, setOpts] = useState(OPTIONS);              // each view's own picks (what it shows)
  const [asTable, setAsTable] = useState(false);
  const [data, setData] = useState(null);
  const [areas, setAreas] = useState(null);
  const [areasLoading, setAreasLoading] = useState(false);
  const [moves, setMoves] = useState([]);  // the group's facility moves (/data/acquisitions), for the deal marks
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [exporting, setExporting] = useState(false);  // the operator's full monthly files are downloading
  const [exportError, setExportError] = useState(null);
  const [canvasRef, canvasHeight] = useHeight();
  // a well or facility of the operator opened with the search ({ kind, id, label, lat, lon }), its details, and a key
  // that empties the search box when it is closed
  const [item, setItem] = useState(null);
  const [itemDetail, setItemDetail] = useState(null);
  const [itemError, setItemError] = useState(null);
  const [searchKey, setSearchKey] = useState(0);
  const closeItem = () => { setItem(null); setSearchKey(k => k + 1); };
  useEffect(() => {
    setItemDetail(null);
    setItemError(null);
    if (!item) return;
    let current = true;
    getMapDetail(item.kind, item.id)
      .then(d => { if (current) setItemDetail(d); })
      .catch(err => { if (current) setItemError(err.message); });
    return () => { current = false; };
  }, [item, dataVersion]);
  useEffect(() => { setItem(null); }, [target]);  // another operator: back to its whole data

  useEffect(() => {  // start on the target list's first row (or the last pick, while it is still on the list)
    if (targets.length && !targets.some(t => t.name === target)) setTarget(targets[0].name);
  }, [targets, target]);  // eslint-disable-line react-hooks/exhaustive-deps
  // the guided demo shows the operator it runs as (after the check above, so it wins in the same pass)
  useEffect(() => { if (demoTarget) setTarget(demoTarget); }, [demoTarget, targets]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!target) return;
    let current = true;
    setLoading(true);
    setError(null);
    getProduction(target)
      .then(d => { if (current) { setData(d); if (!d.provinces.includes(province) && province !== "All") setProvince("All"); } })
      .catch(err => { if (current) setError(err.message); })
      .finally(() => { if (current) setLoading(false); });
    // Areas take a few seconds the first time (facility-level volumes): loaded on their own, so the page doesn't wait
    setAreas(null);
    setAreasLoading(true);
    getAreas(target)
      .then(a => { if (current) setAreas(a); })
      .catch(() => { if (current) setAreas({ areas: [], rows: [] }); })
      .finally(() => { if (current) setAreasLoading(false); });
    setMoves([]);
    getAcquisitions(target)
      .then(a => { if (current) setMoves(namedRows(a.moves)); })
      .catch(() => { if (current) setMoves([]); });
    return () => { current = false; };
  }, [target, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  // The group's wells by current status in the province picked (the map's counts, so Home shows the same numbers);
  // null while loading, {} when they couldn't be loaded
  const [wells, setWells] = useState(null);
  useEffect(() => {
    if (!target) return;
    let current = true;
    setWells(null);
    getMapLayers([target], province === "All" ? null : province)
      .then(d => { if (current) setWells(d.counts?.statuses || {}); })
      .catch(() => { if (current) setWells({}); });
    return () => { current = false; };
  }, [target, province, dataVersion]);

  const operatorRows = useMemo(() => (data?.rows || []).filter(r => r.province === province), [data, province]);
  const itemMonths = useMemo(() => itemRows(itemDetail), [itemDetail]);
  const rows = item ? itemMonths : operatorRows;
  const itemLoading = !!item && !itemDetail && !itemError;
  // The months on show: a preset (the latest N), or the months picked with the brush (kept across operators by month;
  // all of them when none of those months exist for this operator)
  const shown = useMemo(() => {
    if (range.first) {
      const picked = rows.filter(r => r.month >= range.first && r.month <= range.last);
      if (picked.length) return picked;
    }
    const count = RANGES.find(([key]) => key === range.preset)?.[2];
    return count ? rows.slice(-count) : rows;
  }, [rows, range]);
  const startAt = shown.length ? rows.indexOf(shown[0]) : 0;
  const end = shown.length ? startAt + shown.length - 1 : -1;
  const months = shown.map(r => r.month);
  const areaList = useMemo(() => areaTotals(areas, shown, province, rate), [areas, shown, province, rate]);
  // the areas ranked over every month (not just the range shown): the pie's fixed colours
  const areaRank = useMemo(() => areaTotals(areas, rows, province, rate), [areas, rows, province, rate]);
  const deals = useMemo(() => (item ? [] : province === "All" ? moves : moves.filter(r => r.get("province") === province)),
    [moves, province, item]);
  const itemName = item ? itemDetail?.name || item.label || item.id : null;

  // Every table's CSV is named operator, what, rate, province, months
  const fileFor = (what, perDayOrMonth = true) => fileName(item ? `${target} ${itemName}` : target, what, perDayOrMonth && `per_${rate}`,
    province === "All" ? null : province, months[0], months[months.length - 1]);
  const exportAll = async () => {
    setExportError(null);
    setExporting(true);
    try {
      await downloadMonthly(target);
    } catch (err) {
      setExportError(err.message);
    } finally {
      setExporting(false);
    }
  };
  // an area picked in Production by area: the map for this operator in that area's province, on that field
  const showArea = onShowOnMap && !item ? a => onShowOnMap({ targets: [target], province: a.province, area: a.name }) : null;
  const ctx = { rows, shown, startAt, end, rate, province: item ? "All" : province, opts, item: itemDetail, areaList, areaRank, areasLoading, deals, fileFor, exportAll, exporting, showArea,
                wells };
  // one well: no flaring (facilities report it); one facility: every item view
  const builders = item ? ITEM_VIEWS.filter((_, k) => item.kind === "facility" || k < 3) : VIEWS;
  // a view the operator (or item) has nothing for in any month is left out
  const views = useMemo(() => (shown.length ? builders.map(build => build(ctx)).filter(v => v.has !== false) : []),
    [rows, shown, rate, province, opts, areaList, areaRank, areasLoading, deals, exporting, target, wells, itemDetail]);  // eslint-disable-line react-hooks/exhaustive-deps
  const current = views.find(v => v.key === view) || views[0];
  const brushValues = useMemo(() => rows.map(r => perRate(boeOf(r), r.days, rate)), [rows, rate]);

  // The selected operator's whole monthly series as a CSV, from the rows already loaded (no backend call): every month
  // since 2022-01, one row for all provinces together plus one per province, volumes as Petrinex reports them and the
  // same in barrels / MMcf / boe, oldest month first
  const exportMonthly = () => {
    const all = item ? itemMonths : data?.rows || [];
    if (!all.length) return;
    const round = (v, d = 1) => (v == null ? null : Number(v.toFixed(d)));
    const header = ["month", "province", "days", "oil_m3", "oil_bbl", "condensate_m3", "condensate_bbl", "gas_e3m3",
      "gas_mmcf", "gas_boe", "total_boe", "average_boe_per_day", "liquids_share", "water_produced_m3", "water_injected_m3",
      "source_water_m3", "steam_injected_m3", "flared_e3m3", "vented_e3m3", "fuel_e3m3", "wellbores_spudded",
      "facilities_bought", "facilities_sold", "aer_releases"];
    const order = { All: 0, AB: 1, SK: 2, BC: 3 };
    const body = [...all].sort((a, b) => a.month.localeCompare(b.month) || order[a.province] - order[b.province]).map(r => [
      r.month, PROVINCES[r.province] || r.province, r.days, round(r.oil_m3), round(r.oil_m3 * BBL_PER_M3),
      round(r.condensate_m3), round(r.condensate_m3 * BBL_PER_M3), round(r.gas_e3m3), round(r.gas_e3m3 * MCF_PER_E3M3 / 1000, 3),
      round(r.gas_e3m3 * BOE_PER_E3M3), round(boeOf(r)), round(boeOf(r) / r.days), round(r.liquids_share, 4),
      round(r.water_produced_m3), round(r.water_injected_m3), round(r.source_water_m3), round(r.steam_injected_m3),
      round(r.flared_e3m3), round(r.vented_e3m3), round(r.fuel_e3m3), r.wells_spudded, r.facilities_acquired,
      r.facilities_divested, r.releases]);
    const slug = (item ? `${target} ${itemName}` : target).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    const all_months = all.map(r => r.month).sort();
    saveCsv(`${slug}_monthly_production_${all_months[0]}_${all_months[all_months.length - 1]}.csv`, [header, ...body]);
  };

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;
  if (!targets.length) {
    return <div style={ui.page}><Card title="Operators"><div style={ui.statusLine}>No target list: add
      business_context/target_operators.csv.</div></Card></div>;
  }

  const group = data?.group_name && data.group_name.toUpperCase() !== target.toUpperCase() ? `${data.group_name} · ` : "";
  const codes = data?.ba_codes?.length || 0;
  const rangeKey = range.first ? null : range.preset;
  // On a phone a chart gets a fixed height and the summary or a table its own; on a wide screen the canvas fills the stage
  const natural = phone && (asTable || current?.flow);
  const canvasStyle = phone ? { ...s.canvas, flex: "none", height: natural ? "auto" : PHONE_CHART }
    : { ...s.canvas, overflow: asTable ? "auto" : "hidden" };
  const chartHeight = phone ? (natural ? undefined : PHONE_CHART) : Math.max(160, canvasHeight);

  return (
    <div style={phone ? s.pagePhone : s.page}>
      {/* The page's picks in one bar; on a phone each is a scrolling row with no label (global.css .data-filters) */}
      <div className="data-filters" style={s.bar} role="region" aria-label="Filters">
        <div style={s.barInner}>
          <OperatorSelect targets={targets} value={target} onChange={setTarget} labelClassName="filter-label" />
          <div style={s.control}>
            <span className="filter-label" style={ui.label}>Search</span>
            <div style={s.search}>
              <SearchBox key={`${target}|${searchKey}`} target={target ? [target] : null} onChoose={setItem} />
              <InfoTip label="How to search">{SEARCH_HELP}</InfoTip>
              {item && (
                <button type="button" style={s.clearItem} onClick={closeItem} aria-label={`Back to ${target}`}
                  title={`Back to ${target}`}><Icon as={X} size={15} /></button>
              )}
            </div>
          </div>
          {data && !item && (
            // Only the provinces the operator has data in (All only when there are several)
            data.provinces.length > 1 && (
              <div style={s.control}>
                <span className="filter-label" style={ui.label}>Province</span>
                <Chips options={["All", ...["AB", "SK", "BC"].filter(p => data.provinces.includes(p))].map(p => [p, PROVINCES[p]])}
                  value={province} onChange={setProvince} />
              </div>
            )
          )}
          <div style={s.control}>
            <span className="filter-label" style={ui.label}>Rate</span>
            <div style={s.rate}>
              <Chips options={RATES} value={rate} onChange={setRate} />
              <InfoTip label="About the rate">Petrinex reports monthly totals: daily = month total ÷ days in month.</InfoTip>
            </div>
          </div>
          <div style={s.who}>
            {onShowOnMap && (
              <Button variant="secondary" style={s.exportButton} disabled={!target}
                onClick={() => onShowOnMap(item ? { targets: [target], province: itemDetail?.province || null,
                  pick: { kind: item.kind, id: item.id, lat: item.lat, lon: item.lon } }
                  : { targets: [target], province: province === "All" ? null : province })}>
                <Icon as={MapPin} />Show on map
              </Button>
            )}
            <Button variant="secondary" style={s.exportButton} onClick={exportMonthly} disabled={!data?.rows?.length}>
              <DownloadIcon />Export CSV
            </Button>
          </div>
        </div>
      </div>

      {(error || exportError || itemError) && (
        <div style={{ ...ui.alert, margin: "12px 24px 0" }}>{error || exportError || itemError}</div>
      )}
      {((!data && loading) || itemLoading) && <div style={{ ...ui.muted, padding: 24 }}>Loading…</div>}
      {item && itemDetail && !shown.length && (
        <div style={s.noProduction}>
          <StatTiles tiles={itemTiles(itemDetail)} />
          <div style={ui.statusLine}>No prod. for {itemName}.</div>
        </div>
      )}
      {!item && data && !shown.length && (
        <div style={{ ...ui.statusLine, padding: 24 }}>No data{province === "All" ? "" : ` in ${PROVINCES[province]}`}.</div>
      )}

      {current && (
        <div style={{ ...(phone ? s.bodyPhone : s.body), opacity: loading ? 0.5 : 1 }}>
          {phone ? (
            <ViewList views={views.map(v => ({ key: v.key, label: v.label }))} value={current.key} onChange={setView} horizontal />
          ) : (
            <aside style={s.rail}>
              {item ? (
                <div style={s.item}>
                  <div style={s.itemName}>{itemName}</div>
                  <div style={s.itemSub}>{item.kind === "well" ? "Well" : "Facility"} · {itemDetail?.label || item.id}</div>
                  <button type="button" style={{ ...ui.linkBtn, alignSelf: "flex-start" }} onClick={closeItem}>Back to {target}</button>
                </div>
              ) : <div style={s.whoText}>{group}{codes} BA code{codes === 1 ? "" : "s"}</div>}
              <ViewList views={views.map(v => ({ key: v.key, label: v.label, ...v.rail }))} value={current.key}
                onChange={setView} />
              <a href="#/sources" style={s.credit}>Data: Petrinex (© Government of Alberta), AER, BCER,
                Gov. of Canada</a>
            </aside>
          )}

          <section id="data-stage" role="tabpanel" aria-label={current.label} style={s.stage}>
            <div className="stage-head" style={s.stageHead}>
              <h1 style={s.title}>{current.label}</h1>
              <div className="stage-controls" style={s.headControls}>
                {(current.controls || []).map(c => (
                  <Chips key={c.key} label={c.label} options={c.options} value={c.value}
                    onChange={value => setOpts(o => ({ ...o, [c.key]: value }))} />
                ))}
              </div>
              {current.table && (
                  <div style={s.segmented} role="group" aria-label="Show as">
                    {[[false, "Chart"], [true, "Table"]].map(([table, label]) => (
                      <button key={label} type="button" aria-pressed={asTable === table} onClick={() => setAsTable(table)}
                        style={{ ...s.segment, ...ui.iconRow, ...(asTable === table ? s.segmentOn : {}) }}>
                        <Icon as={table ? Table2 : ChartLine} />{label}</button>
                    ))}
                  </div>
              )}
            </div>

            <StatTiles tiles={current.kpis} />

            {!asTable && current.legend?.length > 0 && (
              <div style={s.legend}>
                {current.legend.map(x => (
                  <span key={x.label} style={s.legendItem}><span style={x.dashed ? { ...s.lineKey, background: "none",
                    borderTop: `2px dashed ${x.color}`, height: 0 } : { ...s.lineKey, background: x.color }} />{x.label}</span>
                ))}
              </div>
            )}

            <div ref={canvasRef} style={canvasStyle}>
              {asTable && current.table ? (
                <DataTable key={current.key} collapsible={false} columns={current.table.columns} rows={current.table.rows}
                  file={current.table.file} newestFirst={current.table.newestFirst} actions={current.table.actions}
                  height={phone ? 360 : Math.max(160, canvasHeight - 96)} />
              ) : current.empty ? (
                <div style={ui.muted}>{current.empty}</div>
              ) : (canvasHeight > 0 || phone) && current.render(chartHeight)}
            </div>

            <div style={s.rangeRow}>
              <Chips options={RANGES.map(([key, label]) => [key, label])} value={rangeKey}
                onChange={preset => setRange({ preset })} />
              <RangeBrush months={rows.map(r => r.month)} values={brushValues} from={startAt} to={end}
                onChange={(first, last) => setRange(first === 0 && last === rows.length - 1 ? { preset: "all" }
                  : { first: rows[first].month, last: rows[last].month })} />
              <span style={s.rangeText}>{monthLabel(months[0])} – {monthLabel(months[months.length - 1])}
                <span style={s.rangeCount}> · {months.length} mo</span></span>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

// A row of toggle buttons (one selected, or none), with an optional label before it
// disabled: keys shown but not selectable (greyed out, with disabledTitle(key) as their tooltip)
function Chips({ label, options, value, onChange, disabled = [], disabledTitle }) {
  return (
    <div className="filter-chips" style={s.chips} role="group" aria-label={label}>
      {label && <span style={s.chipsLabel}>{label}</span>}
      {options.map(([key, text]) => {
        const off = disabled.includes(key);
        return (
          <button key={key} type="button" onClick={() => !off && onChange(key)} aria-pressed={value === key}
            disabled={off} title={off && disabledTitle ? disabledTitle(key) : undefined}
            style={{ ...s.chip, ...(value === key ? s.chipOn : {}), ...(off ? s.chipOff : {}) }}>{text}</button>
        );
      })}
    </div>
  );
}

const s = {
  // Wide screens: the page fills the window under the top bar (App fixes the shell's height) and never scrolls
  page: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column" },
  pagePhone: { display: "flex", flexDirection: "column" },
  bar: { background: C.bg, borderBottom: `1px solid ${C.line}` },
  barInner: { maxWidth: 1480, margin: "0 auto", padding: "8px 24px 10px", display: "flex", flexWrap: "wrap",
              gap: "8px 24px", alignItems: "flex-end" },
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  who: { marginLeft: "auto", display: "flex", alignItems: "center", gap: 14, minWidth: 0 },
  whoText: { fontSize: 12, lineHeight: 1.5, color: C.muted, padding: "2px 12px 0" },
  noProduction: { width: "100%", maxWidth: 1480, margin: "0 auto", padding: "16px 24px", display: "flex",
                  flexDirection: "column", gap: 12, boxSizing: "border-box" },
  item: { display: "flex", flexDirection: "column", gap: 2, padding: "2px 12px 0", minWidth: 0 },
  itemName: { fontSize: 14, fontWeight: 600, color: C.text, overflowWrap: "anywhere" },
  itemSub: { fontSize: 12, lineHeight: 1.5, color: C.muted },
  search: { display: "flex", alignItems: "center", gap: 6, width: 300, maxWidth: "100%" },
  rate: { display: "flex", alignItems: "center", gap: 6 },
  clearItem: { display: "flex", alignItems: "center", justifyContent: "center", width: 30, height: 30, flex: "none",
               border: `1px solid ${C.line}`, borderRadius: R.chip, background: C.raised, color: C.textSoft, cursor: "pointer" },
  exportButton: { padding: "6px 12px" },
  body: { flex: 1, minHeight: 0, width: "100%", maxWidth: 1480, margin: "0 auto", padding: "16px 24px 18px",
          display: "grid", gridTemplateColumns: "268px minmax(0, 1fr)", gap: 16, transition: "opacity 120ms" },
  bodyPhone: { padding: "12px 12px 20px", display: "flex", flexDirection: "column", gap: 12 },
  rail: { display: "flex", flexDirection: "column", gap: 12, minHeight: 0, overflowY: "auto" },
  credit: { marginTop: "auto", fontSize: 11, lineHeight: 1.5, color: C.muted, textDecoration: "none", padding: "0 12px" },
  stage: { background: C.surface, borderRadius: R.panel, padding: "16px 20px 14px", minHeight: 0, minWidth: 0,
           display: "flex", flexDirection: "column", gap: 12 },
  // The title, the view's own picks (wrapping in their own box) and Chart / Table at the far right
  stageHead: { display: "flex", alignItems: "flex-start", gap: "8px 16px" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text },
  headControls: { flex: 1, minWidth: 0, display: "flex", flexWrap: "wrap", justifyContent: "flex-end", alignItems: "center",
                  gap: "8px 18px", paddingTop: 2 },
  segmented: { display: "flex", background: C.bg, borderRadius: R.chip, padding: 2, flex: "none", marginLeft: "auto" },
  segment: { background: "transparent", border: "none", borderRadius: R.chip, padding: "4px 12px", fontFamily: "inherit",
             fontSize: 13, color: C.muted, cursor: "pointer" },
  segmentOn: { background: C.textSoft, color: C.onInk, fontWeight: 600 },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 18px", marginBottom: -4 },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  lineKey: { width: 14, height: 3, borderRadius: 8, flex: "none" },
  // The chart's room: whatever the stage leaves (its size comes from the layout, never from the chart inside it)
  canvas: { flex: "1 1 0", minHeight: 0, position: "relative" },
  rangeRow: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 14px", paddingTop: 10,
              borderTop: `1px solid ${C.line}` },
  rangeText: { fontSize: 13, color: C.text, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" },
  rangeCount: { color: C.muted },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  chipsLabel: { fontSize: 12, color: C.muted, marginRight: 2 },
  chip: { ...ui.chip, padding: "4px 11px", flex: "none" },
  chipOn: { ...ui.chipOn, fontWeight: 600 },
  chipOff: { color: C.muted, border: `1px dashed ${C.line}`, textDecoration: "line-through", cursor: "not-allowed", opacity: 0.7 }
};
