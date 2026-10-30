import React, { useEffect, useMemo, useRef, useState } from "react";
import MapView from "../components/map/MapView";
import LayerRail from "../components/map/LayerRail";
import DetailPanel from "../components/map/DetailPanel";
import SelectionPanel from "../components/map/SelectionPanel";
import MoreDetails from "../components/map/MoreDetails";
import SearchBox from "../components/map/SearchBox";
import MapTable from "../components/map/MapTable";
import { OperatorPicker, FormationPicker, FieldPicker, StepThrough } from "../components/map/MapPicker";
import StatusPanel from "../components/home/StatusPanel";
import ReportComposer from "../components/run/ReportComposer";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { namedRows } from "../utils/rows";
import { startJob, getMapLayers, getMapView, getMapDetail, getMapPipelines, getMapLand, getMapGrid, getMapStep, postMapSelection, downloadMapSelection } from "../api/client";
import { STATUS, OPERATOR_COLOURS } from "../constants/map";
import { C, ui } from "../styles/theme";
import { Box, ChevronDown, FilterX, Mountain, ChevronUp, Lasso, Layers, Map as MapIcon, MousePointer2, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import Icon from "../components/common/Icon";

// Home: the map of British Columbia, Alberta and Saskatchewan filling the window, with Atlas's controls floating over it. Left: the status, the next
// report, the running or last action and exports (the former control panel). Top centre: the map's operator filter,
// search and the selection tools. Right: a picked point's details or a selection's combined numbers, and the layers.
// On a phone the map comes first and the panels sit under it as tabs. Kept mounted by App while another page shows, so
// the job, the report choices, the map view and the selection survive a page switch.
const SHOWN_LAYERS = ["wells", "facilities", "incidents", "dormant", "moves", "pipelines", "land", "grid"];
const POINT_LAYERS = ["wells", "facilities", "incidents", "dormant", "moves"];  // asked for per view
const VIEW_WAIT = 200;  // ms after the map stops before asking for the points in its view
// The map's provinces: one at a time (each regulator's data in one view, and fewer points to draw), BC first on opening
const MAP_PROVINCES = [["BC", "British Columbia"], ["AB", "Alberta"], ["SK", "Saskatchewan"], [null, "All provinces"]];
const FIRST_PROVINCE = "BC";
const MAP_TARGETS = 2;  // operators shown on the map at once
// pipelines sent for a view: zoomed out (a province or more) the longest few thousand, the trunk lines, else up to 10,000
const pipeLimit = zoom => (zoom < 7 ? 3000 : 10000);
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
const NO_SELECTION = { wells: [], facilities: [] };
// The type filter: which of the point layers Wells and Facilities are on (the same switches as in Layers)
const POINT_TYPES = [["wells", "Wells"], ["facilities", "Facilities"], ["all", "Wells and facilities"]];
const FIRST_TYPE = "wells";  // the map opens on wells (and Clear filters goes back to them)
const TABS = [["status", "Status and report"], ["layers", "Layers"], ["details", "Details"], ["table", "Table"]];
const TABLE_HEIGHT = 300;  // px: the table drawer when first opened (dragged taller or shorter, remembered)

const LINK_MIN_M = 25;  // a facility's wells closer than this get no link line (most sit at the facility's own point)
const metresApart = (a, b) => Math.hypot((a.lat - b.lat) * 111320, (a.lon - b.lon) * 111320 * Math.cos((a.lat * Math.PI) / 180));

export default function HomePage({ statusState, jobState, reportReady, visible, dataVersion }) {
  const { status, error: statusError } = statusState;
  const { job, setJob, running } = jobState;
  const phone = useMediaQuery("(max-width: 1100px)");  // the floating panels need ~1,100 px: below, map then tabs

  // ---- the next report (the former control panel)
  const [email, setEmail] = useState(true);
  const [chosen, setChosen] = useState(null);                 // report operators; null until the status loads
  const [province, setProvince] = useState(null);             // the report's province; null = every province
  const [recipientsText, setRecipientsText] = useState(null);
  const [startError, setStartError] = useState(null);
  useEffect(() => {
    if (!status) return;
    setChosen(prev => prev ?? status.report_operators);
    setRecipientsText(prev => prev ?? status.recipients.join(", "));
    if (status.job) setJob(status.job);
  }, [status, setJob]);
  const emailOn = email && !!status?.email_configured;
  const recipients = (recipientsText || "").split(/[\s,;]+/).filter(Boolean);
  const start = async kind => {
    setStartError(null);
    try {
      setJob(await startJob({ kind, email: emailOn, operators: chosen, recipients, province }));
    } catch (err) {
      setStartError(err.message);
    }
  };

  // ---- the map
  const targets = useMemo(() => status?.target_operators || [], [status]);
  // the map's operators: up to MAP_TARGETS target-list names (none = every operator), remembered between visits
  const [mapTargets, setMapTargets] = useRemembered("atlas.map.operators", []);
  const pickedTargets = useMemo(() => (Array.isArray(mapTargets) ? mapTargets : []), [mapTargets]);
  const target = pickedTargets;  // what the map's requests send (an empty list = every operator)
  const targetKey = pickedTargets.join("|");
  const [formation, setFormation] = useState(null);  // wells with this formation only (null = every well)
  const [field, setField] = useState(null);          // wells in this field only (null = every well)
  const [mapProvince, setMapProvince] = useState(FIRST_PROVINCE);  // the map's province (null = all three)
  const [summary, setSummary] = useState(null);       // counts, where the data is, operator names (/map/layers)
  const [view, setView] = useState(null);             // {bbox, zoom}: what the map shows (MapView reports it)
  const [points, setPoints] = useState(null);         // the points in the view (/map/view)
  const [error, setError] = useState(null);
  const [show, setShow] = useState({ wells: true, facilities: FIRST_TYPE !== "wells", incidents: false, dormant: false, moves: false,
                                     pipelines: false, land: false, grid: false });
  const [pipes, setPipes] = useState({ key: null, data: null });    // the view's pipelines, asked for when the layer is on
  const [pipeError, setPipeError] = useState(null);
  const [land, setLand] = useState({ key: null, data: null });       // the same for the Land layer
  const [grid, setGrid] = useState(null);                            // the township grid, asked for once when switched on
  const [colourBy, setColourBy] = useState("status");
  const [statuses, setStatuses] = useState(ALL_STATUSES);
  const [picked, setPicked] = useState(null);           // {kind, id}
  const [detail, setDetail] = useState({ data: null, loading: false, error: null });
  const [drawing, setDrawing] = useState(false);
  const [selection, setSelection] = useState(NO_SELECTION);
  const [shapes, setShapes] = useState([]);
  const [combined, setCombined] = useState({ data: null, loading: false, error: null });
  const [more, setMore] = useState(null);                // "detail" | "selection": the More details window
  const [exporting, setExporting] = useState(false);
  const [flyTo, setFlyTo] = useState(null);
  const [layersOpen, setLayersOpen] = useState(true);
  const [view3d, setView3d] = useRemembered("atlas.map.3d", false);
  const [terrain, setTerrain] = useRemembered("atlas.map.terrain", false);
  const [basemap, setBasemap] = useRemembered("atlas.map.base", "dark");  // raised terrain in 3D: slow on most laptops
  const [panelOpen, setPanelOpen] = useRemembered("atlas.home.panel", true);  // the left panel, hidden for a map view
  const [tableOpen, setTableOpen] = useRemembered("atlas.home.table", false);   // the table drawer at the bottom
  const [tableHeight, setTableHeight] = useRemembered("atlas.home.tableHeight", TABLE_HEIGHT);
  const [tab, setTab] = useState("status");
  const asked = useRef(0);

  useEffect(() => {  // a name no longer on the target list drops out
    if (targets.length && pickedTargets.some(n => !targets.some(t => t.name === n))) {
      setMapTargets(pickedTargets.filter(n => targets.some(t => t.name === n)));
    }
  }, [targets, targetKey]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let current = true;
    setError(null);
    getMapLayers(target, mapProvince, formation, field).then(d => {
      if (!current) return;
      setSummary(d);
      // a formation or field the province or operators don't have is let go
      if (formation && !(d.formations || []).some(([name]) => name === formation)) setFormation(null);
      if (field && !(d.fields || []).some(([name]) => name === field)) setField(null);
    }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [targetKey, mapProvince, formation, field, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  // (a new data version, after an update: the old map stays until the new one arrives)
  // the points in the view, for the layers switched on and the statuses shown (asked again after each move)
  const shownPoints = POINT_LAYERS.filter(k => show[k]).join(",");
  const shownStatuses = statuses.size === ALL_STATUSES.size ? null : [...statuses].sort().join(",");
  useEffect(() => {
    if (!view) return;
    const control = new AbortController();  // a newer view cancels this one's request
    const timer = setTimeout(() => {
      getMapView({ bbox: view.bbox, target, statuses: shownStatuses, layers: shownPoints || "none",
                   province: mapProvince, formation, field, signal: control.signal })
        .then(d => { setPoints(d); setError(null); })
        .catch(e => { if (!aborted(e)) setError(e.message); });
    }, VIEW_WAIT);
    return () => { control.abort(); clearTimeout(timer); };
  }, [view, targetKey, mapProvince, formation, field, shownPoints, shownStatuses, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps
  const data = useMemo(() => (points && summary ? { ...points, operators: summary.operators } : null), [points, summary]);

  // the pipelines of the view: one request at a time (a newer view cancels the older one), retried once when the
  // connection drops (e.g. while the backend restarts); a failure shows its own note and clears on the next success
  const pv = view ? pipeView(view.bbox, view.zoom) : null;
  const pipeKey = pv ? `${targetKey}|${mapProvince}|${pv.bbox.join(",")}|${pv.zoom}|${pipeLimit(pv.zoom)}|${dataVersion}` : null;
  useEffect(() => {
    if (!show.pipelines || !pipeKey || pipes.key === pipeKey) return;
    const control = new AbortController();
    const ask = () => getMapPipelines({ target, bbox: pv.bbox, limit: pipeLimit(pv.zoom), province: mapProvince,
                                        zoom: pv.zoom, signal: control.signal });
    const timer = setTimeout(() => {
      ask().catch(e => {
        if (aborted(e) || !(e instanceof TypeError)) throw e;  // TypeError = no answer at all ("Failed to fetch")
        return new Promise(resolve => setTimeout(resolve, 1500)).then(() => (control.signal.aborted ? null : ask()));
      })
        .then(d => { if (d) { setPipes({ key: pipeKey, data: d }); setPipeError(null); } })
        .catch(e => { if (!aborted(e)) setPipeError(e.message); });
    }, VIEW_WAIT);
    return () => { control.abort(); clearTimeout(timer); };
  }, [show.pipelines, pipeKey]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!show.land || (land.data && land.key === targetKey && land.version === dataVersion)) return;
    let current = true;
    getMapLand(target).then(d => { if (current) setLand({ key: targetKey, version: dataVersion, data: d }); }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [show.land, targetKey, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps
  const landData = land.key === targetKey ? land.data : null;
  useEffect(() => {
    if (!show.grid || grid) return;
    let current = true;
    getMapGrid().then(d => { if (current) setGrid(d); }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [show.grid]);  // eslint-disable-line react-hooks/exhaustive-deps
  // The three holders with most land shown get the operator hues; the rest are "Other holders"
  const landHolders = useMemo(() => {
    const area = {}, names = {};
    (landData?.features || []).filter(f => !f.properties.line).forEach(f => {
      const p = f.properties;
      if (!p.holder) return;
      area[p.holder] = (area[p.holder] || 0) + (p.area_ha || 0);
      names[p.holder] = p.holder_name || p.holder;
    });
    const ranked = Object.entries(area).sort((a, b) => b[1] - a[1]);
    const top = ranked.slice(0, OPERATOR_COLOURS.length).map(([holder], i) => ({ holder, name: names[holder], colour: OPERATOR_COLOURS[i] }));
    top.more = ranked.length > top.length;  // the legend lists "Other holders" only when some are left
    return top;
  }, [landData]);
  const landColours = useMemo(() => Object.fromEntries(landHolders.map(h => [h.holder, h.colour])), [landHolders]);

  useEffect(() => {
    if (!picked) return setDetail({ data: null, loading: false, error: null });
    let current = true;
    setDetail(d => ({ ...d, loading: true, error: null }));
    if (phone) setTab("details");
    getMapDetail(picked.kind, picked.id)
      .then(d => { if (current) setDetail({ data: d, loading: false, error: null }); })
      .catch(e => { if (current) setDetail({ data: null, loading: false, error: e.message }); });
    return () => { current = false; };
  }, [picked, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  // ---- the filters: operators, province, formation, type (= the Wells and Facilities layers) and well statuses (in
  // Layers). Clear filters resets all but the province; ‹ › steps through the wells and facilities they keep, best
  // producers first, flying to each and opening its details
  const pointType = show.wells && show.facilities ? "all" : show.wells ? "wells" : show.facilities ? "facilities" : "none";
  const setPointType = t => setShow(v => ({ ...v, wells: t !== "facilities", facilities: t !== "wells" }));
  const filtered = pickedTargets.length > 0 || !!formation || !!field || statuses.size !== ALL_STATUSES.size || pointType !== FIRST_TYPE;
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
  const clearFilters = () => {
    pickOperators([]);
    setFormation(null);
    setField(null);
    setStatuses(ALL_STATUSES);
    setPointType(FIRST_TYPE);
  };
  const stepLayers = ["wells", "facilities"].filter(k => show[k]).join(",") || "none";
  const stepQuery = { target, statuses: shownStatuses, layers: stepLayers, province: mapProvince, formation, field };
  const stepKey = `${targetKey}|${mapProvince}|${formation || ""}|${field || ""}|${shownStatuses || ""}|${stepLayers}|${dataVersion}`;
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
    const next = stepping.at == null ? (delta > 0 ? 0 : -1) : stepping.at + delta;
    setStepping(v => ({ ...v, busy: true }));
    getMapStep({ ...stepQuery, index: next }).then(d => {
      setStepping({ key: stepKey, total: d.total, at: d.index, busy: false });
      if (!d.item) return;
      setFlyTo({ lat: d.item.lat, lon: d.item.lon, zoomIn: true });
      setPicked({ kind: d.item.kind, id: d.item.id });
    }).catch(e => { setStepping(v => ({ ...v, busy: false })); setError(e.message); });
  };
  const stepNoun = pointType === "wells" ? "wells" : pointType === "facilities" ? "facilities" : "wells and facilities";

  // ---- the table (bottom drawer): the same filters' wells or facilities, 100 a page; a cell flies to its point
  const tableKinds = useMemo(() => ["wells", "facilities"].filter(k => show[k]), [show.wells, show.facilities]);  // eslint-disable-line react-hooks/exhaustive-deps
  const tableQuery = { target, statuses: shownStatuses, province: mapProvince, formation, field };
  const goTo = (kind, id, lat, lon) => {
    if (lat != null && lon != null) setFlyTo({ lat, lon, zoomIn: true });
    setPicked({ kind, id });
  };
  const tableLabel = stepping.key === stepKey && !stepping.busy ? `${stepping.total.toLocaleString()} ${stepNoun}` : null;
  const [showSelection, setShowSelection] = useState(0);  // "Show in table" on the selection panel (a counter: each click)
  const tableSelection = useMemo(() => ({ ...selection, shapes }), [selection, shapes]);
  const tableProps = { kinds: tableKinds, query: tableQuery, view, onGo: goTo, picked, dataVersion, closedLabel: tableLabel,
                       selection: tableSelection, showSelection };

  // only what the map shows counts: the statuses and layers switched on
  const body = { ...selection, shapes, target, statuses: [...statuses], province: mapProvince, formation, field,
                 layers: Object.keys(show).filter(k => show[k]) };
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
  }, [selection, shapes, targetKey, mapProvince, formation, field, statuses, show]);  // eslint-disable-line react-hooks/exhaustive-deps

  // The layers' counts (the whole map, for the operators picked) and "colour by operator": each operator picked in its
  // colour (its whole company group), else the three operators with most wells on the map; each named in the legend
  const { counts, operators } = useMemo(() => {
    const c = summary?.counts || {};
    const picked = (summary?.targets || []).map((t, i) => ({ name: t.name, codes: t.codes, colour: OPERATOR_COLOURS[i] }));
    return {
      counts: { wells: c.wells, facilities: c.facilities, incidents: c.incidents, dormant: c.dormant, moves: c.moves,
                status: c.statuses || {}, pipelines: c.pipelines,
                land: land.key === targetKey ? land.data?.features.filter(f => !f.properties.line).length : undefined },
      operators: picked.length ? picked : (summary?.top_operators || []).slice(0, OPERATOR_COLOURS.length)
        .map((ba, i) => ({ name: summary.operators[ba]?.[0] || ba, codes: [ba], colour: OPERATOR_COLOURS[i] }))
    };
  }, [summary, land, targetKey]);
  const operatorColours = useMemo(() => Object.fromEntries(operators.flatMap(o => o.codes.map(c => [c, o.colour]))), [operators]);
  const noData = pickedTargets.length > 0 && summary && !summary.counts.wells && !summary.counts.facilities;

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
  const siblings = picked?.kind === "well" && places.get(`well:${picked.id}`)
    ? (sameSpot.get(`${places.get(`well:${picked.id}`).lat},${places.get(`well:${picked.id}`).lon}`) || []).filter(w => w.id !== picked.id)
    : [];
  // the picked facility's listed wells, ringed on the map
  const related = useMemo(() => (picked?.kind === "facility" && detail.data?.kind === "facility"
    ? detail.data.wells.map(w => w.id) : []), [picked, detail.data]);
  // a picked facility's links to its listed wells: a line to each well drawn elsewhere, and its "N wells" tag
  const links = useMemo(() => {
    const at = picked?.kind === "facility" && places.get(`facility:${picked.id}`);
    if (!at || !related.length) return null;
    const from = [at.lon, at.lat];
    const lines = related.map(id => places.get(`well:${id}`)).filter(Boolean)
      .filter(w => metresApart(w, at) >= LINK_MIN_M)  // wells beside the facility need no line
      .map(w => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [from, [w.lon, w.lat]] } }));
    const label = { type: "Feature", properties: { label: `${related.length} well${related.length > 1 ? "s" : ""}` },
                    geometry: { type: "Point", coordinates: from } };
    return { type: "FeatureCollection", features: [...lines, label] };
  }, [picked, related, places]);
  const focus = !picked ? null : places.get(`${picked.kind}:${picked.id}`)
    || (detail.data?.kind === picked.kind && detail.data.lat != null ? { lat: detail.data.lat, lon: detail.data.lon } : null);
  // a point picked in the More details window: its details in the side panel, highlighted, the camera flying to it
  const openFromWindow = (kind, id) => {
    setMore(null);
    setPicked({ kind, id });
    const place = places.get(`${kind}:${id}`);
    if (place) setFlyTo({ ...place, zoomIn: true });
  };

  const pick = (kind, id, shift) => {
    if (shift && (kind === "well" || kind === "facility")) {
      const key = kind === "well" ? "wells" : "facilities";
      setSelection(sel => ({ ...sel, [key]: sel[key].includes(id) ? sel[key].filter(x => x !== id) : [...sel[key], id] }));
      return;
    }
    setPicked(kind ? { kind, id } : null);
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

  // ---- the pieces, placed below for a wide screen or a phone
  const composer = targets.length > 0 && chosen ? (
    <ReportComposer operators={targets} defaults={status.report_operators} selected={chosen} onChange={setChosen}
      province={province} onProvinceChange={p => {
        // a picked operator with no data in the new province drops out of the report
        setProvince(p);
        if (p) setChosen(c => (c || []).filter(n => (targets.find(t => t.name === n)?.provinces || []).includes(p)));
      }}
      max={status?.max_operators ?? 2} running={running} job={job} status={status} emailOn={emailOn} onEmailChange={setEmail}
      recipientsText={recipientsText} onRecipientsChange={setRecipientsText} onStart={start} error={startError} compact />
  ) : <div style={ui.muted}>{status ? "No target list" : "…"}</div>;
  const statusPanel = (
    <StatusPanel status={status} statusError={statusError} running={running} job={job} onUpdate={() => start("update")}
      composer={composer} reportReady={reportReady} />
  );
  // Three rows: whose and where (operators, province, search), which wells (type, formation, field), then how to
  // work with them (select, step through the filtered points, clear filters, 2D / 3D)
  const toolbar = (
    <div style={s.toolbar}>
      <div className="toolbar-row" style={s.row}>
        <OperatorPicker targets={targets} value={pickedTargets} onChange={pickOperators} max={MAP_TARGETS}
          colours={OPERATOR_COLOURS} />
        <select className="province-select" style={s.province} value={mapProvince || ""} aria-label="Province"
          onChange={e => setMapProvince(e.target.value || null)}>
          {MAP_PROVINCES.map(([code, label]) => {
            const empty = code && summary && !summary.provinces?.[code];  // the operator picked has nothing there
            return <option key={label} value={code || ""}>{empty ? `${label} (no data)` : label}</option>;
          })}
        </select>
        <SearchBox target={target} province={mapProvince} onChoose={item => { setFlyTo({ lat: item.lat, lon: item.lon }); setPicked({ kind: item.kind, id: item.id }); }} />
      </div>
      <div className="toolbar-row" style={s.row}>
        <select className="province-select" style={s.province} value={pointType} aria-label="Type"
          onChange={e => setPointType(e.target.value)}>
          {pointType === "none" && <option value="none" disabled>No wells or facilities</option>}
          {POINT_TYPES.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <FormationPicker formations={summary?.formations} value={formation} onChange={setFormation} />
        <FieldPicker fields={summary?.fields} value={field} onChange={setField} />
      </div>
      <div className="toolbar-row" style={s.row}>
      <div style={s.tools} role="group" aria-label="Select">
        <button type="button" aria-pressed={!drawing} onClick={() => setDrawing(false)}
          style={{ ...ui.chip, ...(!drawing ? ui.chipOn : {}) }}><Icon as={MousePointer2} />Click</button>
        <button type="button" aria-pressed={drawing} onClick={() => setDrawing(true)}
          style={{ ...ui.chip, ...(drawing ? ui.chipOn : {}) }}><Icon as={Lasso} />Select area</button>
        {(selecting || drawing) && <button type="button" onClick={clear} style={ui.chip}><Icon as={X} />Clear</button>}
      </div>
      <div style={s.tools} role="group" aria-label="Filters">
        <StepThrough total={stepping.key === stepKey ? stepping.total : 0} at={stepping.key === stepKey ? stepping.at : null}
          noun={stepNoun} busy={stepping.busy} onStep={stepBy} />
        {filtered && <button type="button" onClick={clearFilters} style={ui.chip}><Icon as={FilterX} />Clear filters</button>}
      </div>
      <div style={{ ...s.tools, marginLeft: "auto" }} role="group" aria-label="View">
        <button type="button" aria-pressed={!view3d} onClick={() => setView3d(false)}
          style={{ ...ui.chip, ...(!view3d ? ui.chipOn : {}) }}><Icon as={MapIcon} />2D</button>
        <button type="button" aria-pressed={view3d} onClick={() => setView3d(true)}
          style={{ ...ui.chip, ...(view3d ? ui.chipOn : {}) }}><Icon as={Box} />3D</button>
        {view3d && <button type="button" aria-pressed={terrain} onClick={() => setTerrain(t => !t)}
          style={{ ...ui.chip, ...(terrain ? ui.chipOn : {}) }}><Icon as={Mountain} />Terrain</button>}
      </div>
      </div>
    </div>
  );
  const side = picked ? (
    <DetailPanel detail={detail.data} loading={detail.loading} error={detail.error} siblings={siblings}
      onOpen={(kind, id) => setPicked({ kind, id })} onClose={() => setPicked(null)}
      onMore={["well", "facility"].includes(detail.data?.kind) ? () => setMore("detail") : null} />
  ) : selecting ? (
    <SelectionPanel result={combined.data} loading={combined.loading} error={combined.error}
      counts={{ shapes: shapes.length, points: selection.wells.length + selection.facilities.length }}
      onExport={exportSelection} exporting={exporting} onClear={clear}
      onMore={combined.data ? () => setMore("selection") : null}
      onTable={() => { setShowSelection(n => n + 1); if (phone) setTab("table"); else setTableOpen(true); }} />
  ) : null;
  const layers = (
    <LayerRail layers={SHOWN_LAYERS} counts={counts} show={show} onShow={setShow} colourBy={colourBy}
      onColourBy={c => { autoColour.current = false; setColourBy(c); }} statuses={statuses} onStatuses={setStatuses} operators={operators} landHolders={landHolders}
      basemap={basemap} onBasemap={setBasemap} floating />
  );
  const map = (
    <>
      <MapView data={data} extent={summary?.extent} fitKey={`${mapProvince || "all"}|${targetKey}|${formation || ""}|${field || ""}`} onView={setView} pipelines={show.pipelines ? pipes.data : null}
        land={landData} grid={grid} landColours={landColours}
        show={show} colourBy={colourBy}
        operatorColours={operatorColours} statuses={statuses} selected={selection} shapes={shapes} drawing={drawing}
        flyTo={flyTo} focus={focus} onPick={pick} onShape={shape => { setShapes(list => [...list, shape]); setDrawing(false); }}
        onDrawCancel={() => setDrawing(false)} visible={visible} view3d={view3d} terrain={terrain} basemap={basemap} related={related}
        pickedPipe={picked?.kind === "pipeline" ? picked.id : null} links={links}
        fitPadding={phone ? 24 : { top: 120, bottom: tableOpen ? tableHeight + 40 : 40, left: 400, right: 360 }} />
      {noData && <div className="home-note">No map data for {pickedTargets.join(" and ")}{mapProvince ? ` in ${MAP_PROVINCES.find(([c]) => c === mapProvince)[1]}` : ""}</div>}
      {show.pipelines && pipes.data?.partial && (
        <div className="home-note">The {pipes.data.features.length.toLocaleString()} longest of {pipes.data.total.toLocaleString()} pipelines in view: zoom in for every one</div>
      )}
      {error && <div className="home-note home-note-error">{error}</div>}
      {!error && show.pipelines && pipeError && <div className="home-note home-note-error">Pipelines couldn't load: {pipeError}</div>}
    </>
  );

  // the More details window, over everything, for the point or the selection shown in the side panel
  const moreWindow = more === "detail" && picked && ["well", "facility"].includes(detail.data?.kind) ? (
    <MoreDetails kind={detail.data.kind} detail={detail.data} onClose={() => setMore(null)}
      onOpen={openFromWindow} />
  ) : more === "selection" && !picked && selecting && combined.data ? (
    <MoreDetails kind="selection" body={body} result={combined.data} onClose={() => setMore(null)}
      onOpen={openFromWindow} />
  ) : null;

  if (phone) {
    const sheet = { status: statusPanel, layers, details: side || <div style={{ ...ui.muted, padding: 18 }}>Pick a point on the map</div>,
                    table: <MapTable {...tableProps} docked={false} /> };
    return (
      <div className="home-page home-phone">
        <div style={{ padding: "10px 12px" }}>{toolbar}</div>
        <div className="home-map">{map}</div>
        <div className="home-tabs" role="tablist">
          {TABS.map(([key, label]) => (
            <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
              style={{ ...ui.chip, ...(tab === key ? ui.chipOn : {}) }}>{label}</button>
          ))}
        </div>
        <div className="float-panel" style={{ margin: "0 12px 16px" }}>{sheet[tab]}</div>
        {moreWindow}
      </div>
    );
  }
  return (
    <div className={`home-page${panelOpen ? "" : " panel-hidden"}${tableOpen ? " table-open" : ""}`}
      style={{ "--table-h": `${tableHeight}px` }}>
      <div className="home-map">{map}</div>
      <div className="home-toolbar float-panel">{toolbar}</div>
      {panelOpen ? (
        <aside className="home-left float-panel" aria-label="Status and report">
          <button type="button" style={s.hide} onClick={() => setPanelOpen(false)} aria-label="Hide panel" title="Hide panel"><Icon as={PanelLeftClose} size={16} /></button>
          {statusPanel}
        </aside>
      ) : (
        <button type="button" className="home-show float-panel" style={s.show} onClick={() => setPanelOpen(true)}>
          <Icon as={PanelLeftOpen} size={16} />Show panel
        </button>
      )}
      <div className="home-right">
        {side && <aside className="float-panel home-side" aria-label="Details">{side}</aside>}
        <aside className="float-panel" aria-label="Layers">
          <button type="button" style={s.layersHead} aria-expanded={layersOpen} onClick={() => setLayersOpen(o => !o)}>
            <span style={ui.iconRow}><Icon as={Layers} />Layers</span>
            <span style={s.caret}>
              <span style={s.layersOn}>{SHOWN_LAYERS.filter(k => show[k]).length} on</span>
              <Icon as={layersOpen ? ChevronUp : ChevronDown} size={16} />
            </span>
          </button>
          {layersOpen && layers}
        </aside>
      </div>
      <MapTable {...tableProps} open={tableOpen} onOpen={setTableOpen} height={tableHeight} onHeight={setTableHeight} />
      {moreWindow}
    </div>
  );
}

const s = {
  toolbar: { display: "flex", flexDirection: "column", gap: 8 },
  row: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  tools: { display: "flex", gap: 6 },
  province: { ...ui.input, padding: "6px 10px", flex: "0 0 auto", cursor: "pointer" },
  layersHead: { display: "flex", justifyContent: "space-between", alignItems: "center", width: "100%", background: "none",
                border: "none", color: C.text, fontFamily: "inherit", fontSize: 14, fontWeight: 600, padding: "12px 16px",
                cursor: "pointer" },
  caret: { color: C.muted, fontSize: 16, display: "flex", alignItems: "center", gap: 8 },
  layersOn: { fontSize: 12, fontWeight: 400 },
  hide: { position: "absolute", top: 10, right: 10, width: 28, height: 28, borderRadius: "50%", border: "none",
          display: "flex", alignItems: "center", justifyContent: "center",
          background: C.raised, color: C.textSoft, fontSize: 18, lineHeight: "26px", cursor: "pointer", zIndex: 1 },
  show: { display: "inline-flex", alignItems: "center", gap: 8, color: C.text, fontFamily: "inherit", fontSize: 14,
          fontWeight: 500, padding: "9px 14px", cursor: "pointer" }
};
