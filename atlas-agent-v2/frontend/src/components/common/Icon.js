import React from "react";

// The site's button icons: Lucide (lucide-react, ISC licence), drawn in the button's text colour at one size and stroke.
// Decorative: the button's own text (or aria-label) names the action. Import the glyph from "lucide-react" and pass it:
//   <Icon as={Download} />   (buttons lay out icon and text with a gap: ui.button, ui.linkBtn, ui.chip)
export default function Icon({ as: Glyph, size = 14 }) {
  return <Glyph size={size} strokeWidth={2} aria-hidden="true" focusable="false" style={{ flex: "none" }} />;
}
