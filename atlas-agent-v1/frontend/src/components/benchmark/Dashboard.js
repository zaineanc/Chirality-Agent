import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Plus, X, Eraser, RotateCcw, GripVertical, ChevronUp, ChevronDown } from "lucide-react";
import Icon from "../common/Icon";
import { FrameBand, ViewFrame } from "../layout/Frame";
import { LeagueTable } from "./Scorecard";
import { BenchChart, chartsOf, xMetaOf } from "./benchChart";
import { barButton } from "./BenchmarkControls";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../../styles/theme";
import useStageFit from "../../hooks/useStageFit";

// The Benchmarks dashboard (docs/superpowers/specs/2026-12-02-benchmark-dashboard-design.md): up to MAX_TILES charts
// the account picked, each following the page's bar (operator, formation, field, years, well). A tile is
// { metric, chart, x } or { chart: "league" } (the Ranking). A tile with no data in this group is left out but stays
// saved. The page (pages/BenchmarkPage.js) loads and saves the tiles (/data/bench-dashboard).
const MAX_TILES = 6;
const LEAGUE_TILE = "league";
// the built-in default, also what Reset brings back
export const DEFAULT_TILES = [
  { metric: "days_per_well", chart: "box" },
  { metric: "metres_per_day", chart: "years" },
  { metric: "stages_per_day", chart: "box" },
  { metric: "treated_m", chart: "histogram" },
  { metric: "boe_12_per_100m", chart: "box" },
  { metric: "boe_12", chart: "cross", x: "treated_m" }
];
// columns by the number of tiles shown: 4 as 2 x 2, 5-6 as 3 x 2
const COLUMNS = [1, 1, 2, 3, 2, 3, 3];
const PHONE_TILE = 300;   // a tile's chart height on a phone (tiles stacked)
// A tile is never shorter than TILE_MIN: when the rows don't fit, the page grows and scrolls down (useStageFit).
// Three tiles across need a stage THREE_ACROSS wide; a narrower one (a laptop) puts two across.
const TILE_MIN = 280;
const THREE_ACROSS = 1080;
const ROW_GAP = 14;

const replaceAt = (list, at, value) => list.map((item, i) => {
  if (i === at) return value;
  return item;
});
// the list with the item at `from` moved to `to`
const moveTo = (list, from, to) => {
  const next = list.slice();
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
};

// The tiles in a grid filling `height` (desktop), or stacked (phone)
export default function Dashboard({ tiles, onChange, data, metrics, shown, league, hasLeague, phone, height, width, onOpen }) {
  // moving a tile: dragged by its grip (desktop), or the grip's arrow keys / the phone's up and down buttons
  const [dragFrom, setDragFrom] = useState(null);   // the dragged tile's saved index
  const [dropAt, setDropAt] = useState(null);       // the tile it is over
  // each saved tile with what it needs to draw; null when it has no data here
  const shownTiles = tiles.map((tile, at) => {
    if (tile.chart === LEAGUE_TILE) {
      if (!hasLeague) return null;
      return { at, tile, title: "Ranking" };
    }
    const meta = metrics.find(m => m.key === tile.metric);
    if (!meta) return null;
    const charts = chartsOf(data, metrics, meta);
    if (!charts.some(([key]) => key === tile.chart)) return null;
    return { at, tile, meta, charts, title: meta.label };
  }).filter(Boolean);

  // an empty place for the next chart while there is room: a lined box with "+ Add" (the same picker as the Add button)
  const room = tiles.length < MAX_TILES;
  let note = null;
  if (tiles.length && !shownTiles.length) note = "No data for these charts in this group.";
  let cells = shownTiles.length;
  if (room) cells += 1;
  let columns = COLUMNS[Math.max(1, cells)];
  if (width && width < THREE_ACROSS) columns = Math.min(columns, 2);
  const rows = Math.ceil(Math.max(1, cells) / columns);
  const needed = rows * TILE_MIN + (rows - 1) * ROW_GAP;
  let fit = needed;
  if (phone) fit = 0;   // a phone's page scrolls anyway
  const gridRef = useRef(null);
  useStageFit(gridRef, fit);
  let gridStyle = { ...s.grid, height: Math.max(height, needed), gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
                    gridAutoRows: "minmax(0, 1fr)" };
  if (phone) gridStyle = s.gridPhone;
  // a step to the shown tile before (-1) or after (+1): hidden tiles keep their place in the saved list
  const step = (k, by) => {
    const other = shownTiles[k + by];
    if (other) onChange(moveTo(tiles, shownTiles[k].at, other.at));
  };
  const endDrag = () => {
    setDragFrom(null);
    setDropAt(null);
  };
  const drop = at => {
    if (dragFrom != null && dragFrom !== at) onChange(moveTo(tiles, dragFrom, at));
    endDrag();
  };
  return (
    <div ref={gridRef} style={gridStyle}>
      {shownTiles.map(({ at, tile, meta, charts, title }, k) => (
        <Tile key={at} title={title} tile={tile} meta={meta} charts={charts} metrics={metrics} phone={phone}
          onOpen={() => onOpen(tile)} onRemove={() => onChange(tiles.filter((_, i) => i !== at))}
          onEdit={next => onChange(replaceAt(tiles, at, next))}
          first={k === 0} last={k === shownTiles.length - 1} onStep={by => step(k, by)}
          dragging={dragFrom === at} target={dropAt === at && dragFrom !== at}
          onDragStart={() => setDragFrom(at)} onDragOver={() => setDropAt(at)} onDrop={() => drop(at)} onDragEnd={endDrag}>
          {box => {
            if (tile.chart === LEAGUE_TILE) return <LeagueTable league={league} phone={phone} name={shown} />;
            return <BenchChart data={data} metrics={metrics} meta={meta} view={tile.chart}
              xMeta={xMetaOf(metrics, meta, tile.x)} shown={shown} height={box} />;
          }}
        </Tile>
      ))}
      {room && (
        <AddPicker centred tiles={tiles} onChange={onChange} data={data} metrics={metrics} hasLeague={hasLeague}
          trigger={(open, toggle) => (
            <button type="button" className="dash-slot" style={styleIf(s.slot, phone, s.slotPhone)} onClick={toggle}
              aria-haspopup="menu" aria-expanded={open}>
              <span style={s.slotAdd}><Icon as={Plus} size={18} />Add</span>
              {note && <span style={s.slotNote}>{note}</span>}
            </button>
          )} />
      )}
      {!room && note && <div style={s.empty}>{note}</div>}
    </div>
  );
}

// One tile: its name (opens the full view), its chart and X menus, remove; the chart fills the rest (`children(height)`)
function Tile({ title, tile, meta, charts, metrics, phone, onOpen, onRemove, onEdit, first, last, onStep, dragging, target,
               onDragStart, onDragOver, onDrop, onDragEnd, children }) {
  const section = useRef(null);
  const [box, setBox] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBox(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  let bodyHeight = Math.max(160, box);
  if (phone) bodyHeight = PHONE_TILE;
  let xMeta = null;
  if (tile.chart === "cross") xMeta = xMetaOf(metrics, meta, tile.x);
  let tileStyle = s.tile;
  if (dragging) tileStyle = { ...s.tile, opacity: 0.4 };
  else if (target) tileStyle = { ...s.tile, ...s.tileTarget };
  // the grip: dragged on a desktop; its arrow keys move the tile too
  const onGripKey = e => {
    let by = 0;
    if (e.key === "ArrowLeft" || e.key === "ArrowUp") by = -1;
    else if (e.key === "ArrowRight" || e.key === "ArrowDown") by = 1;
    if (!by) return;
    e.preventDefault();
    onStep(by);
  };
  let mover;
  if (phone) {
    mover = (
      <>
        <button type="button" style={s.remove} onClick={() => onStep(-1)} disabled={first} aria-label={`Move ${title} up`}>
          <Icon as={ChevronUp} size={15} /></button>
        <button type="button" style={s.remove} onClick={() => onStep(1)} disabled={last} aria-label={`Move ${title} down`}>
          <Icon as={ChevronDown} size={15} /></button>
      </>
    );
  } else {
    mover = (
      <span draggable role="button" tabIndex={0} style={s.grip} aria-label={`Move ${title} (drag, or arrow keys)`}
        title="Drag to move" onKeyDown={onGripKey}
        onDragStart={e => {
          e.dataTransfer.effectAllowed = "move";
          e.dataTransfer.setData("text/plain", title);   // Firefox starts a drag only with data
          if (section.current) e.dataTransfer.setDragImage(section.current, 24, 16);
          onDragStart();
        }}
        onDragEnd={onDragEnd}><Icon as={GripVertical} size={16} /></span>
    );
  }
  return (
    <ViewFrame tile ref={section} style={tileStyle} aria-label={title}
      onDragOver={e => { e.preventDefault(); onDragOver(); }} onDrop={e => { e.preventDefault(); onDrop(); }}>
      <FrameBand style={s.tileHead}>
        {mover}
        <button type="button" style={s.tileTitle} onClick={onOpen} title={`Open ${title}`}>{title}</button>
        {charts && (
          <select style={s.tileSelect} aria-label={`${title} chart`} value={tile.chart}
            onChange={e => onEdit({ ...tile, chart: e.target.value })}>
            {charts.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        )}
        {xMeta && (
          <select style={s.tileSelect} aria-label={`${title} X axis`} value={xMeta.key}
            onChange={e => onEdit({ ...tile, x: e.target.value })}>
            {metrics.filter(m => m.key !== meta.key).map(m => <option key={m.key} value={m.key}>X: {m.label}</option>)}
          </select>
        )}
        <button type="button" style={s.remove} onClick={onRemove} aria-label={`Remove ${title}`} title="Remove">
          <Icon as={X} size={14} />
        </button>
      </FrameBand>
      <div ref={ref} style={s.tileBody}>
        {(box > 0 || phone) && children(bodyHeight)}
      </div>
    </ViewFrame>
  );
}

// The dashboard's buttons over the stage: Add (a metric, then its chart), Clear, Reset
export function DashboardButtons({ tiles, onChange, onClear, onReset, data, metrics, hasLeague }) {
  const full = tiles.length >= MAX_TILES;
  let addTitle = "Add a chart";
  if (full) addTitle = `At most ${MAX_TILES} charts`;
  return (
    <span style={s.buttons}>
      <AddPicker tiles={tiles} onChange={onChange} data={data} metrics={metrics} hasLeague={hasLeague}
        trigger={(open, toggle) => (
          <button type="button" style={barButton} onClick={toggle} disabled={full} title={addTitle}
            aria-haspopup="menu" aria-expanded={open}><Icon as={Plus} />Add</button>
        )} />
      <button type="button" style={barButton} onClick={onClear} disabled={!tiles.length} title="Remove every chart">
        <Icon as={Eraser} />Clear</button>
      <button type="button" style={barButton} onClick={onReset} title="Back to the default charts">
        <Icon as={RotateCcw} />Reset</button>
    </span>
  );
}

// Adding a chart: `trigger(open, toggle)` draws what opens it; the menu lists the metrics by group (and Ranking), then
// the picked metric's charts. Under the trigger's right edge, or `centred` on it (kept inside the window).
function AddPicker({ trigger, centred = false, tiles, onChange, data, metrics, hasLeague }) {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState(null);   // the metric whose charts are offered
  const [at, setAt] = useState(null);           // a centred menu's place in the window
  const box = useRef(null), menuRef = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", key); };
  }, [open]);
  // a centred menu sits on the trigger's middle, moved in so all of it shows
  useLayoutEffect(() => {
    if (!open || !centred || !box.current || !menuRef.current) return;
    const anchor = box.current.getBoundingClientRect(), menu = menuRef.current.getBoundingClientRect();
    const inside = (v, size, limit) => Math.min(Math.max(8, v), limit - size - 8);
    setAt({ left: inside(anchor.left + anchor.width / 2 - menu.width / 2, menu.width, window.innerWidth),
            top: inside(anchor.top + anchor.height / 2 - menu.height / 2, menu.height, window.innerHeight) });
  }, [open, centred, picked]);
  const add = tile => {
    onChange([...tiles, tile]);
    setOpen(false);
  };
  const addChart = key => {
    const tile = { metric: picked.key, chart: key };
    if (key === "cross") tile.x = xMetaOf(metrics, picked, null)?.key;
    add(tile);
  };
  const toggle = () => {
    setPicked(null);
    setAt(null);
    setOpen(o => !o);
  };
  // the metrics by their group (Drilling, Completions, Results), each group a column
  const groups = [];
  metrics.forEach(m => {
    let group = groups.find(g => g.name === m.group);
    if (!group) {
      group = { name: m.group, metrics: [] };
      groups.push(group);
    }
    group.metrics.push(m);
  });
  let menu = null;
  if (open && picked) {
    menu = (
      <>
        <button type="button" style={s.back} onClick={() => setPicked(null)}>‹ Metrics</button>
        <div style={s.menuHead}>{picked.label}</div>
        <div style={s.chartList}>
          {chartsOf(data, metrics, picked).map(([key, label]) => (
            <button key={key} type="button" className="bench-row" style={s.menuItem} onClick={() => addChart(key)}>{label}</button>
          ))}
        </div>
      </>
    );
  } else if (open) {
    menu = (
      <div style={s.columns}>
        {groups.map(g => (
          <div key={g.name} style={s.column}>
            <div style={s.menuHead}>{g.name}</div>
            {g.metrics.map(m => (
              <button key={m.key} type="button" className="bench-row" style={s.menuItem} onClick={() => setPicked(m)}>{m.label}</button>
            ))}
          </div>
        ))}
        {hasLeague && (
          <div style={s.column}>
            <div style={s.menuHead}>Scores</div>
            <button type="button" className="bench-row" style={s.menuItem} onClick={() => add({ chart: LEAGUE_TILE })}>Ranking</button>
          </div>
        )}
      </div>
    );
  }
  let menuStyle = s.menu;
  if (centred) {
    // hidden until measured, then fixed in the window (a tile's box would clip it)
    menuStyle = { ...s.menu, position: "fixed", right: "auto", left: 0, top: 0, visibility: "hidden" };
    if (at) menuStyle = { ...menuStyle, left: at.left, top: at.top, visibility: "visible" };
  }
  let wrapStyle = s.pickerWrap;
  if (centred) wrapStyle = s.pickerFill;
  return (
    <div ref={box} style={wrapStyle}>
      {trigger(open, toggle)}
      {menu && <div ref={menuRef} role="menu" style={menuStyle}>{menu}</div>}
    </div>
  );
}

const s = {
  empty: { ...ui.statusLine, padding: "14px 0" },
  grid: { display: "grid", gap: `${ROW_GAP}px 20px`, minHeight: 0 },
  gridPhone: { display: "flex", flexDirection: "column", gap: 16 },
  tile: { display: "flex", flexDirection: "column", minWidth: 0, minHeight: 0 },   // its edge and band: ViewFrame tile
  tileTarget: { outline: `2px dashed ${C.focus}`, outlineOffset: 4 },
  grip: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 20, height: 24, flex: "none",
          marginLeft: -4, color: C.muted, cursor: "grab", borderRadius: R.control },
  tileHead: { display: "flex", alignItems: "center", gap: 6, minWidth: 0, marginBottom: 4 },
  tileTitle: { flex: "1 1 auto", minWidth: 0, textAlign: "left", background: "none", border: "none", padding: 0, cursor: "pointer",
               fontFamily: FONT_DISPLAY, fontSize: 15, fontWeight: 700, color: C.text, whiteSpace: "nowrap", overflow: "hidden",
               textOverflow: "ellipsis" },
  tileSelect: { ...ui.input, padding: "2px 6px", fontSize: 12, minWidth: 0, maxWidth: 150, cursor: "pointer" },
  remove: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 24, height: 24, flex: "none",
            border: "none", borderRadius: R.control, background: "none", color: C.muted, cursor: "pointer" },
  tileBody: { flex: 1, minHeight: 0, minWidth: 0, overflow: "auto" },
  buttons: { display: "inline-flex", alignItems: "center" },
  pickerWrap: { position: "relative", display: "inline-flex" },
  pickerFill: { position: "relative", display: "flex", minWidth: 0, minHeight: 0 },
  // the next chart's place: a lined box with "+ Add" in its middle
  slot: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 6,
          border: `1.5px dashed ${C.lineControl}`, borderRadius: R.panel, background: "none", cursor: "pointer",
          fontFamily: "inherit", color: C.textSoft },
  slotPhone: { minHeight: 160 },
  slotAdd: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 15, fontWeight: 600 },
  slotNote: { fontSize: 12.5, color: C.muted },
  menu: { position: "absolute", top: "calc(100% + 6px)", right: 0, zIndex: 20, background: C.surface, border: `1px solid ${C.line}`,
          borderRadius: R.float, boxShadow: C.shadowFloat, padding: 10, width: "max-content", maxWidth: "calc(100vw - 32px)" },
  columns: { display: "flex", flexWrap: "wrap", gap: "8px 18px" },
  column: { display: "flex", flexDirection: "column", minWidth: 140 },
  chartList: { display: "flex", flexDirection: "column", minWidth: 180 },
  menuHead: { ...ui.label, padding: "2px 8px 4px" },
  menuItem: { textAlign: "left", background: "none", border: "none", padding: "5px 8px", fontSize: 13, color: C.text, cursor: "pointer",
              borderRadius: R.control, whiteSpace: "nowrap" },
  back: { background: "none", border: "none", padding: "2px 8px 6px", fontSize: 12.5, color: C.link, cursor: "pointer" }
};
