import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { num } from "../format";
import { C } from "../../../styles/theme";
import { cssColor } from "../../../hooks/useTheme";

// The 3D well view's three.js scene (Well3DView.js), loaded with it only when the view opens. Scene axes: x = east,
// y = up (-TVD), z = -north, in metres.
export const RAMP = ["#14324f", "#1f5e8c", "#3987e5", "#7ab8f5", "#cfe6ff"];  // one blue hue, dark to light = low to high
export const ramp = t => {
  const x = Math.max(0, Math.min(1, t)) * (RAMP.length - 1);
  const i = Math.min(RAMP.length - 2, Math.floor(x));
  return new THREE.Color(RAMP[i]).lerp(new THREE.Color(RAMP[i + 1]), x - i);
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

// Builds the scene in `el` and runs it until the returned clean-up is called. The refs are the view's: the scene
// (sceneRef), the camera kept between builds (view), and the hooks the view calls (resetView, sceneApi, focusStages,
// focusStage, onPickStage); setHover and setSceneVersion report back to it.
export function buildWellScene(el, { data, curve, range, props, layers, colours, hiddenF, sceneRef, view, resetView,
                                     sceneApi, focusStages, focusStage, onPickStage, setHover, setSceneVersion }) {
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
}
