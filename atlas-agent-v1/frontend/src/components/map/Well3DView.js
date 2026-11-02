import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { getWell3d, getWellSheet } from "../../api/client";
import WellLogView from "./WellLogView";
import WellSectionView from "./WellSectionView";
import DataTable, { fileName } from "../data/DataTable";
import { C, FONT_DISPLAY, R, ui } from "../../styles/theme";
import { Layers, RotateCcw, X } from "lucide-react";
import Icon from "../common/Icon";
import useMediaQuery from "../../hooks/useMediaQuery";

// PROTOTYPE: one well in 3D from a client workbook (GET /wells/3d/<id>): the survey path, formation tops along it, the
// frac stages as spheres (colour = proppant pumped) and the lateral coloured by a log curve. Drag to orbit, right-drag
// to pan, scroll to zoom; hover a stage for its numbers. Scene axes: x = east, y = up (−TVD), z = −north, in metres.
const RAMP = ["#14324f", "#1f5e8c", "#3987e5", "#7ab8f5", "#cfe6ff"];  // one blue hue, dark to light = low to high
const ramp = t => {
  const x = Math.max(0, Math.min(1, t)) * (RAMP.length - 1);
  const i = Math.min(RAMP.length - 2, Math.floor(x));
  return new THREE.Color(RAMP[i]).lerp(new THREE.Color(RAMP[i + 1]), x - i);
};
const num = (v, d = 0) => (v == null ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d }));
const vec = ([e, n, tvd]) => new THREE.Vector3(e, -tvd, -n);
const LABEL_GAP_M = 80;  // formation tops closer than this to the last labelled one get a ring but no label
// formation layers, shallow to deep: one sand-to-brown hue (ordered strata), apart from the blue log and stage colours
const EARTH = ["#e3cf9a", "#c9a96a", "#a8824a", "#86603a", "#5e3f27"];
const earth = t => {
  const x = Math.max(0, Math.min(1, t)) * (EARTH.length - 1);
  const i = Math.min(EARTH.length - 2, Math.floor(x));
  return new THREE.Color(EARTH[i]).lerp(new THREE.Color(EARTH[i + 1]), x - i);
};
const MIN_LAYER_M = 3;  // a layer the well crosses in under this (vertical) is drawn this thick, so it stays visible

// tabRequest: a tab to show (the guided demo moves through them)
export default function Well3DView({ id, name, onClose, tabRequest }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [curve, setCurve] = useState("Gamma");
  const [layers, setLayers] = useState(true);
  const [tab, setTab] = useState("3d");  // 3D view, the composite log, the section and plan views, the data as tables  // the formation layers (flat slabs at the depths this well crosses them)
  const [hover, setHover] = useState(null);
  useEffect(() => { if (tabRequest) setTab(tabRequest); }, [tabRequest]);
  const narrow = useMediaQuery("(max-width: 760px)");
  const mount = useRef(null);
  const resetView = useRef(null);
  const view = useRef(null);  // the camera where the user left it, kept when the lateral's curve changes

  useEffect(() => {
    let current = true;
    getWell3d(id).then(d => current && setData(d)).catch(e => current && setError(e.message));
    return () => { current = false; };
  }, [id]);
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const range = useMemo(() => {
    const v = (data?.log.curves[curve] || []).filter(x => x != null);
    if (!v.length) return null;
    const sorted = [...v].sort((a, b) => a - b);  // 2nd–98th percentile, so a few spikes don't wash out the colours
    return [sorted[Math.floor(sorted.length * 0.02)], sorted[Math.floor(sorted.length * 0.98)]];
  }, [data, curve]);
  const props = useMemo(() => data?.stages.map(s => s.proppant_t).filter(v => v != null) || [], [data]);

  useEffect(() => {
    if (!data || !mount.current || tab !== "3d") return undefined;
    const el = mount.current;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(C.bg);
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);
    const labels = new CSS2DRenderer();
    Object.assign(labels.domElement.style, { position: "absolute", top: "0", left: "0", pointerEvents: "none" });
    el.appendChild(labels.domElement);
    const camera = new THREE.PerspectiveCamera(45, 1, 5, 60000);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const sun = new THREE.DirectionalLight(0xffffff, 0.9);
    sun.position.set(2000, 4000, 3000);
    scene.add(sun);

    // the path, as a thin grey tube from surface to total depth
    const pts = data.path.map(([, e, n, t]) => vec([e, n, t]));
    const curvePath = new THREE.CatmullRomCurve3(pts);
    scene.add(new THREE.Mesh(new THREE.TubeGeometry(curvePath, Math.min(1200, pts.length * 4), 6, 8, false),
                             new THREE.MeshStandardMaterial({ color: 0x8a98aa })));
    // the lateral coloured by the chosen log curve: one short segment per log sample
    const xyz = data.log.xyz, values = data.log.curves[curve] || [];
    if (range && xyz.length > 1) {
      const seg = new THREE.Group();
      for (let i = 0; i < xyz.length - 1; i += 1) {
        if (values[i] == null) continue;
        const a = vec(xyz[i]), b = vec(xyz[i + 1]);
        const len = a.distanceTo(b);
        if (len < 0.01) continue;
        const m = new THREE.Mesh(new THREE.CylinderGeometry(11, 11, len, 8, 1),
                                 new THREE.MeshStandardMaterial({ color: ramp((values[i] - range[0]) / (range[1] - range[0] || 1)) }));
        m.position.copy(a).add(b).multiplyScalar(0.5);
        m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
        seg.add(m);
      }
      scene.add(seg);
    }
    // formation tops: a ring and a label where each formation starts along the path
    const mdAt = md => {
      const p = data.path;
      const i = p.findIndex(r => r[0] >= md);
      if (i === -1) return vec(p[p.length - 1].slice(1));  // deeper than the survey: its end
      if (i === 0) return vec(p[0].slice(1));
      const [m0, ...a] = p[i - 1], [m1, ...b] = p[i];
      const t = (md - m0) / (m1 - m0 || 1);
      return vec(a.map((v, k) => v + t * (b[k] - v)));
    };
    let labelled = -Infinity, side = 0;
    data.formations.forEach(f => {
      const at = mdAt(f.top_md);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(26, 5, 8, 24), new THREE.MeshStandardMaterial({ color: 0xffd757 }));
      ring.position.copy(at);
      ring.rotation.x = Math.PI / 2;
      scene.add(ring);
      if (f.top_md - labelled < LABEL_GAP_M) return;
      labelled = f.top_md;
      side += 1;
      const div = document.createElement("div");
      div.textContent = `${f.name} · ${num(f.top_md)} m`;
      Object.assign(div.style, { color: C.textSoft, font: `12px ${getComputedStyle(document.body).fontFamily}`,
                                 background: "rgba(18,24,33,0.75)", padding: "1px 6px", borderRadius: "6px",
                                 transform: `translate(${side % 2 ? "12%" : "-112%"}, -50%)`, whiteSpace: "nowrap" });
      const label = new CSS2DObject(div);
      label.position.copy(at);
      scene.add(label);
    });
    // frac stages: spheres coloured by proppant pumped
    const lo = Math.min(...props), hi = Math.max(...props);
    const stages = data.stages.map(st => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(15, 16, 12),
                               new THREE.MeshStandardMaterial({ color: st.proppant_t == null ? 0x8a98aa : ramp((st.proppant_t - lo) / (hi - lo || 1)),
                                                                emissive: 0x000000 }));
      m.position.copy(vec(st.xyz));
      m.userData = st;
      scene.add(m);
      return m;
    });
    // the ground at the surface, with a grid and north / east marks
    const box = new THREE.Box3().setFromPoints(pts);
    const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
    const span = Math.ceil(Math.max(size.x, size.z, 1000) / 500) * 500 + 1000;
    const grid = new THREE.GridHelper(span, span / 250, 0x3a4a60, 0x243041);
    grid.position.set(centre.x, 0, centre.z);
    scene.add(grid);
    // formation layers: from where this well enters a formation to where it enters the next (true vertical depth)
    if (layers) {
      // three.js draws solid objects before translucent ones, so the layers would be blended over the well: put the
      // well's own objects (path, lateral, rings, stages) in the translucent pass too, after the layers
      scene.traverse(o => {
        if (o.isMesh) {
          o.material.transparent = true;
          o.renderOrder = 2;
        }
      });
      const tvdAt = md => {
        const p = data.path;
        const i = p.findIndex(r => r[0] >= md);
        if (i === -1) return p[p.length - 1][3];
        if (i === 0) return p[0][3];
        const t = (md - p[i - 1][0]) / (p[i][0] - p[i - 1][0] || 1);
        return p[i - 1][3] + t * (p[i][3] - p[i - 1][3]);
      };
      const n = data.formations.length;
      data.formations.forEach((f, k) => {
        const top = tvdAt(f.top_md), base = Math.max(tvdAt(f.base_md), top + MIN_LAYER_M);
        const colour = earth(n > 1 ? k / (n - 1) : 0);
        const slab = new THREE.Mesh(new THREE.BoxGeometry(span, base - top, span),
          new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity: 0.07, depthWrite: false,
                                           side: THREE.DoubleSide }));
        slab.position.set(centre.x, -(top + base) / 2, centre.z);
        slab.renderOrder = 0;  // before the well (renderOrder 2), so the well is drawn over the layers
        scene.add(slab);
        const edge = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(span, span)),
          new THREE.LineBasicMaterial({ color: colour, transparent: true, opacity: 0.7, depthWrite: false }));
        edge.rotation.x = -Math.PI / 2;
        edge.position.set(centre.x, -top, centre.z);
        scene.add(edge);
      });
    }
    [["N", new THREE.Vector3(centre.x, 0, centre.z - span / 2)], ["E", new THREE.Vector3(centre.x + span / 2, 0, centre.z)]].forEach(([t, p]) => {
      const d = document.createElement("div");
      d.textContent = t;
      Object.assign(d.style, { color: C.gold, font: `600 14px ${getComputedStyle(document.body).fontFamily}` });
      const o = new CSS2DObject(d);
      o.position.copy(p);
      scene.add(o);
    });
    const home = () => {
      controls.target.copy(centre);
      // the whole path in view (its bounding sphere fitted to the field of view), from the south-east, slightly above
      const fit = (size.length() / 2) / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * 0.92;
      const dir = new THREE.Vector3(0.7, 0.22, 0.7).normalize().multiplyScalar(fit);
      camera.position.copy(centre).add(dir);
      controls.update();
    };
    if (view.current) {
      camera.position.copy(view.current.position);
      controls.target.copy(view.current.target);
      controls.update();
    } else {
      home();
    }
    resetView.current = home;

    const resize = () => {
      const w = el.clientWidth, h = el.clientHeight;
      renderer.setSize(w, h);
      labels.setSize(w, h);
      camera.aspect = w / Math.max(1, h);
      camera.updateProjectionMatrix();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(el);
    resize();
    const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
    let lit = null;
    const onMove = e => {
      const r = renderer.domElement.getBoundingClientRect();
      mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(mouse, camera);
      const hit = ray.intersectObjects(stages)[0]?.object || null;
      if (hit !== lit) {
        if (lit) lit.material.emissive.setHex(0x000000);
        if (hit) hit.material.emissive.setHex(0x554400);
        lit = hit;
        setHover(hit ? { ...hit.userData, x: e.clientX - r.left, y: e.clientY - r.top } : null);
      } else if (hit) {
        setHover(h => h && { ...h, x: e.clientX - r.left, y: e.clientY - r.top });
      }
    };
    renderer.domElement.addEventListener("pointermove", onMove);
    let frame;
    const loop = () => {
      controls.update();
      renderer.render(scene, camera);
      labels.render(scene, camera);
      frame = requestAnimationFrame(loop);
    };
    loop();
    return () => {
      view.current = { position: camera.position.clone(), target: controls.target.clone() };
      cancelAnimationFrame(frame);
      observer.disconnect();
      renderer.domElement.removeEventListener("pointermove", onMove);
      controls.dispose();
      scene.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
      renderer.dispose();
      el.innerHTML = "";
    };
  }, [data, curve, range, props, layers, tab]);

  const reach = data ? Math.hypot(data.path[data.path.length - 1][1], data.path[data.path.length - 1][2]) : 0;
  const proppant = data ? data.stages.reduce((a, s) => a + (s.proppant_t || 0), 0) : 0;
  return createPortal(
    <div style={s.backdrop} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label={`3D well view: ${name || id}`} style={s.dialog}>
        <div style={s.head}>
          <div style={{ minWidth: 0 }}>
            <h2 style={s.title}>Well view</h2>
            <div style={ui.muted}>{[name, data?.uwi].filter(Boolean).join(" · ")}</div>
          </div>
          <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={20} /></button>
        </div>
        <div style={s.tabs} role="tablist" aria-label="Views">
          {TABS.map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
              style={{ ...s.tab, ...(tab === k ? s.tabOn : {}) }}>{label}</button>
          ))}
        </div>
        {error && <div style={{ ...ui.alert, margin: 16 }}>{error}</div>}
        {!data && !error && <div style={{ ...ui.muted, padding: 22 }}>Loading…</div>}
        {data && (
          <div style={tab === "log" || tab === "data" ? (narrow ? s.bodyNarrow : s.bodyWide) : narrow ? s.bodyNarrow : s.body}>
            {tab === "log" && <WellLogView id={id} path={data.path} />}
            {tab === "section" && <div style={narrow ? { ...s.stage, flex: "none", minHeight: 520 } : s.stage}><WellSectionView data={data} /></div>}
            {tab === "data" && <SheetTables id={id} sheets={data.sheets} narrow={narrow} />}
            {tab === "3d" && <div style={narrow ? { ...s.stage, flex: "none" } : s.stage}>
              <div style={s.tools}>
                <div style={s.chips} role="group" aria-label="Colour the lateral by">
                  <span style={s.chipsLabel}>Lateral</span>
                  {Object.entries(data.log.labels).map(([k, label]) => (
                    <button key={k} type="button" onClick={() => setCurve(k)} aria-pressed={curve === k}
                      style={{ ...ui.chip, ...(curve === k ? ui.chipOn : {}) }}>{label.split(" (")[0]}</button>
                  ))}
                </div>
                <div style={s.chips}>
                  <button type="button" onClick={() => setLayers(v => !v)} aria-pressed={layers}
                    style={{ ...ui.chip, ...(layers ? ui.chipOn : {}) }}><Icon as={Layers} />Layers</button>
                  <button type="button" style={ui.chip} onClick={() => resetView.current?.()}><Icon as={RotateCcw} />Reset view</button>
                </div>
              </div>
              <div ref={mount} style={s.canvas}>
                {hover && (
                  <div style={{ ...s.tip, left: hover.x + 14, top: hover.y + 14 }}>
                    <b>Stage {hover.zone}</b> · {num(hover.md, 1)} m MD · {hover.date}<br />
                    {hover.formation} · proppant {num(hover.proppant_t, 1)} t · clean fluid {num(hover.clean_m3, 1)} m³<br />
                    pressure avg {num(hover.pressure_avg_mpa, 1)} / max {num(hover.pressure_max_mpa, 1)} MPa · rate {num(hover.rate_avg_m3min, 1)} m³/min
                  </div>
                )}
              </div>
              <div style={s.legend}>
                {range && <Scale label={`Lateral: ${data.log.labels[curve]}`} lo={range[0]} hi={range[1]} />}
                {props.length > 0 && <Scale label="Stages: proppant pumped (t)" lo={Math.min(...props)} hi={Math.max(...props)} />}
                <span style={s.legendItem}><span style={{ ...s.dot, background: C.gold }} />Formation top</span>
                {layers && <span style={s.legendItem}>Layers, shallow to deep
                  <span style={{ ...s.bar, background: `linear-gradient(90deg, ${EARTH.join(", ")})` }} /></span>}
              </div>
            </div>}
            {(tab === "3d" || tab === "section") && <aside style={narrow ? s.sideNarrow : s.side}>
              <dl style={s.rows}>
                {[["Total depth", `${num(data.td_md)} m MD`], ["Deepest", `${num(data.max_tvd)} m TVD`],
                  ["Horizontal reach", `${num(reach)} m`], ["Frac stages", num(data.stages.length)],
                  ["Proppant pumped", `${num(proppant)} t`], ["Drilling losses", `${num(data.losses.reduce((a, l) => a + (l.volume_m3 || 0), 0), 1)} m³`]]
                  .map(([k, v]) => <React.Fragment key={k}><dt style={s.dt}>{k}</dt><dd style={s.dd}>{v}</dd></React.Fragment>)}
              </dl>
              <h3 style={s.sectionTitle}>Formations (top, m MD)</h3>
              <ul style={s.list}>
                {data.formations.map((f, k) => (
                  <li key={f.name} style={s.listRow}>
                    <span style={{ ...s.swatch, background: `#${earth(data.formations.length > 1 ? k / (data.formations.length - 1) : 0).getHexString()}` }} />
                    <span style={s.grow}>{f.name}</span><span style={s.value}>{num(f.top_md, 1)}</span></li>))}
              </ul>
              <div style={s.note}>Axes assumed: survey X = east, Y = north of the surface location. Source: {data.source}</div>
            </aside>}
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}

const TABS = [["3d", "3D"], ["log", "Log"], ["section", "Section"], ["data", "Data"]];

// The workbook's sheets as tables (search, filters, sorting, CSV export), one at a time, loaded when picked
function SheetTables({ id, sheets, narrow }) {
  const [name, setName] = useState(sheets[0]);
  const [sheet, setSheet] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    let current = true;
    setSheet(null);
    setError(null);
    getWellSheet(id, name).then(d => current && setSheet(d)).catch(e => current && setError(e.message));
    return () => { current = false; };
  }, [id, name]);
  const columns = useMemo(() => (sheet?.columns || []).map((label, i) => ({
    key: `c${i}`, label, value: r => r[i], digits: 4,
    // Excel keeps times of day as fractions of a day: shown as hh:mm in a column named so
    format: v => (typeof v === "number" && /hh:mm/i.test(label) && v >= 0 && v < 1
      ? `${String(Math.floor(v * 24)).padStart(2, "0")}:${String(Math.round((v * 1440) % 60) % 60).padStart(2, "0")}`
      : typeof v === "number" ? v.toLocaleString(undefined, { maximumFractionDigits: 3 }) : String(v).replace("T00:00:00", ""))
  })), [sheet]);
  return (
    <div style={s.sheets}>
      <div style={s.chips} role="group" aria-label="Sheet">
        {sheets.map(n => (
          <button key={n} type="button" aria-pressed={name === n} onClick={() => setName(n)}
            style={{ ...ui.chip, ...(name === n ? ui.chipOn : {}) }}>{n}</button>
        ))}
      </div>
      {error && <div style={ui.alert}>{error}</div>}
      {!sheet && !error && <div style={ui.muted}>Loading {name}…</div>}
      {sheet && <DataTable key={name} collapsible={false} columns={columns} rows={sheet.rows} file={fileName(id, name)}
        height={narrow ? 420 : 560} />}
    </div>
  );
}

function Scale({ label, lo, hi }) {
  return (
    <span style={s.legendItem}>
      {label}: {num(lo, 1)}
      <span style={{ ...s.bar, background: `linear-gradient(90deg, ${RAMP.join(", ")})` }} />
      {num(hi, 1)}
    </span>
  );
}

const s = {
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: "rgba(8, 12, 18, 0.66)", display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  dialog: { width: "min(1400px, 100%)", height: "min(900px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: "0 18px 48px rgba(0,0,0,0.5)", display: "flex", flexDirection: "column", minWidth: 0 },
  head: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, padding: "16px 22px 12px",
          borderBottom: `1px solid ${C.line}` },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 24, color: C.text },
  close: { background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 0 },
  body: { flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "minmax(0, 1fr) 280px", gap: 16, padding: "14px 22px 18px" },
  bodyNarrow: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 12, padding: "12px 14px 14px",
                overflowY: "auto" },
  sideNarrow: { display: "flex", flexDirection: "column", gap: 10, flex: "none" },
  tabs: { display: "flex", gap: 4, padding: "8px 22px 0", borderBottom: `1px solid ${C.line}` },
  tab: { background: "none", border: "none", borderBottom: "2px solid transparent", color: C.muted, cursor: "pointer",
         fontFamily: "inherit", fontSize: 14, padding: "6px 12px 8px" },
  tabOn: { color: C.text, borderBottom: `2px solid ${C.gold}`, fontWeight: 600 },
  bodyWide: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", padding: "14px 22px 18px" },
  sheets: { display: "flex", flexDirection: "column", gap: 10, minHeight: 0, flex: 1, overflow: "auto" },
  stage: { display: "flex", flexDirection: "column", gap: 10, minHeight: 0, minWidth: 0 },
  tools: { display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  chipsLabel: { fontSize: 12, color: C.muted, marginRight: 2 },
  canvas: { flex: 1, minHeight: 320, position: "relative", borderRadius: R.panel, overflow: "hidden", background: C.bg },
  tip: { position: "absolute", pointerEvents: "none", background: C.raised, border: `1px solid ${C.line}`, borderRadius: 8,
         padding: "6px 10px", fontSize: 12, color: C.text, lineHeight: 1.5, whiteSpace: "nowrap", zIndex: 2 },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 20px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  bar: { width: 90, height: 8, borderRadius: 8, display: "inline-block" },
  dot: { width: 10, height: 10, borderRadius: "50%", display: "inline-block" },
  swatch: { width: 10, height: 10, borderRadius: 3, flex: "none", alignSelf: "center" },
  side: { display: "flex", flexDirection: "column", gap: 10, minHeight: 0, overflowY: "auto" },
  rows: { display: "grid", gridTemplateColumns: "auto 1fr", gap: "4px 12px", margin: 0, fontSize: 13 },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, textAlign: "right" },
  sectionTitle: { margin: "6px 0 0", fontSize: 13, fontWeight: 600, color: C.text },
  list: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 3 },
  listRow: { display: "flex", gap: 8, fontSize: 12, color: C.textSoft },
  grow: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  value: { color: C.text, fontVariantNumeric: "tabular-nums" },
  note: { marginTop: "auto", fontSize: 11, color: C.muted, lineHeight: 1.5 }
};
