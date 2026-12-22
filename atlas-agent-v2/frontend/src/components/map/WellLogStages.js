import React, { useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, X } from "lucide-react";
import PickList from "../tables/PickList";
import Icon from "../common/Icon";
import { C, R, ui } from "../../styles/theme";

// PROTOTYPE: picking frac stages on the well log (both views). The workbook gives each stage's interval top only, so a
// stage's interval runs from its top to the next stage's top further along the hole (the stage nearest the toe: to
// total depth). Picking stages highlights their intervals and zooms the log to them; ‹ › step to the stage before or
// after along the hole.
export const STAGE_COLOUR = "var(--log-stage)";  // the picked frac stage
const fmt = v => Number(v).toLocaleString(undefined, { maximumFractionDigits: 1 });

// a stage's interval and start for its list entry: "2,410–2,455 m · 2024-03-02 09:15"
function stageHint(s) {
  let when = "";
  if (s.date) {
    when = ` · ${s.date}`;
    if (s.start) when += ` ${s.start}`;
  }
  return `${fmt(s.from)}–${fmt(s.to)} m${when}`;
}

// [{ zone, from, to, date, start }] in MD order (heel to toe)
export function stageIntervals(data) {
  const sorted = [...(data.stages || [])].filter(s => s.md != null).sort((a, b) => a.md - b.md);
  const td = data.td_md ?? data.track.md[data.track.md.length - 1];
  return sorted.map((s, k) => {
    // to the next stage's top; the stage nearest the toe to total depth, and at least 1 m long
    let to;
    if (k + 1 < sorted.length) to = sorted[k + 1].md;
    else to = Math.max(td ?? s.md, s.md + 1);
    return { zone: String(s.zone), from: s.md, to, date: s.date, start: s.start };
  });
}
export const stageAt = (intervals, md) => {
  if (md == null) return null;
  return intervals.find(s => s.from <= md && md < s.to) || null;
};

// The picked stages' MD range with a margin, as { from, size, key } for a log to move to (null = none picked)
export function stageFocus(intervals, picked) {
  const chosen = intervals.filter(s => picked.includes(s.zone));
  if (!chosen.length) return null;
  const lo = Math.min(...chosen.map(s => s.from)), hi = Math.max(...chosen.map(s => s.to));
  const pad = Math.max(5, (hi - lo) * 0.12);
  return { from: lo - pad, size: Math.max(50, hi - lo + 2 * pad), key: picked.slice().sort().join("|") };
}

// A log's window follows the picked stages: whenever the pick changes, the window covers them
export function useStageFocus(focus, setSpan, setStart) {
  useEffect(() => {
    if (!focus) return;
    setSpan(focus.size);
    setStart(focus.from);
  }, [focus?.key]);  // eslint-disable-line react-hooks/exhaustive-deps
}

export function StagePicker({ intervals, picked, onChange }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const away = e => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setOpen(false); } };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", key, true);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", key, true); };
  }, [open]);
  if (!intervals.length) return null;
  const options = intervals.map(s => ({ value: s.zone, label: `Stage ${s.zone}`, hint: stageHint(s) }));
  const toggle = z => {
    if (picked.includes(z)) onChange(picked.filter(x => x !== z));
    else onChange([...picked, z]);
  };
  // the list's "tick all shown" / "untick all shown"
  const setMany = (values, on) => {
    if (on) onChange([...new Set([...picked, ...values])]);
    else onChange(picked.filter(z => !values.includes(z)));
  };
  // ‹ › : the stage before / after the picked one(s) along the hole (none picked: the first / last)
  const order = intervals.map(s => s.zone);
  let at = null;
  if (picked.length) at = picked.map(z => order.indexOf(z));
  const step = dir => {
    let next;
    if (at == null && dir > 0) next = 0;
    else if (at == null) next = order.length - 1;
    else if (dir > 0) next = Math.max(...at) + 1;
    else next = Math.min(...at) - 1;
    if (next >= 0 && next < order.length) onChange([order[next]]);
  };
  // up to three picked stages are named in hole order, more are counted
  let text;
  if (!picked.length) text = "All stages";
  else if (picked.length <= 3) {
    text = `Stage ${picked.slice().sort((a, b) => order.indexOf(a) - order.indexOf(b)).join(", ")}`;
  }
  else text = `${picked.length} stages`;
  let buttonStyle = s.button;
  let countText = `${intervals.length} stages`;
  if (picked.length) {
    buttonStyle = { ...s.button, ...s.buttonOn };
    countText = `${picked.length} of ${intervals.length} picked`;
  }
  return (
    <div style={s.wrap} role="group" aria-label="Frac stages">
      <span style={s.label}>Stages</span>
      <div ref={box} style={s.box}>
        <button type="button" style={buttonStyle} aria-haspopup="dialog"
          aria-expanded={open} aria-label="Pick stages" onClick={() => setOpen(o => !o)}>
          <span style={s.text}>{text}</span><Icon as={ChevronDown} size={14} />
        </button>
        {open && (
          <div role="dialog" aria-label="Pick stages" style={s.panel}>
            <div style={s.head}>
              <span style={ui.label}>{countText}</span>
              {picked.length > 0 && <button type="button" style={ui.linkBtn} onClick={() => onChange([])}><Icon as={X} />Clear</button>}
            </div>
            <PickList multi options={options} selected={picked} onToggle={toggle} onSetMany={setMany}
              placeholder="Search stages" autoFocus label="Stages" height={240} />
          </div>
        )}
      </div>
      <button type="button" style={ui.chip} aria-label="Stage before" title="Stage before (toward the heel)"
        onClick={() => step(-1)} disabled={at != null && Math.min(...at) <= 0}><Icon as={ChevronLeft} /></button>
      <button type="button" style={ui.chip} aria-label="Stage after" title="Stage after (toward the toe)"
        onClick={() => step(1)} disabled={at != null && Math.max(...at) >= order.length - 1}><Icon as={ChevronRight} /></button>
      {picked.length > 0 && <button type="button" style={ui.chip} onClick={() => onChange([])}><Icon as={X} />Clear</button>}
    </div>
  );
}

const s = {
  wrap: { display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" },
  label: { fontSize: 12, color: C.muted, marginRight: 2 },
  box: { position: "relative" },
  button: { ...ui.input, display: "flex", alignItems: "center", gap: 8, padding: "5px 10px", minWidth: 150, maxWidth: 240,
            cursor: "pointer", color: C.text, fontFamily: "inherit", textAlign: "left", boxSizing: "border-box" },
  buttonOn: { border: `1px solid ${STAGE_COLOUR}`, color: STAGE_COLOUR },
  text: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  panel: { position: "absolute", top: "calc(100% + 6px)", left: 0, zIndex: 20, width: 300, maxWidth: "calc(100vw - 48px)",
           padding: 8, background: C.raised, border: `1px solid ${C.line}`, borderRadius: R.control,
           boxShadow: C.shadowDialog, display: "flex", flexDirection: "column", gap: 8 },
  head: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }
};
