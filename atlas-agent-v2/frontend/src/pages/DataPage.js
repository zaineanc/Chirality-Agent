import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Card from "../components/common/Card";
import OperatorSelect from "../components/common/OperatorSelect";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import usePins from "../hooks/usePins";
import Button from "../components/common/Button";
import DownloadIcon from "../components/common/DownloadIcon";
import { monthLabel } from "../components/charts/TimeSeriesChart";
import DataTable, { saveCsv, fileName } from "../components/tables/DataTable";
import ViewList from "../components/common/ViewList";
import StatTiles, { FigureList } from "../components/charts/StatTiles";
import RangeBrush from "../components/charts/RangeBrush";
import { VIEWS, ITEM_VIEWS } from "../components/operators/views";
import { KIND_LABELS } from "../components/operators/viewHelpers";
import { itemTiles } from "../components/operators/summaryView";
import { areaTotals } from "../components/operators/areasView";
import { PROVINCES } from "../constants/provinces";
import SearchBox from "../components/map/SearchBox";
import { itemRows } from "../utils/itemRows";
import { BBL_PER_M3, MCF_PER_E3M3, BOE_PER_E3M3, boeOf, perRate } from "../utils/units";
import { getProduction, getBreakdowns, getFracs, getDrilling, getOutlook, getAcquisitions, getMapLayers, getMapDetail, downloadMonthly } from "../api/client";
import { namedRows } from "../utils/rows";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../styles/theme";
import { ChartArea, ChartColumnStacked, ChartLine, ChevronLeft, ChevronRight, MapPin, Maximize2, Pin, Minimize2, PanelLeftClose,
         PanelLeftOpen, Table2, X } from "lucide-react";
import Icon from "../components/common/Icon";
import { FrameBand, ViewFrame, ViewsPanel } from "../components/layout/Frame";
import PublicTag from "../components/common/PublicTag";
import InfoTip from "../components/common/InfoTip";

// Data overview: a target operator's monthly production and activity for its whole company group (as in the reports
// and the monthly export), on one screen that doesn't scroll. The bar on top picks the operator, province and rate; the
// list on the left picks a view (components/operators/views.js), shown beside it with its KPIs, its chart (or its table) and
// the range: preset buttons and a brush over the whole series, shared by every view. On a phone the views are a row of
// tabs and the page scrolls. The search beside the operator opens one of its wells or facilities in the same views (its
// own months from /map/detail); "Show on map" then opens that point on Home.
// Every measure per day or per month. Petrinex reports monthly totals only, so per day is the month's average daily
// rate (its total ÷ its days, so months compare evenly), not a daily reading
const RATES = [["day", "Daily"], ["month", "Monthly"]];
// Range presets: how many of the latest months to show (null = all)
const RANGES = [["all", "All", null], ["36", "3-yr", 36], ["24", "2-yr", 24], ["12", "1-yr", 12], ["6", "6-mo", 6]];
const OPTIONS = { measure: "production", compare: "value", deals: "on", water: "volumes", flaring: "volumes", activity: "drilling", fracs: "jobs", fracPurpose: "all",
                  outlookWells: null, outlookHorizon: "24", quarters: "product", chart: "line", areaBy: "area" };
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
// Chart / Table, the stage's two ways to show a view
const SHOW_AS = [[false, "Chart", ChartLine], [true, "Table", Table2]];
// The chart kinds' icons in a chart panel's head (views.js KIND_LABELS)
const KIND_ICONS = { line: ChartLine, area: ChartArea, stack: ChartColumnStacked };
// The province as the backend takes it: null for all of them
const provinceOrNull = province => {
  if (province === "All") return null;
  return province;
};
// A legend's line: dashed for the deal marks, else a solid bar in the series' colour
function lineKeyStyle(x) {
  if (x.dashed) return { ...s.lineKey, background: "none", borderTop: `2px dashed ${x.color}`, height: 0 };
  return { ...s.lineKey, background: x.color };
}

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
  // the views list (desktop): it floats over the stage, whose contents keep the whole width
  const [railOpen, setRailOpen] = useRemembered("atlas.data.rail", false);
  const [province, setProvince] = useState("All");
  const [rate, setRate] = useState("day");
  const [range, setRange] = useState({ preset: "all" });  // a preset, or {first, last} months picked with the brush
  const [opts, setOpts] = useState(OPTIONS);              // each view's own picks (what it shows)
  const [pins, togglePin] = usePins();
  const [expanded, setExpanded] = useState(false);         // the chart panel opened over the whole window
  const [asTable, setAsTable] = useState(false);
  useEffect(() => setExpanded(false), [view, asTable]);  // another view or the table closes it
  const [data, setData] = useState(null);
  const [areas, setAreas] = useState(null);
  const [areasLoading, setAreasLoading] = useState(false);
  // the operator's production by facility (with each one's asset type and wells), by asset type and by location: all
  // in one request with the areas (/data/breakdowns)
  const [assets, setAssets] = useState(null);
  const [splits, setSplits] = useState(null);
  const [fracs, setFracs] = useState(null);  // the frac jobs on the group's wells (/data/fracs), loaded on their own
  const [fracsLoading, setFracsLoading] = useState(false);
  const [drilling, setDrilling] = useState(null);  // the group's wells spudded since 2022 (/data/drilling), on their own
  const [drillingLoading, setDrillingLoading] = useState(false);
  const [outlook, setOutlook] = useState(null);  // the group's wells' declines (/data/outlook), on their own
  const [outlookLoading, setOutlookLoading] = useState(false);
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
    setAssets(null);
    setSplits(null);
    setAreasLoading(true);
    getBreakdowns(target)
      .then(b => {
        if (!current) return;
        setAreas(b.area);
        setAssets(b.facility);
        setSplits({ type: b.asset_type, location: b.location });
      })
      .catch(() => {
        if (!current) return;
        const none = { areas: [], rows: [] };
        setAreas(none);
        setAssets(none);
        setSplits({ type: none, location: none });
      })
      .finally(() => { if (current) setAreasLoading(false); });
    setFracs(null);
    setFracsLoading(true);
    getFracs(target)
      .then(f => { if (current) setFracs(f); })
      .catch(() => { if (current) setFracs(null); })
      .finally(() => { if (current) setFracsLoading(false); });
    setDrilling(null);
    setDrillingLoading(true);
    getDrilling(target)
      .then(w => { if (current) setDrilling(w); })
      .catch(() => { if (current) setDrilling(null); })
      .finally(() => { if (current) setDrillingLoading(false); });
    setOutlook(null);
    setOutlookLoading(true);
    setOpts(o => ({ ...o, outlookWells: null }));  // the slider starts at each operator's own pace
    getOutlook(target)
      .then(o => { if (current) setOutlook(o); })
      .catch(() => { if (current) setOutlook(null); })
      .finally(() => { if (current) setOutlookLoading(false); });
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
    getMapLayers([target], provinceOrNull(province))
      .then(d => { if (current) setWells(d.counts?.statuses || {}); })
      .catch(() => { if (current) setWells({}); });
    return () => { current = false; };
  }, [target, province, dataVersion]);

  const operatorRows = useMemo(() => (data?.rows || []).filter(r => r.province === province), [data, province]);
  const itemMonths = useMemo(() => itemRows(itemDetail), [itemDetail]);
  // a well or facility open: its own months instead of the operator's
  let rows = operatorRows;
  if (item) rows = itemMonths;
  const itemLoading = !!item && !itemDetail && !itemError;
  // The months on show: a preset (the latest N), or the months picked with the brush (kept across operators by month;
  // all of them when none of those months exist for this operator)
  const shown = useMemo(() => {
    if (range.first) {
      const picked = rows.filter(r => r.month >= range.first && r.month <= range.last);
      if (picked.length) return picked;
    }
    const count = RANGES.find(([key]) => key === range.preset)?.[2];
    if (count) return rows.slice(-count);
    return rows;
  }, [rows, range]);
  // the first and last month shown, as indexes in rows (0 and -1 when nothing is shown)
  let startAt = 0, end = -1;
  if (shown.length) {
    startAt = rows.indexOf(shown[0]);
    end = startAt + shown.length - 1;
  }
  const months = shown.map(r => r.month);
  const areaList = useMemo(() => areaTotals(areas, shown, province, rate), [areas, shown, province, rate]);
  // the areas ranked over every month (not just the range shown): the pie's fixed colours
  const areaRank = useMemo(() => areaTotals(areas, rows, province, rate), [areas, rows, province, rate]);
  // the deal marks: the operator's facility moves in the province shown; none on one well or facility
  const deals = useMemo(() => {
    if (item) return [];
    if (province === "All") return moves;
    return moves.filter(r => r.get("province") === province);
  }, [moves, province, item]);
  let itemName = null;
  if (item) itemName = itemDetail?.name || item.label || item.id;
  // who the files are named after: the operator, or the operator and the well or facility open
  let subject = target;
  if (item) subject = `${target} ${itemName}`;

  // Every table's CSV is named operator, what, rate, province, months
  const fileFor = (what, perDayOrMonth = true) => fileName(subject, what, perDayOrMonth && `per_${rate}`,
    provinceOrNull(province), months[0], months[months.length - 1]);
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
  let showArea = null;
  if (onShowOnMap && !item) showArea = a => onShowOnMap({ targets: [target], province: a.province, area: a.name });
  // a frac job's well, opened on this page (as the search would open it)
  const openWell = (id, name) => setItem({ kind: "well", id, label: name || id });
  // one well or facility has its own months, not split by province
  let viewProvince = province;
  if (item) viewProvince = "All";
  const ctx = { rows, shown, startAt, end, rate, province: viewProvince, opts, item: itemDetail, areaList, areaRank, areaRows: areas, areasLoading, assetRows: assets, assetsLoading: areasLoading, typeRows: splits?.type, locationRows: splits?.location, deals, fileFor, exportAll, exporting, showArea,
                wells, fracs, fracsLoading, drilling, drillingLoading, openWell, outlook, outlookLoading,
                setOpt: (key, value) => setOpts(o => ({ ...o, [key]: value })) };
  // one well: no flaring (facilities report it); one facility: every item view
  let builders = VIEWS;
  if (item) builders = ITEM_VIEWS.filter((_, k) => item.kind === "facility" || k < 3);
  // a view the operator (or item) has nothing for in any month is left out
  const views = useMemo(() => {
    if (!shown.length) return [];
    return builders.map(build => build(ctx)).filter(v => v.has !== false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, shown, rate, province, opts, areaList, areaRank, areas, areasLoading, assets, splits, deals, exporting, target, wells, itemDetail,
      fracs, fracsLoading, drilling, drillingLoading, outlook, outlookLoading]);
  const current = views.find(v => v.key === view) || views[0];
  // ‹ › beside the title: the view before or after the open one, wrapping round at either end
  const stepView = by => {
    const at = views.indexOf(current);
    setView(views[(at + by + views.length) % views.length].key);
  };
  const brushValues = useMemo(() => rows.map(r => perRate(boeOf(r), r.days, rate)), [rows, rate]);

  // The selected operator's whole monthly series as a CSV, from the rows already loaded (no backend call): every month
  // since 2022-01, one row for all provinces together plus one per province, volumes as Petrinex reports them and the
  // same in barrels / MMcf / boe, oldest month first
  const exportMonthly = () => {
    let all = data?.rows || [];
    if (item) all = itemMonths;
    if (!all.length) return;
    const round = (v, d = 1) => {
      if (v == null) return null;
      return Number(v.toFixed(d));
    };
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
    const slug = subject.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    const all_months = all.map(r => r.month).sort();
    saveCsv(`${slug}_monthly_production_${all_months[0]}_${all_months[all_months.length - 1]}.csv`, [header, ...body]);
  };

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;
  if (!targets.length) {
    return <div style={ui.page}><Card title="Operators"><div style={ui.statusLine}>No target list: add
      business_context/target_operators.csv.</div></Card></div>;
  }

  // the company group's name, when it is not just the operator's
  let group = "";
  if (data?.group_name && data.group_name.toUpperCase() !== target.toUpperCase()) group = data.group_name;
  const codes = data?.ba_codes?.length || 0;
  let codesLabel = "BA codes";
  if (codes === 1) codesLabel = "BA code";
  // months picked with the brush: no preset chip is on
  let rangeKey = range.preset;
  if (range.first) rangeKey = null;
  // On a phone a chart gets a fixed height and the summary or a table its own; on a wide screen the canvas fills the stage
  const natural = phone && (asTable || current?.flow);
  let canvasStyle;
  let chartHeight;  // undefined: the chart's natural height
  if (phone) {
    let height = PHONE_CHART;
    if (natural) height = "auto";
    canvasStyle = { ...s.canvas, flex: "none", height };
    if (!natural) chartHeight = PHONE_CHART;
  } else {
    let overflow = "hidden";
    if (asTable) overflow = "auto";  // a table scrolls inside the stage
    canvasStyle = { ...s.canvas, overflow };
    chartHeight = Math.max(160, canvasHeight);
  }
  // A chart view on a wide screen: the chart in a panel and its figures in a panel beside it (the panel dashboard look);
  // a phone, a table and the views with their own layout (Summary, Areas, Quarters, Outlook) keep the figures over it
  const sideFigures = !phone && !asTable && !!current && !current.flow && current.kpis?.length > 0;
  let splitStyle = s.splitPlain, chartPanelStyle = s.chartPlain;
  if (!phone) splitStyle = s.split;
  if (!phone && !current?.flow && !asTable) chartPanelStyle = s.chartPanel;
  // A chart in its panel carries its own controls at its head: the legend, the range, the chart kind and expand
  const panelHead = chartPanelStyle === s.chartPanel;
  if (panelHead && expanded) chartPanelStyle = { ...s.chartPanel, ...s.chartExpanded };
  let pageStyle = s.page;
  if (phone) pageStyle = s.pagePhone;
  let bodyLayout = s.body;
  if (phone) bodyLayout = s.bodyPhone;
  let bodyOpacity = 1;
  if (loading) bodyOpacity = 0.5;
  let foldIcon = PanelLeftOpen, foldTitle = "Show the views list";
  if (railOpen) {
    foldIcon = PanelLeftClose;
    foldTitle = "Hide the views list";
  }  // dimmed while another operator loads
  let inProvince = "";
  if (province !== "All") inProvince = ` in ${PROVINCES[province]}`;
  let itemKind = "Facility";
  if (item?.kind === "well") itemKind = "Well";
  let searchTarget = null;
  if (target) searchTarget = [target];
  // Show on map: the open well or facility picked on Home, or the operator in the province shown
  const showOnMap = () => {
    if (item) {
      onShowOnMap({ targets: [target], province: itemDetail?.province || null,
                    pick: { kind: item.kind, id: item.id, lat: item.lat, lon: item.lon } });
      return;
    }
    onShowOnMap({ targets: [target], province: provinceOrNull(province) });
  };
  // The brush over every month: back to the "All" preset when it covers them all, else the months picked
  const pickMonths = (first, last) => {
    if (first === 0 && last === rows.length - 1) setRange({ preset: "all" });
    else setRange({ first: rows[first].month, last: rows[last].month });
  };
  // What fills the canvas: the view's table, why it is empty, or its chart (once the canvas has a height to give it)
  let canvas = null;
  if (current) {
    if (asTable && current.table) {
      let tableHeight = Math.max(160, canvasHeight - 96);
      if (phone) tableHeight = 360;
      canvas = (
        <DataTable key={current.key} collapsible={false} columns={current.table.columns} rows={current.table.rows}
          file={current.table.file} newestFirst={current.table.newestFirst} actions={current.table.actions}
          height={tableHeight} />
      );
    } else if (current.empty) {
      canvas = <div style={ui.muted}>{current.empty}</div>;
    } else if (canvasHeight > 0 || phone) {
      canvas = current.render(chartHeight);
    }
  }

  // the filters: inside the view's window, under its title band, on a wide screen; above the page on a phone or
  // while there is no view to show (so the operator can always be changed)
  const inStage = !phone && !!current;
  let barStyle = s.bar, barInnerStyle = s.barInner;
  if (inStage) {
    barStyle = s.barIn;
    barInnerStyle = s.barInnerIn;
  }
  // Pin keeps the operator in the sidebar's Pinned list (with its latest rate)
  const pinned = pins.includes(target);
  let pinLabel = "Pin", pinTitle = "Pin to the sidebar";
  if (pinned) {
    pinLabel = "Pinned";
    pinTitle = "Unpin";
  }
  // The page's picks in one bar; on a phone each is a scrolling row with no label (global.css .data-filters)
  const filterBar = (
    <div className="data-filters" style={barStyle} role="region" aria-label="Filters">
      <div style={barInnerStyle}>
        <OperatorSelect targets={targets} value={target} onChange={setTarget} labelClassName="filter-label" />
        <PublicTag name={data?.group_name} />
        <div style={s.control}>
          <span className="filter-label" style={ui.label}>Search</span>
          <div style={s.search}>
            <SearchBox key={`${target}|${searchKey}`} target={searchTarget} onChoose={setItem} />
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
          {target && !item && (
            <Button variant="secondary" style={styleIf(s.exportButton, pinned, s.pinOn)} onClick={() => togglePin(target)}
              aria-pressed={pinned} title={pinTitle}>
              <Icon as={Pin} />{pinLabel}
            </Button>
          )}
          {onShowOnMap && (
            <Button variant="secondary" style={s.exportButton} disabled={!target}
              onClick={showOnMap}>
              <Icon as={MapPin} />Show on map
            </Button>
          )}
          <Button variant="secondary" style={s.exportButton} onClick={exportMonthly} disabled={!data?.rows?.length}>
            <DownloadIcon />Export CSV
          </Button>
        </div>
      </div>
    </div>
  );

  return (
    <div style={pageStyle}>
      {!inStage && filterBar}

      {(error || exportError || itemError) && (
        <div style={{ ...ui.alert, margin: "12px 24px 0" }}>{error || exportError || itemError}</div>
      )}
      {((!data && loading) || itemLoading) && <div style={{ ...ui.muted, padding: 24 }}>Loading…</div>}
      {item && itemDetail && !shown.length && (
        <div style={s.noProduction}>
          <StatTiles segmented tiles={itemTiles(itemDetail)} />
          <div style={ui.statusLine}>No prod. for {itemName}.</div>
        </div>
      )}
      {!item && data && !shown.length && (
        <div style={{ ...ui.statusLine, padding: 24 }}>No data{inProvince}.</div>
      )}

      {current && (
        <div style={{ ...bodyLayout, opacity: bodyOpacity }}>
          {/* The views: a row of tabs on a phone, the rail beside the stage on a wide screen */}
          {phone && (
            <ViewList views={views.map(v => ({ key: v.key, label: v.label }))} value={current.key} onChange={setView} horizontal />
          )}
          <ViewFrame full id="data-stage" className="rail-stage" role="tabpanel" aria-label={current.label} style={s.stage}>
            <FrameBand className="stage-head" style={s.stageHead}>
              {!phone && (
                <button type="button" style={styleIf(s.fold, railOpen, ui.chipOn)} onClick={() => setRailOpen(!railOpen)}
                  title={foldTitle} aria-expanded={railOpen} aria-pressed={railOpen}>
                  <Icon as={foldIcon} size={16} />Views</button>
              )}
              {views.length > 1 && (
                <span style={s.steps}>
                  <button type="button" style={s.step} onClick={() => stepView(-1)} title="Previous view"
                    aria-label="Previous view"><Icon as={ChevronLeft} size={16} /></button>
                  <button type="button" style={s.step} onClick={() => stepView(1)} title="Next view"
                    aria-label="Next view"><Icon as={ChevronRight} size={16} /></button>
                </span>
              )}
              <h1 style={s.title}>{current.label}</h1>
              <div className="stage-controls" style={s.headControls}>
                {(current.controls || []).map(c => (
                  <Chips key={c.key} label={c.label} options={c.options} value={c.value}
                    onChange={value => setOpts(o => ({ ...o, [c.key]: value }))} />
                ))}
              </div>
              {current.table && (
                  <div style={s.segmented} role="group" aria-label="Show as">
                    {SHOW_AS.map(([table, label, icon]) => {
                      let style = { ...s.segment, ...ui.iconRow };
                      if (asTable === table) style = { ...style, ...s.segmentOn };
                      return (
                        <button key={label} type="button" aria-pressed={asTable === table}
                          onClick={() => setAsTable(table)} style={style}>
                          <Icon as={icon} />{label}</button>
                      );
                    })}
                  </div>
              )}
            </FrameBand>

            {inStage && filterBar}
            <div style={s.stageBody}>
              {!sideFigures && <StatTiles segmented tiles={current.kpis} />}

              <div style={splitStyle}>
                {panelHead && expanded && <div style={s.scrim} onClick={() => setExpanded(false)} aria-hidden="true" />}
                <section style={chartPanelStyle} aria-label={current.label}
                  onKeyDown={e => { if (e.key === "Escape") setExpanded(false); }}>
                  {panelHead && (
                    <PanelHead legend={current.legend} rangeKey={rangeKey} onRange={preset => setRange({ preset })}
                      kinds={current.kinds} kind={opts.chart} onKind={kind => setOpts(o => ({ ...o, chart: kind }))}
                      expanded={expanded} onExpand={() => setExpanded(!expanded)} title={current.label} />
                  )}
                  {!panelHead && !asTable && current.legend?.length > 0 && (
                    <div style={s.legend}>
                      {current.legend.map(x => (
                        <span key={x.label} style={s.legendItem}><span style={lineKeyStyle(x)} />{x.label}</span>
                      ))}
                    </div>
                  )}

                  <div ref={canvasRef} style={canvasStyle}>
                    {canvas}
                  </div>
                </section>
                {sideFigures && (
                  <aside style={s.figures} aria-label="Figures">
                    <h3 style={s.figuresTitle}>Figures</h3>
                    <FigureList rows={current.figures} tiles={current.figureTiles || current.kpis} />
                  </aside>
                )}
              </div>

              <div style={s.rangeRow}>
                {!panelHead && (
                  <Chips options={RANGES.map(([key, label]) => [key, label])} value={rangeKey}
                    onChange={preset => setRange({ preset })} />
                )}
                <RangeBrush months={rows.map(r => r.month)} values={brushValues} from={startAt} to={end}
                  onChange={pickMonths} />
                <span style={s.rangeText}>{monthLabel(months[0])} – {monthLabel(months[months.length - 1])}
                  <span style={s.rangeCount}> · {months.length} mo</span></span>
              </div>
            </div>
            {!phone && railOpen && (
              <ViewsPanel style={s.rail} onKeyDown={e => { if (e.key === "Escape") setRailOpen(false); }}>
                {item && (
                  <div style={s.item}>
                    <div style={s.itemName}>{itemName}</div>
                    <div style={s.itemSub}>{itemKind} · {itemDetail?.label || item.id}</div>
                    <button type="button" style={{ ...ui.linkBtn, alignSelf: "flex-start" }} onClick={closeItem}>Back to {target}</button>
                  </div>
                )}
                {!item && (  // the company group (when it isn't the operator's own name) over its BA codes
                  <div style={s.whoText}>
                    {group && <div style={s.whoGroup}>{group}</div>}
                    <div>{codes} {codesLabel}</div>
                  </div>
                )}
                <ViewList views={views.map(v => ({ key: v.key, label: v.label, ...v.rail }))} value={current.key}
                  onChange={setView} />
              </ViewsPanel>
            )}
          </ViewFrame>
        </div>
      )}
    </div>
  );
}

// A chart panel's head (BarrelTrace-like): the legend on the left; the range presets, the chart kinds the view offers (as
// icons) and expand (the panel over the whole window; Esc or the scrim closes it) on the right
function PanelHead({ legend, rangeKey, onRange, kinds, kind, onKind, expanded, onExpand, title }) {
  let shownKind = "line";
  if (kinds?.includes(kind)) shownKind = kind;
  let expandIcon = Maximize2, expandLabel = "Expand";
  if (expanded) {
    expandIcon = Minimize2;
    expandLabel = "Close";
  }
  return (
    <div style={s.panelHead}>
      <div style={s.legend}>
        {expanded && <span style={s.panelTitle}>{title}</span>}
        {(legend || []).map(x => (
          <span key={x.label} style={s.legendItem}><span style={lineKeyStyle(x)} />{x.label}</span>
        ))}
      </div>
      <div style={s.panelTools}>
        <div style={s.mini} role="group" aria-label="Range">
          {RANGES.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={rangeKey === key} onClick={() => onRange(key)}
              style={styleIf(s.miniBtn, rangeKey === key, s.miniOn)}>{label}</button>
          ))}
        </div>
        {kinds?.length > 1 && (
          <div style={s.mini} role="group" aria-label="Chart">
            {kinds.map(k => (
              <button key={k} type="button" aria-pressed={shownKind === k} onClick={() => onKind(k)} title={KIND_LABELS[k]}
                aria-label={KIND_LABELS[k]} style={styleIf(s.miniIcon, shownKind === k, s.miniOn)}>
                <Icon as={KIND_ICONS[k]} size={15} />
              </button>
            ))}
          </div>
        )}
        <button type="button" style={s.expand} onClick={onExpand} title={expandLabel} aria-label={expandLabel}>
          <Icon as={expandIcon} size={15} />
        </button>
      </div>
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
        let title;
        if (off && disabledTitle) title = disabledTitle(key);
        let style = { ...s.chip };
        if (value === key) style = { ...style, ...s.chipOn };
        if (off) style = { ...style, ...s.chipOff };
        return (
          <button key={key} type="button" onClick={() => !off && onChange(key)} aria-pressed={value === key}
            disabled={off} title={title} style={style}>{text}</button>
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
  barInner: { padding: "8px 24px 10px", display: "flex", flexWrap: "wrap",
              gap: "8px 24px", alignItems: "flex-end" },
  // the filters inside the view's window
  barIn: { borderBottom: `1px solid ${C.line}`, flex: "none" },
  barInnerIn: { padding: "0 0 12px", display: "flex", flexWrap: "wrap", gap: "8px 24px", alignItems: "flex-end" },
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  who: { marginLeft: "auto", display: "flex", alignItems: "center", gap: 14, minWidth: 0 },
  whoText: { fontSize: 12, lineHeight: 1.5, color: C.muted, padding: "2px 12px 0" },
  whoGroup: { color: C.textSoft, fontWeight: 600, overflowWrap: "anywhere" },
  noProduction: { width: "100%", padding: "16px 24px", display: "flex",
                  flexDirection: "column", gap: 12, boxSizing: "border-box" },
  item: { display: "flex", flexDirection: "column", gap: 2, padding: "2px 12px 0", minWidth: 0 },
  itemName: { fontSize: 14, fontWeight: 600, color: C.text, overflowWrap: "anywhere" },
  itemSub: { fontSize: 12, lineHeight: 1.5, color: C.muted },
  search: { display: "flex", alignItems: "center", gap: 6, width: 300, maxWidth: "100%" },
  rate: { display: "flex", alignItems: "center", gap: 6 },
  clearItem: { display: "flex", alignItems: "center", justifyContent: "center", width: 30, height: 30, flex: "none",
               border: `1px solid ${C.line}`, borderRadius: R.chip, background: C.raised, color: C.textSoft, cursor: "pointer" },
  exportButton: { padding: "6px 12px" },
  body: { flex: 1, minHeight: 0, width: "100%", padding: 0,   // the view's window reaches the page's edges
          boxSizing: "border-box", display: "flex",
          flexDirection: "column", transition: "opacity 120ms" },
  bodyPhone: { padding: "12px 12px 20px", display: "flex", flexDirection: "column", gap: 12 },
  // the views list: a drawer along the application's side (ViewsPanel places it), its contents in a column
  rail: { display: "flex", flexDirection: "column", gap: 12, padding: "12px 10px" },
  stage: { flex: 1, minHeight: 0, minWidth: 0, display: "flex", flexDirection: "column", gap: 12 },
  // everything under the stage's head (the list floats over it)
  stageBody: { position: "relative", flex: 1, minHeight: 0, minWidth: 0, display: "flex", flexDirection: "column", gap: 12 },
  // the chart's panel and the figures panel beside it (a wide screen); plain on a phone
  split: { flex: 1, minHeight: 0, minWidth: 0, display: "flex", gap: 16 },
  splitPlain: { display: "flex", flexDirection: "column", gap: 12, minWidth: 0 },
  chartPanel: { flex: 1, minWidth: 0, minHeight: 0, display: "flex", flexDirection: "column", gap: 10, padding: "14px 16px",
                background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.panel },
  chartPlain: { flex: 1, minWidth: 0, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 },
  figures: { flex: "0 0 300px", minHeight: 0, overflowY: "auto", padding: "12px 16px", background: C.surface,
             border: `1px solid ${C.line}`, borderRadius: R.panel },
  figuresTitle: { margin: "0 0 4px", fontSize: 14, fontWeight: 600, color: C.text },
  steps: { display: "inline-flex", gap: 4, flex: "none" },
  step: { ...ui.chip, display: "inline-flex", alignItems: "center", justifyContent: "center", width: 30, height: 30,
          padding: 0 },
  fold: { ...ui.chip, display: "inline-flex", alignItems: "center", gap: 6, padding: "5px 12px", fontSize: 13.5, fontWeight: 600,
          flex: "none" },
  // The title, the view's own picks (wrapping in their own box) and Chart / Table at the far right
  stageHead: { display: "flex", alignItems: "flex-start", gap: "8px 16px" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text },
  headControls: { flex: 1, minWidth: 0, display: "flex", flexWrap: "wrap", justifyContent: "flex-end", alignItems: "center",
                  gap: "8px 18px", paddingTop: 2 },
  segmented: { display: "flex", background: C.bg, borderRadius: R.chip, padding: 2, flex: "none", marginLeft: "auto" },
  segment: { background: "transparent", border: "none", borderRadius: R.chip, padding: "4px 12px", fontFamily: "inherit",
             fontSize: 13, color: C.muted, cursor: "pointer" },
  segmentOn: { background: C.raised, color: C.text, fontWeight: 600, boxShadow: `inset 0 0 0 1px ${C.line}` },
  legend: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 18px", marginBottom: -4 },
  // a chart panel's head and its compact controls
  panelHead: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px 16px", flexWrap: "wrap",
               flex: "none" },
  panelTitle: { fontSize: 15, fontWeight: 600, color: C.text },
  panelTools: { display: "flex", alignItems: "center", gap: 8, marginLeft: "auto" },
  mini: { display: "flex", gap: 2, padding: 2, background: C.raised, borderRadius: R.control },
  miniBtn: { border: "none", background: "none", color: C.muted, fontFamily: "inherit", fontSize: 12, fontWeight: 500,
             padding: "3px 8px", borderRadius: R.control - 2, cursor: "pointer" },
  miniIcon: { border: "none", background: "none", color: C.muted, padding: "3px 6px", borderRadius: R.control - 2,
              cursor: "pointer", display: "flex", alignItems: "center" },
  miniOn: { background: C.surface, color: C.text, boxShadow: `0 0 0 1px ${C.line}` },
  expand: { border: `1px solid ${C.line}`, background: "none", color: C.muted, padding: 5, borderRadius: R.control,
            cursor: "pointer", display: "flex", alignItems: "center" },
  chartExpanded: { position: "fixed", inset: 24, zIndex: 41, boxShadow: C.shadowDialog },
  scrim: { position: "fixed", inset: 0, zIndex: 40, background: C.scrim },
  pinOn: { background: C.raised, color: C.text },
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
