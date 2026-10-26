import React, { useEffect, useMemo, useRef, useState } from "react";
import MapView from "../components/map/MapView";
import LayerRail from "../components/map/LayerRail";
import DetailPanel from "../components/map/DetailPanel";
import SelectionPanel from "../components/map/SelectionPanel";
import MoreDetails from "../components/map/MoreDetails";
import SearchBox from "../components/map/SearchBox";
import OperatorSelect from "../components/common/OperatorSelect";
import StatusPanel from "../components/home/StatusPanel";
import ReportComposer from "../components/run/ReportComposer";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { namedRows } from "../utils/rows";
import { startJob, getMapLayers, getMapDetail, getMapPipelines, getMapLand, postMapSelection, downloadMapSelection } from "../api/client";
import { STATUS, OPERATOR_COLOURS } from "../constants/map";
import { C, ui } from "../styles/theme";
import { Box, ChevronDown, Mountain, ChevronUp, Lasso, Layers, Map as MapIcon, MousePointer2, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import Icon from "../components/common/Icon";

// Home: the British Columbia map filling the window, with Atlas's controls floating over it. Left: the status, the next
// report, the running or last action and exports (the former control panel). Top centre: the map's operator filter,
// search and the selection tools. Right: a picked point's details or a selection's combined numbers, and the layers.
// On a phone the map comes first and the panels sit under it as tabs. Kept mounted by App while another page shows, so
// the job, the report choices, the map view and the selection survive a page switch.
const SHOWN_LAYERS = ["wells", "facilities", "incidents", "dormant", "moves", "pipelines", "land"];
const ALL_STATUSES = new Set(STATUS.map(([k]) => k));
const NO_SELECTION = { wells: [], facilities: [] };
const TABS = [["status", "Status and report"], ["layers", "Layers"], ["details", "Details"]];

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
  const [target, setTarget] = useRemembered("atlas.map.operator", "");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [show, setShow] = useState({ wells: true, facilities: true, incidents: false, dormant: false, moves: false,
                                     pipelines: false, land: false });
  const [pipes, setPipes] = useState({ target: null, data: null });  // asked for when the layer is first switched on
  const [land, setLand] = useState({ target: null, data: null });    // the same for the Land layer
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
  const [tab, setTab] = useState("status");
  const asked = useRef(0);

  useEffect(() => {
    if (target && targets.length && !targets.some(t => t.name === target)) setTarget("");
  }, [targets, target]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let current = true;
    setError(null);
    getMapLayers(target).then(d => { if (current) setData(d); }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [target, dataVersion]);  // a new data version (after an update): the old layers stay until the new ones arrive

  useEffect(() => {
    if (!show.pipelines || (pipes.data && pipes.target === target && pipes.version === dataVersion)) return;
    let current = true;
    getMapPipelines(target).then(d => { if (current) setPipes({ target, version: dataVersion, data: d }); }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [show.pipelines, target, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!show.land || (land.data && land.target === target && land.version === dataVersion)) return;
    let current = true;
    getMapLand(target).then(d => { if (current) setLand({ target, version: dataVersion, data: d }); }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [show.land, target, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps
  const landData = land.target === target ? land.data : null;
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

  // only what the map shows counts: the statuses and layers switched on
  const body = { ...selection, shapes, target: target || null, statuses: [...statuses],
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
  }, [selection, shapes, target, statuses, show]);  // eslint-disable-line react-hooks/exhaustive-deps

  // Colour by operator: the three operators with most wells shown, each named in the legend
  const { counts, operators } = useMemo(() => {
    const wells = namedRows(data?.wells);
    const byStatus = {}, byOperator = {};
    wells.forEach(w => {
      byStatus[w.get("status")] = (byStatus[w.get("status")] || 0) + 1;
      byOperator[w.get("operator")] = (byOperator[w.get("operator")] || 0) + 1;
    });
    const top = Object.entries(byOperator).filter(([ba]) => ba !== "null" && ba !== "undefined")
      .sort((a, b) => b[1] - a[1]).slice(0, OPERATOR_COLOURS.length);
    return {
      counts: { wells: wells.length, facilities: data?.facilities.rows.length, incidents: data?.incidents.rows.length,
                dormant: data?.dormant.rows.length, moves: data?.moves.rows.length, status: byStatus,
                pipelines: pipes.target === target ? pipes.data?.features.length : undefined,
                land: land.target === target ? land.data?.features.filter(f => !f.properties.line).length : undefined },
      operators: top.map(([ba], i) => ({ ba, name: data.operators[ba]?.[0] || ba, colour: OPERATOR_COLOURS[i] }))
    };
  }, [data, pipes, land, target]);  // eslint-disable-line react-hooks/exhaustive-deps
  const operatorColours = useMemo(() => Object.fromEntries(operators.map(o => [o.ba, o.colour])), [operators]);
  const noBcData = target && data && !data.wells.rows.length && !data.facilities.rows.length;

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
      at.set(key, [...(at.get(key) || []), { id: r.get("id"), name: r.get("name") }]);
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
    || (picked.kind === "title" && detail.data?.kind === "title" && detail.data.lat != null
      ? { lat: detail.data.lat, lon: detail.data.lon } : null);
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
  const toolbar = (
    <div style={s.toolbar}>
      <OperatorSelect targets={targets} value={target} onChange={setTarget} all labelClassName="visually-hidden" />
      <SearchBox data={data} onChoose={item => { setFlyTo({ lat: item.lat, lon: item.lon }); setPicked({ kind: item.kind, id: item.id }); }} />
      <div style={s.tools} role="group" aria-label="Select">
        <button type="button" aria-pressed={!drawing} onClick={() => setDrawing(false)}
          style={{ ...ui.chip, ...(!drawing ? ui.chipOn : {}) }}><Icon as={MousePointer2} />Click</button>
        <button type="button" aria-pressed={drawing} onClick={() => setDrawing(true)}
          style={{ ...ui.chip, ...(drawing ? ui.chipOn : {}) }}><Icon as={Lasso} />Draw area</button>
        {(selecting || drawing) && <button type="button" onClick={clear} style={ui.chip}><Icon as={X} />Clear</button>}
      </div>
      <div style={s.tools} role="group" aria-label="View">
        <button type="button" aria-pressed={!view3d} onClick={() => setView3d(false)}
          style={{ ...ui.chip, ...(!view3d ? ui.chipOn : {}) }}><Icon as={MapIcon} />2D</button>
        <button type="button" aria-pressed={view3d} onClick={() => setView3d(true)}
          style={{ ...ui.chip, ...(view3d ? ui.chipOn : {}) }}><Icon as={Box} />3D</button>
        {view3d && <button type="button" aria-pressed={terrain} onClick={() => setTerrain(t => !t)}
          style={{ ...ui.chip, ...(terrain ? ui.chipOn : {}) }}><Icon as={Mountain} />Terrain</button>}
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
      onMore={combined.data ? () => setMore("selection") : null} />
  ) : null;
  const layers = (
    <LayerRail layers={SHOWN_LAYERS} counts={counts} show={show} onShow={setShow} colourBy={colourBy}
      onColourBy={setColourBy} statuses={statuses} onStatuses={setStatuses} operators={operators} landHolders={landHolders}
      basemap={basemap} onBasemap={setBasemap} floating />
  );
  const map = (
    <>
      <MapView data={data} pipelines={pipes.target === target ? pipes.data : null} land={landData} landColours={landColours}
        show={show} colourBy={colourBy}
        operatorColours={operatorColours} statuses={statuses} selected={selection} shapes={shapes} drawing={drawing}
        flyTo={flyTo} focus={focus} onPick={pick} onShape={shape => { setShapes(list => [...list, shape]); setDrawing(false); }}
        onDrawCancel={() => setDrawing(false)} visible={visible} view3d={view3d} terrain={terrain} basemap={basemap} related={related}
        pickedPipe={picked?.kind === "pipeline" ? picked.id : null} links={links}
        fitPadding={phone ? 24 : { top: 120, bottom: 40, left: 400, right: 360 }} />
      {noBcData && <div className="home-note">No British Columbia data for {target}</div>}
      {error && <div className="home-note home-note-error">{error}</div>}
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
    const sheet = { status: statusPanel, layers, details: side || <div style={{ ...ui.muted, padding: 18 }}>Pick a point on the map</div> };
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
    <div className={`home-page${panelOpen ? "" : " panel-hidden"}`}>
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
            <span style={s.caret}><Icon as={layersOpen ? ChevronUp : ChevronDown} size={16} /></span>
          </button>
          {layersOpen && layers}
        </aside>
      </div>
      {moreWindow}
    </div>
  );
}

const s = {
  toolbar: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" },
  tools: { display: "flex", gap: 6 },
  layersHead: { display: "flex", justifyContent: "space-between", alignItems: "center", width: "100%", background: "none",
                border: "none", color: C.text, fontFamily: "inherit", fontSize: 14, fontWeight: 600, padding: "12px 16px",
                cursor: "pointer" },
  caret: { color: C.muted, fontSize: 16 },
  hide: { position: "absolute", top: 10, right: 10, width: 28, height: 28, borderRadius: "50%", border: "none",
          display: "flex", alignItems: "center", justifyContent: "center",
          background: C.raised, color: C.textSoft, fontSize: 18, lineHeight: "26px", cursor: "pointer", zIndex: 1 },
  show: { display: "inline-flex", alignItems: "center", gap: 8, color: C.text, fontFamily: "inherit", fontSize: 14,
          fontWeight: 500, padding: "9px 14px", cursor: "pointer" }
};
