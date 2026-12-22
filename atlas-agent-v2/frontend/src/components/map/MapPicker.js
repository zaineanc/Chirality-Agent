import React, { useEffect, useRef, useState } from "react";
import { OPERATOR_SHAPES, markStyle } from "../../constants/map";
import { ChevronDown, ChevronLeft, ChevronRight, X } from "lucide-react";
import PickList from "../tables/PickList";
import { sortedTargets } from "../../utils/targets";
import Icon from "../common/Icon";
import { C, R, ui } from "../../styles/theme";

// The map Filters panel's dropdowns: a button showing the current choice that opens its list in place, under the button
// and as wide as it (pushing what follows down), so it always stays inside the side panel; a click outside or Esc
// closes it. OperatorPicker ticks up to `max` target-list operators, each shown on the button as a pill in its map
// colour; FormationPicker and FieldPicker pick one formation or field of what the map shows (or all); TickPicker ticks
// layers or statuses.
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
  let buttonStyle = s.button;
  if (active) buttonStyle = { ...s.button, ...s.buttonActive };
  // a plain choice is cut short to fit; richer content (the operator pills) lays itself out
  let shown = text;
  if (typeof text === "string") shown = <span style={s.text}>{text}</span>;
  return (
    <div ref={box} style={s.box}>
      <button type="button" aria-haspopup="dialog" aria-expanded={open} aria-label={label} onClick={() => setOpen(o => !o)}
        title={title} style={buttonStyle}>
        {shown}
        <Icon as={ChevronDown} size={15} />
      </button>
      {open && <div role="dialog" aria-label={label} style={s.panel}>{children(() => setOpen(false))}</div>}
    </div>
  );
}

// `province`: only the operators with data there are listed (and those already picked, to untick them); every one
// while the provinces are unknown (a fresh database)
export function OperatorPicker({ targets, value, onChange, max = 2, colours = [], province = null }) {
  const known = (targets || []).some(t => t.provinces?.length);
  const options = sortedTargets(targets)
    .filter(t => !province || !known || value.includes(t.name) || (t.provinces || []).includes(province))
    .map(t => ({ value: t.name, label: t.name }));
  const full = value.length >= max;
  const toggle = name => {
    if (value.includes(name)) onChange(value.filter(n => n !== name));
    else if (!full) onChange([...value, name]);
  };
  // the operators picked as pills in their map colours (the same as "colour by operator"), else "All"
  let text = "All";
  if (value.length) {
    text = (
      <span style={s.pills}>
        {value.map((name, i) => (
          <span key={name} style={{ ...s.pill, borderColor: `${colours[i]}88` }}>
            <span style={markStyle(OPERATOR_SHAPES[i], colours[i], 8)} aria-hidden="true" />
            <span style={s.text}>{name}</span>
          </span>
        ))}
      </span>
    );
  }
  let pickedText = "";
  if (value.length) pickedText = ` · ${value.length} picked`;
  // once the maximum is picked, the others say why they can't be ticked
  const listed = options.map(o => {
    if (full && !value.includes(o.value)) return { ...o, hint: `max ${max}` };
    return o;
  });
  return (
    <Dropdown label="Operators" text={text} active={value.length > 0} title={value.join(" and ") || undefined}>
      {() => (
        <>
          <div style={s.head}>
            <span style={ui.label}>Max {max}{pickedText}</span>
            {value.length > 0 && <button type="button" style={ui.linkBtn} onClick={() => onChange([])}><Icon as={X} />Clear</button>}
          </div>
          <PickList multi options={listed}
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
  let text = `No ${lower}`;
  if (value) text = show(value);
  else if (options.length) text = `All ${lower}`;
  return (
    <Dropdown label={label} text={text} active={!!value}>
      {close => (
        <>
          <div style={s.head}>
            <span style={ui.label}>{options.length.toLocaleString()} {lower} · wells</span>
            {value && <button type="button" style={ui.linkBtn} onClick={() => { onChange(null); close(); }}><Icon as={X} />Clear</button>}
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

// Several of a short list ticked ([{ value, label, count }]; `value` = the ticked values): the map's layers or a layer's
// statuses. `least` = how many stay ticked (1 for statuses: unticking the last one is refused); `all` = the ticks that
// "All" brings back. The button names what is ticked, or "All <plural>".
export function TickPicker({ label, plural, options, value, onChange, least = 0, all }) {
  const ticked = options.filter(o => value.includes(o.value));
  const everything = all || options.map(o => o.value);
  const isAll = everything.length === value.length && everything.every(v => value.includes(v));
  const toggle = v => {
    let next;
    if (value.includes(v)) next = value.filter(x => x !== v);
    else next = [...value, v];
    if (next.length >= least) onChange(next);
  };
  // "All" only when there are no defaults to tell apart; up to two ticks are named, more are counted
  const lower = plural.toLowerCase();
  let text;
  if (isAll && !all) text = `All ${lower}`;
  else if (!ticked.length) text = `No ${lower}`;
  else if (ticked.length <= 2) text = ticked.map(o => o.label).join(", ");
  else text = `${ticked.length}/${options.length} ${lower}`;
  let resetText = "Show all";
  if (all) resetText = "Defaults";
  return (
    <Dropdown label={label} text={text} active={!isAll} title={ticked.map(o => o.label).join(", ") || undefined}>
      {() => (
        <>
          <div style={s.head}>
            <span style={ui.label}>{ticked.length}/{options.length} ticked</span>
            {!isAll && <button type="button" style={ui.linkBtn} onClick={() => onChange(everything)}>
              <Icon as={X} />{resetText}</button>}
          </div>
          <PickList multi options={options} selected={value} onToggle={toggle} placeholder={`Search ${plural.toLowerCase()}`}
            label={plural} height={220} />
        </>
      )}
    </Dropdown>
  );
}

// ‹ 3 of 267 › : steps through the points the filters keep (`total`; `at` = the one shown, null before the first step)
export function StepThrough({ total, at, noun, onStep, busy }) {
  let text;
  if (at == null) text = `${total.toLocaleString()} ${noun}`;
  else text = `${(at + 1).toLocaleString()} of ${total.toLocaleString()}`;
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
  buttonActive: { border: `1px solid ${C.textSoft}`, color: C.text },
  text: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  panel: { marginTop: 6, width: "100%", boxSizing: "border-box", padding: 8, background: C.raised,
           border: `1px solid ${C.line}`, borderRadius: R.control, display: "flex", flexDirection: "column", gap: 8,
           minWidth: 0 },
  head: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }
};
