import React, { useCallback, useMemo, useRef, useState } from "react";
import { BOE_D } from "../../utils/rate";
import TimeSeriesChart, { monthLabel } from "../charts/TimeSeriesChart";
import ColumnChart from "../charts/ColumnChart";
import { dealMarks, monthsBetween } from "../../utils/deals";
import { BLUE, ORANGE, whole, compact } from "../../utils/units";
import { C, ui } from "../../styles/theme";

// The Acquisitions page's timeline. For a target: its group's production (average boe/day, all provinces) with each
// deal marked on its month, and the facilities it bought (up) and sold (down) per month. For every operator: the
// facilities that changed hands per month, asset transfers and mergers, with the largest moves marked. Moves are
// /data/acquisitions' (namedRows); production rows are /data/production's (province "All"). A target's marks are its
// deals (10+ facilities or a merger) or all its moves (Mark); it starts on deals, or on all moves when it made no deal.
const FROM = "2022-01";      // the volume data's first month
const LARGEST = 8;           // moves marked when every operator is shown

// the moves the timeline draws: real changes of hands (not internal or within the group) since FROM
export const timelineMoves = moves => moves.filter(r => r.get("kind") !== "internal" && r.get("side") !== "Within the group"
  && r.get("month") >= FROM);

// fill: the charts share the height of the box the timeline sits in (a wide window); else they keep their own heights
export default function DealTimeline({ target, moves, production, fill = false }) {
  const [room, setRoom] = useState(0);
  const observer = useRef(null);
  const measure = useCallback(node => {
    observer.current?.disconnect();
    if (!node || !fill) return;
    observer.current = new ResizeObserver(([e]) => setRoom(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, [fill]);
  // the charts' heights: a target's production over its bought / sold columns (about 3 : 2 of what the legends and
  // note leave), or every operator's one column chart under its legend
  let prodHeight = 300, colHeight = 160, allHeight = 300;
  if (room) {
    const free = room - 140;
    prodHeight = Math.max(300, Math.floor(free * 0.62));
    colHeight = Math.max(160, free - prodHeight);
    allHeight = Math.max(300, room - 44);
  }
  let stackStyle = s.stack;
  if (fill) stackStyle = { ...s.stack, height: "100%" };
  const [mark, setMark] = useState(null);  // "deals" | "all"; null = deals when there are any
  const real = useMemo(() => timelineMoves(moves), [moves]);
  const months = useMemo(() => {
    if (target && production?.length) return production.map(r => r.month);
    let last = FROM;  // the latest month with a move
    for (const r of real) if (r.get("month") > last) last = r.get("month");
    return monthsBetween(FROM, last);
  }, [target, production, real]);
  const perMonth = (pick) => {
    const at = new Map(months.map((m, i) => [m, i]));
    const out = months.map(() => 0);
    for (const r of real) if (pick(r) && at.has(r.get("month"))) out[at.get(r.get("month"))] += r.get("facilities") || 0;
    return out;
  };

  if (!months.length) return null;
  if (target) {
    const deals = dealMarks(real, months);
    // The Mark chip picked, deals by default; all moves when there is no deal to show
    let showing = mark;
    if (!showing) showing = "deals";
    if (showing === "deals" && !deals.length) showing = "all";
    let marks = deals;
    if (showing !== "deals") marks = dealMarks(real, months, { min: 0 });
    const boe = (production || []).map(r => r.boe_per_day);
    const producing = boe.some(v => v);
    // only what has data: no production line without volumes, no Mark chips without a deal to choose, no facility
    // columns or marks without a move in the chart's months
    const moved = marks.length > 0;
    if (!producing && !moved) return null;
    const legend = [];
    if (producing) legend.push({ label: `Prod. (${BOE_D})`, color: BLUE });
    if (moved) {
      let markLabel = "Fac. bought/sold";
      if (showing === "deals") markLabel = "Deal (10+ fac. or merger)";
      legend.push({ label: markLabel, color: C.textSoft, dashed: true });
    }
    return (
      <div ref={measure} style={stackStyle}>
        <div style={s.top}>
          <Legend items={legend} />
          {deals.length > 0 && (
            <div style={s.chips} role="group" aria-label="Mark">
              <span style={s.chipsLabel}>Mark</span>
              {[["deals", "Deals"], ["all", "All"]].map(([key, label]) => (
                <button key={key} type="button" aria-pressed={showing === key} onClick={() => setMark(key)}
                  style={{ ...ui.chip, padding: "4px 11px", ...(showing === key && ui.chipOn) }}>{label}</button>
              ))}
            </div>
          )}
        </div>
        {producing && (
          <TimeSeriesChart months={months} height={prodHeight} unit={BOE_D} formatValue={whole} formatEnd={compact} yTitle={`Prod. (${BOE_D})`}
            series={[{ key: "boe", label: "Prod.", color: BLUE, values: boe }]} marks={marks} />
        )}
        {moved && (
          <>
            <Legend items={[{ label: "Fac. bought", color: BLUE }, { label: "Fac. sold", color: ORANGE }]} />
            <ColumnChart months={months} height={colHeight} marks={marks} yTitle="Facilities" series={[
              { key: "bought", label: "Fac. bought", color: BLUE, values: perMonth(r => r.get("side") !== "Sold") },
              { key: "sold", label: "Fac. sold", color: ORANGE, values: perMonth(r => r.get("side") === "Sold"), down: true }]} />
            <span style={s.note}>{marks.length} mo marked since {monthLabel(FROM)}</span>
          </>
        )}
      </div>
    );
  }
  const largest = [...real].sort((a, b) => b.get("facilities") - a.get("facilities")).slice(0, LARGEST);
  return (
    <div ref={measure} style={stackStyle}>
      <Legend items={[{ label: "Asset transfers (fac.)", color: BLUE }, { label: "Mergers (fac.)", color: ORANGE },
                      { label: `Top ${LARGEST} moves`, color: C.textSoft, dashed: true }]} />
      <ColumnChart months={months} height={allHeight} marks={dealMarks(largest, months, { min: 0 })} yTitle="Facilities" series={[
        { key: "asset", label: "Asset transfers", color: BLUE, values: perMonth(r => r.get("kind") === "asset transfer") },
        { key: "merger", label: "Mergers", color: ORANGE, values: perMonth(r => r.get("kind") === "merger") }]} />
    </div>
  );
}

function Legend({ items }) {
  return (
    <div style={s.legend}>
      {items.map(i => {
        // A dashed key stands for the marks' dashed lines; a solid one for a series
        let keyStyle = { ...s.key, background: i.color };
        if (i.dashed) keyStyle = { ...s.key, background: "none", borderTop: `2px dashed ${i.color}`, height: 0 };
        return (
          <span key={i.label} style={s.item}>
            <span style={keyStyle} />{i.label}
          </span>
        );
      })}
    </div>
  );
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 10 },
  top: { display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  chips: { display: "flex", alignItems: "center", gap: 6 },
  chipsLabel: { fontSize: 12, color: C.muted, marginRight: 2 },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 18px" },
  item: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  key: { width: 14, height: 3, borderRadius: 8, flex: "none" },
  note: { fontSize: 12, color: C.muted }
};
