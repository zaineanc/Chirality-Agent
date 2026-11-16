import React from "react";
import { sortedTargets } from "../../utils/targets";
import { C, ui } from "../../styles/theme";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Icon from "./Icon";

// The operator dropdown of the Data overview, Incidents and Acquisitions pages: the target list A–Z ("All operators"
// first when `all`), with ‹ › to step to the previous / next operator. value = a target's name ("" = All operators).
export default function OperatorSelect({ targets, value, onChange, all = false, labelClassName, style }) {
  const names = [...(all ? [""] : []), ...sortedTargets(targets).map(t => t.name)];
  const at = names.indexOf(value);
  const step = d => {
    const next = names[at + d];
    if (next !== undefined) onChange(next);
  };
  const arrow = (d, label) => {
    const off = at < 0 || names[at + d] === undefined;
    return (
      <button type="button" style={{ ...s.step, ...(off ? s.off : {}) }} disabled={off} onClick={() => step(d)}
        aria-label={label} title={off ? undefined : names[at + d] || "All operators"}><Icon as={d < 0 ? ChevronLeft : ChevronRight} /></button>
    );
  };
  return (
    <div style={{ ...s.control, ...style }} role="group" aria-label="Choose an operator">
      <span className={labelClassName} style={ui.label}>Operator</span>
      <span style={s.row}>
        {arrow(-1, "Previous operator")}
        <select style={s.select} value={value} onChange={e => onChange(e.target.value)} aria-label="Operator">
          {all && <option value="">All</option>}
          {names.filter(Boolean).map(n => <option key={n} value={n}>{n}</option>)}
        </select>
        {arrow(1, "Next operator")}
      </span>
    </div>
  );
}

const s = {
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  row: { display: "flex", alignItems: "stretch", gap: 4, minWidth: 0 },
  select: { ...ui.input, minWidth: 240, maxWidth: "100%", flex: "1 1 auto", padding: "6px 10px" },
  step: {
    background: C.raised, color: C.textSoft, border: `1px solid ${C.line}`, borderRadius: 4, padding: "0 10px", fontFamily: "inherit",
    fontSize: 16, fontWeight: 600, cursor: "pointer", flex: "none"
  },
  off: { color: C.muted, opacity: 0.45, cursor: "default" }
};
