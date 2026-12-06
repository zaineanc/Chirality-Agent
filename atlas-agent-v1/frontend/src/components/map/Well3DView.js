import React, { useEffect, useMemo, useRef, useState } from "react";
import { useDarkClass } from "./darkZone";
import { createPortal } from "react-dom";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { getWell3d, getWellSheet } from "../../api/client";
import WellLogView from "./WellLogView";
import WellSectionView from "./WellSectionView";
import WellStagesView from "./WellStagesView";
import WellStageStrip from "./WellStageStrip";
import DataTable, { fileName } from "../data/DataTable";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../../styles/theme";
import { ChevronLeft, ChevronRight, Focus, Layers, RotateCcw, X } from "lucide-react";
import { LITH, NOT_DESCRIBED, formationColours, rockText } from "./wellColours";
import Icon from "../common/Icon";
import useMediaQuery from "../../hooks/useMediaQuery";
import { cssColor, useTheme } from "../../hooks/useTheme";

// PROTOTYPE: one well in 3D from a client workbook (GET /wells/3d/<id>): the survey path, formation tops along it, the
// frac stages as spheres (colour = proppant pumped) and the lateral coloured by a log curve. Drag to orbit, right-drag
// to pan, scroll to zoom; hover a stage for its numbers, click one to pick it. Scene axes: x = east, y = up (−TVD),
// z = −north, in metres.
// The operation as it happened: Drilling = day by day (the workbook's daily drilled intervals, from its fluid-loss
// records), the well drawn to the depth reached that day; Completion = the frac stages in pumping order. Stages can be
// filtered (pumping day, stage numbers) and one picked; formations coloured one colour each or by rock type, and
// filtered (the Section tab follows the colours and the filter).
const RAMP = ["#14324f", "#1f5e8c", "#3987e5", "#7ab8f5", "#cfe6ff"];  // one blue hue, dark to light = low to high
const ramp = t => {
  const x = Math.max(0, Math.min(1, t)) * (RAMP.length - 1);
  const i = Math.min(RAMP.length - 2, Math.floor(x));
  return new THREE.Color(RAMP[i]).lerp(new THREE.Color(RAMP[i + 1]), x - i);
};
// a number with thousands separators, "—" when missing
const num = (v, d = 0) => {
  if (v == null) return "—";
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
};
const vec = ([e, n, tvd]) => new THREE.Vector3(e, -tvd, -n);
const LABEL_GAP_M = 80;  // formation tops closer than this to the last labelled one get a ring but no label
const MIN_LAYER_M = 3;  // a layer the well crosses in under this (vertical) is drawn this thick, so it stays visible
const STAGE_R = 15;      // a stage sphere's radius in metres
const MIN_STAGE_PX = 7;  // ...but never smaller than this on screen (px radius), however far out the view is zoomed
const PICK_PX = 16;      // a click or hover within this many px of a stage's centre finds it
const HOVER_GROW = 1.4;  // the stage under the pointer grows by this much
const FLY_MS = 700;      // a camera flight (to every stage, or one) takes this long
const STAGE_VIEW_M = 420;  // the stage camera's distance from one picked stage

// tabRequest: a tab to show (the guided demo moves through them)
export default function Well3DView({ id, name, onClose, tabRequest }) {
  const darkClass = useDarkClass();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [curve, setCurve] = useState("Gamma");
  const [layers, setLayers] = useState(true);
  const [tab, setTab] = useState("3d");  // 3D view, the frac stages as charts, the composite log, the section and plan views, the data as tables
  const [hover, setHover] = useState(null);
  useEffect(() => { if (tabRequest) setTab(tabRequest); }, [tabRequest]);
  const narrow = useMediaQuery("(max-width: 760px)");
  const mount = useRef(null);
  const resetView = useRef(null);
  const view = useRef(null);  // the camera where the user left it, kept when the lateral's curve changes
  const sceneApi = useRef(null);
  const sceneRef = useRef(null);  // the built scene, for its background to follow the theme
  const { theme } = useTheme();  // the built scene's apply(state): what the operation step and stage filter show
  const [sceneVersion, setSceneVersion] = useState(0);
  const [colourMode, setColourMode] = useState("formation");   // formations: one colour each, or by rock type
  const [hiddenF, setHiddenF] = useState(() => new Set());     // formations filtered out
  const [phase, setPhase] = useState("all");                    // "all" | "drilling" | "completion"
  const [stepAt, setStepAt] = useState(0);                      // the drilling day or the stage in pumping order
  const [stageDay, setStageDay] = useState("");                 // stage filter: one pumping day ("" = every day)
  const [stageFrom, setStageFrom] = useState(null);             // stage filter: stage numbers from / to
  const [stageTo, setStageTo] = useState(null);
  const [pickedStage, setPickedStage] = useState(null);         // a stage's zone number, picked (whole-well view)
  const [stripOpen, setStripOpen] = useState(true);              // the stage window: open or folded to its title bar
  const focusStages = useRef(null);  // the scene's stage camera: every stage side-on ...
  const focusStage = useRef(null);   // ... or one stage, close up (set while the scene is built)
  // a stage clicked in the scene: picked in the whole-well view; in Completion, the timeline moves to it
  const onPickStage = useRef(() => {});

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
  const colours = useMemo(() => formationColours(data?.formations || [], colourMode), [data, colourMode]);
  const colourKey = Object.values(colours).join(",");
  const hiddenKey = [...hiddenF].sort().join("|");
  // the stages the filter keeps, in pumping order (day, then start time), and the drilling days
  const zones = useMemo(() => (data?.stages || []).map(st => st.zone).sort((a, b) => a - b), [data]);
  const days = useMemo(() => [...new Set((data?.stages || []).map(st => st.date).filter(Boolean))].sort(), [data]);
  const kept = useMemo(() => (data?.stages || [])
    .filter(st => (!stageDay || st.date === stageDay) && (stageFrom == null || st.zone >= stageFrom) && (stageTo == null || st.zone <= stageTo))
    .sort((a, b) => `${a.date} ${a.start}`.localeCompare(`${b.date} ${b.start}`) || a.zone - b.zone), [data, stageDay, stageFrom, stageTo]);
  const drillDays = useMemo(() => [...(data?.losses || [])].filter(l => l.date).sort((a, b) => a.date.localeCompare(b.date)), [data]);
  // the timeline's steps: drilling days, or the stages kept in pumping order (none in the whole-well view)
  let steps = [];
  if (phase === "drilling") steps = drillDays;
  else if (phase === "completion") steps = kept;
  const at = Math.min(stepAt, Math.max(0, steps.length - 1));
  let day = null;
  if (phase === "drilling") day = drillDays[at];
  // the stage shown: the timeline's in Completion, the one picked in the whole-well view, none while drilling
  let stage = null;
  if (phase === "completion") stage = kept[at];
  else if (phase === "all") stage = kept.find(st => st.zone === pickedStage);
  const filteredStages = stageDay || stageFrom != null || stageTo != null;
  useEffect(() => { setStepAt(0); }, [phase, stageDay, stageFrom, stageTo]);
  onPickStage.current = zone => {
    if (phase === "completion") {
      const k = kept.findIndex(st => st.zone === zone);
      if (k >= 0) setStepAt(k);
    } else if (phase === "all") setPickedStage(zone);
  };
  // the stage window: the zones the filter keeps, each stage in its sphere's proppant colour, a pick that also flies the
  // camera to the stage
  const keptZones = useMemo(() => new Set(kept.map(st => st.zone)), [kept]);
  const stageColour = st => {
    if (st.proppant_t == null || !props.length) return "#8a98aa";  // no proppant recorded: the path's grey
    const lo = Math.min(...props), hi = Math.max(...props);
    return `#${ramp((st.proppant_t - lo) / (hi - lo || 1)).getHexString()}`;
  };
  const pickFromWindow = zone => {
    onPickStage.current(zone);
    focusStage.current?.(zone);
  };
  // Show in 3D (the Stages tab): the whole well, every stage kept, that one picked
  const showStageIn3d = zone => {
    setPhase("all");
    setStageDay("");
    setStageFrom(null);
    setStageTo(null);
    setPickedStage(zone);
    setTab("3d");
  };
  // the scene's background follows the theme (the render loop draws it on the next frame)
  // read inside the window, which is dark on the map page whatever the theme
  useEffect(() => {
    if (sceneRef.current) sceneRef.current.background = new THREE.Color(cssColor(C.bg, mount.current));
  }, [theme]);
  // what the scene shows for the step: re-applied when the step, the filter or the scene changes
  useEffect(() => {
    // the stages pumped before the current one (only Completion has an order to pump in)
    let pumped = [];
    if (phase === "completion") pumped = kept.slice(0, at).map(st => st.zone);
    sceneApi.current?.({ phase, day, stage, kept: new Set(kept.map(st => st.zone)), pumped: new Set(pumped) });
  }, [phase, day, stage, kept, at, sceneVersion]);

  useEffect(() => {
    if (!data || !mount.current || tab !== "3d") return undefined;
    const el = mount.current;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(cssColor(C.bg, el));
    sceneRef.current = scene;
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
    const pathTube = new THREE.Mesh(new THREE.TubeGeometry(curvePath, Math.min(1200, pts.length * 4), 6, 8, false),
                                    new THREE.MeshStandardMaterial({ color: 0x8a98aa }));
    scene.add(pathTube);
    // the lateral coloured by the chosen log curve: one short segment per log sample
    const xyz = data.log.xyz, values = data.log.curves[curve] || [];
    let lateral = [];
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
        m.userData.md = data.log.md[i];
        seg.add(m);
      }
      scene.add(seg);
      lateral = seg.children;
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
    const shown = data.formations.filter(f => !hiddenF.has(f.name));
    shown.forEach(f => {
      const at = mdAt(f.top_md);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(26, 5, 8, 24), new THREE.MeshStandardMaterial({ color: colours[f.name] }));
      ring.position.copy(at);
      ring.rotation.x = Math.PI / 2;
      scene.add(ring);
      if (f.top_md - labelled < LABEL_GAP_M) return;
      labelled = f.top_md;
      side += 1;
      // labels alternate sides of the path, so close ones don't overlap
      let shift = "-112%";
      if (side % 2) shift = "12%";
      const div = document.createElement("div");
      div.textContent = `${f.name} · ${num(f.top_md)} m`;
      Object.assign(div.style, { color: C.textSoft, font: `12px ${getComputedStyle(document.body).fontFamily}`,
                                 background: C.float, padding: "1px 6px", borderRadius: "6px",
                                 borderLeft: `3px solid ${colours[f.name]}`,
                                 transform: `translate(${shift}, -50%)`, whiteSpace: "nowrap" });
      const label = new CSS2DObject(div);
      label.position.copy(at);
      scene.add(label);
    });
    // frac stages: spheres coloured by proppant pumped
    const lo = Math.min(...props), hi = Math.max(...props);
    const stages = data.stages.map(st => {
      let colour = 0x8a98aa;  // no proppant recorded: the path's grey
      if (st.proppant_t != null) colour = ramp((st.proppant_t - lo) / (hi - lo || 1));
      const m = new THREE.Mesh(new THREE.SphereGeometry(STAGE_R, 16, 12),
                               new THREE.MeshStandardMaterial({ color: colour, emissive: 0x000000 }));
      m.position.copy(vec(st.xyz));
      m.userData = { ...st, base: m.material.color.clone(), stateScale: 1 };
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
      shown.forEach(f => {
        const top = tvdAt(f.top_md), base = Math.max(tvdAt(f.base_md), top + MIN_LAYER_M);
        const colour = new THREE.Color(colours[f.name]);
        const slab = new THREE.Mesh(new THREE.BoxGeometry(span, base - top, span),
          new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity: 0.09, depthWrite: false,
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
      Object.assign(d.style, { color: C.text, font: `600 14px ${getComputedStyle(document.body).fontFamily}` });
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

    // The operation step and the stage filter: Drilling shows the well down to the depth reached that day (that day's
    // interval in gold, the rest of the path faint, no stages yet); Completion shows the stages pumped so far, the
    // current one in gold and larger, those still to come faint; the whole well shows the stages kept, a picked one in gold
    let progress = [];
    const tubeBetween = (from, to, radius, colour) => {
      const p = data.path.filter(r => r[0] > from && r[0] < to).map(([, e, n, t]) => vec([e, n, t]));
      const ends = [mdAt(from), ...p, mdAt(to)];
      if (ends[0].distanceTo(ends[ends.length - 1]) < 1) return null;
      const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(ends), Math.max(8, ends.length * 4), radius, 8, false),
                               new THREE.MeshStandardMaterial({ color: colour, transparent: true }));
      m.renderOrder = 3;
      scene.add(m);
      return m;
    };
    sceneApi.current = ({ phase: ph, day: d, stage: st, kept: keep, pumped }) => {
      progress.forEach(m => { scene.remove(m); m.geometry.dispose(); m.material.dispose(); });
      progress = [];
      pathTube.material.transparent = true;
      let pathOpacity = 1;
      if (ph === "drilling") pathOpacity = 0.16;  // the path still to drill, faint
      pathTube.material.opacity = pathOpacity;
      lateral.forEach(m => { m.visible = ph !== "drilling" || !d || m.userData.md <= d.to_md; });
      if (ph === "drilling" && d) {
        progress = [tubeBetween(0, d.from_md, 7, 0x8a98aa), tubeBetween(d.from_md, d.to_md, 14, 0xffd757)].filter(Boolean);
      }
      stages.forEach(m => {
        const z = m.userData.zone, current = !!st && st.zone === z;
        m.visible = ph !== "drilling" && keep.has(z);
        const later = ph === "completion" && !current && !pumped.has(z);
        // the current stage gold, glowing and large; those still to pump dim; the rest in their proppant colour
        let colour = m.userData.base, glow = 0x000000, opacity = 1, scale = 1;
        if (current) {
          colour = new THREE.Color(0xffd757);
          glow = 0x554400;
          scale = 2.4;  // large enough to find zoomed out
        } else if (later) {
          colour = new THREE.Color(0x3a4a60);
          opacity = 0.45;
        }
        m.material.color.copy(colour);
        m.material.emissive.setHex(glow);
        m.material.transparent = true;
        m.material.opacity = opacity;
        m.userData.stateScale = scale;  // the render loop sizes it (a minimum size on screen, larger when hovered)
      });
    };
    // The stage camera: looks at the stimulated lateral side-on (level, at right angles to the line from the heel-most
    // stage to the toe-most), from the side nearer the default south-east view. Flights move the camera and its target
    // together over FLY_MS, eased; dragging the scene stops one.
    let flight = null;
    const flyTo = (position, target) => {
      flight = { p0: camera.position.clone(), t0: controls.target.clone(), p1: position, t1: target, start: performance.now() };
    };
    const byDepth = [...stages].sort((a, b) => a.userData.md - b.userData.md);
    const up = new THREE.Vector3(0, 1, 0);
    let viewSide = new THREE.Vector3(0.7, 0, 0.7).normalize();
    if (byDepth.length > 1) {
      const along = byDepth[byDepth.length - 1].position.clone().sub(byDepth[0].position).setY(0);
      if (along.lengthSq() > 1) viewSide = up.clone().cross(along).normalize();
      if (viewSide.dot(new THREE.Vector3(0.7, 0, 0.7)) < 0) viewSide.negate();
    }
    focusStages.current = () => {
      if (!byDepth.length) return;
      const spread = new THREE.Box3().setFromPoints(byDepth.map(m => m.position));
      const middle = spread.getCenter(new THREE.Vector3());
      const fit = Math.max(400, (spread.getSize(new THREE.Vector3()).length() / 2) / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)));
      flyTo(middle.clone().add(viewSide.clone().multiplyScalar(fit)).add(up.clone().multiplyScalar(fit * 0.3)), middle);
    };
    focusStage.current = zone => {
      const m = stages.find(x => x.userData.zone === zone);
      if (!m) return;
      const at = m.position.clone();
      flyTo(at.clone().add(viewSide.clone().multiplyScalar(STAGE_VIEW_M)).add(up.clone().multiplyScalar(STAGE_VIEW_M * 0.35)), at);
    };
    let down = null;
    const onDown = e => {
      down = [e.clientX, e.clientY];
      flight = null;  // the user takes the camera back
    };
    const onUp = e => {  // a click (not a drag) on a stage picks it; on nothing, lets it go
      if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
      const hit = stageNear(e.clientX, e.clientY);
      let zone = null;
      if (hit) zone = hit.userData.zone;
      onPickStage.current(zone);
    };
    // the visible stage whose centre is nearest the pointer on screen, within PICK_PX (null if none): a generous target
    // whatever the zoom, and the nearest one wins when stages crowd together
    const stageNear = (clientX, clientY) => {
      const r = renderer.domElement.getBoundingClientRect();
      const px = clientX - r.left, py = clientY - r.top;
      let best = null, bestDistance = PICK_PX;
      stages.forEach(m => {
        if (!m.visible) return;
        const v = m.position.clone().project(camera);
        if (v.z > 1) return;  // behind the camera
        const d = Math.hypot((v.x + 1) / 2 * r.width - px, (1 - v.y) / 2 * r.height - py);
        if (d < bestDistance) {
          best = m;
          bestDistance = d;
        }
      });
      return best;
    };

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
    let lit = null;
    const onMove = e => {
      const r = renderer.domElement.getBoundingClientRect();
      const hit = stageNear(e.clientX, e.clientY);
      if (hit !== lit) {
        lit = hit;
        let cursor = "";
        if (hit) cursor = "pointer";
        renderer.domElement.style.cursor = cursor;
        if (hit) setHover({ ...hit.userData, x: e.clientX - r.left, y: e.clientY - r.top });
        else setHover(null);
      } else if (hit) {
        setHover(h => h && { ...h, x: e.clientX - r.left, y: e.clientY - r.top });
      }
    };
    renderer.domElement.addEventListener("pointermove", onMove);
    renderer.domElement.addEventListener("pointerdown", onDown);
    renderer.domElement.addEventListener("pointerup", onUp);
    setSceneVersion(v => v + 1);
    let frame;
    // every frame: each stage at least MIN_STAGE_PX on screen (its distance from the camera sets how many metres a
    // pixel is), times its state's size (the current stage larger) and HOVER_GROW under the pointer
    const tanHalf = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const sizeStages = () => {
      const metresPerPx = d => (2 * d * tanHalf) / Math.max(1, el.clientHeight);
      stages.forEach(m => {
        if (!m.visible) return;
        const least = (MIN_STAGE_PX * metresPerPx(camera.position.distanceTo(m.position))) / STAGE_R;
        let grow = 1;
        if (m === lit) grow = HOVER_GROW;
        m.scale.setScalar(Math.max(1, least) * m.userData.stateScale * grow);
      });
    };
    // one step of a camera flight, eased out (fast, then settling)
    const stepFlight = () => {
      if (!flight) return;
      const k = Math.min(1, (performance.now() - flight.start) / FLY_MS);
      const eased = 1 - (1 - k) ** 3;
      camera.position.lerpVectors(flight.p0, flight.p1, eased);
      controls.target.lerpVectors(flight.t0, flight.t1, eased);
      if (k === 1) flight = null;
    };
    const loop = () => {
      stepFlight();
      controls.update();
      sizeStages();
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
      renderer.domElement.removeEventListener("pointerdown", onDown);
      renderer.domElement.removeEventListener("pointerup", onUp);
      sceneApi.current = null;
      focusStages.current = null;
      focusStage.current = null;
      controls.dispose();
      scene.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
      renderer.dispose();
      el.innerHTML = "";
    };
  }, [data, curve, range, props, layers, tab, colourKey, hiddenKey]);  // eslint-disable-line react-hooks/exhaustive-deps

  let reach = 0, proppant = 0;
  if (data) {
    reach = Math.hypot(data.path[data.path.length - 1][1], data.path[data.path.length - 1][2]);
    proppant = data.stages.reduce((a, s) => a + (s.proppant_t || 0), 0);
  }
  // the log and the data tables take the full width; 3D and Section share it with the side panel; a phone stacks
  let bodyStyle = s.body, sectionStyle = s.stage, stageStyle = s.stage, sideStyle = s.side;
  if (narrow) {
    bodyStyle = s.bodyNarrow;
    sectionStyle = { ...s.stage, flex: "none", minHeight: 520 };
    stageStyle = { ...s.stage, flex: "none" };
    sideStyle = s.sideNarrow;
  } else if (tab === "log" || tab === "data" || tab === "stages") {
    bodyStyle = s.bodyWide;
  }
  // the timeline's words: by day while drilling, by stage while completing
  let previousLabel = "Previous stage", nextLabel = "Next stage", sliderLabel = "Stage, in pumping order";
  let stepText = `${at + 1} of ${steps.length} pumped`;
  if (phase === "drilling") {
    previousLabel = "Previous day";
    nextLabel = "Next day";
    sliderLabel = "Drilling day";
    stepText = `Day ${at + 1} of ${steps.length}`;
  }
  // the card over the scene: the drilling day, or the stage shown
  let card = null;
  if (day) {
    card = (
      <>
        <b>Drilling · {longDate(day.date)}</b>
        <div>{num(day.from_md)} → {num(day.to_md)} m MD · {num(day.to_md - day.from_md)} m drilled</div>
        <div style={s.cardMuted}>Fluid lost {num(day.volume_m3, 1)} m³ · {formationAt(data.formations, day.to_md) || "—"} at the bit</div>
      </>
    );
  } else if (stage) {
    let startText = "";
    if (stage.start) startText = ` ${stage.start}`;
    card = (
      <>
        <b>Stage {stage.zone} · {longDate(stage.date)}{startText}</b>
        <div>{num(stage.md, 1)} m MD · {stage.formation || formationAt(data.formations, stage.md) || "—"}</div>
        <div style={s.cardMuted}>Proppant {num(stage.proppant_t, 1)} t · clean fluid {num(stage.clean_m3, 1)} m³</div>
        <div style={s.cardMuted}>Pressure avg {num(stage.pressure_avg_mpa, 1)} / max {num(stage.pressure_max_mpa, 1)} MPa · ISIP {num(stage.isip_mpa, 1)} MPa · rate {num(stage.rate_avg_m3min, 1)} m³/min</div>
      </>
    );
  }
  // the rock-type key: the rock types of this well's formations, and "Not described" when some have none
  let rockKey = [];
  if (data && colourMode === "rock") {
    rockKey = Object.entries(LITH).filter(([k]) => data.formations.some(f => f.rock?.code === k));
    if (data.formations.some(f => !f.rock?.code)) rockKey.push(["", ["Not described", NOT_DESCRIBED]]);
  }
  return createPortal(
    <div style={s.backdrop} className={darkClass} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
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
              style={styleIf(s.tab, tab === k, s.tabOn)}>{label}</button>
          ))}
        </div>
        {error && <div style={{ ...ui.alert, margin: 16 }}>{error}</div>}
        {!data && !error && <div style={{ ...ui.muted, padding: 22 }}>Loading…</div>}
        {data && (
          <div style={bodyStyle}>
            {tab === "log" && <WellLogView id={id} path={data.path} formations={data.formations} colours={colours} hidden={hiddenF} />}
            {tab === "section" && <div style={sectionStyle}><WellSectionView data={data} colours={colours} hidden={hiddenF} /></div>}
            {tab === "data" && <SheetTables id={id} sheets={data.sheets} narrow={narrow} />}
            {tab === "stages" && !data.stages.length && <div style={{ ...ui.muted, padding: 22 }}>No frac stages for this well.</div>}
            {tab === "stages" && data.stages.length > 0 && <WellStagesView data={data} id={id} colours={colours} picked={pickedStage}
              onPick={setPickedStage} onShow3d={showStageIn3d} narrow={narrow} />}
            {tab === "3d" && <div style={stageStyle}>
              <div style={s.tools}>
                <div style={s.chips} role="group" aria-label="Colour the lateral by">
                  <span style={s.chipsLabel}>Lateral</span>
                  {Object.entries(data.log.labels).map(([k, label]) => (
                    <button key={k} type="button" onClick={() => setCurve(k)} aria-pressed={curve === k}
                      style={styleIf(ui.chip, curve === k, ui.chipOn)}>{label.split(" (")[0]}</button>
                  ))}
                </div>
                <div style={s.chips}>
                  <button type="button" onClick={() => setLayers(v => !v)} aria-pressed={layers}
                    style={styleIf(ui.chip, layers, ui.chipOn)}><Icon as={Layers} />Layers</button>
                  {data.stages.length > 0 && phase !== "drilling" && (
                    <button type="button" style={ui.chip} onClick={() => focusStages.current?.()}
                      title="View the stages side-on"><Icon as={Focus} />Stages</button>
                  )}
                  <button type="button" style={ui.chip} onClick={() => resetView.current?.()}><Icon as={RotateCcw} />Reset</button>
                </div>
              </div>
              <div style={s.tools}>
                <div style={s.chips} role="group" aria-label="Operation">
                  <span style={s.chipsLabel}>Operation</span>
                  {PHASES.map(([k, label]) => (
                    <button key={k} type="button" onClick={() => setPhase(k)} aria-pressed={phase === k}
                      disabled={(k === "drilling" && !drillDays.length) || (k === "completion" && !data.stages.length)}
                      style={styleIf(ui.chip, phase === k, ui.chipOn)}>{label}</button>
                  ))}
                </div>
                {phase !== "all" && steps.length > 0 && (
                  <div style={s.timeline}>
                    <button type="button" style={s.stepBtn} disabled={at === 0} onClick={() => setStepAt(at - 1)}
                      aria-label={previousLabel}><Icon as={ChevronLeft} /></button>
                    <input type="range" min={0} max={steps.length - 1} value={at} onChange={e => setStepAt(+e.target.value)}
                      style={s.range} aria-label={sliderLabel} />
                    <button type="button" style={s.stepBtn} disabled={at === steps.length - 1} onClick={() => setStepAt(at + 1)}
                      aria-label={nextLabel}><Icon as={ChevronRight} /></button>
                    <span style={s.stepText}>{stepText}</span>
                  </div>
                )}
              </div>
              {data.stages.length > 0 && (
                <div style={s.chips} role="group" aria-label="Frac stages">
                  <span style={s.chipsLabel}>Stages</span>
                  <select style={s.select} aria-label="Pick a stage" value={stage?.zone ?? ""} disabled={phase === "drilling"}
                    onChange={e => {
                      const z = selectNumber(e.target.value);
                      if (phase === "completion") { const k = kept.findIndex(st => st.zone === z); if (k >= 0) setStepAt(k); }
                      else setPickedStage(z);
                    }}>
                    {phase !== "completion" && <option value="">Pick a stage</option>}
                    {kept.map(st => <option key={st.zone} value={st.zone}>Stage {st.zone} · {shortDate(st.date)} {st.start || ""}</option>)}
                  </select>
                  <select style={s.select} aria-label="Pumping day" value={stageDay} onChange={e => setStageDay(e.target.value)}>
                    <option value="">All days</option>
                    {days.map(d => <option key={d} value={d}>{shortDate(d)} ({data.stages.filter(st => st.date === d).length})</option>)}
                  </select>
                  <select style={s.select} aria-label="From stage" value={stageFrom ?? ""} onChange={e => setStageFrom(selectNumber(e.target.value))}>
                    <option value="">From stage {zones[0]}</option>
                    {zones.filter(z => stageTo == null || z <= stageTo).map(z => <option key={z} value={z}>From stage {z}</option>)}
                  </select>
                  <select style={s.select} aria-label="To stage" value={stageTo ?? ""} onChange={e => setStageTo(selectNumber(e.target.value))}>
                    <option value="">To stage {zones[zones.length - 1]}</option>
                    {zones.filter(z => stageFrom == null || z >= stageFrom).map(z => <option key={z} value={z}>To stage {z}</option>)}
                  </select>
                  <span style={s.stepText}>{kept.length} of {data.stages.length}</span>
                  {filteredStages && <button type="button" style={ui.chip}
                    onClick={() => { setStageDay(""); setStageFrom(null); setStageTo(null); }}><Icon as={X} />Clear</button>}
                </div>
              )}
              <div ref={mount} style={s.canvas}>
                {card && <div style={s.card} aria-live="polite">{card}</div>}
                {data.stages.length > 0 && phase !== "drilling" && (
                  <WellStageStrip stages={data.stages} keptZones={keptZones} current={stage} colourOf={stageColour}
                    onPick={pickFromWindow} onFocusAll={() => focusStages.current?.()} open={stripOpen}
                    onToggle={() => setStripOpen(o => !o)} />
                )}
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
                {props.length > 0 && <Scale label="Proppant (t)" lo={Math.min(...props)} hi={Math.max(...props)} />}
                <span style={s.legendItem}><span style={{ ...s.dot, background: "none", border: `2px solid ${C.textSoft}` }} />Formation top, in its formation's colour</span>
                {rockKey.map(([k, [label, colour]]) => (
                  <span key={k} style={s.legendItem}><span style={{ ...s.swatch, background: colour }} />{label}</span>
                ))}
              </div>
            </div>}
            {(tab === "3d" || tab === "section") && <aside style={sideStyle}>
              <dl style={s.rows}>
                {[["TD", `${num(data.td_md)} m MD`], ["Max TVD", `${num(data.max_tvd)} m`],
                  ["Reach", `${num(reach)} m`], ["Stages", num(data.stages.length)],
                  ["Proppant", `${num(proppant)} t`], ["Losses", `${num(data.losses.reduce((a, l) => a + (l.volume_m3 || 0), 0), 1)} m³`]]
                  .map(([k, v]) => <React.Fragment key={k}><dt style={s.dt}>{k}</dt><dd style={s.dd}>{v}</dd></React.Fragment>)}
              </dl>
              <div style={s.listHead}>
                <h3 style={s.sectionTitle}>Formation tops (m MD)</h3>
                <span style={s.chips}>
                  <button type="button" style={s.mini} onClick={() => setHiddenF(new Set())} disabled={!hiddenF.size}>All</button>
                  <button type="button" style={s.mini} onClick={() => setHiddenF(new Set(data.formations.map(f => f.name)))}
                    disabled={hiddenF.size === data.formations.length}>None</button>
                </span>
              </div>
              <div style={s.chips} role="group" aria-label="Colour formations by">
                <span style={s.chipsLabel}>Colour</span>
                {[["formation", "Formation"], ["rock", "Rock type"]].map(([k, label]) => (
                  <button key={k} type="button" onClick={() => setColourMode(k)} aria-pressed={colourMode === k}
                    style={styleIf(ui.chip, colourMode === k, ui.chipOn)}>{label}</button>
                ))}
              </div>
              <ul style={s.list}>
                {data.formations.map(f => {
                  const on = !hiddenF.has(f.name);
                  return (
                    <li key={f.name}>
                      <label style={styleIf(s.listRow, !on, s.off)} title={rockText(f)}>
                        <input type="checkbox" checked={on} style={s.check} onChange={() => setHiddenF(h => {
                          const next = new Set(h);
                          if (next.has(f.name)) next.delete(f.name); else next.add(f.name);
                          return next;
                        })} />
                        <span style={{ ...s.swatch, background: colours[f.name] }} />
                        <span style={s.grow}>{f.name}
                          {colourMode === "rock" && <span style={s.rock}>{rockText(f)}</span>}</span>
                        <span style={s.value}>{num(f.top_md, 1)}</span>
                      </label>
                    </li>
                  );
                })}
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

// Stages is left out for a well without frac stages (no data, no option)
const TABS = [["3d", "3D"], ["stages", "Stages"], ["log", "Log"], ["section", "Section"], ["data", "Data"]];
const PHASES = [["all", "All"], ["drilling", "Drilling"], ["completion", "Completion"]];
const DATE = d => new Date(`${d}T12:00:00`);
const shortDate = d => {
  if (!d) return "";
  return DATE(d).toLocaleDateString(undefined, { month: "short", day: "numeric" });
};
const longDate = d => {
  if (!d) return "";
  return DATE(d).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
};
// a stage select's number, or null for its "" option (every stage)
const selectNumber = value => {
  if (value === "") return null;
  return +value;
};
// the formation the hole is in at a measured depth (the last whose top is above it)
const formationAt = (formations, md) => [...formations].reverse().find(f => f.top_md <= md)?.name;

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
    format: v => {
      if (typeof v === "number" && /hh:mm/i.test(label) && v >= 0 && v < 1) {
        return `${String(Math.floor(v * 24)).padStart(2, "0")}:${String(Math.round((v * 1440) % 60) % 60).padStart(2, "0")}`;
      }
      if (typeof v === "number") return v.toLocaleString(undefined, { maximumFractionDigits: 3 });
      return String(v).replace("T00:00:00", "");  // a date with no time of day: the date alone
    }
  })), [sheet]);
  let tableHeight = 560;
  if (narrow) tableHeight = 420;
  return (
    <div style={s.sheets}>
      <div style={s.chips} role="group" aria-label="Sheet">
        {sheets.map(n => (
          <button key={n} type="button" aria-pressed={name === n} onClick={() => setName(n)}
            style={styleIf(ui.chip, name === n, ui.chipOn)}>{n}</button>
        ))}
      </div>
      {error && <div style={ui.alert}>{error}</div>}
      {!sheet && !error && <div style={ui.muted}>Loading {name}…</div>}
      {sheet && <DataTable key={name} collapsible={false} columns={columns} rows={sheet.rows} file={fileName(id, name)}
        height={tableHeight} />}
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
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: C.scrim, display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  dialog: { width: "min(1400px, 100%)", height: "min(900px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: C.shadowDialog, display: "flex", flexDirection: "column", minWidth: 0 },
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
  tabOn: { color: C.text, borderBottom: `2px solid ${C.text}`, fontWeight: 600 },
  bodyWide: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", padding: "14px 22px 18px" },
  sheets: { display: "flex", flexDirection: "column", gap: 10, minHeight: 0, flex: 1, overflow: "auto" },
  stage: { display: "flex", flexDirection: "column", gap: 10, minHeight: 0, minWidth: 0 },
  tools: { display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  chipsLabel: { fontSize: 12, color: C.muted, marginRight: 2 },
  canvas: { flex: 1, minHeight: 320, position: "relative", borderRadius: R.panel, overflow: "hidden", background: C.bg },
  tip: { position: "absolute", pointerEvents: "none", background: C.raised, border: `1px solid ${C.line}`, borderRadius: 4,
         padding: "6px 10px", fontSize: 12, color: C.text, lineHeight: 1.5, whiteSpace: "nowrap", zIndex: 2 },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 20px" },
  timeline: { display: "flex", alignItems: "center", gap: 6, flex: "1 1 280px", minWidth: 0, maxWidth: 560 },
  range: { flex: 1, minWidth: 80, accentColor: C.text, cursor: "pointer" },
  stepBtn: { ...ui.chip, padding: "4px 8px" },
  stepText: { fontSize: 12, color: C.textSoft, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" },
  select: { ...ui.input, padding: "4px 8px", fontSize: 12, cursor: "pointer" },
  card: { position: "absolute", top: 10, left: 10, zIndex: 2, maxWidth: "calc(100% - 20px)", background: C.float,
          border: `1px solid ${C.line}`, borderRadius: 4, padding: "8px 12px", fontSize: 12,
          color: C.text, lineHeight: 1.55, pointerEvents: "none" },
  cardMuted: { color: C.textSoft },
  listHead: { display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8 },
  mini: { background: "none", border: "none", color: C.link, fontFamily: "inherit", fontSize: 12, cursor: "pointer", padding: 0 },
  check: { margin: 0, accentColor: C.subject, flex: "none", alignSelf: "center", cursor: "pointer" },
  off: { opacity: 0.45 },
  rock: { display: "block", fontSize: 11, color: C.muted },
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
  listRow: { display: "flex", gap: 8, fontSize: 12, color: C.textSoft, cursor: "pointer", alignItems: "flex-start" },
  grow: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  value: { color: C.text, fontVariantNumeric: "tabular-nums" },
  note: { marginTop: "auto", fontSize: 11, color: C.muted, lineHeight: 1.5 }
};
