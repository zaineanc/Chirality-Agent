import React from "react";
import { sortedTargets } from "../../utils/targets";
import { C, ui } from "../../styles/theme";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Icon from "./Icon";
import OperatorLogo from "./OperatorLogo";

// The operator dropdown of the Data overview, Incidents and Acquisitions pages: the target list A–Z ("All operators"
// first when `all`), with ‹ › to step to the previous / next operator. value = a target's name ("" = All operators).
// inline: no label above and a shorter select, so it sits in a page's title band without making it taller
export default function OperatorSelect({ targets, value, onChange, all = false, labelClassName, style, inline = false }) {
  let names = sortedTargets(targets).map(t => t.name);
  if (all) names = ["", ...names];
  const at = names.indexOf(value);
  const step = d => {
    const next = names[at + d];
    if (next !== undefined) onChange(next);
  };
  const arrow = (d, label) => {
    const off = at < 0 || names[at + d] === undefined;
    let look = s.step;
    let title = names[at + d] || "All operators";  // the operator it steps to ("" = All operators)
    if (off) {
      look = { ...s.step, ...s.off };
      title = undefined;
    }
    let icon = ChevronRight;
    if (d < 0) icon = ChevronLeft;
    return (
      <button type="button" style={look} disabled={off} onClick={() => step(d)}
        aria-label={label} title={title}><Icon as={icon} /></button>
    );
  };
  let selectStyle = s.select;
  if (inline) selectStyle = { ...s.select, ...s.selectInline };
  return (
    <div style={{ ...s.control, ...style }} role="group" aria-label="Choose an operator">
      {!inline && <span className={labelClassName} style={ui.label}>Operator</span>}
      <span style={s.row}>
        {arrow(-1, "Previous operator")}
        {value && <OperatorLogo name={value} size={22} />}
        <select style={selectStyle} value={value} onChange={e => onChange(e.target.value)} aria-label="Operator">
          {all && <option value="">All</option>}
          {names.filter(Boolean).map(n => <option key={n} value={n}>{n}</option>)}
        </select>
        {arrow(1, "Next operator")}
      </span>
    </div>
  );
}

const s = {
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0, maxWidth: "100%" },
  row: { display: "flex", alignItems: "stretch", gap: 4, minWidth: 0 },
  // capped: a native select is as wide as its longest name (Snapshot's and Land Sales' lists hold long ones)
  select: { ...ui.input, minWidth: 240, maxWidth: "min(100%, 420px)", flex: "1 1 auto", padding: "6px 10px" },
  selectInline: { padding: "3px 10px", fontSize: 13, width: 280, minWidth: 0 },  // not the longest name's width: fits a phone band
  step: {
    background: C.raised, color: C.textSoft, border: `1px solid ${C.line}`, borderRadius: 2, padding: "0 10px", fontFamily: "inherit",
    fontSize: 16, fontWeight: 600, cursor: "pointer", flex: "none"
  },
  off: { color: C.muted, opacity: 0.45, cursor: "default" }
};
