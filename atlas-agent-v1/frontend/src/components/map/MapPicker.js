import React, { useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, X } from "lucide-react";
import PickList from "../data/PickList";
import { sortedTargets } from "../../utils/targets";
import Icon from "../common/Icon";
import { C, R, ui } from "../../styles/theme";

// The map Filters panel's dropdowns: a button showing the current choice that opens its list in place, under the button
// and as wide as it (pushing what follows down), so it always stays inside the side panel; a click outside or Esc
// closes it. OperatorPicker ticks up to `max` target-list operators, each shown on the button as a pill in its map
// colour; FormationPicker and FieldPicker pick one formation or field of what the map shows (or all).
function Dropdown({ label, text, active, children, title }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return;
    const away = e => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    // Esc closes just this list: marked as handled, so the side panel around it stays open
    const key = e => { if (e.key === "Escape") { e.preventDefault(); setOpen(false); } };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", key); };
  }, [open]);
  return (
    <div ref={box} style={s.box}>
      <button type="button" aria-haspopup="dialog" aria-expanded={open} aria-label={label} onClick={() => setOpen(o => !o)}
        title={title} style={{ ...s.button, ...(active ? s.buttonActive : {}) }}>
        {typeof text === "string" ? <span style={s.text}>{text}</span> : text}
        <Icon as={ChevronDown} size={15} />
      </button>
      {open && <div role="dialog" aria-label={label} style={s.panel}>{children(() => setOpen(false))}</div>}
    </div>
  );
}

export function OperatorPicker({ targets, value, onChange, max = 2, colours = [] }) {
  const options = sortedTargets(targets).map(t => ({ value: t.name, label: t.name }));
  const full = value.length >= max;
  const toggle = name => {
    if (value.includes(name)) onChange(value.filter(n => n !== name));
    else if (!full) onChange([...value, name]);
  };
  // the operators picked as pills in their map colours (the same as "colour by operator"), else "All operators"
  const text = value.length ? (
    <span style={s.pills}>
      {value.map((name, i) => (
        <span key={name} style={{ ...s.pill, borderColor: `${colours[i]}88` }}>
          <span style={{ ...s.dot, background: colours[i] }} aria-hidden="true" />
          <span style={s.text}>{name}</span>
        </span>
      ))}
    </span>
  ) : "All operators";
  return (
    <Dropdown label="Operators" text={text} active={value.length > 0} title={value.join(" and ") || undefined}>
      {() => (
        <>
          <div style={s.head}>
            <span style={ui.label}>Up to {max} operators{value.length ? ` · ${value.length} picked` : ""}</span>
            {value.length > 0 && <button type="button" style={ui.linkBtn} onClick={() => onChange([])}><Icon as={X} />All operators</button>}
          </div>
          <PickList multi options={options.map(o => (full && !value.includes(o.value) ? { ...o, hint: `max ${max}` } : o))}
            selected={value} onToggle={toggle} placeholder="Search operators" autoFocus label="Operators" />
        </>
      )}
    </Dropdown>
  );
}

// One of a list of [name, wells] (formations or fields); `show` turns a name into its label
function WellListPicker({ label, plural, items, value, onChange, show = n => n }) {
  const options = (items || []).map(([name, wells]) => ({ value: name, label: show(name), count: wells }));
  const lower = plural.toLowerCase();
  return (
    <Dropdown label={label} text={value ? show(value) : (options.length ? `All ${lower}` : `No ${lower}`)} active={!!value}>
      {close => (
        <>
          <div style={s.head}>
            <span style={ui.label}>{options.length.toLocaleString()} {lower} · wells</span>
            {value && <button type="button" style={ui.linkBtn} onClick={() => { onChange(null); close(); }}><Icon as={X} />All {lower}</button>}
          </div>
          <PickList options={options} value={value} onPick={v => { onChange(v); close(); }} placeholder={`Search ${lower}`}
            autoFocus label={plural} />
        </>
      )}
    </Dropdown>
  );
}

export const FormationPicker = ({ formations, value, onChange }) => (
  <WellListPicker label="Formation" plural="Formations" items={formations} value={value} onChange={onChange} />
);

// fields come in capitals (Petrinex, BCER): shown in title case, kept as published
const titleCase = name => String(name).toLowerCase().replace(/(^|[\s\-/(])([a-z])/g, (m, a, b) => a + b.toUpperCase());
export const FieldPicker = ({ fields, value, onChange }) => (
  <WellListPicker label="Field" plural="Fields" items={fields} value={value} onChange={onChange} show={titleCase} />
);

// ‹ 3 of 267 › : steps through the points the filters keep (`total`; `at` = the one shown, null before the first step)
export function StepThrough({ total, at, noun, onStep, busy }) {
  const text = at == null ? `${total.toLocaleString()} ${noun}` : `${(at + 1).toLocaleString()} of ${total.toLocaleString()}`;
  return (
    <div style={s.stepper} role="group" aria-label={`Step through the ${noun}`}>
      <button type="button" style={s.stepButton} disabled={!total || busy} onClick={() => onStep(-1)}
        aria-label={`Previous of the ${noun}`} title="Previous"><Icon as={ChevronLeft} size={16} /></button>
      <span style={s.stepText} aria-live="polite">{text}</span>
      <button type="button" style={s.stepButton} disabled={!total || busy} onClick={() => onStep(1)}
        aria-label={`Next of the ${noun}`} title="Next"><Icon as={ChevronRight} size={16} /></button>
    </div>
  );
}

const s = {
  stepper: { display: "flex", alignItems: "center", gap: 2, padding: 2, borderRadius: R.chip, background: C.raised,
             border: `1px solid ${C.line}` },
  stepButton: { display: "flex", alignItems: "center", justifyContent: "center", width: 28, height: 26, border: "none",
                borderRadius: R.chip, background: "none", color: C.text, cursor: "pointer" },
  stepText: { minWidth: 72, padding: "0 4px", textAlign: "center", fontSize: 13, color: C.textSoft,
              fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  // the box may shrink in its row and the button fills it, so a long choice is cut short instead of spilling over
  box: { position: "relative", minWidth: 0, width: "100%" },
  button: { ...ui.input, display: "flex", alignItems: "center", gap: 8, padding: "6px 10px", cursor: "pointer", width: "100%",
            minWidth: 0, boxSizing: "border-box", color: C.text, fontFamily: "inherit", textAlign: "left" },
  pills: { display: "flex", gap: 4, flex: 1, minWidth: 0 },
  pill: { display: "flex", alignItems: "center", gap: 5, minWidth: 0, maxWidth: 150, padding: "1px 8px 1px 6px",
          borderRadius: R.chip, borderWidth: 1, borderStyle: "solid", background: C.raised, fontSize: 13 },
  dot: { width: 8, height: 8, borderRadius: "50%", flex: "none" },
  buttonActive: { border: "1px solid rgba(72, 184, 200, 0.55)", color: C.cyanText },
  text: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  panel: { marginTop: 6, width: "100%", boxSizing: "border-box", padding: 8, background: C.raised,
           border: `1px solid ${C.line}`, borderRadius: R.control, display: "flex", flexDirection: "column", gap: 8,
           minWidth: 0 },
  head: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }
};
