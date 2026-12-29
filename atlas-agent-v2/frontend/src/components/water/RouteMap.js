import React, { useEffect, useRef, useState } from "react";
import { BASEMAP_STYLE, HAUL_COLOUR, HAUL_WELL_RING, NEAREST_HAUL_COLOUR, SELECTION_COLOUR, WATER_BODY_COLOUR }
  from "../../constants/map";
import { getWaterRoute } from "../../api/client";
import { whole } from "../../utils/units";
import { C } from "../../styles/theme";

// One frac well's water haul on a small map (GET /industry/water/route): the well as a labelled pin; each filed source
// (AB) as a numbered marker at its filed point with its road there; the nearest known source ("N", dashed road); the
// lakes and rivers around. Under the map, the sources by number: kind, m³, straight and road km. MapLibre loads with
// the first map.
const KINDS = { fresh_surface: "Surface", fresh_ground: "Groundwater", central: "Central", reused: "Reused",
                wastewater: "Wastewater", municipal: "Municipal", saline: "Saline", fresh: "Fresh", other: "Other" };

// The nearest known source drawn on its own only when it isn't one of the filed sources (same point within ~50 m)
const SAME_POINT = 0.0005;
function filedAt(route, place) {
  return route.sources.findIndex(x => Math.abs(x.lat - place.lat) < SAME_POINT && Math.abs(x.lon - place.lon) < SAME_POINT);
}
function apartBest(route) {
  if (!route.best || filedAt(route, route.best) >= 0) return null;
  return route.best;
}

export default function RouteMap({ province, licence, wide }) {
  const box = useRef(null);
  const map = useRef(null);
  const [route, setRoute] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let live = true;
    setRoute(null);
    setError(null);
    getWaterRoute({ province, licence })
      .then(r => { if (live) setRoute(r); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [province, licence]);

  useEffect(() => {
    if (!route || !box.current) return undefined;
    let gone = false;
    Promise.all([import("maplibre-gl"), import("maplibre-gl/dist/maplibre-gl.css")]).then(([lib]) => {
      if (gone || !box.current) return;
      const maplibregl = lib.default;
      map.current?.remove();
      const m = new maplibregl.Map({ container: box.current, style: BASEMAP_STYLE, bounds: boundsOf(route),
                                     fitBoundsOptions: { padding: 48, maxZoom: 14 }, attributionControl: { compact: true } });
      map.current = m;
      m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      m.on("load", () => {
        addLayers(m, route);
        addMarkers(maplibregl, m, route);
      });
    });
    return () => { gone = true; };
  }, [route]);

  useEffect(() => () => map.current?.remove(), []);

  if (error) return <div style={s.note}>{error}</div>;
  let mapStyle = s.map;
  if (!wide) mapStyle = { ...s.map, ...s.mapPhone };
  return (
    <div style={s.wrap}>
      <div style={mapStyle}>
        <div ref={box} style={s.canvas} />
        <div style={s.legend}>
          <Key color={SELECTION_COLOUR} label="Well" dot />
          {route?.sources?.length > 0 && <Key color={HAUL_COLOUR} label="Disclosed" />}
          {route && apartBest(route)?.line && <Key color={NEAREST_HAUL_COLOUR} label="Nearest" dashed />}
          <Key color={WATER_BODY_COLOUR} label="Water" />
        </div>
      </div>
      {route && <SourceList route={route} />}
    </div>
  );
}

// The sources by their numbers on the map, and the nearest known source
function SourceList({ route }) {
  let nearestFiled = -1;
  if (route.best) nearestFiled = filedAt(route, route.best);
  const rows = route.sources.map((x, i) => {
    let kind = KINDS[x.kind] || x.kind;
    if (i === nearestFiled) kind = `${kind}, nearest`;
    return { key: `${i}`, mark: `${i + 1}`, color: HAUL_COLOUR, label: x.label, kind, m3: x.water_m3,
             straight: x.straight_km, road: x.road_km };
  });
  if (apartBest(route)) {
    rows.push({ key: "best", mark: "N", color: NEAREST_HAUL_COLOUR, label: route.best.label, kind: "Nearest",
                m3: null, straight: null, road: route.best.road_km });
  }
  if (!rows.length) return null;
  return (
    <div style={s.tableBox}>
    <table className="atlas-table" style={s.table}>
      <thead>
        <tr><th style={s.th} /><th style={s.th}>Source</th><th style={s.th}>Kind</th><th style={s.thNum}>m³</th>
          <th style={s.thNum}>Straight</th><th style={s.thNum}>Road</th></tr>
      </thead>
      <tbody>
        {rows.map(r => (
          <tr key={r.key}>
            <td style={s.td}><span style={{ ...s.badge, background: r.color }}>{r.mark}</span></td>
            <td style={{ ...s.td, ...s.name }} title={r.label}>{r.label}</td>
            <td style={s.td}>{r.kind}</td>
            <td style={s.tdNum}>{dash(r.m3, whole)}</td>
            <td style={s.tdNum}>{dash(r.straight, kmText)}</td>
            <td style={s.tdNum}>{dash(r.road, kmText)}</td>
          </tr>
        ))}
      </tbody>
    </table>
    </div>
  );
}

const kmText = v => `${v.toFixed(1)} km`;
function dash(value, format) {
  if (value === null || value === undefined) return "—";
  return format(value);
}

function Key({ color, label, dashed, dot }) {
  let mark = { ...s.line, background: color };
  if (dashed) mark = { ...s.line, background: "none", borderTop: `2px dashed ${color}`, height: 0 };
  if (dot) mark = { ...s.dot, background: color };
  return <span style={s.key}><span style={mark} />{label}</span>;
}

// Everything drawn: the well, its sources and the nearest source with the roads between
function boundsOf(route) {
  const points = [[route.lon, route.lat]];
  route.sources.forEach(x => {
    points.push([x.lon, x.lat]);
    (x.line || []).forEach(p => points.push(p));
  });
  if (route.best) {
    points.push([route.best.lon, route.best.lat]);
    (route.best.line || []).forEach(p => points.push(p));
  }
  const lons = points.map(p => p[0]), lats = points.map(p => p[1]);
  const pad = 0.005;
  return [[Math.min(...lons) - pad, Math.min(...lats) - pad], [Math.max(...lons) + pad, Math.max(...lats) + pad]];
}

function feature(type, coordinates, properties = {}) {
  return { type: "Feature", geometry: { type, coordinates }, properties };
}

function collection(features) {
  return { type: "FeatureCollection", features };
}

function addLayers(m, route) {
  const lakes = route.water.filter(w => w.kind === "lake").flatMap(w => w.paths.map(p => feature("Polygon", [p])));
  const rivers = route.water.filter(w => w.kind === "river").flatMap(w => w.paths.map(p => feature("LineString", p)));
  const filed = route.sources.filter(x => x.line).map(x => feature("LineString", x.line));
  m.addSource("lakes", { type: "geojson", data: collection(lakes) });
  m.addSource("rivers", { type: "geojson", data: collection(rivers) });
  m.addSource("filed", { type: "geojson", data: collection(filed) });
  m.addLayer({ id: "lakes", type: "fill", source: "lakes", paint: { "fill-color": WATER_BODY_COLOUR, "fill-opacity": 0.35 } });
  m.addLayer({ id: "rivers", type: "line", source: "rivers", paint: { "line-color": WATER_BODY_COLOUR, "line-width": 1.5 } });
  const best = apartBest(route);
  if (best?.line) {
    m.addSource("best", { type: "geojson", data: collection([feature("LineString", best.line)]) });
    m.addLayer({ id: "best", type: "line", source: "best",
                 paint: { "line-color": NEAREST_HAUL_COLOUR, "line-width": 3, "line-dasharray": [2, 1.5] } });
  }
  m.addLayer({ id: "filed", type: "line", source: "filed", paint: { "line-color": HAUL_COLOUR, "line-width": 3.5 } });
}

// HTML markers over the lines: numbered sources, "N" for the nearest known source, the well's pin last (on top)
function addMarkers(maplibregl, m, route) {
  const place = (el, lon, lat, anchor = "center") => new maplibregl.Marker({ element: el, anchor }).setLngLat([lon, lat]).addTo(m);
  route.sources.forEach((x, i) => place(badge(`${i + 1}`, HAUL_COLOUR, `${i + 1}. ${x.label}`), x.lon, x.lat));
  const best = apartBest(route);
  if (best) place(badge("N", NEAREST_HAUL_COLOUR, `Nearest: ${best.label}`), best.lon, best.lat);
  place(wellPin(route.id), route.lon, route.lat, "bottom");
}

function badge(text, color, title) {
  const el = document.createElement("div");
  el.textContent = text;
  el.title = title;
  Object.assign(el.style, { width: "22px", height: "22px", borderRadius: "11px", background: color, color: HAUL_WELL_RING,
                            border: `2px solid ${HAUL_WELL_RING}`, font: "700 12px Inter, sans-serif", display: "flex",
                            alignItems: "center", justifyContent: "center", boxSizing: "border-box", cursor: "default" });
  return el;
}

// A pin: the label above a dot with a dark ring, its tip on the well
function wellPin(id) {
  const el = document.createElement("div");
  el.title = id;
  Object.assign(el.style, { display: "flex", flexDirection: "column", alignItems: "center", pointerEvents: "auto" });
  const tag = document.createElement("div");
  tag.textContent = "Well";
  Object.assign(tag.style, { background: SELECTION_COLOUR, color: HAUL_WELL_RING, font: "700 11px Inter, sans-serif",
                             padding: "2px 6px", borderRadius: "4px", border: `1px solid ${HAUL_WELL_RING}` });
  const stem = document.createElement("div");
  Object.assign(stem.style, { width: "2px", height: "8px", background: HAUL_WELL_RING });
  const dot = document.createElement("div");
  Object.assign(dot.style, { width: "16px", height: "16px", borderRadius: "8px", background: SELECTION_COLOUR,
                             border: `3px solid ${HAUL_WELL_RING}`, boxSizing: "border-box", marginBottom: "-8px" });
  el.append(tag, stem, dot);
  return el;
}

const s = {
  wrap: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 8 },
  map: { position: "relative", flex: 1, minHeight: 180, borderRadius: 6, overflow: "hidden" },
  mapPhone: { flex: "none", height: 320 },
  canvas: { position: "absolute", inset: 0 },
  legend: { position: "absolute", left: 8, top: 8, display: "flex", gap: 10, padding: "4px 8px", borderRadius: 6,
            background: C.float, fontSize: 12, color: C.textSoft },
  key: { display: "inline-flex", alignItems: "center", gap: 6 },
  line: { width: 16, height: 3, display: "inline-block", borderRadius: 2 },
  dot: { width: 10, height: 10, borderRadius: 5, display: "inline-block" },
  tableBox: { flex: "none", overflowX: "auto", minWidth: 0 },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 12 },
  th: { textAlign: "left", color: C.muted, fontWeight: 500, padding: "2px 6px" },
  thNum: { textAlign: "right", color: C.muted, fontWeight: 500, padding: "2px 6px" },
  td: { padding: "3px 6px", color: C.text },
  tdNum: { padding: "3px 6px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  name: { maxWidth: 140, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  badge: { display: "inline-flex", width: 18, height: 18, borderRadius: 9, alignItems: "center", justifyContent: "center",
           fontSize: 11, fontWeight: 700, color: HAUL_WELL_RING },
  note: { fontSize: 13, color: C.muted }
};
