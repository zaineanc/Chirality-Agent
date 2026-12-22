import React, { useEffect, useRef, useState } from "react";
import { ChevronDown, Search } from "lucide-react";
import Icon from "../common/Icon";
import useMediaQuery from "../../hooks/useMediaQuery";
import { C, FONT_DISPLAY, R, ui } from "../../styles/theme";

// The Shared page's operator filter: the picked operator in large type with a chevron, opening a panel with a search
// box and every operator flowed into side-by-side columns (no scrolling inside: navigation shows everything at once).
// Esc or a click outside closes it.
//   options: [[value, text]] ("" = every operator, when `allLabel` is given); value; onChange(value)
const COLUMN_ROWS = 14;   // names per column before the next column starts

export default function OperatorPicker({ options, value, onChange, allLabel = null, label = "Operator" }) {
  const phone = useMediaQuery("(max-width: 600px)");   // two columns there, so names keep their width
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const box = useRef(null);
  const input = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    const esc = e => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", esc);
    input.current?.focus();
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", esc); };
  }, [open]);
  const all = [];
  if (allLabel) all.push(["", allLabel]);
  all.push(...options);
  const q = query.trim().toLowerCase();
  const shown = all.filter(([, text]) => !q || text.toLowerCase().includes(q));
  const picked = all.find(([v]) => v === value);
  let pickedText = allLabel || "Pick one";
  if (picked) pickedText = picked[1];
  const pick = v => { onChange(v); setOpen(false); setQuery(""); };
  let most = 3;
  if (phone) most = 2;
  const columns = Math.max(1, Math.min(most, Math.ceil(shown.length / COLUMN_ROWS)));
  return (
    <div ref={box} style={s.wrap}>
      <span style={s.label} id="operator-picker-label">{label}</span>
      <button type="button" style={s.button} onClick={() => setOpen(o => !o)} aria-haspopup="listbox" aria-expanded={open}
        aria-labelledby="operator-picker-label operator-picker-value">
        <span id="operator-picker-value" style={s.value}>{pickedText}</span>
        <Icon as={ChevronDown} size={18} />
      </button>
      {open && (
        <div style={{ ...s.pop, width: popWidth(phone, columns) }}>
          <label style={s.search}>
            <Icon as={Search} />
            <input ref={input} style={s.searchInput} value={query} onChange={e => setQuery(e.target.value)}
              placeholder="Type to narrow" aria-label="Search operators"
              onKeyDown={e => { if (e.key === "Enter" && shown.length) pick(shown[0][0]); }} />
          </label>
          <ul role="listbox" aria-label={label} style={{ ...s.list, columnCount: columns }}>
            {shown.map(([v, text]) => {
              let itemStyle = s.item;
              if (v === value) itemStyle = { ...s.item, ...s.itemOn };
              return (
                <li key={v || "all"} role="option" aria-selected={v === value} style={s.li}>
                  <button type="button" className="column-pick" style={itemStyle} onClick={() => pick(v)}>{text}</button>
                </li>
              );
            })}
            {!shown.length && <li style={s.none}>No operator matches.</li>}
          </ul>
        </div>
      )}
    </div>
  );
}

function popWidth(phone, columns) {
  if (phone) return "calc(100vw - 32px)";
  return 260 * columns + 24;
}

const s = {
  wrap: { position: "relative", display: "flex", alignItems: "center", gap: 10 },
  label: { fontSize: 13, color: C.muted },
  button: { display: "inline-flex", alignItems: "center", gap: 8, background: "none", border: "none",
            borderBottom: `1px solid ${C.lineControl}`, borderRadius: 0, cursor: "pointer", color: C.text,
            padding: "2px 2px 3px", fontFamily: "inherit" },
  value: { fontFamily: FONT_DISPLAY, fontSize: 20, fontWeight: 700, lineHeight: 1.2 },
  pop: { position: "absolute", top: "calc(100% + 6px)", left: 0, zIndex: 30, maxWidth: "calc(100vw - 32px)",
         background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.float, boxShadow: C.shadowFloat,
         padding: 12, boxSizing: "border-box", display: "flex", flexDirection: "column", gap: 10 },
  search: { display: "flex", alignItems: "center", gap: 8, ...ui.input, height: 34, padding: "0 10px", color: C.muted,
            boxSizing: "border-box" },
  searchInput: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "transparent", color: C.text,
                 fontFamily: "inherit", fontSize: 13.5 },
  list: { listStyle: "none", margin: 0, padding: 0, columnGap: 12 },
  li: { breakInside: "avoid" },
  item: { display: "block", width: "100%", textAlign: "left", background: "none", border: "none", borderRadius: R.control,
          padding: "4px 8px", fontFamily: "inherit", fontSize: 13, color: C.text, cursor: "pointer",
          whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  itemOn: { background: C.raised, fontWeight: 600 },
  none: { fontSize: 13, color: C.muted, padding: "4px 8px" }
};
