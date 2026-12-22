import React from "react";
import { ui, styleIf } from "../../styles/theme";

// A row of toggle buttons, one picked: options [[key, text]]. The research pages use the full size; `compact` is the
// smaller set in the Benchmarks, Snapshot, Transfers and Compare bars, where `scroll` keeps them on one line,
// scrolling sideways (phone).
export default function Chips({ options, value, onChange, label, compact = false, scroll = false }) {
  let groupStyle = s.chips;
  let chipStyle = s.chip;
  if (compact) {
    groupStyle = s.chipsCompact;
    chipStyle = s.chipCompact;
    if (scroll) groupStyle = s.chipsScroll;
  }
  return (
    <div style={groupStyle} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={String(key)} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          style={styleIf(chipStyle, value === key, s.chipOn)}>{text}</button>
      ))}
    </div>
  );
}

const s = {
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  chip: { ...ui.chip, padding: "4px 11px", flex: "none" },
  chipsCompact: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 5 },
  chipsScroll: { display: "flex", alignItems: "center", gap: 5, overflowX: "auto", flex: "1 1 100%", minWidth: 0,
                 scrollbarWidth: "none" },
  chipCompact: { ...ui.chip, padding: "3px 10px", fontSize: 12.5 },
  chipOn: { ...ui.chipOn, fontWeight: 600 }
};
