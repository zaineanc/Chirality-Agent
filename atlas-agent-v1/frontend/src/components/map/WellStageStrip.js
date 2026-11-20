import React, { useMemo } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Focus } from "lucide-react";
import Icon from "../common/Icon";
import { C, R, ui } from "../../styles/theme";

// PROTOTYPE: the 3D tab's stage window (Well3DView), over the scene's bottom-left corner: every frac stage heel to toe as
// a strip of cells in the spheres' proppant colours, so a stage can be found and picked without hovering the scene.
// Clicking a cell picks the stage and flies the camera to it; ‹ › step along the hole; the focus button frames them all.
// Stages the filter leaves out are faint and can't be picked.
//   stages: every stage; keptZones: Set of the zones the filter keeps; current: the stage shown (or null);
//   colourOf(stage): its CSS colour; onPick(zone); onFocusAll(); open / onToggle: shown or folded to its title bar
const CURRENT = "#ffd757";   // the picked stage: the scene's gold
const num = (v, d = 0) => {
  if (v == null) return "—";
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
};

export default function WellStageStrip({ stages, keptZones, current, colourOf, onPick, onFocusAll, open, onToggle }) {
  const byDepth = useMemo(() => stages.filter(st => st.md != null).sort((a, b) => a.md - b.md), [stages]);
  const kept = byDepth.filter(st => keptZones.has(st.zone));
  // ‹ › : the kept stage before / after the current one along the hole (from either end when none is picked)
  const step = dir => {
    if (!kept.length) return;
    const i = kept.findIndex(st => st.zone === current?.zone);
    let next = kept[0];
    if (i === -1 && dir < 0) next = kept[kept.length - 1];
    if (i !== -1) next = kept[Math.max(0, Math.min(kept.length - 1, i + dir))];
    onPick(next.zone);
  };
  let toggleIcon = ChevronDown, toggleLabel = "Fold the stage window";
  if (!open) {
    toggleIcon = ChevronUp;
    toggleLabel = "Open the stage window";
  }
  let summary = "Pick a stage";
  if (current) {
    const parts = [`Stage ${current.zone}`, `${num(current.md, 1)} m MD`];
    if (current.proppant_t != null) parts.push(`${num(current.proppant_t, 1)} t`);
    if (current.pressure_avg_mpa != null) parts.push(`${num(current.pressure_avg_mpa, 1)} MPa`);
    if (current.rate_avg_m3min != null) parts.push(`${num(current.rate_avg_m3min, 1)} m³/min`);
    summary = parts.join(" · ");
  }
  return (
    <div style={s.box} role="group" aria-label="Stage window">
      <div style={s.head}>
        <b style={s.title}>Stages</b>
        <span style={s.count}>{kept.length} of {byDepth.length}</span>
        <span style={s.tools}>
          <button type="button" style={s.icon} onClick={() => step(-1)} aria-label="Stage toward the heel"
            title="Toward the heel"><Icon as={ChevronLeft} /></button>
          <button type="button" style={s.icon} onClick={() => step(1)} aria-label="Stage toward the toe"
            title="Toward the toe"><Icon as={ChevronRight} /></button>
          <button type="button" style={s.icon} onClick={onFocusAll} aria-label="View every stage"
            title="View every stage"><Icon as={Focus} /></button>
          <button type="button" style={s.icon} onClick={onToggle} aria-label={toggleLabel} title={toggleLabel}>
            <Icon as={toggleIcon} /></button>
        </span>
      </div>
      {open && (
        <>
          <div style={s.strip}>
            {byDepth.map(st => {
              const on = current?.zone === st.zone, keep = keptZones.has(st.zone);
              let cell = { ...s.cell, background: colourOf(st) };
              if (on) cell = { ...cell, background: CURRENT, boxShadow: `0 0 0 2px ${C.text}`, zIndex: 1 };
              else if (!keep) cell = { ...cell, opacity: 0.25, cursor: "default" };
              return (
                <button key={st.zone} type="button" style={cell} disabled={!keep} aria-pressed={on}
                  aria-label={`Stage ${st.zone}, ${num(st.md, 1)} m MD`} title={`Stage ${st.zone} · ${num(st.md, 1)} m`}
                  onClick={() => onPick(st.zone)} />
              );
            })}
          </div>
          <div style={s.ends}>
            <span>Heel · {num(byDepth[0]?.md)} m</span>
            <span>Toe · {num(byDepth[byDepth.length - 1]?.md)} m</span>
          </div>
          <div style={s.summary} aria-live="polite">{summary}</div>
        </>
      )}
    </div>
  );
}

const s = {
  box: { position: "absolute", left: 10, bottom: 10, zIndex: 2, width: "min(420px, calc(100% - 20px))", background: C.float,
         border: `1px solid ${C.line}`, borderRadius: R.float, padding: "6px 10px 8px", display: "flex", flexDirection: "column",
         gap: 6, boxShadow: C.shadowFloat, boxSizing: "border-box" },
  head: { display: "flex", alignItems: "center", gap: 8 },
  title: { fontSize: 13, color: C.text },
  count: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" },
  tools: { marginLeft: "auto", display: "flex", gap: 2 },
  icon: { ...ui.chip, padding: "2px 6px", border: "none", background: "transparent", color: C.textSoft },
  strip: { display: "flex", gap: 2, height: 22 },
  // a thin outline keeps the darkest proppant colours visible on the dark theme's window
  cell: { position: "relative", flex: "1 1 0", minWidth: 4, height: "100%", padding: 0, border: "none",
          borderRadius: 2, cursor: "pointer", boxShadow: `inset 0 0 0 1px ${C.line}` },
  ends: { display: "flex", justifyContent: "space-between", fontSize: 11, color: C.muted, fontVariantNumeric: "tabular-nums" },
  summary: { fontSize: 12.5, color: C.text, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", overflow: "hidden",
             textOverflow: "ellipsis" }
};
