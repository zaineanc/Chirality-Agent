import React, { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { namedRows } from "../../utils/rows";
import { facilityKind } from "../../constants/facilityKinds";
import { addFacilityIcons } from "../../utils/facilityIcons";
import { avgAtRate, BOE_D } from "../../utils/rate";
import RulerControl from "./ruler";
import {
  BASEMAP_STYLE, WESTERN_CANADA, STATUS, PRODUCTION, OTHER_COLOUR, FACILITY_COLOUR, INCIDENT_COLOUR, DORMANT_COLOUR, MOVE_COLOUR,
  SELECTION_COLOUR, PIPELINE_COLOUR, PIPELINE_IN_SERVICE, TERRAIN_TILES, TERRAIN_ATTRIBUTION, SATELLITE_TILES,
  SATELLITE_MAX_ZOOM, SATELLITE_ATTRIBUTION, RELATED_COLOUR, GRID_COLOUR, ATS_DETAIL_TILES, ATS_DETAIL_FROM, ALBERTA_BOUNDS,
  GRID_ATTRIBUTION,
  BORDER_COLOUR, LAND_SALE_BANDS, LAND_SALE_OFFERED, LAND_SALE_UNSOLD, RIGHTS_COLOUR, RIGHTS_EXPIRING } from "../../constants/map";

// The map (MapLibre GL, drawn on the graphics card): one GeoJSON source per layer, built once per data load; colour,
// filters, the selection outline and drawn shapes change paint properties and filters only, never the data.
// Click a point = onPick(kind, id, shift); while `drawing`, clicks add corners (double-click or the first corner closes
// the shape = onShape(polygon); Esc = onDrawCancel). The points are the view's (`data` = what the backend sent for it):
// each move reports the view (onView) and Home asks for its points; a layer with too many points in the view comes as a
// grid of counts (data.grids), drawn as circles, and a click on one zooms in.
const SOURCES = ["wells", "facilities", "incidents", "dormant", "moves"];
const OVERLAP_PX = 8;  // px: wells and facilities drawn this close to the one clicked count as on top of it
const STACK_PX = 18;  // px: a click this close to a stacked dot (its number sits ~10 px up-right) picks the dot
const OPERATOR_LABELS_FROM = 11;  // zoom: the operator's name under each well from here (a few townships; labels that would overlap give way)
// the operator name labels, each drawn while its layer is on and its tick in Layers' "Operator names" is
const NAME_LAYERS = { wells: "well-operator", facilities: "facility-operator", pipelines: "pipeline-operator" };
const nameText = { "text-font": ["Noto Sans Regular"], "text-size": 10, "text-padding": 3 };
const namePaint = { "text-color": "#d3dbe4", "text-halo-color": "#0b0f14", "text-halo-width": 1.4,
                    "text-opacity": ["interpolate", ["linear"], ["zoom"], OPERATOR_LABELS_FROM, 0, OPERATOR_LABELS_FROM + 0.5, 0.9] };
const CLICKABLE = [["incidents", "incident"], ["facilities", "facility"], ["moves", "facility"],
                   ["wells", "well"], ["wells-alt", "well"], ["dormant", "well"], ["pipelines", "pipeline"], ["pipelines-old", "pipeline"],
                   ["land-sales-fill", "land_sale"], ["rights-fill", "right"]];  // last: areas give way to anything drawn on them
const LAND_LAYERS = ["land-sales-fill", "land-sales-line", "land-sales-offered", "land-sales-picked"];
const RIGHTS_LAYERS = ["rights-fill", "rights-line", "rights-picked"];
// a right's colour: pink when it expires between soon[0] (today) and soon[1] (a year out), else the earth hue
const rightsColour = soon => ["case", ["all", ["has", "x"], [">=", ["get", "x"], soon[0]], ["<=", ["get", "x"], soon[1]]],
                              RIGHTS_EXPIRING, RIGHTS_COLOUR];
const OFFERED = ["==", ["get", "s"], "Offered"];
// a sold parcel's fill by its $/ha band; any other status a faint grey (offered ones are near-clear: outline only)
const LAND_FILL = ["case", ["==", ["get", "s"], "Sold"],
                   ["step", ["coalesce", ["get", "h"], 0], ...LAND_SALE_BANDS.flatMap(([at, , c], i) => {
                     if (i) return [at, c];
                     return [c];
                   })],
                   OFFERED, LAND_SALE_OFFERED, LAND_SALE_UNSOLD];
const LAND_OPACITY = ["case", ["==", ["get", "s"], "Sold"], 0.55, OFFERED, 0.06, 0.25];
// "$2,000/ha" (none without a bid)
const perHa = h => {
  if (h == null) return "";
  return ` · $${Math.round(h).toLocaleString()}/ha`;
};

function features(table, idField = "id") {
  return {
    type: "FeatureCollection",
    features: namedRows(table).map(r => {
      const properties = Object.fromEntries(table.fields.map(f => [f, r.get(f)]));
      return { type: "Feature", properties: { ...properties, _id: r.get(idField) },
               geometry: { type: "Point", coordinates: [r.get("lon"), r.get("lat")] } };
    })
  };
}

const empty = { type: "FeatureCollection", features: [] };
// a layer's layout visibility for a switch
const visibility = on => {
  if (on) return "visible";
  return "none";
};
const VIEW_MARGIN = 0.1;  // the view asked for reaches this share beyond the screen, so a small pan needs no new points
const GRID_COLOURS = () => ["match", ["get", "layer"], "wells", STATUS[0][2], "facilities", FACILITY_COLOUR,
                            "incidents", INCIDENT_COLOUR, "dormant", DORMANT_COLOUR, "moves", MOVE_COLOUR, OTHER_COLOUR];

// The grid cells of the layers that have too many points in the view: one circle per cell, sized by its count
function gridCells(grids) {
  const features = [];
  Object.entries(grids || {}).forEach(([layer, table]) => namedRows(table).forEach(r => features.push({
    type: "Feature", properties: { layer, count: r.get("count"), status: r.get("status"), operator: r.get("operator"),
                                   boe_day: r.get("boe_day") },
    geometry: { type: "Point", coordinates: [r.get("lon"), r.get("lat")] } })));
  return { type: "FeatureCollection", features };
}

// Terrain shading under the base map's roads and labels (so under every Atlas layer too); added once the points are drawn,
// so its tiles don't compete with the page's own data. Stronger zoomed out, where the relief is subtle.
function addTerrain(m, shaded = true) {
  if (m.getSource("terrain")) return;
  m.addSource("terrain", { type: "raster-dem", tiles: [TERRAIN_TILES], tileSize: 256, maxzoom: 15, encoding: "terrarium",
                           attribution: TERRAIN_ATTRIBUTION });
  const under = m.getStyle().layers.find(l => l.type === "line" || l.type === "symbol")?.id;
  m.addLayer({ id: "terrain-shade", type: "hillshade", source: "terrain",
               paint: { "hillshade-exaggeration": ["interpolate", ["linear"], ["zoom"], 4, 0.8, 10, 0.55],
                        "hillshade-shadow-color": "#000000", "hillshade-highlight-color": "rgba(255, 255, 255, 0.22)",
                        "hillshade-accent-color": "#000000", "hillshade-illumination-direction": 315 },
               layout: { visibility: visibility(shaded) } }, under);
}
const FIT_PADDING = 24;

// Light base map: the dark base map's own layers recoloured in place (same tiles, fonts and icons), so Atlas's layers
// stay as they are; each layer's light colours by what it draws (its source layer and type)
const LIGHT = { background: "#f2f3f0", water: "#c3d5e2", waterLine: "#a3bfd3", land: "#e8ebe3", park: "#dce6d2",
                building: "#dcd8d1", road: "#ffffff", casing: "#c7cbd1", rail: "#b3b8bf", boundary: "#9aa3ad",
                text: "#3d4652", halo: "#ffffff" };
function lightPaint({ id, type, sourceLayer }) {
  const water = sourceLayer === "water" || sourceLayer === "waterway";
  if (type === "background") return { "background-color": LIGHT.background };
  if (type === "fill") {
    let colour = LIGHT.land;
    if (water) colour = LIGHT.water;
    else if (sourceLayer === "building") colour = LIGHT.building;
    else if (/park|wood|grass|landcover/.test(`${sourceLayer} ${id}`)) colour = LIGHT.park;
    return { "fill-color": colour };
  }
  if (type === "line") {
    let colour = LIGHT.road;
    if (water) colour = LIGHT.waterLine;
    else if (sourceLayer === "boundary") colour = LIGHT.boundary;
    else if (/rail/.test(id)) colour = LIGHT.rail;
    else if (/casing/.test(id)) colour = LIGHT.casing;
    return { "line-color": colour };
  }
  if (type === "symbol") return { "text-color": LIGHT.text, "text-halo-color": LIGHT.halo };
  if (type === "raster") return { "raster-opacity": 0.25 };
  return {};
}
// Atlas's own colours for a light ground (lines and labels darker, the hill shading softer) or a dark one
function groundTones(light) {
  if (light) {
    return { shade: "#6b7480", exaggeration: ["interpolate", ["linear"], ["zoom"], 4, 0.45, 10, 0.3],
             pipeline: "#5d6877", border: "#6f7c8c", grid: "#7b8794", gridText: "#3d4652", gridHalo: "#ffffff",
             name: "#1d2838", nameHalo: "#ffffff" };
  }
  return { shade: "#000000", exaggeration: ["interpolate", ["linear"], ["zoom"], 4, 0.8, 10, 0.55],
           pipeline: PIPELINE_COLOUR, border: BORDER_COLOUR, grid: GRID_COLOUR, gridText: GRID_COLOUR,
           gridHalo: "#0b0f14", name: "#d3dbe4", nameHalo: "#0b0f14" };
}
// Atlas's own layers drawn for a light ground, and back for the dark ones
function atlasOnGround(m, light) {
  const set = (id, prop, value) => m.getLayer(id) && m.setPaintProperty(id, prop, value);
  const tones = groundTones(light);
  set("terrain-shade", "hillshade-shadow-color", tones.shade);
  set("terrain-shade", "hillshade-accent-color", tones.shade);
  set("terrain-shade", "hillshade-exaggeration", tones.exaggeration);
  ["pipelines", "pipelines-old"].forEach(id => set(id, "line-color", tones.pipeline));
  ["borders-province", "borders-country"].forEach(id => set(id, "line-color", tones.border));
  set("survey-grid", "line-color", tones.grid);
  set("survey-grid-labels", "text-color", tones.gridText);
  set("survey-grid-labels", "text-halo-color", tones.gridHalo);
  ["well-operator", "facility-operator", "pipeline-operator"].forEach(id => {
    set(id, "text-color", tones.name);
    set(id, "text-halo-color", tones.nameHalo);
  });
}

// The "!" marker of a pipeline incident: a red disc with a white ring and a white exclamation mark, drawn once at twice
// the pixel size for sharp edges
function incidentMarker(size = 44) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const g = canvas.getContext("2d");
  const c = size / 2;
  g.beginPath(); g.arc(c, c, c - 2, 0, 2 * Math.PI);
  g.fillStyle = INCIDENT_COLOUR; g.fill();
  g.lineWidth = size / 11; g.strokeStyle = "#ffffff"; g.stroke();
  g.fillStyle = "#ffffff";
  g.fillRect(c - size * 0.06, size * 0.22, size * 0.12, size * 0.36);
  g.beginPath(); g.arc(c, size * 0.72, size * 0.07, 0, 2 * Math.PI); g.fill();
  return g.getImageData(0, 0, size, size);
}

const polygon = coords => ({ type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [[...coords, coords[0]]] } });

function wellColour(colourBy, operatorColours) {
  if (colourBy === "production") {
    // a step expression: the first band's colour, then each next band's lower bound and colour
    return ["step", ["coalesce", ["get", "boe_day"], 0], ...PRODUCTION.flatMap(([at, , c], i) => {
      if (i) return [at, c];
      return [c];
    })];
  }
  if (colourBy === "operator") {
    const pairs = Object.entries(operatorColours).flat();
    if (pairs.length) return ["match", ["get", "operator"], ...pairs, OTHER_COLOUR];
    return OTHER_COLOUR;  // no operator picked: a match expression needs at least one pair
  }
  return ["match", ["get", "status"], ...STATUS.slice(0, -1).flatMap(([k, , c]) => [k, c]), STATUS[STATUS.length - 1][2]];
}

// A facility's symbol: a gold marker with its kind's icon (constants/facilityKinds.js, utils/facilityIcons.js); until
// those images have loaded, a hollow gold square
const WELL_CORE_PX = 4;  // a click this close to a well's point picks the well, even under a facility's marker
const FACILITY_ICON = ["concat", "fac-", ["get", "kind"]];

// each facility's kind, for its icon
function withKinds(fc) {
  fc.features.forEach(f => { f.properties.kind = facilityKind(f.properties.type); });
  return fc;
}

// The second operator's well marker: a diamond as a signed distance field (alpha 191 on the edge, ramping over a few
// pixels either side), so MapLibre colours it per well and draws a clean edge at any size
const DIAMOND_PX = 32;
const WELL_LAYERS = ["wells", "wells-alt"];
function diamond(size) {
  const data = new Uint8Array(size * size * 4), c = (size - 1) / 2, half = size * 0.375;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const inside = (half - (Math.abs(x - c) + Math.abs(y - c))) / Math.SQRT2;  // px inside the edge (negative: outside)
      data.set([255, 255, 255, Math.max(0, Math.min(255, Math.round(191 + inside * 24)))], (y * size + x) * 4);
    }
  }
  return { width: size, height: size, data };
}

function hollowSquare(size, ring, edge, thickness = 2) {
  const data = new Uint8Array(size * size * 4);
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const [r, e] = [rgb(ring), rgb(edge)];
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const d = Math.min(x, y, size - 1 - x, size - 1 - y);  // pixels in from the border
      if (d === 0 || d === thickness + 1) data.set([...e, 255], (y * size + x) * 4);
      else if (d <= thickness) data.set([...r, 255], (y * size + x) * 4);
    }
  }
  return { width: size, height: size, data };
}

// One pipeline's route, highlighted, with its start and end (the first and last points of its route as BCER records it)
function pipeHighlight(feature) {
  if (!feature) return empty;
  let lines = [feature.geometry.coordinates];
  if (feature.geometry.type === "MultiLineString") lines = feature.geometry.coordinates;
  const first = lines[0]?.[0], last = lines[lines.length - 1]?.[lines[lines.length - 1].length - 1];
  if (!first || !last) return empty;
  const point = (coordinates, end) => ({ type: "Feature", properties: { end }, geometry: { type: "Point", coordinates } });
  return { type: "FeatureCollection", features: [{ type: "Feature", properties: {}, geometry: feature.geometry },
                                                 point(first, "Start"), point(last, "End")] };
}

// Wells and facilities drawn on top of each other: a small list over the map to pick one from (opened by clicking
// them, or a stacked dot's number). items: [{ kind: "well" | "facility", id, p (its properties) }]
const STATUS_NAME = Object.fromEntries(STATUS.map(([k, label]) => [k, label]));
// "1 well", "3 wells"
const plural = (n, one, many) => {
  if (n === 1) return `${n} ${one}`;
  return `${n} ${many}`;
};
function hereText(items) {
  const wells = items.filter(i => i.kind === "well").length, facilities = items.length - wells;
  return [wells && plural(wells, "well", "wells"), facilities && plural(facilities, "facility", "facilities")]
    .filter(Boolean).join(" + ");
}
function pointChooser(items, onChoose) {
  const box = document.createElement("div");
  const title = document.createElement("div");
  title.className = "map-chooser-title";
  title.textContent = `${hereText(items)} here`;
  box.append(title);
  items.forEach(({ kind, id, p }) => {
    // a well by its name (else its licence), with its licence, status and rate; a facility by its name, with its code
    let label, details;
    if (kind === "well") {
      label = p.name || p.label || id;
      let licence = null, rateText = null;
      if (p.name) licence = p.label;
      if (p.boe_day) rateText = `${Math.round(p.boe_day).toLocaleString()} ${BOE_D}`;
      details = ["Well", licence, STATUS_NAME[p.status] || p.status, rateText];
    } else {
      label = p.name || id;
      let code = null;
      if (p.name) code = id;
      details = ["Facility", code, p.type, p.status];
    }
    const row = document.createElement("button");
    row.type = "button";
    row.className = "map-chooser-row";
    const name = document.createElement("span");
    name.className = "map-chooser-name";
    name.textContent = label;
    const sub = document.createElement("span");
    sub.className = "map-chooser-sub";
    sub.textContent = details.filter(Boolean).join(" · ");
    row.append(name, sub);
    row.addEventListener("click", () => onChoose(kind, id));
    box.append(row);
  });
  return box;
}

// Wells drawn on exactly the same point: the first well there carries how many share it (`stack`), the rest 0
function stacks(fc) {
  const first = new Map();
  fc.features.forEach(f => {
    const key = f.geometry.coordinates.join(",");
    const at = first.get(key);
    if (at) { at.properties.stack += 1; f.properties.stack = 0; } else { f.properties.stack = 1; first.set(key, f); }
  });
  return fc;
}

export default function MapView({ data, extent = null, fitKey = null, onView, pipelines, grid = null, show, colourBy, operatorColours,
                                  statuses, selected, shapes, drawing, flyTo, focus, onPick, onShape, onDrawCancel,
                                  visible = true, fitPadding = FIT_PADDING, basemap = "dark",
                                  related = [], pickedPipe = null, links = null, rate = "day",
                                  names = { wells: true, facilities: true, pipelines: true }, altCodes = null, measure = null,
                                  landSales = null, landFilter = null, pickedLand = null,
                                  rights = null, rightsSoon = null, pickedRight = null }) {
  const box = useRef(null);
  const map = useRef(null);
  const ready = useRef(false);
  const draft = useRef([]);
  const ruler = useRef(null);  // the ruler (ruler.js): while on, clicks measure instead of picking
  const handlers = useRef({});
  const pipeById = useRef(new Map());   // each pipeline's whole route by id (hover finds only the piece under the pointer)
  const pinnedPipe = useRef(null);      // the picked pipeline: stays highlighted when the pointer moves off
  const baseLayers = useRef([]);  // the base map style's own layers (not Atlas's), read once it loads
  const satellite = basemap === "satellite";
  const groundNow = useRef(true);  // hill shading on the drawn base maps (dark, light), not on satellite or none
  groundNow.current = basemap === "dark" || basemap === "light";
  const lightNow = useRef(false);
  lightNow.current = basemap === "light";
  const stackAt = useRef(new Map());  // a well's id -> the wells drawn on its point (when two or more share it)
  const rateNow = useRef(rate);  // the hover reads the rate picked (set up once, so through a ref)
  rateNow.current = rate;
  handlers.current = { onPick, onShape, onDrawCancel, onView, drawing };

  // The map and its layers, once
  useEffect(() => {
    // no box zoom: it takes Shift+drag and Shift+click, which add points to the selection here
    const m = new maplibregl.Map({ container: box.current, style: BASEMAP_STYLE, bounds: WESTERN_CANADA, attributionControl: false,
                                   fadeDuration: 0, boxZoom: false, maxPitch: 0 });  // a flat map: never tilted
    // the map's controls together in the bottom-right corner (each added one sits above the last): the scale at the
    // bottom, the zoom and compass buttons above it, the ruler, the data credits' "i" on top
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");
    m.addControl(new maplibregl.NavigationControl({ showCompass: true, visualizePitch: false }), "bottom-right");
    ruler.current = new RulerControl();
    m.addControl(ruler.current, "bottom-right");
    m.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
    map.current = m;
    if (process.env.NODE_ENV === "development") window.__atlasMap = m;  // for browser checks in development only
    const tip = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, className: "map-tip" });
    const chooser = new maplibregl.Popup({ closeButton: true, closeOnClick: true, offset: 12, className: "map-chooser",
                                           maxWidth: "300px", focusAfterOpen: false });
    m.on("load", () => {
      // the data credits start folded behind their "i" (MapLibre opens them until the first drag); a click shows them
      box.current?.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
      // the base map's own layers, with what light mode changes and their own values to go back to
      baseLayers.current = m.getStyle().layers.map(l => {
        const layer = { id: l.id, type: l.type, sourceLayer: l["source-layer"], visibility: l.layout?.visibility || "visible" };
        const light = lightPaint(layer);
        return { ...layer, light, own: Object.fromEntries(Object.keys(light).map(k => [k, l.paint?.[k]])) };
      });
      SOURCES.forEach(id => m.addSource(id, { type: "geojson", data: empty }));
      m.addSource("shapes", { type: "geojson", data: empty });
      m.addSource("draft", { type: "geojson", data: empty });
      m.addSource("focus", { type: "geojson", data: empty });
      m.addImage("facility", hollowSquare(13, FACILITY_COLOUR, "#0b0f14"));
      const r = (small, large) => ["interpolate", ["linear"], ["zoom"], 4, small, 12, large];
      // the township grid under every Atlas layer: outlines (getting firmer zoomed in) and labels from zoom 8.5; zoomed
      // in on Alberta, its official sections, quarters and LSDs as images from the province's map service
      m.addSource("survey-grid", { type: "geojson", data: empty, attribution: GRID_ATTRIBUTION });
      m.addSource("ats-detail", { type: "raster", tiles: [ATS_DETAIL_TILES], tileSize: 256, minzoom: ATS_DETAIL_FROM,
                                  bounds: ALBERTA_BOUNDS });
      m.addLayer({ id: "ats-detail", type: "raster", source: "ats-detail", minzoom: ATS_DETAIL_FROM, layout: { visibility: "none" },
                   // brightness reversed (min above max inverts the image): the service's dark labels on white halos and
                   // light grey lines become light labels on dark halos and mid-grey lines, readable on the dark map
                   paint: { "raster-brightness-min": 0.95, "raster-brightness-max": 0.2, "raster-opacity": 0.9,
                            "raster-fade-duration": 0 } });
      // province and country borders from the base map's own tiles (OpenMapTiles boundary layer: admin_level 4 =
      // province, 2 = country; maritime ones left out), drawn over the base map and under every Atlas layer
      const land = ["!=", ["get", "maritime"], 1];
      m.addLayer({ id: "borders-province", type: "line", source: "openmaptiles", "source-layer": "boundary",
                   filter: ["all", ["==", ["get", "admin_level"], 4], land], layout: { "line-join": "round" },
                   paint: { "line-color": BORDER_COLOUR, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.8, 8, 1.6, 12, 2.2],
                            "line-opacity": ["interpolate", ["linear"], ["zoom"], 3, 0.55, 8, 0.75] } });
      m.addLayer({ id: "borders-country", type: "line", source: "openmaptiles", "source-layer": "boundary",
                   filter: ["all", ["==", ["get", "admin_level"], 2], land], layout: { "line-join": "round" },
                   paint: { "line-color": BORDER_COLOUR, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 1.2, 8, 2.2, 12, 3],
                            "line-opacity": 0.8 } });
      m.addLayer({ id: "survey-grid", type: "line", source: "survey-grid", minzoom: 6, filter: ["has", "line"], layout: { visibility: "none" },
                   paint: { "line-color": GRID_COLOUR, "line-width": ["interpolate", ["linear"], ["zoom"], 5, 0.3, 10, 1.1],
                            "line-opacity": ["interpolate", ["linear"], ["zoom"], 4, 0.22, 9, 0.6] } });
      m.addLayer({ id: "survey-grid-labels", type: "symbol", source: "survey-grid", minzoom: 8.5, filter: ["!", ["has", "line"]],
                   layout: { visibility: "none", "text-field": ["get", "label"], "text-font": ["Noto Sans Regular"],
                             "text-size": ["interpolate", ["linear"], ["zoom"], 8.5, 10, 12, 13] },
                   paint: { "text-color": GRID_COLOUR, "text-halo-color": "#0b0f14", "text-halo-width": 1.4,
                            "text-opacity": 0.85 } });
      // Crown mineral rights held today over the grid, under land sales, the selection and every point
      m.addSource("rights", { type: "geojson", data: empty });
      m.addLayer({ id: "rights-fill", type: "fill", source: "rights", layout: { visibility: "none" },
                   paint: { "fill-color": RIGHTS_COLOUR, "fill-opacity": 0.22 } });
      m.addLayer({ id: "rights-line", type: "line", source: "rights", layout: { visibility: "none" },
                   paint: { "line-color": RIGHTS_COLOUR, "line-width": r(0.3, 1), "line-opacity": 0.8 } });
      m.addLayer({ id: "rights-picked", type: "line", source: "rights", filter: ["==", ["get", "_id"], ""],
                   layout: { visibility: "none" }, paint: { "line-color": SELECTION_COLOUR, "line-width": r(2, 3.5) } });
      // Crown land sale parcels over the grid, under the selection and every point
      m.addSource("land-sales", { type: "geojson", data: empty });
      m.addLayer({ id: "land-sales-fill", type: "fill", source: "land-sales", layout: { visibility: "none" },
                   paint: { "fill-color": LAND_FILL, "fill-opacity": LAND_OPACITY } });
      m.addLayer({ id: "land-sales-line", type: "line", source: "land-sales", filter: ["!", OFFERED], layout: { visibility: "none" },
                   paint: { "line-color": LAND_FILL, "line-width": r(0.4, 1.2), "line-opacity": 0.9 } });
      m.addLayer({ id: "land-sales-offered", type: "line", source: "land-sales", filter: OFFERED, layout: { visibility: "none" },
                   paint: { "line-color": LAND_SALE_OFFERED, "line-width": r(0.8, 1.8), "line-dasharray": [2, 1.5] } });
      m.addLayer({ id: "land-sales-picked", type: "line", source: "land-sales", filter: ["==", ["get", "_id"], ""],
                   layout: { visibility: "none" }, paint: { "line-color": SELECTION_COLOUR, "line-width": r(2, 3.5) } });
      m.addLayer({ id: "shapes-fill", type: "fill", source: "shapes", paint: { "fill-color": SELECTION_COLOUR, "fill-opacity": 0.08 } });
      m.addLayer({ id: "shapes-line", type: "line", source: "shapes", paint: { "line-color": SELECTION_COLOUR, "line-width": 2 } });
      m.addSource("pipelines", { type: "geojson", data: empty });
      const inService = ["in", ["get", "status"], ["literal", PIPELINE_IN_SERVICE]];
      m.addLayer({ id: "pipelines", type: "line", source: "pipelines", filter: inService,
                   paint: { "line-color": PIPELINE_COLOUR, "line-width": r(0.8, 2.5), "line-opacity": 0.8 } });
      m.addLayer({ id: "pipelines-old", type: "line", source: "pipelines", filter: ["!", inService],
                   paint: { "line-color": PIPELINE_COLOUR, "line-width": r(0.6, 2), "line-opacity": 0.55,
                            "line-dasharray": [2, 2] } });
      // the hovered or picked pipeline: its whole route over a dark casing, its start and end marked
      m.addSource("pipe-highlight", { type: "geojson", data: empty });
      const isLine = ["!", ["has", "end"]];  // the route (MultiLineString or LineString), not its end points
      m.addLayer({ id: "pipe-casing", type: "line", source: "pipe-highlight", filter: isLine,
                   layout: { "line-cap": "round", "line-join": "round" },
                   paint: { "line-color": "#0b0f14", "line-width": r(5, 9), "line-opacity": 0.85 } });
      m.addLayer({ id: "pipe-line", type: "line", source: "pipe-highlight", filter: isLine,
                   layout: { "line-cap": "round", "line-join": "round" },
                   paint: { "line-color": SELECTION_COLOUR, "line-width": r(2.5, 4.5) } });
      m.addLayer({ id: "pipe-ends", type: "circle", source: "pipe-highlight", filter: ["has", "end"],
                   paint: { "circle-radius": r(4, 7), "circle-stroke-width": 2.5, "circle-stroke-color": SELECTION_COLOUR,
                            "circle-color": ["match", ["get", "end"], "Start", SELECTION_COLOUR, "#0b0f14"] } });
      m.addLayer({ id: "pipe-end-labels", type: "symbol", source: "pipe-highlight", filter: ["has", "end"],
                   layout: { "text-field": ["get", "end"], "text-font": ["Noto Sans Regular"], "text-size": 12,
                             "text-offset": [0, -1.4], "text-allow-overlap": true, "text-ignore-placement": true },
                   paint: { "text-color": "#ffffff", "text-halo-color": "#0b0f14", "text-halo-width": 1.6 } });
      m.addLayer({ id: "wells", type: "circle", source: "wells",
                   paint: { "circle-radius": r(1.6, 6), "circle-color": STATUS[0][2], "circle-opacity": 0.9 } });
      // the second operator picked: its wells as diamonds (the same area as a dot), so the two differ by shape too
      m.addImage("well-diamond", diamond(DIAMOND_PX), { sdf: true });
      m.addLayer({ id: "wells-alt", type: "symbol", source: "wells", filter: ["in", ["get", "operator"], ["literal", []]],
                   layout: { "icon-image": "well-diamond", "icon-size": r(0.17, 0.62), "icon-allow-overlap": true,
                             "icon-ignore-placement": true },
                   paint: { "icon-color": STATUS[0][2], "icon-opacity": 0.9, "icon-halo-color": "#0b0f14" } });
      // the current operator's name in small text under each well, zoomed in close (labels that would overlap give way)
      m.addLayer({ id: "well-operator", type: "symbol", source: "wells", minzoom: OPERATOR_LABELS_FROM,
                   layout: { ...nameText, "text-field": ["get", "opname"], "text-anchor": "top", "text-offset": [0, 0.7],
                             "text-max-width": 10 },
                   paint: namePaint });
      m.addLayer({ id: "dormant", type: "circle", source: "dormant",
                   paint: { "circle-radius": r(2.6, 8), "circle-opacity": 0, "circle-stroke-color": DORMANT_COLOUR,
                            "circle-stroke-width": 1.2 } });
      m.addLayer({ id: "moves", type: "circle", source: "moves",
                   paint: { "circle-radius": r(3.5, 10), "circle-opacity": 0, "circle-stroke-color": MOVE_COLOUR,
                            "circle-stroke-width": 1.5 } });
      m.addLayer({ id: "facilities", type: "symbol", source: "facilities",
                   // ignore-placement: the markers never push the township labels off the map
                   layout: { "icon-image": "facility", "icon-allow-overlap": true, "icon-ignore-placement": true,
                             "icon-size": ["interpolate", ["linear"], ["zoom"], 4, 0.5, 10, 0.9, 14, 1.3] } });
      // under each facility's icon, and along each pipeline (repeated along long lines), the same way
      m.addLayer({ id: "facility-operator", type: "symbol", source: "facilities", minzoom: OPERATOR_LABELS_FROM,
                   layout: { ...nameText, "text-field": ["get", "opname"], "text-anchor": "top", "text-offset": [0, 1.1],
                             "text-max-width": 10 },
                   paint: namePaint });
      m.addLayer({ id: "pipeline-operator", type: "symbol", source: "pipelines", minzoom: OPERATOR_LABELS_FROM,
                   layout: { ...nameText, "text-field": ["coalesce", ["get", "operator_name"], ["get", "operator"], ""],
                             "symbol-placement": "line", "symbol-spacing": 400, "text-offset": [0, 0.8] },
                   paint: namePaint }, "pipe-casing");
      addFacilityIcons(m).then(() => m.getLayer("facilities") && m.setLayoutProperty("facilities", "icon-image", FACILITY_ICON))
        .catch(() => {});  // the hollow squares stay
      m.addImage("incident", incidentMarker(), { pixelRatio: 2 });
      m.addLayer({ id: "incidents", type: "symbol", source: "incidents",
                   layout: { "icon-image": "incident", "icon-size": r(0.55, 0.95), "icon-allow-overlap": true,
                             "icon-ignore-placement": true } });
      // how many wells share a point, beside it (zoomed in)
      m.addLayer({ id: "well-stack", type: "symbol", source: "wells", minzoom: 9, filter: [">", ["get", "stack"], 1],
                   layout: { "text-field": ["to-string", ["get", "stack"]], "text-font": ["Noto Sans Regular"], "text-size": 11,
                             "text-offset": [0.9, -0.9], "text-allow-overlap": true, "text-ignore-placement": true },
                   paint: { "text-color": "#ffffff", "text-halo-color": "#0b0f14", "text-halo-width": 1.4 } });
      // the picked facility linked to its wells: a dashed line to each (wells at the facility's own point have none) and
      // a "N wells" tag under the facility
      m.addSource("links", { type: "geojson", data: empty });
      m.addLayer({ id: "links-line", type: "line", source: "links", filter: ["!", ["has", "label"]],
                   paint: { "line-color": RELATED_COLOUR, "line-width": 1.6, "line-dasharray": [2, 1.5] } });
      m.addLayer({ id: "links-label", type: "symbol", source: "links", filter: ["has", "label"],
                   layout: { "text-field": ["get", "label"], "text-font": ["Noto Sans Regular"], "text-size": 12,
                             "text-offset": [0, 2.6], "text-allow-overlap": true, "text-ignore-placement": true },
                   paint: { "text-color": RELATED_COLOUR, "text-halo-color": "#0b0f14", "text-halo-width": 1.8 } });
      // the picked facility's wells, ringed
      m.addLayer({ id: "related", type: "circle", source: "wells", filter: ["in", ["get", "_id"], ["literal", []]],
                   paint: { "circle-radius": r(5, 11), "circle-opacity": 0, "circle-stroke-color": RELATED_COLOUR,
                            "circle-stroke-width": 2 } });
      m.addLayer({ id: "selected", type: "circle", source: "wells", filter: ["in", ["get", "_id"], ["literal", []]],
                   paint: { "circle-radius": r(4, 10), "circle-opacity": 0, "circle-stroke-color": SELECTION_COLOUR,
                            "circle-stroke-width": 2 } });
      m.addLayer({ id: "selected-facilities", type: "circle", source: "facilities",
                   filter: ["in", ["get", "_id"], ["literal", []]],
                   paint: { "circle-radius": r(5, 12), "circle-opacity": 0, "circle-stroke-color": SELECTION_COLOUR,
                            "circle-stroke-width": 2 } });
      // the picked point (focus), over every layer: a soft gold halo and a white ring (white, so it stands out among the
      // gold facility squares)
      m.addLayer({ id: "focus-halo", type: "circle", source: "focus",
                   paint: { "circle-radius": r(22, 34), "circle-color": SELECTION_COLOUR, "circle-opacity": 0.32, "circle-blur": 0.5 } });
      m.addLayer({ id: "focus-ring", type: "circle", source: "focus",
                   paint: { "circle-radius": r(11, 16), "circle-opacity": 0, "circle-stroke-color": "#ffffff",
                            "circle-stroke-width": 3 } });
      m.addLayer({ id: "draft-line", type: "line", source: "draft", paint: { "line-color": SELECTION_COLOUR, "line-width": 2,
                                                                           "line-dasharray": [2, 1] } });
      m.addLayer({ id: "draft-points", type: "circle", source: "draft", filter: ["==", ["geometry-type"], "Point"],
                   paint: { "circle-radius": 4, "circle-color": SELECTION_COLOUR } });
      // a layer's grid of counts (too many points in the view): circles sized by count, with the count, under the points
      m.addSource("grid", { type: "geojson", data: empty });
      m.addLayer({ id: "grid", type: "circle", source: "grid",
                   paint: { "circle-color": GRID_COLOURS(), "circle-opacity": 0.38, "circle-stroke-width": 1.2,
                            "circle-stroke-color": GRID_COLOURS(), "circle-stroke-opacity": 0.85,
                            // well cells sized by their count; the other layers' cells small, so the wells stay readable
                            "circle-radius": ["case", ["==", ["get", "layer"], "wells"],
                                              ["interpolate", ["linear"], ["sqrt", ["get", "count"]], 1, 4, 30, 13, 200, 26],
                                              ["interpolate", ["linear"], ["sqrt", ["get", "count"]], 1, 2.5, 100, 6]] } },
                 "wells");
      m.addLayer({ id: "grid-count", type: "symbol", source: "grid",
                   filter: ["all", ["==", ["get", "layer"], "wells"], [">", ["get", "count"], 9]],
                   layout: { "text-field": ["to-string", ["get", "count"]], "text-font": ["Noto Sans Regular"],
                             "text-size": 10, "text-allow-overlap": false },
                   paint: { "text-color": "#ffffff", "text-halo-color": "#0b0f14", "text-halo-width": 1.2 } }, "wells");
      m.moveLayer("links-label");  // the facility's "N wells" tag above the focus ring and every other layer
      ready.current = true;
      m.fire("atlas:ready");
      report();
    });
    // the view (with a margin) and zoom, after each move, for Home to ask for the points in it
    const report = () => {
      const b = m.getBounds();
      const dx = (b.getEast() - b.getWest()) * VIEW_MARGIN, dy = (b.getNorth() - b.getSouth()) * VIEW_MARGIN;
      const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
      handlers.current.onView?.({
        bbox: [clamp(b.getWest() - dx, -180, 180), clamp(b.getSouth() - dy, -90, 90), clamp(b.getEast() + dx, -180, 180),
               clamp(b.getNorth() + dy, -90, 90)].map(v => Math.round(v * 1e4) / 1e4),
        zoom: m.getZoom() });
    };
    m.on("moveend", () => { if (ready.current) report(); });

    const near = e => {
      const p = e.point;
      const layers = CLICKABLE.map(([l]) => l).filter(l => m.getLayer(l) && m.getLayoutProperty(l, "visibility") !== "none");
      const found = m.queryRenderedFeatures([[p.x - 5, p.y - 5], [p.x + 5, p.y + 5]], { layers });
      const incident = found.find(x => x.layer.id === "incidents");
      if (incident) return { kind: "incident", id: incident.properties._id, f: incident };
      // right on a well (inside a facility's hollow square): the well; on the square's ring: the facility
      const core = found.find(x => WELL_LAYERS.includes(x.layer.id) && Math.hypot(...(([a, b]) => [a - p.x, b - p.y])(
        Object.values(m.project(x.geometry.coordinates)))) <= WELL_CORE_PX);
      if (core) return { kind: "well", id: core.properties._id, f: core };
      for (const [layer, kind] of CLICKABLE) {
        const f = found.find(x => x.layer.id === layer);
        if (f) {
          // an operator change opens its facility; a pipeline goes by its own id
          let id = f.properties._id;
          if (layer === "moves") id = f.properties.facility_id;
          else if (kind === "pipeline") id = f.properties.id;
          return { kind, id, f };
        }
      }
      // the number beside a stacked dot (drawn without taking clicks): a click near it counts as on the dot
      if (layers.includes("wells")) {
        const stacked = m.queryRenderedFeatures([[p.x - STACK_PX, p.y - STACK_PX], [p.x + STACK_PX, p.y + STACK_PX]],
                                                { layers: WELL_LAYERS.filter(l => layers.includes(l)) })
          .find(x => stackAt.current.has(x.properties._id));
        if (stacked) return { kind: "well", id: stacked.properties._id, f: stacked };
      }
      return null;
    };
    const drawDraft = cursor => {
      let pts = draft.current;
      if (cursor) pts = [...draft.current, cursor];
      const fs = pts.map(c => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: c } }));
      if (pts.length > 1) fs.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: pts } });
      m.getSource("draft")?.setData({ type: "FeatureCollection", features: fs });
    };
    const finish = () => {
      const pts = draft.current;
      draft.current = [];
      drawDraft(null);
      if (pts.length >= 3) handlers.current.onShape(pts);
      else handlers.current.onDrawCancel();
    };
    const pointsAt = at => {
      const layers = ["facilities", ...WELL_LAYERS].filter(l => m.getLayer(l) && m.getLayoutProperty(l, "visibility") !== "none");
      const seen = new Set(), items = [];
      m.queryRenderedFeatures([[at.x - OVERLAP_PX, at.y - OVERLAP_PX], [at.x + OVERLAP_PX, at.y + OVERLAP_PX]], { layers })
        .forEach(f => {
          let kind = "well";
          if (f.layer.id === "facilities") kind = "facility";
          const key = `${kind}:${f.properties._id}`;
          const q = m.project(f.geometry.coordinates);
          if (seen.has(key) || Math.hypot(q.x - at.x, q.y - at.y) > OVERLAP_PX) return;
          seen.add(key);
          items.push({ kind, id: f.properties._id, p: f.properties });
        });
      // facilities first, then the wells busiest first
      return items.sort((a, b) => {
        if (a.kind === b.kind) return (b.p.boe_day || 0) - (a.p.boe_day || 0);
        if (a.kind === "facility") return -1;
        return 1;
      });
    };
    // the wells and facilities drawn on the point hit (none for a pipeline or an incident)
    const overlapping = hit => {
      if (hit && (hit.kind === "well" || hit.kind === "facility") && hit.f.geometry.type === "Point") {
        return pointsAt(m.project(hit.f.geometry.coordinates));
      }
      return [];
    };
    m.on("click", e => {
      if (ruler.current?.active) return;
      if (handlers.current.drawing) {
        const pts = draft.current;
        const first = pts[0] && m.project(pts[0]);
        if (pts.length >= 3 && first && Math.hypot(first.x - e.point.x, first.y - e.point.y) < 10) return finish();
        draft.current = [...pts, [e.lngLat.lng, e.lngLat.lat]];
        return drawDraft(null);
      }
      const hit = near(e);
      // wells and facilities on top of each other: choose which one (Shift+click still adds the one hit to the selection)
      let here = [];
      if (!e.originalEvent.shiftKey) here = overlapping(hit);
      if (here.length > 1) {
        tip.remove();
        return chooser.setLngLat(hit.f.geometry.coordinates).setDOMContent(pointChooser(here, (kind, id) => {
          chooser.remove();
          handlers.current.onPick(kind, id, false);
        })).addTo(m);
      }
      if (!hit) {  // a grid cell: zoom in on it
        const cell = m.queryRenderedFeatures([[e.point.x - 6, e.point.y - 6], [e.point.x + 6, e.point.y + 6]], { layers: ["grid"] })[0];
        if (cell) return m.easeTo({ center: cell.geometry.coordinates, zoom: m.getZoom() + 2, duration: 600 });
      }
      handlers.current.onPick(hit && hit.kind, hit && hit.id, e.originalEvent.shiftKey);
    });
    m.on("dblclick", e => {
      if (!handlers.current.drawing) return;
      e.preventDefault();
      draft.current = draft.current.slice(0, -1);  // the double click's second click added a corner
      finish();
    });
    m.on("mousemove", e => {
      if (ruler.current?.active) return tip.remove();
      if (handlers.current.drawing) {
        m.getCanvas().style.cursor = "crosshair";
        if (draft.current.length) drawDraft([e.lngLat.lng, e.lngLat.lat]);
        tip.remove();
        return;
      }
      const hit = ready.current && near(e);
      const cell = !hit && ready.current && m.queryRenderedFeatures([[e.point.x - 6, e.point.y - 6], [e.point.x + 6, e.point.y + 6]], { layers: ["grid"] })[0];
      let cursor = "";
      if (hit || cell) cursor = "pointer";
      m.getCanvas().style.cursor = cursor;
      if (cell) {
        const label = { wells: "wells", facilities: "facilities", incidents: "incidents", dormant: "inactive or dormant wells",
                        moves: "operator changes" }[cell.properties.layer];
        return tip.setLngLat(cell.geometry.coordinates).setText(`${cell.properties.count.toLocaleString()} ${label} · click to zoom in`).addTo(m);
      }
      // the pipeline under the pointer is highlighted, else the picked one stays
      let pipe = pinnedPipe.current;
      if (hit && hit.kind === "pipeline") pipe = hit.id;
      if (pipe !== m._atlasPipe) {
        m._atlasPipe = pipe;
        m.getSource("pipe-highlight")?.setData(pipeHighlight(pipeById.current.get(pipe)));
      }
      if (!hit) return tip.remove();
      const p = hit.f.properties;
      const here = overlapping(hit);
      let choose = "";
      if (here.length > 1) choose = `${hereText(here)} · click to choose · `;
      let line;
      if (hit.kind === "pipeline") {
        let statusText = "";  // only a pipeline out of service says its status
        if (!PIPELINE_IN_SERVICE.includes(p.status)) statusText = ` · ${p.status}`;
        const km = ((p.length_m || 0) / 1000).toFixed(1);
        line = `${p.type || "Pipeline"} · ${p.operator_name || ""} · ${km} km${statusText}`;
      } else if (hit.kind === "incident") {
        line = `${p.date || ""} · ${p.product || "Incident"}`;
      } else if (hit.kind === "land_sale") {
        line = `${p.s} · ${p.d || ""}${perHa(p.h)}`;
      } else if (hit.kind === "right") {
        line = "Mineral right";  // a date still ahead only: BC's first term has long ended for most titles
        if (p.x && p.x >= new Date().toISOString().slice(0, 10)) line += ` · expires ${p.x}`;
      } else if (hit.f.layer.id === "moves") {
        line = `${p.month}: ${p.from} → ${p.to}`;
      } else if (hit.kind === "facility") {
        line = `${choose}${p.name || p._id} · ${p.type || ""}`;
      } else {
        let rateText = "";
        if (p.boe_day) {
          let unit = `${BOE_D} (12-mo)`;
          if (rateNow.current === "month") unit = "boe/mo (12-mo avg)";
          rateText = ` · ${Math.round(avgAtRate(p.boe_day, rateNow.current)).toLocaleString()} ${unit}`;
        }
        line = `${choose}${p.name || p._id} · ${p.status}${rateText}`;
      }
      let tipAt = e.lngLat;  // a line: at the pointer
      if (hit.f.geometry.type === "Point") tipAt = hit.f.geometry.coordinates;
      tip.setLngLat(tipAt).setText(line).addTo(m);
    });
    m.getCanvas().addEventListener("mouseleave", () => {
      tip.remove();
      if (m._atlasPipe !== pinnedPipe.current) {
        m._atlasPipe = pinnedPipe.current;
        m.getSource("pipe-highlight")?.setData(pipeHighlight(pipeById.current.get(pinnedPipe.current)));
      }
    });
    const key = e => {
      if (e.key === "Escape" && handlers.current.drawing) {
        draft.current = [];
        drawDraft(null);
        handlers.current.onDrawCancel();
      }
    };
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("keydown", key);
      m.remove();
    };
  }, []);

  // Runs `apply` now if the layers exist, else once they do
  const whenReady = apply => {
    const m = map.current;
    if (!m) return;
    if (ready.current) apply(m);
    else m.once("atlas:ready", () => apply(m));
  };

  // The summary sets the view: where its wells and facilities are, the first time and whenever `fitKey` changes (another
  // province picked); otherwise the view stays where the user left it
  const framed = useRef(undefined);
  useEffect(() => whenReady(m => {
    if (extent && framed.current !== fitKey) {
      // the first framing jumps there; a later one (another province) flies
      let duration = 900;
      if (framed.current === undefined) duration = 0;
      m.fitBounds([[extent[0], extent[1]], [extent[2], extent[3]]], { padding: fitPadding, duration });
      framed.current = fitKey;
    }
  }), [extent]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => whenReady(m => {
    m.getSource("grid").setData(gridCells(data?.grids));
    // each well carries its current operator's name, for the label under it when zoomed in
    const byCode = data?.operators || {};
    let wells = empty;
    if (data) wells = stacks(features(data.wells));
    // the wells sharing each point (for the chooser), busiest first
    const shared = new Map();
    wells.features.forEach(f => {
      const key = f.geometry.coordinates.join(",");
      shared.set(key, [...(shared.get(key) || []), f.properties]);
    });
    // by each well's id (a clicked feature's coordinates come back rounded, so they can't be the key)
    stackAt.current = new Map([...shared.values()].filter(list => list.length > 1)
      .flatMap(list => { list.sort((a, b) => (b.boe_day || 0) - (a.boe_day || 0)); return list.map(w => [w._id, list]); }));
    wells.features.forEach(f => { f.properties.opname = byCode[f.properties.operator]?.[0] || f.properties.operator || ""; });
    m.getSource("wells").setData(wells);
    let facilities = empty;
    if (data) facilities = withKinds(features(data.facilities));
    facilities.features.forEach(f => { f.properties.opname = byCode[f.properties.operator]?.[0] || f.properties.operator || ""; });
    m.getSource("facilities").setData(facilities);
    let incidents = empty, dormant = empty, moves = empty;
    if (data) {
      incidents = features(data.incidents);
      dormant = features(data.dormant);
      moves = features(data.moves, "facility_id");
    }
    m.getSource("incidents").setData(incidents);
    m.getSource("dormant").setData(dormant);
    m.getSource("moves").setData(moves);
    if (data) m.once("idle", () => { addTerrain(m, groundNow.current); atlasOnGround(m, lightNow.current); });
  }), [data]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => whenReady(m => {
    m.getSource("pipelines").setData(pipelines || empty);
    pipeById.current = new Map((pipelines?.features || []).map(f => [f.properties.id, f]));
  }), [pipelines]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => whenReady(m => {
    pinnedPipe.current = pickedPipe;
    m._atlasPipe = pickedPipe;
    m.getSource("pipe-highlight").setData(pipeHighlight(pipeById.current.get(pickedPipe)));
  }), [pickedPipe, pipelines]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => whenReady(m => m.getSource("survey-grid").setData(grid || empty)), [grid]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => whenReady(m => m.getSource("land-sales").setData(landSales || empty)), [landSales]);  // eslint-disable-line react-hooks/exhaustive-deps
  // the period shown (Home's filter expression; none = every parcel), each layer keeping its own status filter
  useEffect(() => whenReady(m => {
    const within = landFilter || ["has", "_id"];
    m.setFilter("land-sales-fill", within);
    m.setFilter("land-sales-line", ["all", within, ["!", OFFERED]]);
    m.setFilter("land-sales-offered", ["all", within, OFFERED]);
  }), [landFilter]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => whenReady(m => m.setFilter("land-sales-picked", ["==", ["get", "_id"], pickedLand || ""])),
            [pickedLand]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => whenReady(m => {
    m.getSource("rights").setData(rights || empty);
    if (!rightsSoon) return;
    m.setPaintProperty("rights-fill", "fill-color", rightsColour(rightsSoon));
    m.setPaintProperty("rights-line", "line-color", rightsColour(rightsSoon));
  }), [rights]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => whenReady(m => m.setFilter("rights-picked", ["==", ["get", "_id"], pickedRight || ""])),
            [pickedRight]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => whenReady(m => {
    SOURCES.forEach(id => m.setLayoutProperty(id, "visibility", visibility(show[id])));
    m.setLayoutProperty("wells-alt", "visibility", visibility(show.wells));
    ["pipelines", "pipelines-old", "pipe-casing", "pipe-line", "pipe-ends", "pipe-end-labels"]
      .forEach(id => m.setLayoutProperty(id, "visibility", visibility(show.pipelines)));
    ["survey-grid", "survey-grid-labels", "ats-detail"]
      .forEach(id => m.setLayoutProperty(id, "visibility", visibility(show.grid)));
    LAND_LAYERS.forEach(id => m.setLayoutProperty(id, "visibility", visibility(show.land_sales)));
    RIGHTS_LAYERS.forEach(id => m.setLayoutProperty(id, "visibility", visibility(show.rights)));
    ["borders-province", "borders-country"]
      .forEach(id => m.getLayer(id) && m.setLayoutProperty(id, "visibility", visibility(show.borders)));
    m.setLayoutProperty("selected", "visibility", visibility(show.wells));
    ["well-stack", "related"].forEach(id => m.setLayoutProperty(id, "visibility", visibility(show.wells)));
    Object.entries(NAME_LAYERS).forEach(([layer, id]) => m.getLayer(id)
      && m.setLayoutProperty(id, "visibility", visibility(show[layer] && names[layer] !== false)));
    m.setLayoutProperty("selected-facilities", "visibility", visibility(show.facilities));
  }), [show, names]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => whenReady(m => {
    m.setPaintProperty("wells", "circle-color", wellColour(colourBy, operatorColours));
    m.setPaintProperty("wells-alt", "icon-color", wellColour(colourBy, operatorColours));
    // well cells in the wells' colours (their most common status or operator, their average production)
    const cells = ["case", ["==", ["get", "layer"], "wells"], wellColour(colourBy, operatorColours), GRID_COLOURS()];
    m.setPaintProperty("grid", "circle-color", cells);
    m.setPaintProperty("grid", "circle-stroke-color", cells);
    const shown = ["in", ["get", "status"], ["literal", [...statuses]]], alt = ["in", ["get", "operator"], ["literal", altCodes || []]];
    m.setFilter("wells", ["all", shown, ["!", alt]]);
    m.setFilter("wells-alt", ["all", shown, alt]);
    m.setFilter("well-operator", ["in", ["get", "status"], ["literal", [...statuses]]]);
  }), [colourBy, operatorColours, statuses, (altCodes || []).join("|")]);  // eslint-disable-line react-hooks/exhaustive-deps

  // The base map: dark (the style as it comes), light (its layers recoloured, see LIGHT), satellite (the imagery under
  // the base map's roads and labels, its flat colour fills hidden, no hill shading: the imagery shows the relief) or none
  // (only the dark ground: Atlas's layers alone). A dark edge around the well dots on satellite and light.
  useEffect(() => whenReady(m => {
    const light = basemap === "light", none = basemap === "none";
    baseLayers.current.forEach(l => {
      if (!m.getLayer(l.id)) return;
      // light mode's colours, or the style's own to go back to
      let paint = l.own;
      if (light) paint = l.light;
      Object.keys(l.light).forEach(k => m.setPaintProperty(l.id, k, paint[k]));
      const hide = (none && l.type !== "background") || (satellite && (l.type === "fill" || l.type === "fill-extrusion"));
      let shown = l.visibility;
      if (hide) shown = "none";
      m.setLayoutProperty(l.id, "visibility", shown);
    });
    atlasOnGround(m, light);
    if (satellite && !m.getSource("satellite")) {
      m.addSource("satellite", { type: "raster", tiles: [SATELLITE_TILES], tileSize: 256, maxzoom: SATELLITE_MAX_ZOOM,
                                 attribution: SATELLITE_ATTRIBUTION });
      const first = baseLayers.current.find(l => l.type !== "background")?.id;
      m.addLayer({ id: "satellite", type: "raster", source: "satellite", paint: { "raster-fade-duration": 0 } }, first);
    }
    if (m.getLayer("satellite")) m.setLayoutProperty("satellite", "visibility", visibility(satellite));
    if (m.getLayer("terrain-shade")) m.setLayoutProperty("terrain-shade", "visibility", visibility(groundNow.current));
    let edge = 0;
    if (satellite || light) edge = 0.8;
    m.setPaintProperty("wells", "circle-stroke-color", "#0b0f14");
    m.setPaintProperty("wells", "circle-stroke-width", edge);
    m.setPaintProperty("wells-alt", "icon-halo-width", edge);
  }), [basemap]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => whenReady(m => {
    m.setFilter("selected", ["in", ["get", "_id"], ["literal", selected.wells]]);
    m.setFilter("selected-facilities", ["in", ["get", "_id"], ["literal", selected.facilities]]);
    m.getSource("shapes").setData({ type: "FeatureCollection", features: shapes.map(polygon) });
  }), [selected, shapes]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => whenReady(m => m.getSource("links").setData(links || empty)),
            [links]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => whenReady(m => m.setFilter("related", ["in", ["get", "_id"], ["literal", related]])),
            [related]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => whenReady(m => {
    if (drawing && ruler.current?.active) ruler.current.toggle(false);
    if (drawing) m.doubleClickZoom.disable();
    else if (!ruler.current?.active) m.doubleClickZoom.enable();
  }), [drawing]);  // eslint-disable-line react-hooks/exhaustive-deps

  // measure: a line for the ruler to show ([lon, lat] points; the guided demo), cleared when it goes back to null
  const measured = useRef(false);
  useEffect(() => whenReady(() => {
    if (measure) { ruler.current?.show(measure); measured.current = true; }
    else if (measured.current) { ruler.current?.toggle(false); measured.current = false; }
  }), [JSON.stringify(measure)]);  // eslint-disable-line react-hooks/exhaustive-deps

  // kept mounted while another page shows: back on Home, the map takes its size again
  useEffect(() => { if (visible) map.current?.resize(); }, [visible]);

  useEffect(() => whenReady(m => {
    let point = empty;
    if (focus) {
      const geometry = { type: "Point", coordinates: [focus.lon, focus.lat] };
      point = { type: "FeatureCollection", features: [{ type: "Feature", properties: {}, geometry }] };
    }
    m.getSource("focus").setData(point);
  }), [focus?.lat, focus?.lon]);  // eslint-disable-line react-hooks/exhaustive-deps

  // flyTo {lat, lon}: to zoom 11 at least; with zoomIn, a slight zoom from where the view is (1.5 levels, 9 to 12.5),
  // the point landing in the room between the floating panels
  useEffect(() => {
    if (!flyTo) return;
    whenReady(m => {
      let zoom;
      if (flyTo.zoomIn) zoom = Math.min(Math.max(m.getZoom() + 1.5, 9), 12.5);
      else zoom = Math.max(m.getZoom(), 11);
      m.flyTo({ center: [flyTo.lon, flyTo.lat], padding: fitPadding, duration: 1200, essential: true, zoom });
    });
  }, [flyTo]);  // eslint-disable-line react-hooks/exhaustive-deps

  return <div ref={box} className="map-canvas" role="region" aria-label="Map" />;
}
