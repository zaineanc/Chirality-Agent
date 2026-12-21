import React, { Suspense, useEffect, useMemo, useRef, useState } from "react";
import MapView from "../components/map/MapView";
import LayerRail from "../components/map/LayerRail";
import DetailPanel from "../components/map/DetailPanel";
import SelectionPanel from "../components/map/SelectionPanel";
import MoreDetails from "../components/map/MoreDetails";
import SearchBox from "../components/map/SearchBox";
import MapTable from "../components/map/MapTable";
import { OperatorPicker, FormationPicker, FieldPicker, StepThrough, TickPicker } from "../components/map/MapPicker";
import RateFilter from "../components/map/RateFilter";
import DataFilter from "../components/map/DataFilter";
import StatusPanel from "../components/home/StatusPanel";
import ComparePanel, { compareScopes } from "../components/home/ComparePanel";
import AboutPanel from "../components/home/AboutPanel";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { namedRows } from "../utils/rows";
import { startJob, getMapLayers, getMapView, getMapDetail, getMapPipelines, getMapGrid, getLandSaleProvinces, getLandSales, getRightProvinces, getRights, getMapStep, postMapSelection, postMapCompareArea, downloadMapSelection, getWells3d, getMapSearch } from "../api/client";
import { STATUS, OPERATOR_COLOURS, OPERATOR_SHAPES, FACILITY_STATUS, PIPELINE_STATUS, LAND_SALE_PERIODS, RIGHTS_EXPIRING_DAYS } from "../constants/map";
import { C, ui, styleIf } from "../styles/theme";
import { DarkZone } from "../components/map/darkZone";
import { BookOpen, Database, GitCompareArrows, Info, Lasso, Layers, MousePointer2, PlayCircle, RotateCcw, SlidersHorizontal, SquareDashedMousePointer, Table2, X } from "lucide-react";
import { DEMO_LICENCE } from "../demo/steps";
import SideNav from "../components/home/SideNav";
import lazyWithReload from "../utils/lazyWithReload";
import Icon from "../components/common/Icon";
import InfoTip from "../components/common/InfoTip";

// Home: the map of British Columbia, Alberta and Saskatchewan filling the window. Left: the side navbar, an icon rail with
// one panel open at a time (Filters: operators, province, type, formation, field, search, selection tools, the stepper;
// Layers; Details: a picked point's; Selection: a selection's combined numbers; Data: the data's age, the admin's update,
// exports and the running or last update). Picking a point or drawing an area lights its icon; panels open only when
// clicked.
// Bottom: the table drawer. On a phone the rail is a tab bar along the bottom and each panel (plus the table) a sheet
// above it. Kept mounted by App while another page shows, so the job, the map view and the selection survive a page
// switch.
// PROTOTYPE: the 3D well view (three.js) loads only when opened, so the map page doesn't carry it
// loaded on demand; reloads the page once if this tab predates a rebuild (the file was renamed)
const Well3DView = lazyWithReload(() => import("../components/map/Well3DView"));
const SHOWN_LAYERS = ["wells", "facilities", "incidents", "dormant", "moves", "pipelines", "borders", "grid", "land_sales", "rights"];
// Land sales: the period chips' filters on a parcel's status (s) and sale date (d); "all" = no filter
const SOLD_OR_NOT = ["!=", ["get", "s"], "Offered"];
// the ISO date n months before today
const monthsAgo = n => {
  const d = new Date();
  d.setMonth(d.getMonth() - n);
  return d.toISOString().slice(0, 10);
};
// a period's start (ISO date) for the sales held: the latest sale's month, or the last 12 months
function periodStart(period, latest) {
  if (period === "month" && latest) return `${latest.slice(0, 7)}-01`;
  if (period === "year") return monthsAgo(12);
  return null;
}
// the map's filter for a period, and the same test on one feature's properties (the layer's count)
function landFilterOf(period, latest) {
  if (period === "next") return ["==", ["get", "s"], "Offered"];
  const start = periodStart(period, latest);
  if (!start) return null;
  return ["all", SOLD_OR_NOT, [">=", ["coalesce", ["get", "d"], ""], start]];
}
function inLandPeriod(p, period, latest) {
  if (period === "next") return p.s === "Offered";
  const start = periodStart(period, latest);
  if (!start) return true;
  return p.s !== "Offered" && (p.d || "") >= start;
}
// the Buyer filter: parcels whose buyer (SK: holder) contains the text, any case; joint bids match on either name
const buyerFilter = text => ["in", text.toLowerCase(), ["downcase", ["coalesce", ["get", "b"], ""]]];
const hasBuyer = (p, text) => (p.b || "").toLowerCase().includes(text.toLowerCase());
// every buyer name in the parcels (a joint bid's names one by one, their shares dropped), A to Z
function buyerNames(features) {
  const names = new Set();
  features.forEach(f => (f.properties.b || "").split("; ").forEach(n => {
    const name = n.replace(/\s*\([\d.]+%\)$/, "").trim();
    if (name) names.add(name);
  }));
  return [...names].sort((a, b) => a.localeCompare(b));
}
// a parcel's outline rings as selection shapes ([lon, lat] corners, the closing corner dropped)
const ringShapes = rings => rings.filter(r => r.length > 3).map(r => r.slice(0, -1));
const POINT_LAYERS = ["wells", "facilities", "incidents", "dormant", "moves"];  // asked for per view
const VIEW_WAIT = 200;  // ms after the map stops before asking for the points in its view
// The map's provinces: one at a time (each regulator's data in one view, and fewer points to draw), BC first on opening
const MAP_PROVINCES = [["BC", "British Columbia"], ["AB", "Alberta"], ["SK", "Saskatchewan"], [null, "All"]];
const FIRST_PROVINCE = "BC";
const MAP_TARGETS = 2;  // operators shown on the map at once
// pipelines sent for a view: zoomed out (a province or more) the longest few thousand, the trunk lines, else up to 10,000
const pipeLimit = zoom => {
  if (zoom < 7) return 3000;
  return 10000;
};
// The pipelines asked for cover the view snapped outward to a grid (a quarter of a map tile at that zoom), so small
// pans keep the same request and the lines already loaded; routes come thinned for the zoom (whole levels)
function pipeView(bbox, zoom) {
  const z = Math.floor(zoom), step = 360 / 2 ** z / 4;
  const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
  const [w, s, e, n] = bbox;
  return { zoom: z, bbox: [clamp(Math.floor(w / step) * step, -180, 180), clamp(Math.floor(s / step) * step, -90, 90),
                           clamp(Math.ceil(e / step) * step, -180, 180), clamp(Math.ceil(n / step) * step, -90, 90)]
    .map(v => +v.toFixed(4)) };
}
const aborted = e => e?.name === "AbortError";
const ALL_STATUSES = new Set(STATUS.map(([k]) => k));
// the statuses the map opens with (and Clear filters goes back to): suspended and abandoned wells left out
const FIRST_STATUSES = new Set(STATUS.map(([k]) => k).filter(k => k !== "suspended" && k !== "abandoned"));
const sameStatuses = (a, b) => a.size === b.size && [...a].every(k => b.has(k));
// facility and pipeline status groups: every one shown at first (the map as before the filters existed)
const ALL_FACILITY_STATUSES = new Set(FACILITY_STATUS.map(([k]) => k));
const ALL_PIPELINE_STATUSES = new Set(PIPELINE_STATUS.map(([k]) => k));
// a picked point's layer and the status ticks it sits under (Show on map turns both on so the point is visible)
const PICK_LAYER = { well: "wells", facility: "facilities", pipeline: "pipelines" };
const PICK_STATUSES = { well: ALL_STATUSES, facility: ALL_FACILITY_STATUSES, pipeline: ALL_PIPELINE_STATUSES };
// a status filter as a request sends it: the chosen keys, sorted and joined, or null when every one is chosen (= all)
const groupParam = (chosen, all) => {
  if (chosen.size === all.size) return null;
  return [...chosen].sort().join(",");
};
const NO_SELECTION = { wells: [], facilities: [] };
const FIRST_TYPE = "wells";  // the map opens on wells (and Clear filters goes back to them)
const FIRST_BASEMAP = "satellite";  // the base map the map opens on (Reset to defaults in Layers goes back to it)
const FIRST_NAMES = { wells: true, facilities: true, pipelines: true };  // operator name labels: all on at first
const TABLE_HEIGHT = 300;  // px: the table drawer when first opened (dragged taller or shorter, remembered)

const LINK_MIN_M = 25;  // a facility's wells closer than this get no link line (most sit at the facility's own point)
const metresApart = (a, b) => Math.hypot((a.lat - b.lat) * 111320, (a.lon - b.lon) * 111320 * Math.cos((a.lat * Math.PI) / 180));

const DEMO_BOX = { lat: 0.018, lon: 0.029 };  // the demo's selected area: about 4 km square around the demo well
// the demo's Ruler step: two legs from the demo well, east then north (about 2 km each in the WCSB)
const demoLegs = ({ lat, lon }) => [[lon, lat], [lon + 0.036, lat], [lon + 0.036, lat + 0.02]];
const demoBox = ({ lat, lon }) => [[lon - DEMO_BOX.lon, lat - DEMO_BOX.lat], [lon + DEMO_BOX.lon, lat - DEMO_BOX.lat],
                                   [lon + DEMO_BOX.lon, lat + DEMO_BOX.lat], [lon - DEMO_BOX.lon, lat + DEMO_BOX.lat]];
const FIRST_SHOW = { wells: true, facilities: FIRST_TYPE !== "wells", incidents: false, dormant: false, moves: false,
                     pipelines: false, borders: true, grid: false, land_sales: false, rights: false };

// demo: the guided demo's run, current step (steps.js), the operator it runs as and the WA number of that operator's well
// it follows ({ run, step, operator, well }), null outside it; onDemo starts it
// mapRequest: { targets, province, area, pick: { kind, id, lat, lon, group }, at } from another page's "Show on map"
// (applied once per `at`; a pick is made visible: Rate and Top cleared, its layer on, its status group ticked)
export default function HomePage({ statusState, jobState, visible, dataVersion, demo, onDemo, mapRequest }) {
  const { status, error: statusError } = statusState;
  const { job, setJob, running } = jobState;
  const phone = useMediaQuery("(max-width: 760px)");  // a phone: the side navbar becomes a bottom tab bar

  // ---- the data update (menu 3), started from the Data panel by the admin
  const [startError, setStartError] = useState(null);
  useEffect(() => {
    if (status?.job) setJob(status.job);
  }, [status, setJob]);
  const startUpdate = async () => {
    setStartError(null);
    try {
      setJob(await startJob({ kind: "update" }));
    } catch (err) {
      setStartError(err.message);
    }
  };

  // ---- the map
  const targets = useMemo(() => status?.target_operators || [], [status]);
  // the map's operators: up to MAP_TARGETS target-list names (none = every operator), remembered between visits
  const [mapTargets, setMapTargets] = useRemembered("atlas.map.operators", []);
  // a remembered value that isn't a list counts as no operator picked
  const pickedTargets = useMemo(() => {
    if (Array.isArray(mapTargets)) return mapTargets;
    return [];
  }, [mapTargets]);
  const target = pickedTargets;  // what the map's requests send (an empty list = every operator)
  const targetKey = pickedTargets.join("|");
  const [formation, setFormation] = useState(null);  // wells with this formation only (null = every well)
  const [field, setField] = useState(null);          // wells in this field only (null = every well)
  const [rateRange, setRateRange] = useState(null);          // wells with a 12-mo avg boe/d in "lo-hi" (null = every well)
  const [top, setTop] = useState(null);              // only the N best wells by that rate among those kept (null = all)
  const [dataKinds, setDataKinds] = useState(null);  // wells with every kind of data ticked (Files, Drilling...; null = all)
  const [mapProvince, setMapProvince] = useState(FIRST_PROVINCE);  // the map's province (null = all three)
  const [summary, setSummary] = useState(null);       // counts, where the data is, operator names (/map/layers)
  const [view, setView] = useState(null);             // {bbox, zoom}: what the map shows (MapView reports it)
  const [points, setPoints] = useState(null);         // the points in the view (/map/view)
  const [error, setError] = useState(null);
  const [show, setShow] = useState(FIRST_SHOW);
  const [pipes, setPipes] = useState({ key: null, data: null });    // the view's pipelines, asked for when the layer is on
  const [pipeError, setPipeError] = useState(null);
  const [grid, setGrid] = useState(null);                            // the township grid, asked for once when switched on
  const [landProvinces, setLandProvinces] = useState(null);         // { AB: parcels, SK: parcels }: where land sales are
  const [landData, setLandData] = useState({});                      // each province's parcels, asked for when shown
  const [rightProvinces, setRightProvinces] = useState(null);       // { AB: rights, ... }: where mineral rights are
  const [rightData, setRightData] = useState({});                    // each province's rights, asked for when shown
  const [landPeriod, setLandPeriod] = useRemembered("atlas.map.landPeriod", "year");
  const [landBuyer, setLandBuyer] = useState("");                    // the Buyer filter's text ("" = every buyer)
  const [colourBy, setColourBy] = useState("status");
  const [statuses, setStatuses] = useState(FIRST_STATUSES);
  const [facilityStatuses, setFacilityStatuses] = useState(ALL_FACILITY_STATUSES);
  const [pipelineStatuses, setPipelineStatuses] = useState(ALL_PIPELINE_STATUSES);
  const shownFacilityStatuses = groupParam(facilityStatuses, ALL_FACILITY_STATUSES);
  const shownPipelineStatuses = groupParam(pipelineStatuses, ALL_PIPELINE_STATUSES);
  const [picked, setPicked] = useState(null);           // {kind, id}
  const [detail, setDetail] = useState({ data: null, loading: false, error: null });
  const [drawing, setDrawing] = useState(false);
  const [selection, setSelection] = useState(NO_SELECTION);
  const [shapes, setShapes] = useState([]);
  const [combined, setCombined] = useState({ data: null, loading: false, error: null });
  const [more, setMore] = useState(null);                // "detail" | "selection" | "well3d": the window open
  const [wells3d, setWells3d] = useState(() => new Set()); // PROTOTYPE: the wells with a 3D well view (client data)
  useEffect(() => {
    getWells3d().then(d => setWells3d(new Set(d.wells || []))).catch(() => {});
  }, [dataVersion]);
  const [exporting, setExporting] = useState(false);
  const [flyTo, setFlyTo] = useState(null);
  const [basemap, setBasemap] = useRemembered("atlas.map.basemap", FIRST_BASEMAP);
  // the map page is dark in both themes: a light base map remembered from before becomes the dark one
  useEffect(() => {
    if (basemap === "light") setBasemap("dark");
  }, [basemap]);  // eslint-disable-line react-hooks/exhaustive-deps
  // production per day (average) or per month, everywhere on Home: hover, Details, Selection, table, key, More details
  const [rate, setRate] = useRemembered("atlas.more.rate", "day");
  // the operator's name under wells and facilities and along pipelines when zoomed in, each switched in Layers
  const [names, setNames] = useRemembered("atlas.map.names", FIRST_NAMES);
  // the side navbar's open panel (null = only the icons): Filters at first on a wide screen; on a phone none
  const [panel, setPanel] = useRemembered("atlas.home.side", "filters");
  const [sheet, setSheet] = useState(null);
  // a panel opens as a sheet on a phone, beside the rail otherwise
  const openPanel = key => {
    if (phone) setSheet(key);
    else setPanel(key);
  };
  const [tableOpen, setTableOpen] = useRemembered("atlas.home.table", false);   // the table drawer at the bottom
  const [tableHeight, setTableHeight] = useRemembered("atlas.home.tableHeight", TABLE_HEIGHT);
  const asked = useRef(0);

  useEffect(() => {  // a name no longer on the target list drops out
    if (targets.length && pickedTargets.some(n => !targets.some(t => t.name === n))) {
      setMapTargets(pickedTargets.filter(n => targets.some(t => t.name === n)));
    }
  }, [targets, targetKey]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let current = true;
    setError(null);
    getMapLayers(target, mapProvince, formation, field, rateRange, top, dataKinds).then(d => {
      if (!current) return;
      setSummary(d);
      // a formation or field the province or operators don't have is let go
      if (formation && !(d.formations || []).some(([name]) => name === formation)) setFormation(null);
      if (field && !(d.fields || []).some(([name]) => name === field)) setField(null);
    }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [targetKey, mapProvince, formation, field, rateRange, top, dataKinds, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  // (a new data version, after an update: the old map stays until the new one arrives)
  // the points in the view, for the layers switched on and the statuses shown (asked again after each move)
  const shownPoints = POINT_LAYERS.filter(k => show[k]).join(",");
  const shownStatuses = groupParam(statuses, ALL_STATUSES);
  useEffect(() => {
    if (!view) return;
    const control = new AbortController();  // a newer view cancels this one's request
    const timer = setTimeout(() => {
      getMapView({ bbox: view.bbox, target, statuses: shownStatuses, layers: shownPoints || "none",
                   province: mapProvince, formation, field, rate: rateRange, top, has: dataKinds, facility_statuses: shownFacilityStatuses, signal: control.signal })
        .then(d => { setPoints(d); setError(null); })
        .catch(e => { if (!aborted(e)) setError(e.message); });
    }, VIEW_WAIT);
    return () => { control.abort(); clearTimeout(timer); };
  }, [view, targetKey, mapProvince, formation, field, rateRange, top, dataKinds, shownPoints, shownStatuses, shownFacilityStatuses, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps
  const data = useMemo(() => {
    if (!points || !summary) return null;
    return { ...points, operators: summary.operators };
  }, [points, summary]);

  // the pipelines of the view: one request at a time (a newer view cancels the older one), retried once when the
  // connection drops (e.g. while the backend restarts); a failure shows its own note and clears on the next success
  // (none before the map has reported its view)
  let pv = null;
  let pipeKey = null;
  if (view) {
    pv = pipeView(view.bbox, view.zoom);
    pipeKey = `${targetKey}|${mapProvince}|${pv.bbox.join(",")}|${pv.zoom}|${pipeLimit(pv.zoom)}`
      + `|${shownPipelineStatuses || ""}|${dataVersion}`;
  }
  useEffect(() => {
    if (!show.pipelines || !pipeKey || pipes.key === pipeKey) return;
    const control = new AbortController();
    const ask = () => getMapPipelines({ target, bbox: pv.bbox, limit: pipeLimit(pv.zoom), province: mapProvince,
                                        zoom: pv.zoom, pipeline_statuses: shownPipelineStatuses, signal: control.signal });
    const timer = setTimeout(() => {
      ask().catch(e => {
        if (aborted(e) || !(e instanceof TypeError)) throw e;  // TypeError = no answer at all ("Failed to fetch")
        return new Promise(resolve => setTimeout(resolve, 1500)).then(() => {
          if (control.signal.aborted) return null;
          return ask();
        });
      })
        .then(d => { if (d) { setPipes({ key: pipeKey, data: d }); setPipeError(null); } })
        .catch(e => { if (!aborted(e)) setPipeError(e.message); });
    }, VIEW_WAIT);
    return () => { control.abort(); clearTimeout(timer); };
  }, [show.pipelines, pipeKey]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let current = true;
    getLandSaleProvinces().then(d => { if (current) setLandProvinces(d); }).catch(() => { if (current) setLandProvinces({}); });
    return () => { current = false; };
  }, []);
  // the land sale provinces the map shows (one, or every one with sales while all provinces are on)
  const landShown = useMemo(() => Object.keys(landProvinces || {}).filter(p => !mapProvince || p === mapProvince),
                            [landProvinces, mapProvince]);
  useEffect(() => {
    if (!show.land_sales) return;
    let current = true;
    landShown.filter(p => !landData[p]).forEach(p => getLandSales(p)
      .then(d => { if (current) setLandData(all => ({ ...all, [p]: d })); })
      .catch(e => { if (current) setError(e.message); }));
    return () => { current = false; };
  }, [show.land_sales, landShown]);  // eslint-disable-line react-hooks/exhaustive-deps
  // the parcels shown, the periods they offer (Next only with parcels on offer) and the chosen one's filter and count
  const land = useMemo(() => {
    const parts = landShown.map(p => landData[p]).filter(Boolean);
    const latest = parts.map(d => d.sales?.[0]).filter(Boolean).sort().pop() || null;
    const periods = LAND_SALE_PERIODS.filter(([k]) => k !== "next" || parts.some(d => d.offered?.length));
    let period = landPeriod;
    if (!periods.some(([k]) => k === period)) period = "year";
    const features = parts.flatMap(d => d.features);
    const buyer = landBuyer.trim();
    let filter = landFilterOf(period, latest);
    if (buyer && filter) filter = ["all", filter, buyerFilter(buyer)];
    else if (buyer) filter = buyerFilter(buyer);
    const shown = f => inLandPeriod(f.properties, period, latest) && (!buyer || hasBuyer(f.properties, buyer));
    return { geojson: { type: "FeatureCollection", features }, periods, period, filter, buyers: buyerNames(features),
             count: features.filter(shown).length, loaded: parts.length > 0 };
  }, [landShown, landData, landPeriod, landBuyer]);
  let landCount = null;  // the layer row's count, once its parcels are in
  if (land.loaded) landCount = land.count;

  useEffect(() => {
    let current = true;
    getRightProvinces().then(d => { if (current) setRightProvinces(d); }).catch(() => { if (current) setRightProvinces({}); });
    return () => { current = false; };
  }, []);
  // the mineral rights provinces the map shows, loaded when the layer is on
  const rightShown = useMemo(() => Object.keys(rightProvinces || {}).filter(p => !mapProvince || p === mapProvince),
                             [rightProvinces, mapProvince]);
  useEffect(() => {
    if (!show.rights) return;
    let current = true;
    rightShown.filter(p => !rightData[p]).forEach(p => getRights(p)
      .then(d => { if (current) setRightData(all => ({ ...all, [p]: d })); })
      .catch(e => { if (current) setError(e.message); }));
    return () => { current = false; };
  }, [show.rights, rightShown]);  // eslint-disable-line react-hooks/exhaustive-deps
  // the rights shown and the expiry window (today to a year out) the map marks
  const rights = useMemo(() => {
    const parts = rightShown.map(p => rightData[p]).filter(Boolean);
    const features = parts.flatMap(d => d.features);
    const day = offset => new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);
    const soon = [day(0), day(RIGHTS_EXPIRING_DAYS)];
    const expiring = features.filter(f => f.properties.x && f.properties.x >= soon[0] && f.properties.x <= soon[1]).length;
    let count = null;
    if (parts.length) count = features.length;
    return { geojson: { type: "FeatureCollection", features }, soon, expiring, count };
  }, [rightShown, rightData]);

  useEffect(() => {
    if (!show.grid || grid) return;
    let current = true;
    getMapGrid().then(d => { if (current) setGrid(d); }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [show.grid]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!picked) return setDetail({ data: null, loading: false, error: null });
    let current = true;
    setDetail(d => ({ ...d, loading: true, error: null }));
    getMapDetail(picked.kind, picked.id)
      .then(d => { if (current) setDetail({ data: d, loading: false, error: null }); })
      .catch(e => { if (current) setDetail({ data: null, loading: false, error: e.message }); });
    return () => { current = false; };
  }, [picked, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  // ---- the filters: operators, province, facility and pipeline statuses (the same ticks as in Layers), formation,
  // field. The layers and well statuses are set in Layers only. Reset to defaults (top of the Filters panel) puts the
  // filters back as the map opens, the province too; Reset to defaults in Layers does the same for the layers' own
  // settings; ‹ › steps through the wells and facilities they keep, best producers first, flying to each and opening
  // its details
  // the point layers on: "wells", "facilities", both ("all") or neither ("none")
  let pointType = "none";
  if (show.wells && show.facilities) pointType = "all";
  else if (show.wells) pointType = "wells";
  else if (show.facilities) pointType = "facilities";
  const layersChanged = SHOWN_LAYERS.some(k => !!show[k] !== !!FIRST_SHOW[k]);
  const filtered = pickedTargets.length > 0 || !!formation || !!field || !!rateRange || !!top || !!dataKinds || !!shownFacilityStatuses || !!shownPipelineStatuses
    || mapProvince !== FIRST_PROVINCE;
  // the Filters icon's badge: how many filters differ from the defaults (each operator picked counts as one)
  const otherFilters = [formation, field, rateRange, top, dataKinds, shownFacilityStatuses, shownPipelineStatuses, mapProvince !== FIRST_PROVINCE];
  const activeFilters = pickedTargets.length + otherFilters.filter(Boolean).length;
  // the Layers panel's own settings at their defaults: switches, statuses, colouring, base map
  const layersAtDefault = !layersChanged && sameStatuses(statuses, FIRST_STATUSES) && !shownFacilityStatuses
    && !shownPipelineStatuses && colourBy === "status" && basemap === FIRST_BASEMAP
    && Object.keys(FIRST_NAMES).every(k => (names?.[k] !== false) === FIRST_NAMES[k]);
  // two operators picked: wells take each operator's colour (the colours of their pills), until the user picks
  // another colouring; back to status when fewer are picked again, if Atlas had switched it
  const autoColour = useRef(false);
  const pickOperators = names => {
    if (names.length >= 2 && pickedTargets.length < 2 && colourBy !== "operator") {
      autoColour.current = true;
      setColourBy("operator");
    } else if (names.length < 2 && autoColour.current) {
      autoColour.current = false;
      if (colourBy === "operator") setColourBy("status");
    }
    setMapTargets(names);
  };
  // "Show on map" from Operator Data or Benchmarks: that operator and province, every other filter cleared; an area becomes
  // the Field filter when the map knows a field by that name (Petrinex / BCER fields; Saskatchewan pools and townships
  // aren't); a formation (Benchmarks) becomes the Formation filter once the map lists the operator's formations, then the
  // field from that formation's list
  const pendingField = useRef(null);
  const pendingFormation = useRef(null);
  const pendingFly = useRef(null);  // a picked point's place, flown to once the map has framed its operator
  // a picked point made visible whatever the filters were: no Rate or Top limit, its layer shown, its status group ticked
  // (every status of its layer when the request doesn't say which)
  const revealPick = p => {
    const layer = PICK_LAYER[p.kind];
    if (!layer) return;
    setRateRange(null);
    setTop(null);
    setDataKinds(null);
    setShow(prev => ({ ...prev, [layer]: true }));
    const tick = prev => {
      const next = new Set(prev);
      if (p.group && PICK_STATUSES[p.kind].has(p.group)) next.add(p.group);
      else PICK_STATUSES[p.kind].forEach(k => next.add(k));
      return next;
    };
    if (p.kind === "well") setStatuses(tick);
    else if (p.kind === "facility") setFacilityStatuses(tick);
    else setPipelineStatuses(tick);
  };
  const fieldNamed = (fields, name) => (fields || []).find(([f]) => String(f).toLowerCase() === String(name).toLowerCase())?.[0];
  useEffect(() => {
    if (!mapRequest) return;
    const targets = mapRequest.targets || [], province = mapRequest.province ?? null;
    const same = targets.join("|") === targetKey && province === mapProvince;
    pickOperators(targets);
    setMapProvince(province);
    setFormation(null);
    pendingFormation.current = mapRequest.formation || null;
    if (mapRequest.formation) {  // the formation first; the field waits for the formation's own list
      setField(null);
      pendingField.current = mapRequest.area || null;
      if (same) resolveFormation(summary);  // nothing else changes: the map's list is already here
    } else if (same) {  // the map's list of fields is already here
      let match = null;
      if (mapRequest.area) match = fieldNamed(summary?.fields, mapRequest.area) || null;
      setField(match);
      pendingField.current = null;
    } else {  // the field waits for the map's list for the new operators or province
      setField(null);
      pendingField.current = mapRequest.area || null;
    }
    const landAsk = mapRequest.land;  // from the Land Sales page: the land layer on, with its period and buyer
    if (landAsk) {
      setShow(prev => ({ ...prev, land_sales: true }));
      if (landAsk.period) setLandPeriod(landAsk.period);
      setLandBuyer(landAsk.buyer || "");
    }
    const p = mapRequest.pick;  // a well, facility, pipeline or land parcel from another page: shown, picked, flown to, Details open
    if (p) {
      if (p.kind !== "land_sale") revealPick(p);  // a parcel's layer is turned on above
      setPicked({ kind: p.kind, id: p.id });
      // the map frames the operator once its summary arrives: fly after that, or now when nothing changes
      let place = null;
      if (p.lat != null && p.lon != null) place = { lat: p.lat, lon: p.lon, zoomIn: true };
      if (same && !formation && !field && !mapRequest.formation) setFlyTo(place);
      else pendingFly.current = place;
      openPanel("details");
    } else if (landAsk) openPanel("layers");  // the land layer's period and Buyer search
    else if (!phone) setPanel("filters");
  }, [mapRequest?.at]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {  // after the formation and field asked for are set: each re-frames the map
    if (!summary || !pendingFly.current || pendingFormation.current || pendingField.current) return;
    setFlyTo(pendingFly.current);
    pendingFly.current = null;
  }, [summary]);
  // the formation asked for, from the map's list for the operators shown (an unknown one leaves every formation)
  // a fly that waited for the filters, now: when nothing more will re-frame the map (a name the map doesn't list)
  const flyNow = () => { if (pendingFly.current) { setFlyTo(pendingFly.current); pendingFly.current = null; } };
  const resolveFormation = list => {
    if (!pendingFormation.current || !list) return;
    const match = fieldNamed(list.formations, pendingFormation.current);
    pendingFormation.current = null;
    if (match) setFormation(match);
    else if (!pendingField.current) flyNow();
  };
  useEffect(() => { resolveFormation(summary); }, [summary]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!pendingField.current || !summary || pendingFormation.current) return;
    const match = fieldNamed(summary.fields, pendingField.current);
    pendingField.current = null;
    if (match) setField(match);
    else flyNow();
  }, [summary]);  // eslint-disable-line react-hooks/exhaustive-deps
  const clearFilters = () => {
    pickOperators([]);
    setMapProvince(FIRST_PROVINCE);
    setFormation(null);
    setField(null);
    setRateRange(null);
    setTop(null);
    setDataKinds(null);
    setFacilityStatuses(ALL_FACILITY_STATUSES);
    setPipelineStatuses(ALL_PIPELINE_STATUSES);
  };
  const resetLayers = () => {
    setShow(FIRST_SHOW);
    setStatuses(FIRST_STATUSES);
    setFacilityStatuses(ALL_FACILITY_STATUSES);
    setPipelineStatuses(ALL_PIPELINE_STATUSES);
    autoColour.current = false;
    setColourBy("status");
    setBasemap(FIRST_BASEMAP);
    setNames(FIRST_NAMES);
  };
  const stepLayers = ["wells", "facilities"].filter(k => show[k]).join(",") || "none";
  const stepQuery = { target, statuses: shownStatuses, layers: stepLayers, province: mapProvince, formation, field, rate: rateRange, top, has: dataKinds,
                      facility_statuses: shownFacilityStatuses };
  const stepKey = `${targetKey}|${mapProvince}|${formation || ""}|${field || ""}|${rateRange || ""}|${top || ""}|${dataKinds || ""}|${shownStatuses || ""}|${shownFacilityStatuses || ""}|${stepLayers}|${dataVersion}`;
  const [stepping, setStepping] = useState({ key: null, total: 0, at: null, busy: false });
  useEffect(() => {
    const control = new AbortController();
    setStepping({ key: stepKey, total: 0, at: null, busy: true });
    getMapStep({ ...stepQuery, signal: control.signal })
      .then(d => setStepping({ key: stepKey, total: d.total, at: null, busy: false }))
      .catch(e => { if (!aborted(e)) setStepping(v => ({ ...v, busy: false })); });
    return () => control.abort();
  }, [stepKey]);  // eslint-disable-line react-hooks/exhaustive-deps
  const stepBy = delta => {
    // from the current point; the first step goes to the first point (›) or the last (‹, index -1)
    let next;
    if (stepping.at != null) next = stepping.at + delta;
    else if (delta > 0) next = 0;
    else next = -1;
    setStepping(v => ({ ...v, busy: true }));
    getMapStep({ ...stepQuery, index: next }).then(d => {
      setStepping({ key: stepKey, total: d.total, at: d.index, busy: false });
      if (!d.item) return;
      setFlyTo({ lat: d.item.lat, lon: d.item.lon, zoomIn: true });
      setPicked({ kind: d.item.kind, id: d.item.id });
    }).catch(e => { setStepping(v => ({ ...v, busy: false })); setError(e.message); });
  };
  let stepNoun = "wells/fac.";
  if (pointType === "wells" || pointType === "facilities") stepNoun = pointType;
  // the stepper's count and place, once they belong to the current filters
  const stepCurrent = stepping.key === stepKey;
  let stepTotal = 0;
  let stepAt = null;
  if (stepCurrent) {
    stepTotal = stepping.total;
    stepAt = stepping.at;
  }

  // ---- the table (bottom drawer): the same filters' wells or facilities, 100 a page; a cell flies to its point
  // a kind with no point under the filters gets no tab (both kept when neither has any: the table then says so)
  const tableKinds = useMemo(() => {
    const on = ["wells", "facilities"].filter(k => show[k]);
    const raw = summary?.counts;
    let has = on;
    if (raw) has = on.filter(k => (raw[k] || 0) + (summary.unplaced?.[k] || 0) > 0);
    if (has.length) return has;
    return on;
  }, [show.wells, show.facilities, summary]);  // eslint-disable-line react-hooks/exhaustive-deps
  const tableQuery = { target, statuses: shownStatuses, province: mapProvince, formation, field, rate: rateRange, top, has: dataKinds,
                       facility_statuses: shownFacilityStatuses };
  const goTo = (kind, id, lat, lon) => {
    if (lat != null && lon != null) setFlyTo({ lat, lon, zoomIn: true });
    setPicked({ kind, id });
  };
  // the closed table's bar: the stepper's count, once it has loaded for the current filters
  let tableLabel = null;
  if (stepCurrent && !stepping.busy) tableLabel = `${stepping.total.toLocaleString()} ${stepNoun}`;
  const [showSelection, setShowSelection] = useState(0);  // "Show in table" on the selection panel (a counter: each click)
  const tableSelection = useMemo(() => ({ ...selection, shapes }), [selection, shapes]);
  const tableProps = { rate, kinds: tableKinds, query: tableQuery, view, onGo: goTo, picked, dataVersion, closedLabel: tableLabel,
                       selection: tableSelection, showSelection };

  // only what the map shows counts: the statuses and layers switched on (facility and pipeline statuses: null = all)
  let facilityStatusList = null;
  if (shownFacilityStatuses) facilityStatusList = [...facilityStatuses];
  let pipelineStatusList = null;
  if (shownPipelineStatuses) pipelineStatusList = [...pipelineStatuses];
  const body = { ...selection, shapes, target, statuses: [...statuses], province: mapProvince, formation, field, rate: rateRange, top, has: dataKinds,
                 layers: Object.keys(show).filter(k => show[k]),
                 facility_statuses: facilityStatusList,
                 pipeline_statuses: pipelineStatusList };
  const selecting = selection.wells.length + selection.facilities.length + shapes.length > 0;
  useEffect(() => {
    if (!selecting) return setCombined({ data: null, loading: false, error: null });
    const n = ++asked.current;
    setCombined(c => ({ ...c, loading: true, error: null }));
    const timer = setTimeout(() => {
      postMapSelection(body)
        .then(d => { if (n === asked.current) setCombined({ data: d, loading: false, error: null }); })
        .catch(e => { if (n === asked.current) setCombined({ data: null, loading: false, error: e.message }); });
    }, 150);
    return () => clearTimeout(timer);
  }, [selection, shapes, targetKey, mapProvince, formation, field, rateRange, top, dataKinds, statuses, show, facilityStatuses, pipelineStatuses]);  // eslint-disable-line react-hooks/exhaustive-deps

  // The layers' counts (the whole map, for the operators picked) and "colour by operator": each operator picked in its
  // colour (its whole company group), else the three operators with most wells on the map; each named in the legend
  const { counts, operators } = useMemo(() => {
    const c = summary?.counts || {};
    const picked = (summary?.targets || []).map((t, i) => ({ name: t.name, codes: t.codes, colour: OPERATOR_COLOURS[i],
                                                              shape: OPERATOR_SHAPES[i] }));
    // a layer's count under its status ticks: the whole total while every status is ticked (or no breakdown came),
    // else the ticked statuses' counts added up
    const shownOf = (chosen, all, total, byGroup) => {
      if (chosen.size === all.size || !byGroup) return total;
      return [...chosen].reduce((n, k) => n + (byGroup[k] || 0), 0);
    };
    // the Wells count follows the status ticks too (the statuses shown), as the stepper and the table do; the
    // Facilities and Pipelines counts follow their own ticks the same way
    const shownWells = shownOf(statuses, ALL_STATUSES, c.wells, c.statuses);
    // each operator picked in its colour, else the operators with most wells on the map
    let coloured = picked;
    if (!picked.length) {
      coloured = (summary?.top_operators || []).slice(0, OPERATOR_COLOURS.length)
        .map((ba, i) => ({ name: summary.operators[ba]?.[0] || ba, codes: [ba], colour: OPERATOR_COLOURS[i] }));
    }
    return {
      counts: { wells: shownWells, facilities: shownOf(facilityStatuses, ALL_FACILITY_STATUSES, c.facilities, c.facility_statuses),
                incidents: c.incidents, dormant: c.dormant, moves: c.moves, status: c.statuses || {},
                pipelines: shownOf(pipelineStatuses, ALL_PIPELINE_STATUSES, c.pipelines, c.pipeline_statuses),
                facility_status: c.facility_statuses || {}, pipeline_status: c.pipeline_statuses || {} },
      operators: coloured
    };
  }, [summary, statuses, facilityStatuses, pipelineStatuses]);
  const operatorColours = useMemo(() => Object.fromEntries(operators.flatMap(o => o.codes.map(c => [c, o.colour]))), [operators]);
  const noData = pickedTargets.length > 0 && summary && !summary.counts.wells && !summary.counts.facilities;
  // Only what the operators picked have: the provinces with their wells or facilities (every one while none is picked,
  // or while a formation or field is chosen, as the province counts then follow it too and a province left out would
  // trap the choice; the current one always); the layers with any point for them (the map's own lines and grid
  // always; every layer while none is picked: map-wide then)
  const summaryNow = !!summary && (summary.target || []).join("|") === targetKey;  // not one for the operators before
  const provinceHasData = code => !code || code === mapProvince || !summaryNow || !pickedTargets.length || !!formation
    || !!field || !!summary.provinces?.[code];
  useEffect(() => {  // the province picked has nothing of theirs: the first province that has some
    if (!summaryNow || !pickedTargets.length || !mapProvince || formation || field || summary.provinces?.[mapProvince]) return;
    const next = MAP_PROVINCES.find(([code]) => code && summary.provinces?.[code]);
    if (next) setMapProvince(next[0]);
  }, [summary]);  // eslint-disable-line react-hooks/exhaustive-deps
  const shownLayers = useMemo(() => {
    const raw = summary?.counts;
    if (!pickedTargets.length || !raw) return SHOWN_LAYERS;
    return SHOWN_LAYERS.filter(k => raw[k] == null || raw[k] + (summary.unplaced?.[k] || 0) > 0);
  }, [summary, pickedTargets.length]);
  // land sales only where a province shown has them
  const layersShown = useMemo(() => shownLayers.filter(k => (k !== "land_sales" || landShown.length > 0)
                                                        && (k !== "rights" || rightShown.length > 0)),
                              [shownLayers, landShown, rightShown]);
  // Compare: while two operators are picked, each one's wells as the map shows them (the same filters and layers)
  const comparing = pickedTargets.length === 2 && operators.length === 2;
  const compareQuery = { target: pickedTargets, statuses: [...statuses], province: mapProvince, formation, field, rate: rateRange, top, has: dataKinds,
                         layers: Object.keys(show).filter(k => show[k]) };
  // Compare's picked wells (either operator's: each joins its own operator's side) and its pick tool: "click" (a well
  // clicked is picked or dropped), "area" (a shape drawn adds the two operators' wells inside it) or null (clicks open
  // details). The click tool is on whenever the panel opens; picks belong to the operators they were made for.
  const [comparePicks, setComparePicks] = useState([]);
  const [compareTool, setCompareTool] = useState(null);
  const [compareAll, setCompareAll] = useState([false, false]);
  const [comparePage, setComparePage] = useState(null);  // the Compare window's page to open on (its Wells: a side's picks)  // a side switched back to All while it has picks
  const compareOpen = comparing && (panel === "compare" || sheet === "compare");
  useEffect(() => {
    if (compareOpen) setCompareTool("click");
    else setCompareTool(null);
  }, [compareOpen]);
  useEffect(() => {
    setComparePicks([]);
    setCompareAll([false, false]);
  }, [targetKey]);
  useEffect(() => {
    if (compareTool === "area") setDrawing(true);
    else if (compareOpen) setDrawing(false);
  }, [compareTool]);  // eslint-disable-line react-hooks/exhaustive-deps
  const toggleComparePick = id => setComparePicks(list => {
    if (list.includes(id)) return list.filter(x => x !== id);
    return [...list, id];
  });
  // a shape drawn: Compare's Area adds the wells inside it (then back to clicking); otherwise it's a selection area
  const onShape = shape => {
    setDrawing(false);
    if (compareTool !== "area") {
      setShapes(list => [...list, shape]);
      return;
    }
    setCompareTool("click");
    postMapCompareArea({ ...compareQuery, shapes: [shape] })
      .then(d => setComparePicks(list => [...list, ...d.wells.filter(id => !list.includes(id))]))
      .catch(e => setError(e.message));
  };
  const onDrawCancel = () => {
    setDrawing(false);
    if (compareTool === "area") setCompareTool("click");
  };
  // where a well, facility or incident is (from the layers), for the camera and the picked point's highlight
  const places = useMemo(() => {
    const at = (table, kind) => namedRows(table).map(r => [`${kind}:${r.get("id")}`, { lat: r.get("lat"), lon: r.get("lon") }]);
    return new Map([...at(data?.wells, "well"), ...at(data?.facilities, "facility"), ...at(data?.incidents, "incident")]);
  }, [data]);
  // wells on exactly the same point, for a picked well's "Other wells at this point"
  const sameSpot = useMemo(() => {
    const at = new Map();
    namedRows(data?.wells || { fields: [], rows: [] }).forEach(r => {
      const key = `${r.get("lat")},${r.get("lon")}`;
      at.set(key, [...(at.get(key) || []), { id: r.get("id"), name: r.get("name"), label: r.get("label") }]);
    });
    return at;
  }, [data]);
  let siblings = [];
  const wellPlace = picked?.kind === "well" && places.get(`well:${picked.id}`);
  if (wellPlace) siblings = (sameSpot.get(`${wellPlace.lat},${wellPlace.lon}`) || []).filter(w => w.id !== picked.id);
  // the picked facility's listed wells, ringed on the map
  const related = useMemo(() => {
    if (picked?.kind === "facility" && detail.data?.kind === "facility") return detail.data.wells.map(w => w.id);
    return [];
  }, [picked, detail.data]);
  // a picked facility's links to its listed wells: a line to each well drawn elsewhere, and its "N wells" tag
  const links = useMemo(() => {
    const at = picked?.kind === "facility" && places.get(`facility:${picked.id}`);
    if (!at || !related.length) return null;
    const from = [at.lon, at.lat];
    const lines = related.map(id => places.get(`well:${id}`)).filter(Boolean)
      .filter(w => metresApart(w, at) >= LINK_MIN_M)  // wells beside the facility need no line
      .map(w => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [from, [w.lon, w.lat]] } }));
    let noun = "well";
    if (related.length > 1) noun = "wells";
    const label = { type: "Feature", properties: { label: `${related.length} ${noun}` },
                    geometry: { type: "Point", coordinates: from } };
    return { type: "FeatureCollection", features: [...lines, label] };
  }, [picked, related, places]);
  // the picked point's place: from the map's layers, else from its details (a point outside the view)
  let focus = null;
  if (picked && picked.kind !== "land_sale" && picked.kind !== "right") {  // a parcel or right is outlined instead
    const place = places.get(`${picked.kind}:${picked.id}`);
    if (place) focus = place;
    else if (detail.data?.kind === picked.kind && detail.data.lat != null) {
      focus = { lat: detail.data.lat, lon: detail.data.lon };
    }
  }
  // a point picked in the More details window: its details in the side panel, highlighted, the camera flying to it
  const openFromWindow = (kind, id) => {
    setMore(null);
    setPicked({ kind, id });
    openPanel("details");
    const place = places.get(`${kind}:${id}`);
    if (place) setFlyTo({ ...place, zoomIn: true });
  };

  const pick = (kind, id, shift) => {
    // Compare's click tool: a well clicked joins (or leaves) the comparison instead of opening its details
    if (compareTool === "click" && kind === "well" && !shift) {
      toggleComparePick(id);
      return;
    }
    if (shift && (kind === "well" || kind === "facility")) {
      let key = "facilities";
      if (kind === "well") key = "wells";
      // Shift+click adds the point to the selection, or takes it out when it's already in
      setSelection(sel => {
        let list;
        if (sel[key].includes(id)) list = sel[key].filter(x => x !== id);
        else list = [...sel[key], id];
        return { ...sel, [key]: list };
      });
      return;
    }
    if (kind) {
      setPicked({ kind, id });
      openPanel("details");  // a point clicked on the map opens its details in the side navbar
    } else setPicked(null);
  };
  const clear = () => {
    setSelection(NO_SELECTION);
    setShapes([]);
    setDrawing(false);
  };
  const exportSelection = () => {
    setExporting(true);
    downloadMapSelection(body).catch(e => setCombined(c => ({ ...c, error: e.message }))).finally(() => setExporting(false));
  };

  // ---- the guided demo: its start resets the map to the demo well's province with no filters, then each step sets
  // Home's whole state (operators, panel, the well picked, a window, the selected area, the ruler, the table, layers), so
  // Back and Next work from any step; its end puts the map back as it opens. It follows the demo operator's own well
  // (demo.well); the 3D step uses the example well with client data (licence DEMO_LICENCE, its company anonymized).
  const [demoWell, setDemoWell] = useState(null);        // { kind, id, lat, lon } of demo.well (BC, a WA number)
  const [exampleWell, setExampleWell] = useState(null);  // the same for licence DEMO_LICENCE (AB)
  const [demoSearch, setDemoSearch] = useState(null);
  const [demoTab, setDemoTab] = useState(null);
  const [demoMeasure, setDemoMeasure] = useState(null);
  const demoRun = demo?.run;
  // the demo's operators: its own; for Compare, it and the first other BC operator on the target list
  let demoPeer = null;
  if (demo) demoPeer = targets.find(t => t.name !== demo.operator && (t.provinces || []).includes("BC"))?.name;
  const resetHome = province => {
    clearFilters();
    setMapProvince(province);
    setShow(FIRST_SHOW);
    setColourBy("status");
    setPicked(null);
    setMore(null);
    clear();
    setTableOpen(false);
  };
  useEffect(() => {
    if (!demoRun) return undefined;
    // the demo well is in BC; without one the demo starts in Alberta, at the example well
    let demoProvince = "AB";
    if (demo.well) demoProvince = "BC";
    resetHome(demoProvince);
    let current = true;
    const well = list => list.filter(f => f.kind === "well");
    if (demo.well) {
      getMapSearch(demo.well, null, "BC").then(found => {
        if (current) setDemoWell(well(found).find(f => String(f.id) === demo.well) || well(found)[0] || null);
      }).catch(e => setError(e.message));
    } else setDemoWell(null);
    getMapSearch(DEMO_LICENCE, null, "AB").then(found => { if (current) setExampleWell(well(found)[0] || null); })
      .catch(() => {});
    return () => { current = false; };
  }, [demoRun]);  // eslint-disable-line react-hooks/exhaustive-deps
  const wasDemo = useRef(false);
  useEffect(() => {
    if (demo) wasDemo.current = true;
    else if (wasDemo.current) {
      wasDemo.current = false;
      resetHome(FIRST_PROVINCE);
      setDemoSearch(null);
      setDemoMeasure(null);
      setPanel("filters");
    }
  }, [!!demo]);  // eslint-disable-line react-hooks/exhaustive-deps
  const step = demo?.step;
  useEffect(() => {
    if (!step) return;
    if (!step.home) { setMore(null); return; }  // another page's step: Home's windows (on the page's body) close
    const h = step.home;
    // the operators: the demo operator's wells, or it and a peer (Compare); a change re-frames the map, so a fly waits for it
    const wantedNames = [demo.operator];
    if (h.operators === "compare" && demoPeer) wantedNames.push(demoPeer);
    const wanted = wantedNames.filter(Boolean);
    const reframe = wanted.join("|") !== targetKey;
    pickOperators(wanted);  // always: the demo's start has just cleared them in the same pass
    openPanel(h.panel);
    let pickWell = demoWell;
    if (h.example) pickWell = exampleWell;
    // the Search step types the demo well's number into Search
    if (h.search && demoWell) setDemoSearch({ text: demo.well, at: Date.now() });
    else setDemoSearch(null);
    if (h.pick && pickWell) {
      if (picked?.id !== pickWell.id || reframe) {
        const place = { lat: pickWell.lat, lon: pickWell.lon };
        if (reframe) pendingFly.current = place; else setFlyTo(place);
        setPicked({ kind: pickWell.kind, id: pickWell.id });
      }
    } else if (!h.pick) setPicked(null);
    if (h.ruler && demoWell) setDemoMeasure(demoLegs(demoWell));
    else setDemoMeasure(null);
    if (h.select && demoWell) setShapes([demoBox(demoWell)]);
    else setShapes([]);
    setSelection(NO_SELECTION);
    setDrawing(false);
    setMore(h.more || null);
    setDemoTab(h.tab || null);
    if (h.table) { setShowSelection(n => n + 1); setTableOpen(true); } else setTableOpen(false);
    setShow(v => ({ ...v, pipelines: !!h.layers, incidents: !!h.layers }));
  }, [step, demoWell, exampleWell]);  // eslint-disable-line react-hooks/exhaustive-deps

  // ---- the pieces, placed below for a wide screen or a phone
  const statusPanel = (
    <StatusPanel status={status} statusError={statusError} running={running} job={job} onUpdate={startUpdate}
      error={startError} />
  );
  // A status picker in Filters: only the groups the map has (count above 0; all while the counts load), none when it
  // has none. The ticks of the groups left out stay as they are, and every group shown ticked = every group ticked.
  const statusPicker = (label, groups, byGroup, chosen, setChosen) => {
    let shown = groups;
    if (byGroup && Object.keys(byGroup).length) shown = groups.filter(([k]) => byGroup[k] > 0);
    if (!shown.length) return null;
    const keys = shown.map(([k]) => k);
    const hidden = [...chosen].filter(k => !keys.includes(k));
    const onTick = v => {
      if (v.length === keys.length) setChosen(new Set(groups.map(([k]) => k)));
      else setChosen(new Set([...v, ...hidden]));
    };
    return (
      <TickPicker label={label} plural="Statuses" value={[...chosen].filter(k => keys.includes(k))} least={1}
        onChange={onTick}
        options={shown.map(([key, l]) => ({ value: key, label: l, count: byGroup?.[key] || 0 }))} />
    );
  };
  const facilityPicker = statusPicker("Facility status", FACILITY_STATUS, counts.facility_status, facilityStatuses, setFacilityStatuses);
  const pipelinePicker = statusPicker("Pipeline status", PIPELINE_STATUS, counts.pipeline_status, pipelineStatuses, setPipelineStatuses);
  // The Filters panel: whose and where (operators, province, search), what is shown (layers, each one's statuses,
// formation, field), then how
  // to work with them (select, step through the filtered points, clear filters); stacked for the side panel
  let changesNote = "No changes";
  if (activeFilters) changesNote = `${activeFilters} changed`;
  let defaultsStyle = { ...ui.chip };
  if (!filtered) defaultsStyle = { ...ui.chip, ...s.off };  // nothing to put back: the button looks off
  const filtersPanel = (
    <div style={s.stack}>
      <div style={s.resetRow}>
        <span style={ui.muted}>{changesNote}</span>
        <button type="button" onClick={clearFilters} disabled={!filtered} style={defaultsStyle}>
          <Icon as={RotateCcw} />Defaults</button>
      </div>
      <div style={s.field}><span style={ui.label}>Operators</span>
        <OperatorPicker targets={targets} value={pickedTargets} onChange={pickOperators} max={MAP_TARGETS}
          colours={OPERATOR_COLOURS} province={mapProvince} /></div>
      <label style={s.field}><span style={ui.label}>Province</span>
        <select style={s.select} value={mapProvince || ""} aria-label="Province" onChange={e => setMapProvince(e.target.value || null)}>
          {MAP_PROVINCES.filter(([code]) => provinceHasData(code)).map(([code, label]) => (
            <option key={label} value={code || ""}>{label}</option>
          ))}
        </select></label>
      {show.facilities && facilityPicker && <div style={s.field}><span style={ui.label}>Facilities</span>{facilityPicker}</div>}
      {show.pipelines && pipelinePicker && <div style={s.field}><span style={ui.label}>Pipelines</span>{pipelinePicker}</div>}
      {(!summary || summary.formations?.length > 0 || formation) && <div style={s.field}><span style={ui.label}>Formation</span>
        <FormationPicker formations={summary?.formations} value={formation} onChange={setFormation} /></div>}
      {(!summary || summary.fields?.length > 0 || field) && <div style={s.field}><span style={ui.label}>Field</span>
        <FieldPicker fields={summary?.fields} value={field} onChange={setField} /></div>}
      {show.wells && <div style={s.field}><span style={ui.label}>Rate · 12-mo</span>
        <RateFilter rate={rateRange} onRate={setRateRange} top={top} onTop={setTop} perMonth={rate === "month"}
          onUnit={setRate} /></div>}
      {show.wells && <div style={s.field}><span style={ui.label}>Data</span>
        <DataFilter value={dataKinds} onChange={setDataKinds} province={mapProvince} /></div>}
      <div style={s.field}><span style={ui.label}>Search</span>
        <SearchBox target={target} province={mapProvince} preset={demoSearch} onChoose={item => { setFlyTo({ lat: item.lat, lon: item.lon }); setPicked({ kind: item.kind, id: item.id }); }} /></div>
      <div style={s.field}><span style={ui.label}>Select</span>
        <div style={s.tools} role="group" aria-label="Select">
          <button type="button" aria-pressed={!drawing} onClick={() => setDrawing(false)}
            style={styleIf(ui.chip, !drawing, ui.chipOn)}><Icon as={MousePointer2} />Click</button>
          <button type="button" aria-pressed={drawing} onClick={() => setDrawing(true)}
            style={styleIf(ui.chip, drawing, ui.chipOn)}><Icon as={Lasso} />Draw area</button>
          {(selecting || drawing) && <button type="button" onClick={clear} style={ui.chip}><Icon as={X} />Clear</button>}
        </div></div>
      <div style={s.field}><span style={ui.label}>Step through</span>
        <div style={s.tools} role="group" aria-label="Filters">
          <StepThrough total={stepTotal} at={stepAt} noun={stepNoun} busy={stepping.busy} onStep={stepBy} />
        </div></div>
    </div>
  );
  // a picked point's details: the side navbar's Details panel (a sheet on a phone), never opened by itself; with
  // nothing picked it asks for a point
  let side;
  if (picked) {
    // More details for a well or facility; the 3D view for a well with client data
    let onMoreDetail = null;
    if (["well", "facility"].includes(detail.data?.kind)) onMoreDetail = () => setMore("detail");
    let on3d = null;
    if (detail.data?.kind === "well" && wells3d.has(picked.id)) on3d = () => setMore("well3d");
    side = (
      <DetailPanel detail={detail.data} loading={detail.loading} error={detail.error} siblings={siblings} rate={rate}
        onOpen={(kind, id) => setPicked({ kind, id })} onMore={onMoreDetail} on3d={on3d}
        onSelectArea={rings => { setShapes(ringShapes(rings)); openPanel("selection"); }} />
    );
  } else {
    side = (
      <div style={s.stack}>
        <span style={ui.muted}>No point picked.</span>
      </div>
    );
  }
  // the selection's combined numbers: the side navbar's Selection panel (how to make one while there is none)
  let selectionPanel;
  if (selecting) {
    let onMoreSelection = null;
    if (combined.data) onMoreSelection = () => setMore("selection");
    selectionPanel = (
      <SelectionPanel inNav result={combined.data} loading={combined.loading} error={combined.error} rate={rate}
        counts={{ shapes: shapes.length, points: selection.wells.length + selection.facilities.length }}
        onExport={exportSelection} exporting={exporting} onClear={clear}
        onMore={onMoreSelection}
        onTable={() => { setShowSelection(n => n + 1); if (phone) setSheet("table"); else setTableOpen(true); }} />
    );
  } else {
    selectionPanel = (
      <div style={s.stack}>
        <span style={{ ...ui.muted, ...ui.iconRow }}>
          No selection.<InfoTip label="How to select">Draw an area, or Shift+click points.</InfoTip></span>
        <button type="button" style={{ ...ui.chip, alignSelf: "flex-start" }} onClick={() => setDrawing(true)}
          aria-pressed={drawing}><Icon as={Lasso} />Draw area</button>
      </div>
    );
  }
  const layers = (
    <LayerRail layers={layersShown} counts={{ ...counts, land_sales: landCount, rights: rights.count }} show={show} onShow={setShow} colourBy={colourBy}
      onColourBy={c => { autoColour.current = false; setColourBy(c); }} statuses={statuses} onStatuses={setStatuses} operators={operators}
      basemap={basemap} onBasemap={setBasemap} floating facilityStatuses={facilityStatuses}
      onFacilityStatuses={setFacilityStatuses} pipelineStatuses={pipelineStatuses} onPipelineStatuses={setPipelineStatuses}
      firstStatuses={[...FIRST_STATUSES]} onReset={resetLayers} atDefault={layersAtDefault} rate={rate} onRate={setRate}
      names={names || FIRST_NAMES} onNames={setNames} landPeriod={land.period} onLandPeriod={setLandPeriod}
      landPeriods={land.periods} landBuyer={landBuyer} onLandBuyer={setLandBuyer} landBuyers={land.buyers} rightsExpiring={rights.expiring} />
  );
  let mapPipelines = null;
  if (show.pipelines) mapPipelines = pipes.data;
  // Compare draws the second operator's wells as diamonds
  let altCodes = null;
  if (comparing) altCodes = operators[1].codes;
  // while Compare is open the map rings its picked wells (and hides the selection's areas) instead of the selection
  let mapSelected = selection, mapShapes = shapes;
  if (compareOpen) {
    mapSelected = { wells: comparePicks, facilities: [] };
    mapShapes = [];
  }
  let pickedPipe = null;
  if (picked?.kind === "pipeline") pickedPipe = picked.id;
  let pickedLand = null;  // the land sale parcel picked: outlined on the map
  if (picked?.kind === "land_sale") pickedLand = picked.id;
  let pickedRight = null;  // the mineral right picked: outlined on the map
  if (picked?.kind === "right") pickedRight = picked.id;
  // the map frames its points clear of the side panel and the table drawer (on a phone: an even margin)
  let fitPadding = 24;
  if (!phone) {
    let bottom = 40;
    if (tableOpen) bottom = tableHeight + 24;
    let left = 72;
    if (panel) left = 400;
    fitPadding = { top: 80, bottom, left, right: 24 };
  }
  let noDataWhere = "";
  if (noData && mapProvince) noDataWhere = ` in ${MAP_PROVINCES.find(([c]) => c === mapProvince)[1]}`;
  const map = (
    <>
      <MapView data={data} rate={rate} names={names || FIRST_NAMES} extent={summary?.extent} fitKey={`${mapProvince || "all"}|${targetKey}|${formation || ""}|${field || ""}|${demoRun || ""}`} onView={setView} pipelines={mapPipelines}
        grid={grid}
        show={show} colourBy={colourBy}
        operatorColours={operatorColours} altCodes={altCodes} measure={demoMeasure} statuses={statuses} selected={mapSelected} shapes={mapShapes} drawing={drawing}
        flyTo={flyTo} focus={focus} onPick={pick} onShape={onShape}
        onDrawCancel={onDrawCancel} visible={visible} basemap={basemap} related={related}
        pickedPipe={pickedPipe} links={links} fitPadding={fitPadding} landSales={land.geojson} landFilter={land.filter}
        pickedLand={pickedLand} rights={rights.geojson} rightsSoon={rights.soon} pickedRight={pickedRight} />
      {noData && <div className="home-note">No map data for {pickedTargets.join(" and ")}{noDataWhere}</div>}
      {show.pipelines && pipes.data?.partial && (
        <div className="home-note">Longest {pipes.data.features.length.toLocaleString()} of {pipes.data.total.toLocaleString()} pipelines · zoom in for all</div>
      )}
      {error && <div className="home-note home-note-error">{error}</div>}
      {!error && show.pipelines && pipeError && <div className="home-note home-note-error">Pipelines failed: {pipeError}</div>}
    </>
  );

  // the More details window, over everything, for the point or the selection shown in the side panel
  let moreWindow = null;
  if (more === "detail" && picked && ["well", "facility"].includes(detail.data?.kind)) {
    moreWindow = (
      <MoreDetails kind={detail.data.kind} detail={detail.data} onClose={() => setMore(null)} rate={rate}
        onRate={setRate} onOpen={openFromWindow} />
    );
  } else if (more === "selection" && selecting && combined.data) {  // whether or not a point is picked too (Details)
    moreWindow = (
      <MoreDetails kind="selection" body={body} result={combined.data} onClose={() => setMore(null)} rate={rate}
        onRate={setRate} onOpen={openFromWindow} />
    );
  } else if (more === "compare" && comparing) {
    moreWindow = (
      <MoreDetails kind="compare" body={{ ...compareQuery, picks: comparePicks, scopes: compareScopes(compareAll) }}
        operators={operators} onClose={() => setMore(null)} rate={rate}
        onRate={setRate} onOpen={openFromWindow} startPage={comparePage} />
    );
  } else if (more === "well3d" && picked && wells3d.has(picked.id)) {
    moreWindow = (
      <Suspense fallback={null}>
        <Well3DView id={picked.id} name={detail.data?.name || detail.data?.label} onClose={() => setMore(null)}
          tabRequest={demoTab} />
      </Suspense>
    );
  }

  // The side navbar's panels (one open at a time), in the order they're used: what the map shows (Layers, Filters), an
  // area then one point in it (Selection, Details), then Data; on a phone the table sits before Data, as sheets over
  // the bottom tab bar
  const selectedPoints = selection.wells.length + selection.facilities.length;
  let selectionBadge = shapes.length;
  if (!selectionBadge && selectedPoints) selectionBadge = true;
  let compareOperators = [];
  if (comparing) compareOperators = operators;
  const items = [
    { key: "layers", label: "Layers", icon: Layers },
    { key: "filters", label: "Filters", icon: SlidersHorizontal, badge: activeFilters },
    // two operators' production side by side (lit while two are picked)
    { key: "compare", label: "Compare", icon: GitCompareArrows, lit: comparing },
    // lit while a selection exists; the badge counts its drawn areas (a dot for points picked only)
    { key: "selection", label: "Selection", icon: SquareDashedMousePointer, lit: selecting,
      badge: selectionBadge },
    // a picked point's details: lit, with a dot, while a point is picked
    { key: "details", label: "Details", icon: Info, lit: !!picked, badge: !!picked },
    // the data's age, the admin's update, exports and the running or last update (badge while it runs)
    { key: "status", label: "Data", icon: Database, badge: running },
    // what Atlas is: the rail's very last button, under the demo
    { key: "about", label: "About", icon: BookOpen, bottom: true }
  ];
  const panels = { filters: filtersPanel, layers, details: side, selection: selectionPanel, status: statusPanel,
                   about: <AboutPanel />,
                   compare: <ComparePanel operators={compareOperators} picked={pickedTargets} query={compareQuery}
                                          picks={comparePicks} onPicks={setComparePicks} tool={compareTool}
                                          onTool={setCompareTool} allSides={compareAll} onAllSides={setCompareAll}
                                          rate={rate} onMore={page => { setComparePage(page || null); setMore("compare"); }}
                                          dataVersion={dataVersion} picker={
                                            <OperatorPicker targets={targets} value={pickedTargets} onChange={pickOperators}
                                              max={MAP_TARGETS} colours={OPERATOR_COLOURS} province={mapProvince} />} /> };
  const demoButton = { key: "demo", label: "Demo", icon: PlayCircle, lit: !!demo, onClick: onDemo };

  if (phone) {
    // the table goes just before Data (About stays last, after the demo)
    const data = items.findIndex(i => i.key === "status");
    const phoneItems = [...items.slice(0, data), { key: "table", label: "Table", icon: Table2 }, ...items.slice(data)];
    return (
      <DarkZone.Provider value={true}>
        <div className="home-page home-phone nav-chrome">
          <div className="home-map">{map}</div>
          <SideNav compact items={phoneItems} footer={demoButton} active={sheet} onActive={setSheet}
            panels={{ ...panels, table: <MapTable {...tableProps} docked={false} /> }} />
          {moreWindow}
        </div>
      </DarkZone.Provider>
    );
  }
  // dark in both themes (nav-chrome = tokens.css's dark colours; DarkZone darkens the windows it opens in portals)
  let pageClass = "home-page nav-chrome";
  if (tableOpen) pageClass = "home-page nav-chrome table-open";
  return (
    <DarkZone.Provider value={true}>
      <div className={pageClass} style={{ "--table-h": `${tableHeight}px` }}>
        <div className="home-map">{map}</div>
        <SideNav items={items} footer={demoButton} active={panel} onActive={setPanel} panels={panels} />
        <MapTable {...tableProps} open={tableOpen} onOpen={setTableOpen} height={tableHeight} onHeight={setTableHeight} />
        {moreWindow}
      </div>
    </DarkZone.Provider>
  );
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 12, padding: "12px 14px 16px" },
  resetRow: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap",
              paddingBottom: 10, borderBottom: `1px solid ${C.line}` },
  off: { opacity: 0.45, cursor: "default" },
  field: { display: "flex", flexDirection: "column", gap: 5, minWidth: 0 },
  tools: { display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" },
  select: { ...ui.input, width: "100%", padding: "6px 10px", cursor: "pointer" }
};
