import React from "react";
import { C, FONT, FONT_DISPLAY } from "../../styles/theme";

// The Atlas mark ("Horizon", chosen 2026-11-19): the land as one line with a single peak, and a gold sun rising to the
// east over the prairie, as on the sign-in screen. No container: open strokes on a 40 × 32 grid (wider than tall),
// stroke 3.4 with round joins, the sun a gold disc of radius 3.6. Ink follows the theme (C.text); gold is the mark's only
// colour (C.brand). The view is cropped to the drawing (y 3–28), so the mark centres on the wordmark; `size` is the
// mark's height in px, its width 1.6 × that.
export function Mark({ size = 22 }) {
  return (
    <svg viewBox="0 3 40 25" width={size * 1.6} height={size} aria-hidden="true" focusable="false"
      style={{ flex: "none", display: "block" }}>
      <path d="M2 25 H13 L20 13 L27 25 H38" fill="none" stroke={C.text} strokeWidth="3.4" strokeLinejoin="round"
        strokeLinecap="round" />
      <circle cx="31" cy="9" r="3.6" fill={C.brand} />
    </svg>
  );
}

// The lockup: the mark at about 1.3× the wordmark's cap height, then ATLAS in the condensed face; "by Chirality
// Research" under it where there is room (sign-in, the loading screen), never in the top bar
// (the mark centres on ATLAS alone; the byline starts under the word)
export default function Logo({ size = 22, fontSize = 18, byline = false }) {
  return (
    <span style={s.lock} aria-label="Atlas" role="img">
      <span style={s.row}>
        <Mark size={size} />
        <span style={{ ...s.word, fontSize }}>ATLAS</span>
      </span>
      {byline && <span style={{ ...s.by, marginLeft: size * 1.6 + GAP }}>by Chirality Research</span>}
    </span>
  );
}

const GAP = 8;   // px between the mark and the word
const s = {
  lock: { display: "inline-flex", flexDirection: "column" },
  row: { display: "inline-flex", alignItems: "center", gap: GAP },
  word: { fontFamily: FONT_DISPLAY, fontWeight: 700, letterSpacing: "0.06em", color: C.text, lineHeight: 1 },
  by: { fontFamily: FONT, fontSize: 12, fontWeight: 500, color: C.muted, marginTop: 6 }
};
