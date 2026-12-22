import React from "react";
import StatTiles from "../charts/StatTiles";
import { C } from "../../styles/theme";
import { BLUE, AQUA, ORANGE, whole, signed, signedPct, unitFor } from "../../utils/units";
import AreasBoard, { areaStats } from "./AreasBoard";
import { PROVINCES } from "../../constants/provinces";
import { lastMonth } from "./viewHelpers";

// --- Production by area: the range's production by area, largest first; a pie of the operator's five largest areas
// (over all its months, so each area keeps its colour whatever range is picked) and "Other", beside the bars
export const PIE_COLOURS = [BLUE, ORANGE, AQUA, "var(--series-4)", "var(--series-5)"];  // the series order (styles/tokens.css), both themes
export const PIE_OTHER = C.peer;  // a neutral grey that still clears 3:1 on the panel
// Areas' layout (px): the figures strip's height over the board
const AREA_FIGURES_H = 104;
export function areaTotals(areas, shown, province, rate) {
  if (!areas || !shown.length) return [];
  const months = new Set(shown.map(r => r.month));
  const latest = shown[shown.length - 1].month;
  const totals = new Map();
  for (const [month, p, a, boe, facilities] of areas.rows) {
    if (!months.has(month) || (province !== "All" && p !== province)) continue;
    const key = `${a}|${p}`;
    const t = totals.get(key) || { name: areas.areas[a], province: p, boe: 0, facilities: 0 };
    t.boe += boe;
    if (month === latest) t.facilities = facilities;
    totals.set(key, t);
  }
  const days = shown.reduce((sum, r) => sum + r.days, 0);
  // per day: the range's total over its days; per month: over its months
  const scale = total => {
    if (rate === "day") return total / days;
    return total / shown.length;
  };
  const sum = [...totals.values()].reduce((t, a) => t + Math.max(0, a.boe), 0);
  return [...totals.values()].filter(t => t.boe > 0).sort((a, b) => b.boe - a.boe)
    .map(a => ({ ...a, value: scale(a.boe), share: (a.boe / sum) * 100 }));
}

// The Areas view's two ways to split production: by area, or by facility (the operator's largest assets; loaded the
// first time it is picked)
const AREA_BY = [["area", "Areas"], ["facility", "Facilities"]];
const AREA_WORDS = {
  area: { noun: "Area", plural: "Areas", top: "Top area", file: "production_by_area" },
  facility: { noun: "Facility", plural: "Facilities", top: "Top facility", file: "production_by_facility" }
};

export function areas(ctx) {
  const { rate, areaRank = [], opts } = ctx;
  const unit = unitFor("boe", rate);
  let by = "area", source = ctx.areaRows, loading = ctx.areasLoading;
  if (opts.areaBy === "facility") {
    by = "facility";
    source = ctx.assetRows;
    loading = ctx.assetsLoading || !ctx.assetRows;
  }
  const words = AREA_WORDS[by];
  // every area (or facility) by its latest month shown (AreasBoard.js): the table, Movers and the top 5 all come
  // from this
  const stats = areaStats(source, ctx.rows, ctx.end, ctx.startAt, ctx.province, rate);
  const all = stats.list;
  const both = new Set(all.map(a => a.province)).size > 1;
  const live = all.filter(a => a.latest > 0);
  const top3 = all.slice(0, 3).reduce((t, a) => t + a.share, 0);
  const facilities = all.reduce((t, a) => t + (a.facilities || 0), 0);
  // an area's name, with its province when the areas span more than one
  const label = a => {
    if (both) return `${a.name} (${a.province})`;
    return a.name;
  };
  const latest = lastMonth(ctx);
  // a click on an area opens it on the map, when the page can
  let onOpen = null;
  if (ctx.showArea && by === "area") onOpen = a => ctx.showArea(a);
  // The top area on the rail and the figures; while the areas load (or when there are none) only the rail's line is left
  let rail = { value: null, sub: "top area" };
  let kpis = [];
  let empty = `No ${words.noun.toLowerCase()} data in range.`;
  if (all.length) {
    rail = { value: all[0].name, sub: `${all[0].share.toFixed(0)}% of prod.` };
    kpis = [
      { key: "count", label: `${words.plural} · ${latest}`, value: whole(live.length), sub: `${whole(all.length)} in 24 mo` },
      { key: "top", label: words.top, value: label(all[0]), sub: `${all[0].share.toFixed(1)}% · ${whole(all[0].latest)} ${unit}` },
      { key: "top3", label: "Top 3", value: `${top3.toFixed(0)}%`, sub: "of prod." }
    ];
    if (by === "area") kpis.push({ key: "fac", label: "Reporting fac.", value: whole(facilities), sub: latest });
    empty = null;
  } else if (loading) {
    rail = { value: "Loading…", sub: "top area" };
    empty = `Loading ${words.plural.toLowerCase()}…`;
  }
  const controls = [{ key: "areaBy", label: "By", options: AREA_BY, value: by }];
  return {
    key: "areas", label: "Areas", has: ctx.areasLoading || areaRank.length > 0,
    rail,
    kpis: [],  // drawn in the view: a strip of figures over the board
    controls,
    empty,
    flow: true,  // on a phone the table and Movers stack at their own height (the page scrolls)
    render: height => {
      let boardHeight;
      if (height) boardHeight = height - AREA_FIGURES_H - 12;
      let areasStyle = s.areasPhone;
      if (height) areasStyle = { ...s.areas, height };
      return (
        <div style={areasStyle}>
          <section style={s.areaFigures} aria-label="Figures"><StatTiles segmented tiles={kpis} /></section>
          <AreasBoard stats={stats} unit={unit} height={boardHeight} both={both} onOpen={onOpen} noun={words.noun} />
        </div>
      );
    },
    table: {
      file: ctx.fileFor(words.file), rows: all,
      columns: [
        { key: "rank", label: "#", value: a => a.rank, digits: 0 },
        { key: "area", label: words.noun, value: a => a.name },
        { key: "province", label: "Province", value: a => PROVINCES[a.province] || a.province },
        { key: "latest", label: `${latest} (${unit})`, value: a => a.latest, format: whole, bar: true },
        { key: "mom", label: "MoM %", value: a => a.mom, format: signedPct, digits: 2, change: true },
        { key: "yoy", label: "YoY %", value: a => a.yoy, format: signedPct, digits: 2, change: true },
        { key: "delta", label: `YoY (${unit})`, value: a => a.delta, format: signed, change: true },
        { key: "share", label: "Share", value: a => a.share, format: v => `${v.toFixed(1)}%`, digits: 2 },
        { key: "facilities", label: `Reporting fac. (${latest})`, value: a => a.facilities, format: whole, digits: 0 }
      ].filter(c => c.key !== "facilities" || by === "area")
    }
  };
}


// Areas: the figures strip over the board (AreasBoard); a phone stacks them at their own height
const s = {
  areas: { height: "100%", display: "flex", flexDirection: "column", gap: 12, minWidth: 0 },
  areasPhone: { display: "flex", flexDirection: "column", gap: 12, minWidth: 0 },
  areaFigures: { flex: "none", minWidth: 0 }
};
