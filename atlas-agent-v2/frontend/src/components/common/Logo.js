import React from "react";
import { C, FONT, BRAND_FONT } from "../../styles/theme";

// The Atlas wordmark: ATLAS as text in its own face (Syncopate Bold, BRAND_FONT; user 2026-12-31: "Remove the Atlas
// Logo, and just keep the Atlas text but make it a unique Font"), no mark beside it. Under the word, `byline` true =
// "by Chirality Research" in text (sign-in, the loading screen), "logo" = "by" and Chirality's own logo (the top bar,
// user 2026-11-25: "Atlas by Chirality").
export default function Logo({ fontSize = 18, byline = false }) {
  return (
    <span style={s.lock} aria-label="Atlas" role="img">
      <span style={{ ...s.word, fontSize }}>ATLAS</span>
      {byline === true && <span style={s.by}>by Chirality Research</span>}
      {byline === "logo" && (
        <span style={s.byLogo}>
          by
          <img src={`${process.env.PUBLIC_URL}/chirality-logo-white.gif`} alt="Chirality Research" style={s.company} />
        </span>
      )}
    </span>
  );
}

// The folded sidebar rail (60 px) has no room for the word: its first letter in the same face
export function Initial({ fontSize = 20 }) {
  return <span style={{ ...s.word, fontSize }} aria-hidden="true">A</span>;
}

const s = {
  lock: { display: "inline-flex", flexDirection: "column" },
  // the face is already wide: little extra spacing
  word: { fontFamily: BRAND_FONT, fontWeight: 700, letterSpacing: "0.04em", color: C.text, lineHeight: 1 },
  by: { fontFamily: FONT, fontSize: 12, fontWeight: 500, color: C.muted, marginTop: 6 },
  byLogo: { display: "inline-flex", alignItems: "center", gap: 5, fontFamily: FONT, fontSize: 12, fontWeight: 500,
            color: C.muted, marginTop: 4, lineHeight: 1 },
  // the logo is white artwork: the theme's --company-logo filter darkens it on a light ground
  company: { height: 15, display: "block", opacity: 0.85, filter: "var(--company-logo)" }
};
