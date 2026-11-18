// The map's ruler: a button in the zoom/compass stack. While on, each click adds a point; every point after the first
// shows the distance along the line so far (the last one the total), and the pointer shows it to where it is.
// Double-click ends the line (the next click starts a new one); Esc or the button again clears it and turns it off.
// MapView skips its own clicks and hover while `active`.
const EARTH_KM = 6371.0088;  // mean Earth radius
const rad = d => (d * Math.PI) / 180;

// great-circle distance between [lon, lat] points, km
export function km([lon1, lat1], [lon2, lat2]) {
  const h = Math.sin(rad(lat2 - lat1) / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lon2 - lon1) / 2) ** 2;
  return 2 * EARTH_KM * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function lengthText(k) {
  if (k < 1) return `${Math.round(k * 1000)} m`;
  if (k < 10) return `${k.toFixed(2)} km`;
  if (k < 100) return `${k.toFixed(1)} km`;
  return `${Math.round(k).toLocaleString()} km`;
}

const ICON = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6'
  + 'a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0Z"/><path d="m14.5 12.5 2-2"/>'
  + '<path d="m11.5 9.5 2-2"/><path d="m8.5 6.5 2-2"/><path d="m17.5 15.5 2-2"/></svg>';
const empty = { type: "FeatureCollection", features: [] };
const LINE = "#ffffff", EDGE = "#0b0f14";

export default class RulerControl {
  active = false;
  points = [];
  done = false;

  onAdd(map) {
    this.map = map;
    this.box = document.createElement("div");
    this.box.className = "maplibregl-ctrl maplibregl-ctrl-group";
    this.button = document.createElement("button");
    this.button.type = "button";
    this.button.className = "map-ruler";
    this.button.title = "Measure";
    this.button.setAttribute("aria-label", "Measure distance");
    this.button.setAttribute("aria-pressed", "false");
    this.button.innerHTML = ICON;
    this.button.addEventListener("click", () => this.toggle());
    this.box.append(this.button);
    this.events = {
      click: e => this.click(e),
      mousemove: e => this.move(e),
      dblclick: e => this.finish(e)
    };
    Object.entries(this.events).forEach(([name, fn]) => map.on(name, fn));
    this.key = e => { if (e.key === "Escape" && this.active) this.toggle(false); };
    window.addEventListener("keydown", this.key);
    return this.box;
  }

  onRemove() {
    Object.entries(this.events).forEach(([name, fn]) => this.map.off(name, fn));
    window.removeEventListener("keydown", this.key);
    this.box.remove();
    this.map = null;
  }

  toggle(on = !this.active) {
    const m = this.map;
    this.active = on;
    this.points = [];
    this.done = false;
    this.button.setAttribute("aria-pressed", String(on));
    if (on) {
      this.layers();
      m.doubleClickZoom.disable();
      m.getCanvas().style.cursor = "crosshair";
    } else {
      m.doubleClickZoom.enable();
      m.getCanvas().style.cursor = "";
    }
    this.draw(null);
  }

  // a finished line through `points` ([lon, lat]), drawn as if clicked (the guided demo's Ruler step)
  show(points) {
    if (!this.map) return;
    this.toggle(true);
    this.points = points;
    this.done = true;
    this.draw(null);
  }

  click(e) {
    if (!this.active) return;
    if (this.done) { this.points = []; this.done = false; }
    this.points = [...this.points, [e.lngLat.lng, e.lngLat.lat]];
    this.draw(null);
  }

  move(e) {
    if (!this.active) return;
    this.map.getCanvas().style.cursor = "crosshair";
    if (this.points.length && !this.done) this.draw([e.lngLat.lng, e.lngLat.lat]);
  }

  finish(e) {
    if (!this.active) return;
    e.preventDefault();
    this.points = this.points.slice(0, -1);  // the double click's second click added the same point again
    this.done = true;
    this.draw(null);
  }

  // the line (with the pointer's leg while drawing), a dot at each point, the distance so far beside each point after the first
  draw(cursor) {
    const source = this.map?.getSource("ruler");
    if (!source) return;
    let pts = this.points;
    if (cursor) pts = [...this.points, cursor];
    const features = [];
    let total = 0;
    pts.forEach((c, i) => {
      // the first point has no distance yet, so no label
      let label = "";
      if (i) {
        total += km(pts[i - 1], c);
        label = lengthText(total);
      }
      const end = cursor && i === pts.length - 1;
      features.push({ type: "Feature", geometry: { type: "Point", coordinates: c },
                      properties: { label, cursor: end } });
    });
    let ariaLabel = "Measure distance";
    if (pts.length > 1) {
      features.unshift({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: pts } });
      ariaLabel = `Measure distance: ${lengthText(total)}`;
    }
    source.setData({ type: "FeatureCollection", features });
    this.button.setAttribute("aria-label", ariaLabel);
  }

  // its source and layers, once, over every other layer
  layers() {
    const m = this.map;
    if (m.getSource("ruler")) return;
    m.addSource("ruler", { type: "geojson", data: empty });
    const line = ["==", ["geometry-type"], "LineString"], point = ["==", ["geometry-type"], "Point"];
    m.addLayer({ id: "ruler-casing", type: "line", source: "ruler", filter: line, layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": EDGE, "line-width": 5, "line-opacity": 0.7 } });
    m.addLayer({ id: "ruler-line", type: "line", source: "ruler", filter: line, layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": LINE, "line-width": 2, "line-dasharray": [3, 2] } });
    m.addLayer({ id: "ruler-points", type: "circle", source: "ruler", filter: ["all", point, ["!", ["get", "cursor"]]],
                 paint: { "circle-radius": 4, "circle-color": LINE, "circle-stroke-color": EDGE, "circle-stroke-width": 1.5 } });
    m.addLayer({ id: "ruler-labels", type: "symbol", source: "ruler", filter: point,
                 layout: { "text-field": ["get", "label"], "text-font": ["Noto Sans Regular"], "text-size": 12,
                           "text-anchor": "left", "text-offset": [0.8, -0.6], "text-allow-overlap": true,
                           "text-ignore-placement": true },
                 paint: { "text-color": LINE, "text-halo-color": EDGE, "text-halo-width": 1.6 } });
  }
}
