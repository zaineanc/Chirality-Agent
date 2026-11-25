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

// The lockup: the mark at about 1.3× the wordmark's cap height, then ATLAS in the condensed face; under the word,
// `byline` true = "by Chirality Research" in text (sign-in, the loading screen), "logo" = "by" and Chirality's own
// logo (the top bar, user 2026-11-25: "Atlas by Chirality"). The mark centres on ATLAS alone; the byline starts under
// the word.
export default function Logo({ size = 22, fontSize = 18, byline = false }) {
  const indent = size * 1.6 + GAP;
  return (
    <span style={s.lock} aria-label="Atlas" role="img">
      <span style={s.row}>
        <Mark size={size} />
        <span style={{ ...s.word, fontSize }}>ATLAS</span>
      </span>
      {byline === true && <span style={{ ...s.by, marginLeft: indent }}>by Chirality Research</span>}
      {byline === "logo" && (
        <span style={{ ...s.byLogo, marginLeft: indent }}>
          by
          <img src={`${process.env.PUBLIC_URL}/chirality-logo-white.gif`} alt="Chirality Research" style={s.company} />
        </span>
      )}
    </span>
  );
}

const GAP = 8;   // px between the mark and the word
const s = {
  lock: { display: "inline-flex", flexDirection: "column" },
  row: { display: "inline-flex", alignItems: "center", gap: GAP },
  word: { fontFamily: FONT_DISPLAY, fontWeight: 700, letterSpacing: "0.06em", color: C.text, lineHeight: 1 },
  by: { fontFamily: FONT, fontSize: 12, fontWeight: 500, color: C.muted, marginTop: 6 },
  byLogo: { display: "inline-flex", alignItems: "center", gap: 5, fontFamily: FONT, fontSize: 12, fontWeight: 500,
            color: C.muted, marginTop: 4, lineHeight: 1 },
  // the logo is white artwork: the theme's --company-logo filter darkens it on a light ground
  company: { height: 15, display: "block", opacity: 0.85, filter: "var(--company-logo)" }
};
