import React, { useMemo, useState } from "react";
import { Search } from "lucide-react";
import Icon from "../common/Icon";
import { C, R, ui } from "../../styles/theme";

// A list to pick from, with a search box that narrows it as you type, sorted A–Z (numbers inside text in order). One
// choice (onPick) or several (checkboxes, onToggle). ↑ ↓ move through the list, Enter picks or ticks.
//   options: [{ value, label, hint (small text after the label), count (rows with it) }]
//   selected: the ticked values (several), value: the picked one (one choice)
//   limit: at most this many rows are drawn (type to narrow the rest)
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

export default function PickList({ options, multi = false, selected = [], value, onPick, onToggle, onSetMany,
                                   placeholder = "Search", autoFocus = false, height = 240, limit = 200,
                                   label = "Choices" }) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const sorted = useMemo(() => [...options].sort((a, b) => collator.compare(String(a.label), String(b.label))), [options]);
  const needle = query.trim().toLowerCase();
  // Matches on the label first (those starting with what was typed at the top), then matches on the hint only
  const matches = useMemo(() => {
    if (!needle) return sorted;
    const inLabel = sorted.filter(o => String(o.label).toLowerCase().includes(needle));
    const starts = inLabel.filter(o => String(o.label).toLowerCase().startsWith(needle));
    const inside = inLabel.filter(o => !String(o.label).toLowerCase().startsWith(needle));
    const hintOnly = sorted.filter(o => !String(o.label).toLowerCase().includes(needle)
      && String(o.hint || "").toLowerCase().includes(needle));
    return [...starts, ...inside, ...hintOnly];
  }, [sorted, needle]);
  const drawn = matches.slice(0, limit);
  const at = Math.min(active, Math.max(0, drawn.length - 1));
  const choose = o => {
    if (multi) onToggle(o.value);
    else onPick(o.value);
  };
  const onKey = e => {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive(Math.min(drawn.length - 1, at + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive(Math.max(0, at - 1)); }
    else if (e.key === "Enter" && drawn[at]) { e.preventDefault(); choose(drawn[at]); }
  };
  const allShownTicked = multi && drawn.length > 0 && drawn.every(o => selected.includes(o.value));
  // Tick all only when every match is in the list (else it would tick just the ones drawn); an empty span keeps the
  // ticked count on the right
  let bulkButton = <span />;
  if (matches.length > 0 && matches.length <= limit) {
    let verb = "Tick", scope = "all";
    if (allShownTicked) verb = "Untick";
    if (needle) scope = "matches";
    bulkButton = (
      <button type="button" style={ui.linkBtn} onClick={() => onSetMany(drawn.map(o => o.value), !allShownTicked)}>
        {verb} {scope} ({drawn.length.toLocaleString()})
      </button>
    );
  }

  return (
    <div style={s.box}>
      <label style={s.searchRow}>
        <Icon as={Search} />
        <input style={s.search} type="search" value={query} placeholder={placeholder} autoFocus={autoFocus}
          aria-label={placeholder} onChange={e => { setQuery(e.target.value); setActive(0); }} onKeyDown={onKey} />
      </label>
      {multi && onSetMany && (
        <div style={s.bulk}>
          {bulkButton}
          {selected.length > 0 && <span style={s.count}>{selected.length.toLocaleString()} ticked</span>}
        </div>
      )}
      <div style={{ ...s.list, maxHeight: height }} role="listbox" aria-label={label} aria-multiselectable={multi || undefined}>
        {drawn.map((o, i) => {
          let on = o.value === value;
          if (multi) on = selected.includes(o.value);
          return (
            <div key={String(o.value)} role="option" aria-selected={on} onMouseDown={e => e.preventDefault()}
              onClick={() => choose(o)} onMouseEnter={() => setActive(i)}
              style={{ ...s.row, ...(i === at && s.rowActive), ...(on && !multi && s.rowOn) }}>
              {multi && <input type="checkbox" checked={on} readOnly tabIndex={-1} style={s.check} />}
              <span style={s.label} title={String(o.label)}>{o.label}</span>
              {o.hint && <span style={s.hint}>{o.hint}</span>}
              {o.count != null && <span style={s.count}>{o.count.toLocaleString()}</span>}
            </div>
          );
        })}
        {!drawn.length && <div style={s.empty}>No match</div>}
      </div>
      {matches.length > drawn.length && (
        <div style={s.more}>Showing {drawn.length.toLocaleString()} of {matches.length.toLocaleString()}: type to narrow</div>
      )}
    </div>
  );
}

const s = {
  box: { display: "flex", flexDirection: "column", gap: 6, minWidth: 0 },
  searchRow: { display: "flex", alignItems: "center", gap: 6, background: C.bg, borderRadius: R.control, padding: "0 10px",
               color: C.muted },
  search: { flex: 1, minWidth: 0, background: "transparent", border: "none", color: C.text, fontFamily: "inherit",
            fontSize: 13, padding: "7px 0", outline: "none" },
  bulk: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 },
  list: { overflowY: "auto", background: C.bg, borderRadius: R.control, padding: 4 },
  row: { display: "flex", alignItems: "center", gap: 8, padding: "6px 8px", borderRadius: 2, cursor: "pointer",
         fontSize: 13, color: C.textSoft },
  rowActive: { background: C.raised, color: C.text },
  rowOn: { color: C.text, fontWeight: 700 },
  check: { margin: 0, flex: "none", pointerEvents: "none" },
  label: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  hint: { fontSize: 11, color: C.muted, background: C.surface, borderRadius: R.chip, padding: "1px 8px", whiteSpace: "nowrap" },
  count: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" },
  empty: { padding: "8px 10px", fontSize: 13, color: C.muted },
  more: { fontSize: 12, color: C.muted }
};
