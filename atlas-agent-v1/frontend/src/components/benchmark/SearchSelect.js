import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { C, R, ui } from "../../styles/theme";

// A menu you can type into: the box shows the picked option; typing filters the list (any part of the name), ↑ ↓ move,
// Enter picks, Escape closes. Each option shows its count on the right.
//   options: [[value, text, count]]; value: the picked value; onChange(value)
export default function SearchSelect({ label, value, options, onChange, placeholder = "Search", width = 240 }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const box = useRef(null);
  const list = useRef(null);
  const picked = options.find(o => o[0] === value);
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? options.filter(o => o[1].toLowerCase().includes(q)) : options;
  }, [options, query]);

  useEffect(() => {
    if (!open) return undefined;
    const close = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);
  useEffect(() => { list.current?.children[active]?.scrollIntoView({ block: "nearest" }); }, [active]);

  const start = () => { setOpen(true); setQuery(""); setActive(Math.max(0, options.findIndex(o => o[0] === value))); };
  const pick = o => { onChange(o[0]); setOpen(false); setQuery(""); };
  const onKey = e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) return start();
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive(a => (shown.length ? (a + step + shown.length) % shown.length : 0));
    } else if (e.key === "Enter" && open && shown[active]) {
      e.preventDefault();
      pick(shown[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
      setQuery("");
    }
  };

  return (
    <div ref={box} style={{ ...s.control, width }}>
      <label htmlFor={id} className="filter-label" style={ui.label}>{label}</label>
      <input id={id} role="combobox" aria-expanded={open} aria-controls={`${id}-list`} aria-autocomplete="list"
        aria-activedescendant={open && shown[active] ? `${id}-${active}` : undefined} autoComplete="off"
        style={s.input} placeholder={open ? placeholder : ""} value={open ? query : picked ? picked[1] : ""}
        onFocus={start} onClick={() => !open && start()} onKeyDown={onKey}
        onChange={e => { setQuery(e.target.value); setActive(0); if (!open) setOpen(true); }} />
      <span aria-hidden="true" style={s.caret}>▾</span>
      {open && (
        <ul ref={list} id={`${id}-list`} role="listbox" aria-label={label} style={s.list}>
          {shown.length ? shown.map((o, i) => (
            <li key={o[0]} id={`${id}-${i}`} role="option" aria-selected={o[0] === value}
              onPointerDown={e => { e.preventDefault(); pick(o); }} onPointerEnter={() => setActive(i)}
              style={{ ...s.option, ...(i === active ? s.optionActive : {}), ...(o[0] === value ? s.optionPicked : {}) }}>
              <span style={s.optionText}>{o[1]}</span>
              {o[2] != null && <span style={s.count}>{o[2].toLocaleString()}</span>}
            </li>
          )) : <li style={{ ...s.option, color: C.muted, cursor: "default" }}>No match</li>}
        </ul>
      )}
    </div>
  );
}

const s = {
  control: { position: "relative", display: "flex", flexDirection: "column", gap: 4, minWidth: 0, maxWidth: "100%" },
  input: { ...ui.input, minWidth: 0, width: "100%", boxSizing: "border-box", padding: "6px 28px 6px 10px", cursor: "text" },
  caret: { position: "absolute", right: 10, bottom: 8, fontSize: 11, color: C.muted, pointerEvents: "none" },
  list: { position: "absolute", top: "100%", left: 0, right: 0, zIndex: 40, margin: "4px 0 0", padding: 4, listStyle: "none",
          maxHeight: 300, overflowY: "auto", background: C.header, border: `1px solid ${C.border}`, borderRadius: R.control,
          boxShadow: "0 6px 18px rgba(0,0,0,0.4)" },
  option: { display: "flex", justifyContent: "space-between", gap: 12, padding: "7px 10px", borderRadius: R.control - 2,
            fontSize: 13.5, color: C.textSoft, cursor: "pointer" },
  optionActive: { background: C.raised, color: C.text },
  optionPicked: { color: C.cyanText, fontWeight: 600 },
  optionText: { minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  count: { color: C.muted, fontVariantNumeric: "tabular-nums", flex: "none" }
};
