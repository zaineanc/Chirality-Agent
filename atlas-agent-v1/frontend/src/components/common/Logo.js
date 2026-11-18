import React, { useId } from "react";
import { C, FONT, FONT_DISPLAY } from "../../styles/theme";

// The Atlas mark ("Landing", the Atlas Design Kit): a horizontal well's build curve cut out of an ink tile, the lateral
// turning gold and running off the edge. Drawn on a 32-unit grid (tile corner 7, stroke 4, bend radius 8). `cut` is the
// colour of the ground the mark sits on, so the bend reads as cut out of the tile.
export function Mark({ size = 22, cut = C.bg }) {
  const id = `atlas-tile-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  return (
    <svg viewBox="0 0 32 32" width={size} height={size} aria-hidden="true" focusable="false" style={{ flex: "none", display: "block" }}>
      <defs><clipPath id={id}><rect x="1" y="1" width="30" height="30" rx="7" /></clipPath></defs>
      <rect x="1" y="1" width="30" height="30" rx="7" fill={C.text} />
      <g clipPath={`url(#${id})`}>
        <path d="M11.5 -2V14A8 8 0 0 0 19.5 22" fill="none" stroke={cut} strokeWidth="4" />
        <path d="M19.5 22H34" stroke={C.brand} strokeWidth="4" />
      </g>
    </svg>
  );
}

// The lockup: the mark at about 1.3× the wordmark's cap height, then ATLAS in the condensed face; "by Chirality
// Research" under it where there is room (sign-in, the loading screen), never in the top bar
export default function Logo({ size = 22, fontSize = 18, byline = false, cut }) {
  return (
    <span style={s.lock} aria-label="Atlas" role="img">
      <Mark size={size} cut={cut} />
      <span style={s.words}>
        <span style={{ ...s.word, fontSize }}>ATLAS</span>
        {byline && <span style={s.by}>by Chirality Research</span>}
      </span>
    </span>
  );
}

const s = {
  lock: { display: "inline-flex", alignItems: "center", gap: 8 },
  words: { display: "flex", flexDirection: "column", lineHeight: 1 },
  word: { fontFamily: FONT_DISPLAY, fontWeight: 700, letterSpacing: "0.06em", color: C.text, lineHeight: 1 },
  by: { fontFamily: FONT, fontSize: 12, fontWeight: 500, color: C.muted, marginTop: 6 }
};
