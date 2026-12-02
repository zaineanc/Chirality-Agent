import React from "react";
import InfoTip from "../common/InfoTip";
import { ui, styleIf } from "../../styles/theme";

// The kinds of data a well can be filtered by (backend map_data.HAS_KINDS): ticking several keeps the wells that have
// every one. Drilling and casing come from BCER only, so they are left out when an AB or SK map is shown.
const KINDS = [
  { key: "files", label: "Files" },
  { key: "drilling", label: "Drilling", bcOnly: true },
  { key: "frac", label: "Frac" },
  { key: "casing", label: "Casing", bcOnly: true }
];

const HELP = "Wells with every kind ticked. Files: shared files you can see. Drilling, Casing: BCER drilling records. "
  + "Frac: a frac disclosure (water, proppant, chemicals) or BC frac stages.";

// value: the kinds ticked (null = no filter); onChange gets the new list, null when the last one is unticked
export default function DataFilter({ value, onChange, province }) {
  const on = new Set(value || []);
  const kinds = KINDS.filter(k => !k.bcOnly || !province || province === "BC");
  const toggle = key => {
    const next = new Set(on);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    // in the backend's order, so the same ticks always make the same request
    const list = KINDS.map(k => k.key).filter(k => next.has(k));
    if (list.length) onChange(list);
    else onChange(null);
  };
  return (
    <div style={s.row} role="group" aria-label="Data">
      {kinds.map(k => (
        <button key={k.key} type="button" aria-pressed={on.has(k.key)} onClick={() => toggle(k.key)}
          style={styleIf(ui.chip, on.has(k.key), ui.chipOn)}>{k.label}</button>
      ))}
      <InfoTip label="Data filter">{HELP}</InfoTip>
    </div>
  );
}

const s = {
  row: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }
};
