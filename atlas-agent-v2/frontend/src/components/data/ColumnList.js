import React, { useMemo, useState } from "react";
import { Search } from "lucide-react";
import Icon from "../common/Icon";
import { C, R } from "../../styles/theme";

// A table's columns as a list in the table's own order, under their group headings (the table's header band), with a
// search box (a column's name or its group). It never scrolls (navigation fits its popup): the groups flow into side-by-
// side columns as wide as the popup allows, a group never split. Two uses:
//   checks: each column a checkbox (shown or hidden), a group heading's checkbox shows or hides the whole group
//           (selected: the shown keys; onToggle(key); onSetMany(keys, on))
//   pick:   click a column (or Enter on the first match) to choose it (onPick(key)), e.g. the column to filter on
//   columns: [{ key, label, group }]
export default function ColumnList({ columns, mode = "pick", selected = [], onToggle, onSetMany, onPick, autoFocus = true }) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  // the matching columns, in order, cut into runs of one group (a group can come back later in the table)
  const sections = useMemo(() => {
    const out = [];
    columns.forEach(c => {
      const hit = !needle || c.label.toLowerCase().includes(needle) || (c.group || "").toLowerCase().includes(needle);
      if (!hit) return;
      const last = out[out.length - 1];
      if (last && last.group === (c.group || "")) last.columns.push(c);
      else out.push({ group: c.group || "", columns: [c] });
    });
    return out;
  }, [columns, needle]);
  const first = sections[0]?.columns[0];
  const onKey = e => {
    if (e.key === "Enter" && mode === "pick" && first) {
      e.preventDefault();
      onPick(first.key);
    }
  };
  const checks = mode === "checks";

  return (
    <div style={s.box}>
      <label style={s.searchRow}>
        <Icon as={Search} />
        <input style={s.search} type="search" value={query} placeholder="Search columns" autoFocus={autoFocus}
          aria-label="Search columns" onChange={e => setQuery(e.target.value)} onKeyDown={onKey} />
      </label>
      <div style={s.list} role="listbox" aria-label="Columns" aria-multiselectable={checks || undefined}>
        {sections.map((sec, i) => {
          const keys = sec.columns.map(c => c.key);
          const shown = keys.filter(k => selected.includes(k)).length;
          return (
            <div key={`${sec.group}|${i}`} style={s.section}>
              {sec.group && checks && (
                <label style={s.groupRow}>
                  <input type="checkbox" style={s.check} checked={shown === keys.length}
                    ref={el => { if (el) el.indeterminate = shown > 0 && shown < keys.length; }}
                    onChange={() => onSetMany(keys, shown < keys.length)} />
                  <span style={s.groupName}>{sec.group}</span>
                </label>
              )}
              {sec.group && !checks && <div style={{ ...s.groupRow, ...s.groupPlain }}><span style={s.groupName}>{sec.group}</span></div>}
              {sec.columns.map(c => {
                let rowStyle = s.row;
                if (sec.group) rowStyle = { ...s.row, ...s.indented };
                if (checks) {
                  return (
                    <label key={c.key} style={rowStyle} role="option" aria-selected={selected.includes(c.key)}>
                      <input type="checkbox" style={s.check} checked={selected.includes(c.key)} onChange={() => onToggle(c.key)} />
                      <span style={s.label}>{c.label}</span>
                    </label>
                  );
                }
                return (
                  <button key={c.key} type="button" role="option" aria-selected={false} className="column-pick"
                    style={{ ...rowStyle, ...s.pick, ...(c === first && needle && s.firstMatch) }} onClick={() => onPick(c.key)}>
                    <span style={s.label}>{c.label}</span>
                  </button>
                );
              })}
            </div>
          );
        })}
        {!sections.length && <div style={s.empty}>No column matches</div>}
      </div>
    </div>
  );
}

const s = {
  box: { display: "flex", flexDirection: "column", gap: 8, minWidth: 0 },
  searchRow: { display: "flex", alignItems: "center", gap: 6, background: C.bg, border: `1px solid ${C.lineControl}`,
               borderRadius: R.control, padding: "0 10px", color: C.muted },
  search: { flex: 1, minWidth: 0, background: "transparent", border: "none", color: C.text, fontFamily: "inherit",
            fontSize: 13, padding: "7px 0", outline: "none" },
  // side-by-side columns of at least 150 px, as many as fit (two on a phone); a group stays in one column
  list: { columns: "150px auto", columnGap: 16 },
  section: { display: "flex", flexDirection: "column", breakInside: "avoid", marginBottom: 6 },
  groupRow: { display: "flex", alignItems: "center", gap: 8, padding: "4px 6px", cursor: "pointer" },
  groupPlain: { cursor: "default" },
  groupName: { fontSize: 12, fontWeight: 600, color: C.muted },
  row: { display: "flex", alignItems: "center", gap: 8, padding: "5px 6px", borderRadius: R.control, cursor: "pointer",
         fontSize: 13, color: C.text },
  indented: { paddingLeft: 26 },
  pick: { background: "none", border: "none", fontFamily: "inherit", textAlign: "left", width: "100%" },
  firstMatch: { background: C.raised },
  check: { margin: 0, flex: "none", cursor: "pointer" },
  label: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  empty: { padding: "8px 6px", fontSize: 13, color: C.muted }
};
