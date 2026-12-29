import React, { useEffect, useRef, useState } from "react";
import { BASEMAP_STYLE, HAUL_COLOUR, HAUL_WELL_RING, NEAREST_HAUL_COLOUR, SELECTION_COLOUR, WATER_BODY_COLOUR }
  from "../../constants/map";
import { getWaterRoute } from "../../api/client";
import { C } from "../../styles/theme";

// One frac well's water haul on a small map (GET /industry/water/route): the roads to its filed sources (AB), the road
// to the nearest known source (dashed), the lakes and rivers around, the well. MapLibre loads with the first map.
export default function RouteMap({ province, licence, height }) {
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
                                     fitBoundsOptions: { padding: 36 }, attributionControl: { compact: true } });
      map.current = m;
      m.on("load", () => addLayers(m, route));
    });
    return () => { gone = true; };
  }, [route]);

  useEffect(() => () => map.current?.remove(), []);

  if (error) return <div style={s.note}>{error}</div>;
  return (
    <div style={{ ...s.wrap, height }}>
      <div ref={box} style={s.map} />
      <div style={s.legend}>
        {route?.sources?.some(x => x.line) && <Key color={HAUL_COLOUR} label="Filed" />}
        {route?.best?.line && <Key color={NEAREST_HAUL_COLOUR} label="Nearest" dashed />}
        <Key color={WATER_BODY_COLOUR} label="Water" />
      </div>
    </div>
  );
}

function Key({ color, label, dashed }) {
  let line = { ...s.line, background: color };
  if (dashed) line = { ...s.line, background: "none", borderTop: `2px dashed ${color}`, height: 0 };
  return <span style={s.key}><span style={line} />{label}</span>;
}

// Everything drawn: the well, its sources and the nearest source with the roads between
function boundsOf(route) {
  const points = [[route.lon, route.lat]];
  route.sources.forEach(x => points.push([x.lon, x.lat]));
  if (route.best) points.push([route.best.lon, route.best.lat]);
  const lons = points.map(p => p[0]), lats = points.map(p => p[1]);
  const pad = 0.02;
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
  const points = route.sources.map(x => feature("Point", [x.lon, x.lat], { label: x.label }));
  m.addSource("lakes", { type: "geojson", data: collection(lakes) });
  m.addSource("rivers", { type: "geojson", data: collection(rivers) });
  m.addSource("filed", { type: "geojson", data: collection(filed) });
  m.addSource("sources", { type: "geojson", data: collection(points) });
  m.addSource("well", { type: "geojson", data: collection([feature("Point", [route.lon, route.lat])]) });
  m.addLayer({ id: "lakes", type: "fill", source: "lakes", paint: { "fill-color": WATER_BODY_COLOUR, "fill-opacity": 0.35 } });
  m.addLayer({ id: "rivers", type: "line", source: "rivers", paint: { "line-color": WATER_BODY_COLOUR, "line-width": 1.5 } });
  if (route.best?.line) {
    m.addSource("best", { type: "geojson", data: collection([feature("LineString", route.best.line)]) });
    m.addSource("best-point", { type: "geojson", data: collection([feature("Point", [route.best.lon, route.best.lat])]) });
    m.addLayer({ id: "best", type: "line", source: "best",
                 paint: { "line-color": NEAREST_HAUL_COLOUR, "line-width": 3, "line-dasharray": [2, 1.5] } });
    m.addLayer({ id: "best-point", type: "circle", source: "best-point",
                 paint: { "circle-color": NEAREST_HAUL_COLOUR, "circle-radius": 6 } });
  }
  m.addLayer({ id: "filed", type: "line", source: "filed", paint: { "line-color": HAUL_COLOUR, "line-width": 3 } });
  m.addLayer({ id: "sources", type: "circle", source: "sources", paint: { "circle-color": HAUL_COLOUR, "circle-radius": 6 } });
  m.addLayer({ id: "well", type: "circle", source: "well",
               paint: { "circle-color": SELECTION_COLOUR, "circle-radius": 7, "circle-stroke-width": 2,
                        "circle-stroke-color": HAUL_WELL_RING } });
}

const s = {
  wrap: { position: "relative", flex: 1, minHeight: 0, borderRadius: 6, overflow: "hidden" },
  map: { position: "absolute", inset: 0 },
  legend: { position: "absolute", left: 8, top: 8, display: "flex", gap: 10, padding: "4px 8px", borderRadius: 6,
            background: C.float, fontSize: 12, color: C.textSoft },
  key: { display: "inline-flex", alignItems: "center", gap: 6 },
  line: { width: 16, height: 3, display: "inline-block", borderRadius: 2 },
  note: { fontSize: 13, color: C.muted }
};
