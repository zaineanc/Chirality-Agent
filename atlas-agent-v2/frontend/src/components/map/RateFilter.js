import React, { useEffect, useState } from "react";
import RangeSlider, { rangeText, short } from "../common/RangeSlider";
import { C, ui, styleIf } from "../../styles/theme";
import { BOE_D, DAYS_PER_MONTH } from "../../utils/rate";

// Home's Filters: the wells' 12-month average rate as a range on a two-handle slider, and Top N (the N best wells by
// that rate among what the other filters keep). The slider shows the map's production rate (Layers' Daily / Monthly:
// avg boe/d, or boe/mo = the average month) and moves in that unit's STOPS (closer together at low rates, where most
// wells are); its far left and far right ends are open ("any"). The range is applied when a handle is let go, always
// in avg boe/d (a month's figure ÷ the average month's days), as "lo-hi" with either end open ("1000-" = 1,000+), the
// form the backend takes (map_data._rate_range).
// The unit switch (avg boe/d | boe/mo) sets the map's Daily / Monthly too, so the slider and the map always agree.
//   rate / onRate: the range string (avg boe/d) or null; top / onTop: N or null; perMonth: the map shows boe/mo;
//   onUnit("day" | "month"): switch the unit (left out when not given)
const STOPS = {
  day: [0, 50, 100, 250, 500, 750, 1000, 1500, 2000, 3000, 5000],
  month: [0, 1500, 3000, 7500, 15000, 22500, 30000, 45000, 60000, 90000, 150000]
};
const LAST = STOPS.day.length - 1;
const TOPS = [10, 25, 100];
const UNITS = [["day", BOE_D], ["month", "boe/mo"]];

// a stop's label ("1.5k"; the last one open-ended: "5k+")
function stopLabel(stops, i) {
  if (i === LAST) return `${short(stops[LAST])}+`;
  return short(stops[i]);
}

// a rate in the slider's unit ↔ avg boe/d (the backend's unit)
function toDay(v, perMonth) {
  if (perMonth) return v / DAYS_PER_MONTH;
  return v;
}
function fromDay(v, perMonth) {
  if (perMonth) return v * DAYS_PER_MONTH;
  return v;
}

// the stop nearest a value in avg boe/d (a range set in the other unit lands on this unit's closest step)
function stopOf(stops, value, fallback, perMonth) {
  if (value === "" || value == null || Number.isNaN(Number(value))) return fallback;
  const v = fromDay(Number(value), perMonth);
  let k = 0;
  stops.forEach((s, i) => { if (Math.abs(s - v) < Math.abs(stops[k] - v)) k = i; });
  return k;
}

// "lo-hi" → [low stop, high stop]; open ends are the slider's ends
function stopsOf(stops, rate, perMonth) {
  if (!rate) return [0, LAST];
  const [lo, hi] = rate.split("-");
  return [stopOf(stops, lo, 0, perMonth), stopOf(stops, hi, LAST, perMonth)];
}

// a stop as the backend's avg boe/d ("49.28" for 1,500 boe/mo)
function dayText(stops, i, perMonth) {
  return String(Number(toDay(stops[i], perMonth).toFixed(2)));
}

// [low stop, high stop] → "lo-hi" in avg boe/d (an end at the slider's end is open), or null for the whole range
function rateOf(stops, lo, hi, perMonth) {
  let a = "", b = "";
  if (lo > 0) a = dayText(stops, lo, perMonth);
  if (hi < LAST) b = dayText(stops, hi, perMonth);
  if (!a && !b) return null;
  return `${a}-${b}`;
}

export default function RateFilter({ rate, onRate, top, onTop, perMonth = false, onUnit = null }) {
  let stops = STOPS.day;
  if (perMonth) stops = STOPS.month;
  const [range, setRange] = useState(stopsOf(stops, rate, perMonth));  // follows the handles while they move
  useEffect(() => { setRange(stopsOf(stops, rate, perMonth)); }, [rate, perMonth]);  // eslint-disable-line react-hooks/exhaustive-deps
  const [lo, hi] = range;
  const commit = () => {
    const next = rateOf(stops, lo, hi, perMonth);
    if (next !== rate) onRate(next);
  };
  const toggleTop = n => {
    if (top === n) onTop(null);
    else onTop(n);
  };
  const label = i => stopLabel(stops, i);
  let unit = BOE_D;
  if (perMonth) unit = "boe/mo";
  return (
    <>
      <div style={s.head}>
        <span style={s.value} aria-live="polite">{rangeText(lo, hi, LAST, label, unit)}</span>
        <span style={s.headEnd}>
          {rate && <button type="button" style={s.clear} onClick={() => onRate(null)}>Clear</button>}
          {onUnit && (
            <span style={s.units} role="group" aria-label="Rate unit">
              {UNITS.map(([key, label]) => {
                const on = (key === "month") === perMonth;
                return (
                  <button key={key} type="button" aria-pressed={on} style={styleIf(s.unit, on, ui.chipOn)}
                    onClick={() => { if (!on) onUnit(key); }}>{label}</button>
                );
              })}
            </span>
          )}
        </span>
      </div>
      <RangeSlider stops={stops} lo={lo} hi={hi} onMove={setRange} onCommit={commit} label="rate"
        ticks={[0, 2, 4, 6, 8, LAST]} stopLabel={label} />
      <div style={s.topRow} role="group" aria-label="Top wells">
        <span style={s.topLabel}>Top</span>
        {TOPS.map(n => (
          <button key={n} type="button" aria-pressed={top === n} style={styleIf(s.chip, top === n, ui.chipOn)}
            onClick={() => toggleTop(n)}>{n}</button>
        ))}
      </div>
    </>
  );
}

const s = {
  head: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 },
  value: { fontSize: 13, fontWeight: 600, color: C.text, fontVariantNumeric: "tabular-nums" },
  clear: { ...ui.linkBtn, fontSize: 12 },
  headEnd: { display: "flex", alignItems: "center", gap: 8 },
  units: { display: "flex", gap: 4 },
  unit: { ...ui.chip, padding: "1px 7px", fontSize: 11 },
  chip: { ...ui.chip, padding: "3px 10px" },
  topRow: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6, marginTop: 4 },
  topLabel: { fontSize: 12, color: C.muted, marginRight: 2 }
};
