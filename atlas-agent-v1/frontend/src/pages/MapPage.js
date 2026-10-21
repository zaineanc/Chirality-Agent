import React, { useEffect, useMemo, useState } from "react";
import MapView from "../components/map/MapView";
import LayerRail from "../components/map/LayerRail";
import DetailPanel from "../components/map/DetailPanel";
import OperatorSelect from "../components/common/OperatorSelect";
import useRemembered from "../hooks/useRemembered";
import { namedRows } from "../utils/rows";
import { getMapLayers, getMapDetail } from "../api/client";
import { STATUS, OPERATOR_COLOURS } from "../constants/map";
import { C, ui } from "../styles/theme";

// The Map page (BC for now): every well, facility, pipeline incident, dormant well and operator change on a base map,
// for every operator or one target's company group (GET /map/layers). Click a point for its details on the right.
const SHOWN_LAYERS = ["wells", "facilities"];
const ALL_STATUSES = new Set(STATUS.map(([k]) => k));

export default function MapPage({ status }) {
  const targets = useMemo(() => status?.target_operators || [], [status]);
  const [target, setTarget] = useRemembered("atlas.map.operator", "");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [show, setShow] = useState({ wells: true, facilities: true, incidents: false, dormant: false, moves: false });
  const [colourBy, setColourBy] = useState("status");
  const [statuses, setStatuses] = useState(ALL_STATUSES);
  const [picked, setPicked] = useState(null);           // {kind, id}
  const [detail, setDetail] = useState({ data: null, loading: false, error: null });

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
    if (!picked) return setDetail({ data: null, loading: false, error: null });
    let current = true;
    setDetail(d => ({ ...d, loading: true, error: null }));
    getMapDetail(picked.kind, picked.id)
      .then(d => { if (current) setDetail({ data: d, loading: false, error: null }); })
      .catch(e => { if (current) setDetail({ data: null, loading: false, error: e.message }); });
    return () => { current = false; };
  }, [picked]);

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
                dormant: data?.dormant.rows.length, moves: data?.moves.rows.length, status: byStatus },
      operators: top.map(([ba], i) => ({ ba, name: data.operators[ba]?.[0] || ba, colour: OPERATOR_COLOURS[i] }))
    };
  }, [data]);
  const operatorColours = useMemo(() => Object.fromEntries(operators.map(o => [o.ba, o.colour])), [operators]);

  const pick = (kind, id) => setPicked(kind ? { kind, id } : null);

  return (
    <div className="map-page">
      <div className="section-nav data-filters" style={s.bar}>
        <div style={s.barInner}>
          <OperatorSelect targets={targets} value={target} onChange={setTarget} all labelClassName="filter-label" />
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
          <MapView data={data} show={show} colourBy={colourBy} operatorColours={operatorColours} statuses={statuses}
            selected={NONE} shapes={NO_SHAPES} drawing={false} flyTo={null} onPick={pick} onShape={() => {}}
            onDrawCancel={() => {}} />
          {!data && !error && <div style={s.loading}>Loading the map data…</div>}
        </div>
        <div className="map-side" style={s.side}>
          <DetailPanel detail={detail.data} loading={detail.loading} error={detail.error}
            onOpen={(kind, id) => setPicked({ kind, id })} onClose={() => setPicked(null)} />
        </div>
      </div>
    </div>
  );
}

const NONE = { wells: [], facilities: [] };
const NO_SHAPES = [];

const s = {
  bar: { zIndex: 9, background: C.nav, borderBottom: `1px solid ${C.border}`, boxShadow: "0 2px 6px rgba(0,0,0,0.25)" },
  barInner: { padding: "8px 16px 10px", display: "flex", flexWrap: "wrap", gap: "8px 24px", alignItems: "flex-end" },
  side: { background: C.panel, borderLeft: `1px solid ${C.border}`, overflowY: "auto" },
  loading: { position: "absolute", top: 12, left: "50%", transform: "translateX(-50%)", background: C.header, color: C.text,
             padding: "6px 12px", fontSize: 13, border: `1px solid ${C.border}` }
};
