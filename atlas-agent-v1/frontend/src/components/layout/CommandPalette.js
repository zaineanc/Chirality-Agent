import React, { useEffect, useMemo, useRef, useState } from "react";
import { Building2, CornerDownLeft, Search } from "lucide-react";
import { C, R, FONT } from "../../styles/theme";
import { PAGES } from "../../constants/pages";
import Icon from "../common/Icon";
import OperatorLogo from "../common/OperatorLogo";

// Search (Ctrl K, or the top bar's search box): a window over the app that finds a page or an operator by any part of
// its name; Enter or a click opens it (a page by its address; an operator on the Operators page: onOperator(name)).
// ↑ ↓ move, Esc closes. No scroll inside (navigation never scrolls): at most MAX_OPERATORS operators show, the rest
// narrowed by typing.
const MAX_OPERATORS = 8;

export default function CommandPalette({ open, onClose, operators = [], onOperator }) {
  const [query, setQuery] = useState("");
  const [at, setAt] = useState(0);
  const input = useRef(null);
  useEffect(() => {
    if (!open) return;
    setQuery("");
    setAt(0);
    setTimeout(() => input.current?.focus(), 0);
  }, [open]);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    const has = name => !q || name.toLowerCase().includes(q);
    const pages = PAGES.filter(p => has(p.label)).map(p => ({ key: `page:${p.key}`, kind: "Page", label: p.label, icon: p.icon,
                                                             go: () => { window.location.hash = `#/${p.path}`; } }));
    const matched = operators.filter(has);
    const ops = matched.slice(0, MAX_OPERATORS).map(name => ({ key: `op:${name}`, kind: "Operator", label: name,
                                                                icon: Building2, go: () => onOperator(name) }));
    return { list: [...pages, ...ops], more: Math.max(0, matched.length - MAX_OPERATORS) };
  }, [query, operators, onOperator]);

  if (!open) return null;
  const pick = item => {
    if (!item) return;
    item.go();
    onClose();
  };
  const onKey = e => {
    if (e.key === "Escape") onClose();
    else if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.min(results.list.length - 1, at + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(0, at - 1)); }
    else if (e.key === "Enter") pick(results.list[at]);
  };
  return (
    <div style={s.scrim} onMouseDown={onClose}>
      <div role="dialog" aria-label="Search" style={s.box} onMouseDown={e => e.stopPropagation()} onKeyDown={onKey}>
        <div style={s.field}>
          <Icon as={Search} size={16} />
          <input ref={input} value={query} placeholder="Search pages and operators" style={s.input}
            onChange={e => { setQuery(e.target.value); setAt(0); }} aria-label="Search pages and operators" />
          <kbd style={s.kbd}>Esc</kbd>
        </div>
        <ul style={s.list} role="listbox" aria-label="Results">
          {results.list.map((item, k) => {
            let look = s.item;
            if (k === at) look = { ...s.item, ...s.itemOn };
            return (
              <li key={item.key} role="option" aria-selected={k === at} style={look}
                onMouseEnter={() => setAt(k)} onClick={() => pick(item)}>
                <ItemIcon item={item} />
                <span style={s.name}>{item.label}</span>
                <span style={s.kind}>{item.kind}</span>
                {k === at && <Icon as={CornerDownLeft} size={13} />}
              </li>
            );
          })}
          {!results.list.length && <li style={s.empty}>No match</li>}
        </ul>
        {results.more > 0 && <div style={s.more}>{results.more} more operators · type to narrow</div>}
      </div>
    </div>
  );
}

const s = {
  scrim: { position: "fixed", inset: 0, zIndex: 40, background: C.scrim, display: "flex", justifyContent: "center",
           alignItems: "flex-start", paddingTop: "12vh" },
  box: { width: "min(560px, calc(100vw - 24px))", background: C.surface, border: `1px solid ${C.line}`,
         borderRadius: R.float, boxShadow: C.shadowDialog, overflow: "hidden", fontFamily: FONT },
  field: { display: "flex", alignItems: "center", gap: 10, padding: "12px 14px", borderBottom: `1px solid ${C.line}`,
           color: C.muted },
  input: { flex: 1, minWidth: 0, background: "none", border: "none", outline: "none", color: C.text, fontSize: 15,
           fontFamily: FONT },
  kbd: { fontSize: 11, color: C.muted, border: `1px solid ${C.line}`, borderRadius: 4, padding: "0 5px", fontFamily: FONT },
  list: { listStyle: "none", margin: 0, padding: 6 },
  item: { display: "flex", alignItems: "center", gap: 10, padding: "8px 10px", borderRadius: R.control, fontSize: 13.5,
          color: C.textSoft, cursor: "pointer" },
  itemOn: { background: C.raised, color: C.text },
  name: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  kind: { fontSize: 12, color: C.muted },
  empty: { padding: "10px", fontSize: 13, color: C.muted },
  more: { padding: "8px 16px 10px", fontSize: 12, color: C.muted, borderTop: `1px solid ${C.line}` }
};

// An operator shows its logo (or initials); a page its icon
function ItemIcon({ item }) {
  if (item.kind === "Operator") return <OperatorLogo name={item.label} size={16} />;
  return <Icon as={item.icon} size={15} />;
}
