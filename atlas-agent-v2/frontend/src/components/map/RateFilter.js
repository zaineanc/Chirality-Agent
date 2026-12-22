import React, { useEffect, useState } from "react";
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

// a stop in few characters: "750", "1.5k", "150k"
function short(v) {
  if (v < 1000) return v.toLocaleString();
  return `${(v / 1000).toLocaleString()}k`;
}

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

// the range as words above the slider: "Any", "500+", "< 1k", "500 – 1k"
function rangeText(stops, lo, hi) {
  if (lo === 0 && hi === LAST) return "Any";
  if (hi === LAST) return `${stopLabel(stops, lo)}+`;
  if (lo === 0) return `< ${stopLabel(stops, hi)}`;
  return `${stopLabel(stops, lo)} – ${stopLabel(stops, hi)}`;
}

export default function RateFilter({ rate, onRate, top, onTop, perMonth = false, onUnit = null }) {
  let stops = STOPS.day;
  if (perMonth) stops = STOPS.month;
  const [range, setRange] = useState(stopsOf(stops, rate, perMonth));  // follows the handles while they move
  useEffect(() => { setRange(stopsOf(stops, rate, perMonth)); }, [rate, perMonth]);  // eslint-disable-line react-hooks/exhaustive-deps
  const [lo, hi] = range;
  // a handle never passes the other (they may meet: a range of one step)
  const moveLo = v => setRange([Math.min(v, hi), hi]);
  const moveHi = v => setRange([lo, Math.max(v, lo)]);
  const commit = () => {
    const next = rateOf(stops, lo, hi, perMonth);
    if (next !== rate) onRate(next);
  };
  const toggleTop = n => {
    if (top === n) onTop(null);
    else onTop(n);
  };
  const pct = i => `${(i / LAST) * 100}%`;
  // the low handle sits on top when both are at the right end, so it can still be dragged back
  let loLayer = 3;
  if (lo === LAST) loLayer = 5;
  return (
    <>
      <div style={s.head}>
        <span style={s.value} aria-live="polite">{rangeText(stops, lo, hi)}</span>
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
      <div style={s.slider} className="rate-slider">
        <div style={s.track} />
        <div style={{ ...s.fill, left: pct(lo), width: `calc(${pct(hi)} - ${pct(lo)})` }} />
        <input type="range" min={0} max={LAST} step={1} value={lo} aria-label="Minimum rate"
          aria-valuetext={stopLabel(stops, lo)} style={{ ...s.input, zIndex: loLayer }}
          onChange={e => moveLo(Number(e.target.value))} onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
        <input type="range" min={0} max={LAST} step={1} value={hi} aria-label="Maximum rate"
          aria-valuetext={stopLabel(stops, hi)} style={{ ...s.input, zIndex: 4 }}
          onChange={e => moveHi(Number(e.target.value))} onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
      </div>
      <div style={s.ticks} aria-hidden="true">
        {[0, 2, 4, 6, 8, LAST].map(i => <span key={i} style={{ ...s.tick, left: pct(i) }}>{stopLabel(stops, i)}</span>)}
      </div>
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

const THUMB = 16;
const s = {
  head: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 },
  value: { fontSize: 13, fontWeight: 600, color: C.text, fontVariantNumeric: "tabular-nums" },
  clear: { ...ui.linkBtn, fontSize: 12 },
  headEnd: { display: "flex", alignItems: "center", gap: 8 },
  units: { display: "flex", gap: 4 },
  unit: { ...ui.chip, padding: "1px 7px", fontSize: 11 },
  // the two range inputs lie on one track; only their thumbs take the pointer (global.css .rate-slider)
  slider: { position: "relative", height: THUMB + 4, margin: `0 ${THUMB / 2}px` },
  track: { position: "absolute", left: 0, right: 0, top: "50%", height: 4, marginTop: -2, borderRadius: 2,
           background: C.line },
  fill: { position: "absolute", top: "50%", height: 4, marginTop: -2, borderRadius: 2, background: C.text },
  input: { position: "absolute", left: -THUMB / 2, width: `calc(100% + ${THUMB}px)`, top: 0, height: "100%", margin: 0,
           background: "transparent", pointerEvents: "none", appearance: "none", WebkitAppearance: "none" },
  ticks: { position: "relative", height: 14, margin: `0 ${THUMB / 2}px` },
  tick: { position: "absolute", transform: "translateX(-50%)", fontSize: 11, color: C.muted, whiteSpace: "nowrap",
          fontVariantNumeric: "tabular-nums" },
  chip: { ...ui.chip, padding: "3px 10px" },
  topRow: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6, marginTop: 4 },
  topLabel: { fontSize: 12, color: C.muted, marginRight: 2 }
};
