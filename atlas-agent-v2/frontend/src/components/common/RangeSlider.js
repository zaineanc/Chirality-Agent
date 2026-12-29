import React from "react";
import { C } from "../../styles/theme";

// A two-handle slider over fixed stops (the map's Production and Frac water filters): the handles move between stop
// indexes; the far left and far right ends stand for open ends ("any"). The parent keeps [lo, hi] while the handles move
// (onMove) and applies the range when one is let go (onCommit). The handles never pass each other; they may meet.
//   stops: the values, low to high; lo / hi: stop indexes; label: what the handles set ("rate" → "Minimum rate");
//   ticks: the stop indexes labelled under the track; stopLabel(i): a stop's text
export default function RangeSlider({ stops, lo, hi, onMove, onCommit, label, ticks, stopLabel }) {
  const last = stops.length - 1;
  const pct = i => `${(i / last) * 100}%`;
  // the low handle sits on top when both are at the right end, so it can still be dragged back
  let loLayer = 3;
  if (lo === last) loLayer = 5;
  return (
    <>
      <div style={s.slider} className="rate-slider">
        <div style={s.track} />
        <div style={{ ...s.fill, left: pct(lo), width: `calc(${pct(hi)} - ${pct(lo)})` }} />
        <input type="range" min={0} max={last} step={1} value={lo} aria-label={`Minimum ${label}`}
          aria-valuetext={stopLabel(lo)} style={{ ...s.input, zIndex: loLayer }}
          onChange={e => onMove([Math.min(Number(e.target.value), hi), hi])}
          onPointerUp={onCommit} onKeyUp={onCommit} onBlur={onCommit} />
        <input type="range" min={0} max={last} step={1} value={hi} aria-label={`Maximum ${label}`}
          aria-valuetext={stopLabel(hi)} style={{ ...s.input, zIndex: 4 }}
          onChange={e => onMove([lo, Math.max(Number(e.target.value), lo)])}
          onPointerUp={onCommit} onKeyUp={onCommit} onBlur={onCommit} />
      </div>
      <div style={s.ticks} aria-hidden="true">
        {ticks.map(i => {
          let place = { ...s.tick, left: pct(i) };
          if (i === last) place = { ...s.tick, ...s.tickLast };  // the last label ends at the track's end
          return <span key={i} style={place}>{stopLabel(i)}</span>;
        })}
      </div>
    </>
  );
}

// a number in few characters: "750", "1.5k", "150k"
export function short(v) {
  if (v < 1000) return v.toLocaleString();
  return `${(v / 1000).toLocaleString()}k`;
}

// the range as words: "Any", "500+", "< 1k", "500 – 1k" (unit after, when given)
export function rangeText(lo, hi, last, stopLabel, unit = "") {
  let text = `${stopLabel(lo)} – ${stopLabel(hi)}`;
  if (lo === 0 && hi === last) return "Any";
  if (hi === last) text = `${stopLabel(lo)}+`;
  else if (lo === 0) text = `< ${stopLabel(hi)}`;
  if (unit) return `${text} ${unit}`;
  return text;
}

const THUMB = 16;
const s = {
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
  tickLast: { left: "auto", right: -THUMB / 2, transform: "none" }
};
