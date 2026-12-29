import React from "react";
import { C, ui } from "../../styles/theme";

// Every page's filter bar, the Operators page's: under the title band, each control with its label above, the page's
// buttons at the right end, a rule under it. `edge`: the bar across the page's top (Operators and Benchmarks on a phone
// or with nothing to show yet) instead of inside the page's window. On a phone the labels hide and the controls stack
// (global.css .data-filters).
export function FilterBar({ children, actions, edge = false, label = "Filters", className = "" }) {
  let bar = s.bar, inner = s.inner, place = "filter-bar-in";
  if (edge) {
    place = "";
    bar = s.barEdge;
    inner = s.innerEdge;
  }
  return (
    <div className={`data-filters ${place} ${className}`} style={bar} role="region" aria-label={label}>
      <div style={inner}>
        {children}
        {actions && <div style={s.actions}>{actions}</div>}
      </div>
    </div>
  );
}

// One control with its label above (the label hides on a phone)
export function Filter({ label, children, className }) {
  return (
    <div className={className} style={s.control}>
      <span className="filter-label" style={ui.label}>{label}</span>
      <div style={s.row}>{children}</div>
    </div>
  );
}

const s = {
  bar: { borderBottom: `1px solid ${C.line}`, flex: "none" },
  inner: { padding: "0 0 12px", display: "flex", flexWrap: "wrap", gap: "8px 24px", alignItems: "flex-end" },
  barEdge: { background: C.bg, borderBottom: `1px solid ${C.line}`, flex: "none" },
  innerEdge: { padding: "8px 24px 10px", display: "flex", flexWrap: "wrap", gap: "8px 24px", alignItems: "flex-end" },
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  row: { display: "flex", alignItems: "center", gap: 6, minWidth: 0 },
  actions: { marginLeft: "auto", display: "flex", alignItems: "center", gap: 14, minWidth: 0 }
};
