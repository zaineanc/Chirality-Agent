import React, { useEffect, useState } from "react";
import RangeSlider, { rangeText, short } from "../common/RangeSlider";
import { C, ui } from "../../styles/theme";

// Home's Filters: wells by the frac water disclosed for them (AB and BC; the details window's "Frac water": every job
// added up), as a range on a two-handle slider in m³. The stops are closer together at low volumes, where most wells
// are (AB P50 ~4k m³, BC ~15k); the far ends are open. Applied when a handle is let go, as "lo-hi" in m³ with either end
// open ("50000-" = 50k+), the form the backend's `water:lo-hi` takes (map_data.Has.water).
//   value / onChange: the range string or null (every well)
const STOPS = [0, 500, 1000, 2500, 5000, 10000, 20000, 30000, 50000, 75000, 100000];
const LAST = STOPS.length - 1;
const TICKS = [0, 2, 4, 6, 8, LAST];

function stopLabel(i) {
  if (i === LAST) return `${short(STOPS[LAST])}+`;
  return short(STOPS[i]);
}

// the stop nearest a value in m³ (fallback when the end is open)
function stopOf(value, fallback) {
  if (value === "" || value == null || Number.isNaN(Number(value))) return fallback;
  let k = 0;
  STOPS.forEach((v, i) => { if (Math.abs(v - Number(value)) < Math.abs(STOPS[k] - Number(value))) k = i; });
  return k;
}

function stopsOf(value) {
  if (!value) return [0, LAST];
  const [lo, hi] = value.split("-");
  return [stopOf(lo, 0), stopOf(hi, LAST)];
}

// [low stop, high stop] → "lo-hi" (an end at the slider's end is open), or null for the whole range
function valueOf(lo, hi) {
  let a = "", b = "";
  if (lo > 0) a = String(STOPS[lo]);
  if (hi < LAST) b = String(STOPS[hi]);
  if (!a && !b) return null;
  return `${a}-${b}`;
}

export default function WaterFilter({ value, onChange }) {
  const [range, setRange] = useState(stopsOf(value));
  useEffect(() => { setRange(stopsOf(value)); }, [value]);
  const [lo, hi] = range;
  const commit = () => {
    const next = valueOf(lo, hi);
    if (next !== value) onChange(next);
  };
  return (
    <>
      <div style={s.head}>
        <span style={s.value} aria-live="polite">{rangeText(lo, hi, LAST, stopLabel, "m³")}</span>
        {value && <button type="button" style={s.clear} onClick={() => onChange(null)}>Clear</button>}
      </div>
      <RangeSlider stops={STOPS} lo={lo} hi={hi} onMove={setRange} onCommit={commit} label="frac water"
        ticks={TICKS} stopLabel={stopLabel} />
    </>
  );
}

const s = {
  head: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 },
  value: { fontSize: 13, fontWeight: 600, color: C.text, fontVariantNumeric: "tabular-nums" },
  clear: { ...ui.linkBtn, fontSize: 12 }
};
