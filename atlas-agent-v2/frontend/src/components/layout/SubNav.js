import React from "react";
import { C } from "../../styles/theme";
import { styleIf } from "../../styles/theme";

// A page's sub navigation: one row of tabs under its header (each a section that fills the page below it), with an
// optional `aside` at the right end (the open section's actions, e.g. its CSV). Scrolls sideways when it doesn't fit.
//   items: [[key, label]]; value: the key shown; onChange(key)
export default function SubNav({ items, value, onChange, aside = null, label = "Sections" }) {
  return (
    <div style={s.bar}>
      <div role="tablist" aria-label={label} style={s.tabs} className="sub-nav">
        {items.map(([key, text]) => (
          <button key={key} type="button" role="tab" aria-selected={value === key}
            style={styleIf(s.tab, value === key, s.tabOn)} onClick={() => onChange(key)}>{text}</button>
        ))}
      </div>
      {aside && <div style={s.aside}>{aside}</div>}
    </div>
  );
}

const s = {
  bar: { display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 12,
         borderBottom: `1px solid ${C.line}`, flex: "none" },
  tabs: { display: "flex", gap: "0 4px", overflowX: "auto", scrollbarWidth: "none", minWidth: 0 },
  tab: { background: "none", border: "none", borderBottom: "2px solid transparent", color: C.muted, cursor: "pointer",
         fontFamily: "inherit", fontSize: 14, padding: "6px 12px 8px", whiteSpace: "nowrap", marginBottom: -1 },
  tabOn: { color: C.text, borderBottom: `2px solid ${C.text}`, fontWeight: 600 },
  aside: { display: "flex", alignItems: "center", gap: 12, paddingBottom: 6, flex: "none" }
};
