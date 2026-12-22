import React, { useEffect, useMemo, useRef, useState } from "react";
import { useDarkClass } from "./darkZone";
import { createPortal } from "react-dom";
import * as THREE from "three";
import { getWell3d, getWellSheet } from "../../api/client";
import WellLogView from "./WellLogView";
import WellSectionView from "./WellSectionView";
import WellStagesView from "./WellStagesView";
import WellStageStrip from "./WellStageStrip";
import { num, shortDate, formationAt } from "./format";
import DataTable, { fileName } from "../tables/DataTable";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../../styles/theme";
import { ChevronLeft, ChevronRight, Focus, Layers, RotateCcw, X } from "lucide-react";
import { LITH, NOT_DESCRIBED, formationColours, rockText } from "./wellColours";
import Icon from "../common/Icon";
import useMediaQuery from "../../hooks/useMediaQuery";
import { cssColor, useTheme } from "../../hooks/useTheme";
import { RAMP, ramp, buildWellScene } from "./well3d/scene";

// PROTOTYPE: one well in 3D from a client workbook (GET /wells/3d/<id>): the survey path, formation tops along it, the
// frac stages as spheres (colour = proppant pumped) and the lateral coloured by a log curve. Drag to orbit, right-drag
// to pan, scroll to zoom; hover a stage for its numbers, click one to pick it. Scene axes: x = east, y = up (−TVD),
// z = −north, in metres.
// The operation as it happened: Drilling = day by day (the workbook's daily drilled intervals, from its fluid-loss
// records), the well drawn to the depth reached that day; Completion = the frac stages in pumping order. Stages can be
// filtered (pumping day, stage numbers) and one picked; formations coloured one colour each or by rock type, and
// filtered (the Section tab follows the colours and the filter).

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
    return buildWellScene(mount.current, { data, curve, range, props, layers, colours, hiddenF, sceneRef, view, resetView,
                                           sceneApi, focusStages, focusStage, onPickStage, setHover, setSceneVersion });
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
const longDate = d => {
  if (!d) return "";
  return DATE(d).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
};
// a stage select's number, or null for its "" option (every stage)
const selectNumber = value => {
  if (value === "") return null;
  return +value;
};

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
