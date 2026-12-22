import React, { useEffect, useRef, useState } from "react";
import { CalendarDays, ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";
import Icon from "../common/Icon";
import { C, R, ui, tint } from "../../styles/theme";

// A month chosen on a small calendar instead of a long list: the button shows the month; it opens the year (‹ 2025 ›)
// over its twelve months, months without data greyed out, the chosen range (rangeFrom–rangeTo) tinted. Arrow keys move
// a month (↑ ↓ a row), Enter picks, Esc closes (without closing the panel around it).
//   value / options / rangeFrom / rangeTo: "YYYY-MM"; options = the months that can be picked
const NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
// The button's text: "Jan 2025", or "Month" when none is chosen
const labelOf = m => {
  if (!m) return "Month";
  return `${NAMES[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
};
const ym = (y, i) => `${y}-${String(i + 1).padStart(2, "0")}`;

export default function MonthPicker({ value, options, onChange, label, rangeFrom, rangeTo }) {
  const [open, setOpen] = useState(false);
  const [year, setYear] = useState(() => Number((value || options[options.length - 1] || "2000").slice(0, 4)));
  const [focus, setFocus] = useState(null);  // the month the keyboard is on
  const box = useRef(null);
  const grid = useRef(null);
  const years = [...new Set(options.map(m => Number(m.slice(0, 4))))];
  const minYear = Math.min(...years), maxYear = Math.max(...years);
  const available = new Set(options);

  useEffect(() => {
    if (!open) return;
    const away = e => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", away);
    return () => document.removeEventListener("mousedown", away);
  }, [open]);
  useEffect(() => {  // keep the keyboard's month in view: focus its button
    if (open && focus) grid.current?.querySelector(`[data-month="${focus}"]`)?.focus();
  }, [open, focus]);

  const show = () => {
    const start = value || options[options.length - 1];
    setYear(Number(start.slice(0, 4)));
    setFocus(start);
    setOpen(true);
  };
  const pick = m => { onChange(m); setOpen(false); };
  const toggle = () => {
    if (open) setOpen(false);
    else show();
  };
  // The chosen range's ends in order, whichever was picked first
  let rangeLo = rangeTo, rangeHi = rangeFrom;
  if (rangeFrom < rangeTo) {
    rangeLo = rangeFrom;
    rangeHi = rangeTo;
  }
  const onKey = e => {
    if (e.key === "Escape") { e.stopPropagation(); setOpen(false); return; }
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -3, ArrowDown: 3 }[e.key];
    if (step && focus) {
      e.preventDefault();
      const d = new Date(Number(focus.slice(0, 4)), Number(focus.slice(5, 7)) - 1 + step, 1);
      const next = ym(d.getFullYear(), d.getMonth());
      if (d.getFullYear() >= minYear && d.getFullYear() <= maxYear) { setYear(d.getFullYear()); setFocus(next); }
    } else if (e.key === "Enter" && focus && available.has(focus)) { e.preventDefault(); pick(focus); }
  };

  return (
    <div ref={box} style={s.wrap}>
      <button type="button" style={s.button} aria-haspopup="dialog" aria-expanded={open} aria-label={`${label}: ${labelOf(value)}`}
        onClick={toggle}>
        <Icon as={CalendarDays} /><span style={s.value}>{labelOf(value)}</span><Icon as={ChevronDown} />
      </button>
      {open && (
        <div style={s.pop} role="dialog" aria-label={`${label} month`} onKeyDown={onKey}>
          <div style={s.head}>
            <button type="button" style={s.nav} disabled={year <= minYear} aria-label="Previous year"
              onClick={() => setYear(y => y - 1)}><Icon as={ChevronLeft} /></button>
            <span style={s.year}>{year}</span>
            <button type="button" style={s.nav} disabled={year >= maxYear} aria-label="Next year"
              onClick={() => setYear(y => y + 1)}><Icon as={ChevronRight} /></button>
          </div>
          <div ref={grid} style={s.grid} role="grid">
            {NAMES.map((name, i) => {
              const m = ym(year, i);
              const has = available.has(m), on = m === value;
              const inRange = Boolean(rangeFrom && rangeTo && m >= rangeLo && m <= rangeHi);
              // Only the keyboard's month is in the Tab order (arrows move between months)
              let tabIndex = -1;
              if (m === focus) tabIndex = 0;
              let noData = "";
              if (!has) noData = " (no data)";
              return (
                <button key={m} type="button" data-month={m} disabled={!has} tabIndex={tabIndex}
                  aria-pressed={on} aria-label={`${name} ${year}${noData}`}
                  onClick={() => pick(m)} onFocus={() => setFocus(m)}
                  style={{ ...s.month, ...(inRange && s.inRange), ...(on && s.on), ...(!has && s.off) }}>
                  {name}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

const s = {
  wrap: { position: "relative" },
  button: { ...ui.input, display: "inline-flex", alignItems: "center", gap: 8, minWidth: 160, fontSize: 13, padding: "5px 10px",
            cursor: "pointer", textAlign: "left" },
  value: { flex: 1, whiteSpace: "nowrap" },
  pop: { position: "absolute", top: "calc(100% + 6px)", left: 0, zIndex: 20, width: 240, background: C.surface,
         border: `1px solid ${C.line}`, borderRadius: R.panel, boxShadow: C.shadowFloat, padding: 10,
         display: "flex", flexDirection: "column", gap: 8 },
  head: { display: "flex", alignItems: "center", justifyContent: "space-between" },
  nav: { background: C.raised, border: "none", borderRadius: R.control, color: C.text, width: 30, height: 28,
         display: "inline-flex", alignItems: "center", justifyContent: "center", cursor: "pointer" },
  year: { fontSize: 15, fontWeight: 700, color: C.text, fontVariantNumeric: "tabular-nums" },
  grid: { display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 4 },
  month: { background: "transparent", border: "1px solid transparent", borderRadius: R.control, color: C.text,
           fontFamily: "inherit", fontSize: 13, padding: "7px 0", cursor: "pointer" },
  inRange: { background: tint(C.text, 10), color: C.text },
  on: { background: C.textSoft, color: C.onInk, fontWeight: 700 },
  off: { color: C.muted, opacity: 0.4, cursor: "default" }
};
