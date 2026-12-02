import React, { useCallback, useEffect, useRef, useState } from "react";
import { Plus, X, Eraser, RotateCcw } from "lucide-react";
import Icon from "../common/Icon";
import { LeagueTable } from "./Scorecard";
import { BenchChart, chartsOf, xMetaOf } from "./benchChart";
import { barButton } from "./BenchmarkControls";
import { C, FONT_DISPLAY, R, ui } from "../../styles/theme";

// The Benchmarks dashboard (docs/superpowers/specs/2026-12-02-benchmark-dashboard-design.md): up to MAX_TILES charts
// the account picked, each following the page's bar (operator, formation, field, years, well). A tile is
// { metric, chart, x } or { chart: "league" } (the Ranking). A tile with no data in this group is left out but stays
// saved. The page (pages/BenchmarkPage.js) loads and saves the tiles (/data/bench-dashboard).
export const MAX_TILES = 6;
export const LEAGUE_TILE = "league";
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

const replaceAt = (list, at, value) => list.map((item, i) => {
  if (i === at) return value;
  return item;
});

// The tiles in a grid filling `height` (desktop), or stacked (phone)
export default function Dashboard({ tiles, onChange, data, metrics, shown, league, hasLeague, phone, height, onOpen }) {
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

  if (!tiles.length) return <div style={s.empty}>No charts. Add one.</div>;
  if (!shownTiles.length) return <div style={s.empty}>No data for these charts in this group.</div>;

  let gridStyle = { ...s.grid, height, gridTemplateColumns: `repeat(${COLUMNS[shownTiles.length]}, minmax(0, 1fr))`,
                    gridAutoRows: "minmax(0, 1fr)" };
  if (phone) gridStyle = s.gridPhone;
  return (
    <div style={gridStyle}>
      {shownTiles.map(({ at, tile, meta, charts, title }) => (
        <Tile key={at} title={title} tile={tile} meta={meta} charts={charts} metrics={metrics} phone={phone}
          onOpen={() => onOpen(tile)} onRemove={() => onChange(tiles.filter((_, i) => i !== at))}
          onEdit={next => onChange(replaceAt(tiles, at, next))}>
          {box => {
            if (tile.chart === LEAGUE_TILE) return <LeagueTable league={league} phone={phone} name={shown} />;
            return <BenchChart data={data} metrics={metrics} meta={meta} view={tile.chart}
              xMeta={xMetaOf(metrics, meta, tile.x)} shown={shown} height={box} />;
          }}
        </Tile>
      ))}
    </div>
  );
}

// One tile: its name (opens the full view), its chart and X menus, remove; the chart fills the rest (`children(height)`)
function Tile({ title, tile, meta, charts, metrics, phone, onOpen, onRemove, onEdit, children }) {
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
  return (
    <section style={s.tile} aria-label={title}>
      <div style={s.tileHead}>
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
      </div>
      <div ref={ref} style={s.tileBody}>
        {(box > 0 || phone) && children(bodyHeight)}
      </div>
    </section>
  );
}

// The dashboard's buttons over the stage: Add (a metric, then its chart), Clear, Reset
export function DashboardButtons({ tiles, onChange, onClear, onReset, data, metrics, hasLeague }) {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState(null);   // the metric whose charts are offered
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", key); };
  }, [open]);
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
  const full = tiles.length >= MAX_TILES;
  let addTitle = "Add a chart";
  if (full) addTitle = `At most ${MAX_TILES} charts`;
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
  return (
    <span ref={box} style={s.buttons}>
      <button type="button" style={barButton} onClick={toggle} disabled={full} title={addTitle}
        aria-haspopup="menu" aria-expanded={open}><Icon as={Plus} />Add</button>
      <button type="button" style={barButton} onClick={onClear} disabled={!tiles.length} title="Remove every chart">
        <Icon as={Eraser} />Clear</button>
      <button type="button" style={barButton} onClick={onReset} title="Back to the default charts">
        <Icon as={RotateCcw} />Reset</button>
      {menu && <div role="menu" style={s.menu}>{menu}</div>}
    </span>
  );
}

const s = {
  empty: { ...ui.statusLine, padding: "14px 0" },
  grid: { display: "grid", gap: "14px 20px", minHeight: 0 },
  gridPhone: { display: "flex", flexDirection: "column", gap: 16 },
  tile: { display: "flex", flexDirection: "column", minWidth: 0, minHeight: 0, borderTop: `1px solid ${C.line}`, paddingTop: 6 },
  tileHead: { display: "flex", alignItems: "center", gap: 6, minWidth: 0, marginBottom: 4 },
  tileTitle: { flex: "1 1 auto", minWidth: 0, textAlign: "left", background: "none", border: "none", padding: 0, cursor: "pointer",
               fontFamily: FONT_DISPLAY, fontSize: 15, fontWeight: 700, color: C.text, whiteSpace: "nowrap", overflow: "hidden",
               textOverflow: "ellipsis" },
  tileSelect: { ...ui.input, padding: "2px 6px", fontSize: 12, minWidth: 0, maxWidth: 150, cursor: "pointer" },
  remove: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 24, height: 24, flex: "none",
            border: "none", borderRadius: R.control, background: "none", color: C.muted, cursor: "pointer" },
  tileBody: { flex: 1, minHeight: 0, minWidth: 0, overflow: "auto" },
  buttons: { position: "relative", display: "inline-flex", alignItems: "center" },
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
