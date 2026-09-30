import React, { useState } from "react";
import Card from "../common/Card";
import { C, ui } from "../../styles/theme";

// Pick up to `max` target-list operators for the next report (default: the first high-priority ones)
export default function OperatorPicker({ operators, defaults, selected, onChange, max, disabled }) {
  const [filter, setFilter] = useState("");

  const toggle = name => onChange(
    selected.includes(name) ? selected.filter(n => n !== name) : selected.length < max ? [...selected, name] : selected);

  const tools = (
    <div style={s.tools}>
      <input style={ui.input} placeholder="Search the target list…" value={filter}
        onChange={e => setFilter(e.target.value)} />
      <button style={ui.linkBtn} onClick={() => onChange(defaults)}>Reset to default</button>
      <button style={ui.linkBtn} onClick={() => onChange([])}>Clear</button>
    </div>
  );

  return (
    <Card title={`Operators · ${selected.length} / ${max} selected`} aside={tools}>
      <div style={s.list}>
        {operators
          .filter(op => op.name.toLowerCase().includes(filter.toLowerCase()))
          .map(op => {
            const checked = selected.includes(op.name);
            const full = !checked && selected.length >= max;
            return (
              <label key={op.name} style={{ ...s.item, ...(checked ? s.itemOn : {}), opacity: full ? 0.45 : 1 }}>
                <input type="checkbox" checked={checked} disabled={full || disabled} onChange={() => toggle(op.name)} />
                <span style={s.name}>{op.name}</span>
                <span style={{ ...s.priority, ...(op.priority === "high" ? s.priorityHigh : {}) }}>{op.priority}</span>
              </label>
            );
          })}
      </div>
    </Card>
  );
}

const s = {
  tools: { display: "flex", alignItems: "center", gap: 14, marginBottom: 10, flexWrap: "wrap" },
  list: {
    display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 6,
    maxHeight: 280, overflowY: "auto", paddingRight: 4
  },
  item: {
    display: "flex", alignItems: "center", gap: 8, background: C.header, border: `1px solid ${C.border}`,
    borderRadius: 2, padding: "6px 10px", fontSize: 14, color: C.textSoft, cursor: "pointer"
  },
  itemOn: { borderColor: C.gold, color: C.text },
  name: { flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  priority: { fontSize: 11, color: C.muted, textTransform: "uppercase", letterSpacing: "0.06em" },
  priorityHigh: { color: C.gold, fontWeight: 700 }
};
