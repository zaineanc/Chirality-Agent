import React, { useRef, useState } from "react";
import { C, tint } from "../../styles/theme";
import { useChartFrame } from "./TimeSeriesChart";

// The range picker under the Data overview's charts: the whole series as a faint line, with a window over the months
// shown. Drag the window to move it, drag either handle to resize it, press anywhere outside it and drag to draw a new
// one (a click centres the window there). Once focused: ← → move it a month, Shift+← → move its end, Home / End jump
// to the start or the end of the data. onChange(first, last) gets indexes into `months`.
const HEIGHT = 46;
const PAD = 8;           // room for the handles at the ends
const HANDLE = 8;
const MIN_MONTHS = 2;
const KEY_STEP = { ArrowRight: 1, ArrowLeft: -1 };  // months an arrow key moves the window

export default function RangeBrush({ months, values, from, to, onChange }) {
  const { wrap, width } = useChartFrame(months, 160, 600);
  const dragRef = useRef(null);  // { mode: "move" | "start" | "end" | "new", at, from, to, moved } while dragging
  const [dragMode, setDragMode] = useState(null);  // for the cursor
  const svg = useRef(null);
  const n = months.length;
  const innerW = width - PAD * 2;
  // A single month sits in the middle
  const x = i => {
    if (n > 1) return PAD + (i / (n - 1)) * innerW;
    return PAD + innerW / 2;
  };
  const indexAt = clientX => {
    const box = svg.current.getBoundingClientRect();
    return Math.min(n - 1, Math.max(0, Math.round(((clientX - box.left - PAD) / innerW) * (n - 1))));
  };
  const set = (a, b) => {
    const lo = Math.max(0, Math.min(a, b)), hi = Math.min(n - 1, Math.max(a, b));
    if (hi - lo + 1 >= MIN_MONTHS && (lo !== from || hi !== to)) onChange(lo, hi);
  };

  const down = mode => e => {
    if (n < MIN_MONTHS) return;
    e.stopPropagation();
    svg.current.setPointerCapture?.(e.pointerId);
    dragRef.current = { mode, at: indexAt(e.clientX), from, to, moved: false };
    setDragMode(mode);
  };
  const move = e => {
    const drag = dragRef.current;
    if (!drag) return;
    const i = indexAt(e.clientX), d = i - drag.at;
    if (d) drag.moved = true;
    if (drag.mode === "move") {
      const shift = Math.max(-drag.from, Math.min(n - 1 - drag.to, d));
      set(drag.from + shift, drag.to + shift);
    } else if (drag.mode === "start") set(Math.min(i, drag.to - MIN_MONTHS + 1), drag.to);
    else if (drag.mode === "end") set(drag.from, Math.max(i, drag.from + MIN_MONTHS - 1));
    else if (drag.moved) set(drag.at, i);
  };
  const end = () => { dragRef.current = null; setDragMode(null); };
  const up = e => {
    const drag = dragRef.current;
    if (drag?.mode === "new" && !drag.moved) {  // a click outside the window: centre the window there
      const size = to - from, start = Math.max(0, Math.min(n - 1 - size, indexAt(e.clientX) - Math.floor(size / 2)));
      set(start, start + size);
    }
    end();
  };
  const onKey = e => {
    const step = KEY_STEP[e.key] || 0;
    if (step) {
      e.preventDefault();
      if (e.shiftKey) set(from, Math.max(from + MIN_MONTHS - 1, Math.min(n - 1, to + step)));
      else if (from + step >= 0 && to + step <= n - 1) set(from + step, to + step);
    } else if (e.key === "Home") { e.preventDefault(); set(0, to - from); }
    else if (e.key === "End") { e.preventDefault(); set(n - 1 - (to - from), n - 1); }
  };

  const nums = values.filter(v => v != null);
  let max = 1, min = 0;
  if (nums.length) {
    max = Math.max(...nums);
    min = Math.min(0, ...nums);
  }
  const y = v => 6 + (1 - (v - min) / (max - min || 1)) * (HEIGHT - 12);
  // The SVG path: "M" starts a stretch (the first value, or the first after a gap), "L" continues it
  let line = "";
  values.forEach((v, i) => {
    if (v == null) return;
    let command = "M";
    if (i > 0 && values[i - 1] != null) command = "L";
    line += `${command}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
  });
  const left = x(from), right = x(to);
  // Grabbing while the window is dragged; drawing a new window anywhere else
  let cursor = "crosshair", windowCursor = "grab";
  if (dragMode === "move") cursor = "grabbing";
  if (dragMode) windowCursor = "grabbing";
  let valueText = "no months";
  if (n) valueText = `${months[from]} to ${months[to]}`;

  return (
    <div ref={wrap} style={s.wrap}>
      <svg ref={svg} width={width} height={HEIGHT} style={{ display: "block", touchAction: "none", cursor }}
        onPointerDown={down("new")} onPointerMove={move} onPointerUp={up} onPointerCancel={end}
        role="slider" tabIndex={0} onKeyDown={onKey} aria-label="Months shown"
        aria-valuetext={valueText}
        aria-valuemin={0} aria-valuemax={Math.max(0, n - 1)} aria-valuenow={from}>
        <rect x={PAD} y={2} width={innerW} height={HEIGHT - 4} rx={8} fill={C.bg} />
        <path d={line} fill="none" stroke={C.muted} strokeWidth={1.25} opacity={0.7} />
        {/* the window: brighter, its line in the second colour, a handle at each end */}
        <rect x={left} y={2} width={Math.max(2, right - left)} height={HEIGHT - 4} rx={3} fill={tint(C.text, 10)}
          stroke={C.textSoft} style={{ cursor: windowCursor }} onPointerDown={down("move")} />
        <clipPath id="brush-window"><rect x={left} y={0} width={Math.max(2, right - left)} height={HEIGHT} /></clipPath>
        <path d={line} fill="none" stroke={C.subject} strokeWidth={1.5} clipPath="url(#brush-window)" pointerEvents="none" />
        {[["start", left], ["end", right]].map(([mode, at]) => (
          <g key={mode} data-handle={mode} style={{ cursor: "ew-resize" }} onPointerDown={down(mode)}>
            <rect x={at - HANDLE / 2} y={HEIGHT / 2 - 11} width={HANDLE} height={22} rx={4} fill={C.text} />
            <rect x={at - 12} y={0} width={24} height={HEIGHT} fill="transparent" />{/* an easier target than the grip */}
          </g>
        ))}
      </svg>
    </div>
  );
}

const s = { wrap: { flex: "1 1 240px", minWidth: 0 } };
