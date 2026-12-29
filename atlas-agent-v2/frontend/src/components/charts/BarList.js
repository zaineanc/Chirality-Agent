import React, { useState } from "react";
import { C, R } from "../../styles/theme";

// Ranked horizontal bars: one per item, longest first, the value and share at each bar's tip (one magnitude, so one
// hue). Hovering (or focusing) a row highlights it and shows a small card beside the pointer with its details, so the
// rows never move. items: [{ key, label, value, share, detail? (a line or a list of lines), muted?, onClick? }]; a muted
// item ("Other") shows its value and share without a bar; an item with onClick opens it (click or Enter), e.g. on the map
const CARD_W = 260;  // px: the card's width, for flipping it left of the pointer near the right edge

//   color: the bars' colour (default the subject colour)
//   shareOf: what a share is of, in the hover card ("of production"; "of wells", "of km" for counts and lengths)
//   labelWidth: the names column in px (else up to 32% of the row)
export default function BarList({ items, color = C.subject, formatValue, unit, shareOf = "of production", labelWidth }) {
  const [hover, setHover] = useState(null);   // { key, x, y } (x, y in the window, for the card)
  // Scaled to the named items: a catch-all "Other" (muted) can be larger than any of them, so it gets no bar
  const max = Math.max(1, ...items.filter(i => !i.muted).map(i => i.value));
  const pct = item => Math.max(0.5, (item.value / max) * 100);  // of the track, which leaves room for the label
  const at = hover && items.find(i => i.key === hover.key);
  // right of the pointer, else left of it, always inside the window
  let left = null;
  if (hover) {
    let cardX = hover.x + 16;
    if (hover.x + 16 + CARD_W > window.innerWidth) cardX = hover.x - 16 - CARD_W;
    left = Math.max(8, Math.min(window.innerWidth - CARD_W - 8, cardX));
  }
  let rowStyle = s.row;
  if (labelWidth) rowStyle = { ...s.row, gridTemplateColumns: `minmax(90px, ${labelWidth}px) 1fr` };
  return (
    <div style={s.wrap} role="list" onPointerLeave={() => setHover(null)}>
      {items.map(item => {
        // A row that opens its item does so on Enter too
        let onKeyDown;
        if (item.onClick) onKeyDown = e => { if (e.key === "Enter") item.onClick(); };
        // The value sits at the bar's tip, or at the start of a muted row (no bar)
        let valueLeft = `calc(${pct(item)}% + 8px)`;
        if (item.muted) valueLeft = 0;
        let shareDigits = 0;  // a share under 1% keeps a decimal
        if (item.share < 0.01) shareDigits = 1;
        return (
          <div key={item.key} role="listitem"
            style={{ ...rowStyle, ...(hover?.key === item.key && s.rowOn), ...(item.onClick && s.clickable) }}
            onPointerMove={e => setHover({ key: item.key, x: e.clientX, y: e.clientY })} tabIndex={0}
            onFocus={e => {
              const r = e.currentTarget.getBoundingClientRect();
              setHover({ key: item.key, x: r.left + r.width * 0.4, y: r.bottom });
            }}
            onBlur={() => setHover(null)}
            onClick={item.onClick || undefined} onKeyDown={onKeyDown}
            aria-label={`${item.label}: ${formatValue(item.value)} ${unit}, ${(item.share * 100).toFixed(0)}%`}>
            <span style={{ ...s.label, ...(item.muted && s.labelMuted) }}>{item.label}</span>
            <span style={s.track}>
              {!item.muted && <span style={{ ...s.bar, width: `${pct(item)}%`, background: color }} />}
              <span style={{ ...s.value, left: valueLeft }}>
                {formatValue(item.value)} <span style={s.share}>{(item.share * 100).toFixed(shareDigits)}%</span>
              </span>
            </span>
          </div>
        );
      })}
      {at && (
        <div role="tooltip" style={{ ...s.card, left, top: hover.y + 14 }}>
          <div style={s.cardTitle}>{at.label}</div>
          <div style={s.cardValue}>{formatValue(at.value)} {unit} · {(at.share * 100).toFixed(1)}% {shareOf}</div>
          {[].concat(at.detail || []).filter(Boolean).map(line => <div key={line} style={s.cardLine}>{line}</div>)}
          {at.onClick && <div style={s.cardHint}>Show on map</div>}
        </div>
      )}
    </div>
  );
}

const s = {
  wrap: { display: "flex", flexDirection: "column", gap: 2 },
  row: { display: "grid", gridTemplateColumns: "minmax(90px, 32%) 1fr", alignItems: "center", gap: 10, padding: "3px 4px",
         borderRadius: 4, position: "relative", outline: "none" },
  rowOn: { background: C.hover },
  clickable: { cursor: "pointer" },
  label: { fontSize: 13, color: C.text, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  labelMuted: { color: C.muted, fontStyle: "italic" },
  // The track stops 120px short of the row's end, so the value at the longest bar's tip always fits
  track: { position: "relative", height: 18, marginRight: 120, minWidth: 40 },
  // <= 24px thick (14 here), 4px rounded data end, square at the start (the baseline)
  bar: { position: "absolute", left: 0, top: 2, height: 14, borderRadius: "0 4px 4px 0" },
  value: { position: "absolute", top: 1, fontSize: 12, color: C.text, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" },
  share: { color: C.muted },
  // the card beside the pointer: fixed in the window (no panel can clip it), never in the pointer's way
  card: { position: "fixed", zIndex: 40, width: CARD_W, boxSizing: "border-box", padding: "8px 10px", pointerEvents: "none",
          background: C.raised, border: `1px solid ${C.line}`, borderRadius: R.control, boxShadow: C.shadowFloat,
          display: "flex", flexDirection: "column", gap: 3 },
  cardTitle: { fontSize: 13, fontWeight: 600, color: C.text },
  cardValue: { fontSize: 12, color: C.text, fontVariantNumeric: "tabular-nums" },
  cardLine: { fontSize: 12, color: C.textSoft },
  cardHint: { fontSize: 11, color: C.muted, marginTop: 2 }
};
