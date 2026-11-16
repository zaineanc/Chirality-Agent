import React, { useMemo, useState } from "react";
import TimeSeriesChart, { monthLabel } from "./TimeSeriesChart";
import ColumnChart from "./ColumnChart";
import { dealMarks, monthsBetween } from "../../utils/deals";
import { BLUE, ORANGE, whole, compact } from "./units";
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

export default function DealTimeline({ target, moves, production }) {
  const [mark, setMark] = useState(null);  // "deals" | "all"; null = deals when there are any
  const real = useMemo(() => timelineMoves(moves), [moves]);
  const months = useMemo(() => {
    if (target && production?.length) return production.map(r => r.month);
    const last = real.reduce((m, r) => (r.get("month") > m ? r.get("month") : m), FROM);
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
    const showing = mark === "deals" && !deals.length ? "all" : mark || (deals.length ? "deals" : "all");
    const marks = showing === "deals" ? deals : dealMarks(real, months, { min: 0 });
    const boe = (production || []).map(r => r.boe_per_day);
    const producing = boe.some(v => v);
    // only what has data: no production line without volumes, no Mark chips without a deal to choose, no facility
    // columns or marks without a move in the chart's months
    const moved = marks.length > 0;
    if (!producing && !moved) return null;
    return (
      <div style={s.stack}>
        <div style={s.top}>
          <Legend items={[...(producing ? [{ label: "Production (average boe/day)", color: BLUE }] : []),
                          ...(moved ? [{ label: showing === "deals" ? "Deal (10+ facilities or a merger)" : "Facilities bought or sold",
                                         color: C.gold, dashed: true }] : [])]} />
          {deals.length > 0 && (
            <div style={s.chips} role="group" aria-label="Mark">
              <span style={s.chipsLabel}>Mark</span>
              {[["deals", "Deals (10+)"], ["all", "All moves"]].map(([key, label]) => (
                <button key={key} type="button" aria-pressed={showing === key} onClick={() => setMark(key)}
                  style={{ ...ui.chip, padding: "4px 11px", ...(showing === key ? ui.chipOn : {}) }}>{label}</button>
              ))}
            </div>
          )}
        </div>
        {producing && (
          <TimeSeriesChart months={months} height={300} unit="average boe/day" formatValue={whole} formatEnd={compact}
            series={[{ key: "boe", label: "Production", color: BLUE, values: boe }]} marks={marks} />
        )}
        {moved && (
          <>
            <Legend items={[{ label: "Facilities bought", color: BLUE }, { label: "Facilities sold", color: ORANGE }]} />
            <ColumnChart months={months} height={160} marks={marks} series={[
              { key: "bought", label: "Facilities bought", color: BLUE, values: perMonth(r => r.get("side") !== "Sold") },
              { key: "sold", label: "Facilities sold", color: ORANGE, values: perMonth(r => r.get("side") === "Sold"), down: true }]} />
            <span style={s.note}>{marks.length} month{marks.length === 1 ? "" : "s"} marked since {monthLabel(FROM)}</span>
          </>
        )}
      </div>
    );
  }
  const largest = [...real].sort((a, b) => b.get("facilities") - a.get("facilities")).slice(0, LARGEST);
  return (
    <div style={s.stack}>
      <Legend items={[{ label: "Asset transfers (facilities)", color: BLUE }, { label: "Mergers (facilities)", color: ORANGE },
                      { label: `The ${LARGEST} largest moves`, color: C.gold, dashed: true }]} />
      <ColumnChart months={months} height={300} marks={dealMarks(largest, months, { min: 0 })} series={[
        { key: "asset", label: "Asset transfers", color: BLUE, values: perMonth(r => r.get("kind") === "asset transfer") },
        { key: "merger", label: "Mergers", color: ORANGE, values: perMonth(r => r.get("kind") === "merger") }]} />
    </div>
  );
}

function Legend({ items }) {
  return (
    <div style={s.legend}>
      {items.map(i => (
        <span key={i.label} style={s.item}>
          <span style={i.dashed ? { ...s.key, background: "none", borderTop: `2px dashed ${i.color}`, height: 0 }
            : { ...s.key, background: i.color }} />{i.label}
        </span>
      ))}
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
