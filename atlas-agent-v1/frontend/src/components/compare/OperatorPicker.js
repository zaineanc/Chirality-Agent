import React, { useEffect, useMemo, useRef, useState } from "react";
import { Plus, X } from "lucide-react";
import Icon from "../common/Icon";
import PublicTag from "../common/PublicTag";
import { compact } from "../data/units";
import { demoOn } from "../../demo/anonymize";
import { Chips } from "../benchmark/BenchmarkControls";
import { C, R, ui } from "../../styles/theme";

// The Compare page's operator picker: the picked operators as chips (× removes one), then a box to add another, "type to
// narrow" over every company group (GET /compare/operators). The list shows the best SHOWN matches only, so it never
// scrolls (navigation never scrolls); typing narrows it. Largest first, as the backend sorts them.
const SHOWN = 12;

const TYPES = [["all", "All"], ["public", "Public"], ["private", "Private"]];

export default function OperatorPicker({ operators, picked, max, colours, onChange }) {
  const [text, setText] = useState("");
  const [type, setType] = useState("all");
  // Type only once a listed company is known, and never while the demo makes names up (no data, no option)
  const typed = !demoOn() && operators.some(o => o.public);
  let kind = "all";
  if (typed) kind = type;
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", key); };
  }, [open]);

  const matches = useMemo(() => {
    const words = text.toLowerCase().split(/\s+/).filter(Boolean);
    const ofKind = o => kind === "all" || (kind === "public") === Boolean(o.public);
    return operators.filter(o => !picked.includes(o.name) && ofKind(o) && words.every(w => o.name.toLowerCase().includes(w)))
      .slice(0, SHOWN);
  }, [operators, picked, text, kind]);

  const add = name => {
    onChange([...picked, name]);
    setText("");
    setOpen(false);
  };
  const full = picked.length >= max;
  return (
    <div style={s.row} ref={box}>
      {picked.map((name, i) => (
        <span key={name} style={s.chip}>
          <span style={{ ...s.swatch, background: colours[i] }} />
          <span style={s.chipName} title={name}>{name}</span>
          <PublicTag name={name} />
          <button type="button" style={s.remove} aria-label={`Remove ${name}`}
            onClick={() => onChange(picked.filter(p => p !== name))}><Icon as={X} size={13} /></button>
        </span>
      ))}
      {!full && (
        <span style={s.addWrap}>
          <span style={s.addBox}>
            <Icon as={Plus} size={14} />
            <input style={s.input} value={text} placeholder="Operator" aria-label="Add an operator"
              onFocus={() => setOpen(true)} onChange={e => { setText(e.target.value); setOpen(true); }}
              onKeyDown={e => { if (e.key === "Enter" && matches[0]) add(matches[0].name); }} />
          </span>
          {open && (matches.length > 0 || typed) && (
            <span role="listbox" style={s.list}>
              {typed && <span style={s.types}><Chips label="Type" options={TYPES} value={type} onChange={setType} /></span>}
              {matches.map(o => (
                <button key={o.name} type="button" role="option" aria-selected={false} style={s.option}
                  className="bench-row" onClick={() => add(o.name)}>
                  <span style={s.optionName}>{o.name}</span>
                  <PublicTag name={o.name} />
                  <span style={s.optionFacts}>{[o.province, rateText(o.boe_d)].filter(Boolean).join(" · ")}</span>
                </button>
              ))}
            </span>
          )}
        </span>
      )}
    </div>
  );
}

function rateText(v) {
  if (v == null) return "";
  return `${compact(v)} avg boe/d`;
}

const s = {
  row: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6, minWidth: 0 },
  chip: { display: "inline-flex", alignItems: "center", gap: 6, maxWidth: 320, padding: "3px 4px 3px 8px", fontSize: 13,
          background: C.raised, border: `1px solid ${C.line}`, borderRadius: R.control, color: C.text },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  chipName: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  remove: { display: "inline-flex", padding: 2, border: "none", background: "none", color: C.muted, cursor: "pointer" },
  addWrap: { position: "relative" },
  addBox: { ...ui.input, display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 8px", color: C.muted },
  input: { border: "none", outline: "none", background: "none", color: C.text, font: "inherit", fontSize: 13, width: 200 },
  list: { position: "absolute", top: "calc(100% + 4px)", left: 0, zIndex: 20, display: "flex", flexDirection: "column",
          width: 380, maxWidth: "calc(100vw - 32px)", padding: 4, background: C.surface, border: `1px solid ${C.line}`,
          borderRadius: R.panel, boxShadow: C.shadowFloat },
  option: { display: "flex", alignItems: "center", gap: 8, padding: "6px 8px", border: "none", background: "none",
            color: C.text, font: "inherit", fontSize: 13, textAlign: "left", cursor: "pointer", borderRadius: R.control },
  optionName: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  types: { padding: "2px 4px 6px" },
  optionFacts: { flex: "none", fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" }
};
