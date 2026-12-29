import React from "react";
import InfoTip from "../common/InfoTip";
import { ui, styleIf } from "../../styles/theme";

// Home's Filters: wells by the frac water disclosed for them (AB and BC; the details window's "Frac water"), one band
// at a time; a second click clears it. value / onChange: "lo-hi" in m³ (either end open) or null.
const BANDS = [["-1000", "< 1k"], ["1000-5000", "1–5k"], ["5000-20000", "5–20k"], ["20000-50000", "20–50k"],
               ["50000-", "50k+"]];

export default function WaterFilter({ value, onChange }) {
  const pick = band => {
    if (band === value) onChange(null);
    else onChange(band);
  };
  return (
    <div style={s.row} role="group" aria-label="Frac water">
      {BANDS.map(([band, label]) => (
        <button key={band} type="button" aria-pressed={band === value} onClick={() => pick(band)}
          style={styleIf(ui.chip, band === value, ui.chipOn)}>{label}</button>
      ))}
      <InfoTip label="Frac water filter">
        m³ of frac water disclosed for the well, every job added up (AER and BCER disclosures). Saskatchewan files none.
      </InfoTip>
    </div>
  );
}

const s = {
  row: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }
};
