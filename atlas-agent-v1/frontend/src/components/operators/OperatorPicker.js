import React, { useState } from "react";
import Card from "../common/Card";
import { C, ui } from "../../styles/theme";

// Pick up to `max` target-list operators for the next report (default: the first high-priority ones)
export default function OperatorPicker({ operators, defaults, selected, onChange, max, disabled }) {
  const [filter, setFilter] = useState("");

  const toggle = name => onChange(
    selected.includes(name) ? selected.filter(n => n !== name) : selected.length < max ? [...selected, name] : selected);
  const shown = operators.filter(op => op.name.toLowerCase().includes(filter.toLowerCase()));

  return (
    <Card title="Operators" style={s.card}
      aside={<span style={{ ...s.count, ...(selected.length === max ? { color: C.gold } : {}) }}>{selected.length} / {max}</span>}
      info={`Pick up to ${max} operators from the target list for the next report. The default is the first ${max} high-priority rows. The list itself is business_context/target_operators.csv.`}>
      <div style={s.tools}>
        <input style={{ ...ui.input, flex: 1, minWidth: 0 }} placeholder="Search…" value={filter} aria-label="Search the target list"
          onChange={e => setFilter(e.target.value)} />
        <button type="button" style={ui.linkBtn} onClick={() => onChange(defaults)} disabled={disabled}>Default</button>
        <button type="button" style={ui.linkBtn} onClick={() => onChange([])} disabled={disabled}>Clear</button>
      </div>
      <div style={s.list}>
        {shown.map(op => {
          const checked = selected.includes(op.name);
          const full = !checked && selected.length >= max;
          return (
            <label key={op.name} style={{ ...s.item, ...(checked ? s.itemOn : {}), opacity: full ? 0.45 : 1 }}>
              <input type="checkbox" checked={checked} disabled={full || disabled} onChange={() => toggle(op.name)} />
              <span style={s.name}>{op.name}</span>
              {op.priority === "high" && <span style={s.high}>High</span>}
            </label>
          );
        })}
        {shown.length === 0 && <div style={ui.muted}>No match</div>}
      </div>
    </Card>
  );
}

const s = {
  card: { display: "flex", flexDirection: "column" },
  count: { fontSize: 14, fontWeight: 700, color: C.text },
  tools: { display: "flex", alignItems: "center", gap: 12, marginBottom: 10 },
  list: { display: "flex", flexDirection: "column", gap: 4, maxHeight: 300, overflowY: "auto", paddingRight: 4 },
  item: {
    display: "flex", alignItems: "center", gap: 8, background: C.header, border: `1px solid ${C.border}`,
    borderRadius: 2, padding: "6px 10px", fontSize: 14, color: C.textSoft, cursor: "pointer"
  },
  itemOn: { border: `1px solid ${C.gold}`, color: C.text },
  name: { flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  high: { fontSize: 10, color: C.gold, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.08em" }
};
