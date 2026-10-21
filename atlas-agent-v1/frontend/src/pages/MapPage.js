import React, { useEffect, useMemo, useRef, useState } from "react";
import MapView from "../components/map/MapView";
import LayerRail from "../components/map/LayerRail";
import DetailPanel from "../components/map/DetailPanel";
import SelectionPanel from "../components/map/SelectionPanel";
import SearchBox from "../components/map/SearchBox";
import OperatorSelect from "../components/common/OperatorSelect";
import useRemembered from "../hooks/useRemembered";
import { namedRows } from "../utils/rows";
import { getMapLayers, getMapDetail, getMapPipelines, postMapSelection, downloadMapSelection } from "../api/client";
import { STATUS, OPERATOR_COLOURS } from "../constants/map";
import { C, ui } from "../styles/theme";

// The Map page (BC for now): every well, facility, pipeline incident, dormant well and operator change on a base map,
// for every operator or one target's company group (GET /map/layers). Click a point for its details on the right;
// Shift+click adds points to a selection and Draw area adds areas; the right panel then shows their combined numbers
// (search finds a well or facility, flies there and opens it)
// (POST /map/selection, asked 150 ms after the last change; a reply to an older selection is ignored).
const SHOWN_LAYERS = ["wells", "facilities", "incidents", "dormant", "moves", "pipelines"];
const ALL_STATUSES = new Set(STATUS.map(([k]) => k));
const NO_SELECTION = { wells: [], facilities: [] };

export default function MapPage({ status }) {
  const targets = useMemo(() => status?.target_operators || [], [status]);
  const [target, setTarget] = useRemembered("atlas.map.operator", "");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [show, setShow] = useState({ wells: true, facilities: true, incidents: false, dormant: false, moves: false,
                                     pipelines: false });
  const [pipes, setPipes] = useState({ target: null, data: null });  // asked for when the layer is first switched on
  const [colourBy, setColourBy] = useState("status");
  const [statuses, setStatuses] = useState(ALL_STATUSES);
  const [picked, setPicked] = useState(null);           // {kind, id}
  const [detail, setDetail] = useState({ data: null, loading: false, error: null });
  const [drawing, setDrawing] = useState(false);
  const [selection, setSelection] = useState(NO_SELECTION);
  const [shapes, setShapes] = useState([]);
  const [combined, setCombined] = useState({ data: null, loading: false, error: null });
  const [exporting, setExporting] = useState(false);
  const [flyTo, setFlyTo] = useState(null);
  const asked = useRef(0);

  useEffect(() => {
    if (target && targets.length && !targets.some(t => t.name === target)) setTarget("");
  }, [targets, target]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let current = true;
    setError(null);
    getMapLayers(target).then(d => { if (current) setData(d); }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [target]);

  useEffect(() => {
    if (!show.pipelines || (pipes.data && pipes.target === target)) return;
    let current = true;
    getMapPipelines(target).then(d => { if (current) setPipes({ target, data: d }); }).catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [show.pipelines, target]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!picked) return setDetail({ data: null, loading: false, error: null });
    let current = true;
    setDetail(d => ({ ...d, loading: true, error: null }));
    getMapDetail(picked.kind, picked.id)
      .then(d => { if (current) setDetail({ data: d, loading: false, error: null }); })
      .catch(e => { if (current) setDetail({ data: null, loading: false, error: e.message }); });
    return () => { current = false; };
  }, [picked]);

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
                pipelines: pipes.target === target ? pipes.data?.features.length : undefined },
      operators: top.map(([ba], i) => ({ ba, name: data.operators[ba]?.[0] || ba, colour: OPERATOR_COLOURS[i] }))
    };
  }, [data, pipes, target]);  // eslint-disable-line react-hooks/exhaustive-deps
  const operatorColours = useMemo(() => Object.fromEntries(operators.map(o => [o.ba, o.colour])), [operators]);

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

  return (
    <div className="map-page">
      <div className="section-nav data-filters" style={s.bar}>
        <div style={s.barInner}>
          <OperatorSelect targets={targets} value={target} onChange={setTarget} all labelClassName="filter-label" />
          <SearchBox data={data} onChoose={item => { setFlyTo({ lat: item.lat, lon: item.lon }); setPicked({ kind: item.kind, id: item.id }); }} />
          <div style={s.tools} role="group" aria-label="Select">
            <button type="button" aria-pressed={!drawing} onClick={() => setDrawing(false)}
              style={{ ...s.tool, ...(!drawing ? s.toolOn : {}) }}>Click</button>
            <button type="button" aria-pressed={drawing} onClick={() => setDrawing(true)}
              style={{ ...s.tool, ...(drawing ? s.toolOn : {}) }}>Draw area</button>
            <button type="button" onClick={clear} disabled={!selecting && !drawing}
              style={{ ...s.tool, ...(!selecting && !drawing ? s.toolOff : {}) }}>Clear selection</button>
          </div>
          {data && <span className="filter-note" style={ui.muted}>
            British Columbia · production to {data.latest_month}
            {data.unplaced.wells + data.unplaced.facilities > 0 &&
              ` · not on the map: ${data.unplaced.wells.toLocaleString()} wells, ${data.unplaced.facilities.toLocaleString()} facilities`}
          </span>}
        </div>
      </div>
      {error && <div style={{ ...ui.alert, margin: 16 }}>{error}</div>}
      <div className="map-body">
        <LayerRail layers={SHOWN_LAYERS} counts={counts} show={show} onShow={setShow} colourBy={colourBy}
          onColourBy={setColourBy} statuses={statuses} onStatuses={setStatuses} operators={operators} />
        <div className="map-main">
          <MapView data={data} pipelines={pipes.target === target ? pipes.data : null} show={show} colourBy={colourBy} operatorColours={operatorColours} statuses={statuses}
            selected={selection} shapes={shapes} drawing={drawing} flyTo={flyTo} onPick={pick}
            onShape={shape => { setShapes(list => [...list, shape]); setDrawing(false); }}
            onDrawCancel={() => setDrawing(false)} />
          {!data && !error && <div style={s.loading}>Loading the map data…</div>}
        </div>
        <div className="map-side" style={s.side}>
          {picked ? (
            <DetailPanel detail={detail.data} loading={detail.loading} error={detail.error}
              onOpen={(kind, id) => setPicked({ kind, id })} onClose={() => setPicked(null)} />
          ) : selecting ? (
            <SelectionPanel result={combined.data} loading={combined.loading} error={combined.error}
              counts={{ shapes: shapes.length, points: selection.wells.length + selection.facilities.length }}
              onExport={exportSelection} exporting={exporting} onClear={clear} />
          ) : null}
        </div>
      </div>
    </div>
  );
}

const s = {
  bar: { zIndex: 9, background: C.nav, borderBottom: `1px solid ${C.border}`, boxShadow: "0 2px 6px rgba(0,0,0,0.25)" },
  barInner: { padding: "8px 16px 10px", display: "flex", flexWrap: "wrap", gap: "8px 24px", alignItems: "flex-end" },
  tools: { display: "flex", gap: 6, flexWrap: "wrap" },
  tool: { background: C.raised, color: C.textSoft, border: "1px solid transparent", borderRadius: 999, padding: "6px 12px",
          fontFamily: "inherit", fontSize: 13, cursor: "pointer", whiteSpace: "nowrap" },
  toolOn: { color: C.cyanText, background: C.cyanTint, border: "1px solid rgba(72, 184, 200, 0.35)", fontWeight: 600 },
  toolOff: { opacity: 0.45, cursor: "default" },
  side: { background: C.panel, borderLeft: `1px solid ${C.border}`, overflowY: "auto" },
  loading: { position: "absolute", top: 12, left: "50%", transform: "translateX(-50%)", background: C.header, color: C.text,
             padding: "6px 12px", fontSize: 13, border: `1px solid ${C.border}` }
};
