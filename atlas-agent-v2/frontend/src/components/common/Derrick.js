import React from "react";

// A drilling rig's derrick in Lucide's style (24 grid, round caps, drawn in the text colour), for the Drilling file type:
// Lucide has no rig, and its "Drill" is a power tool. Takes the props Icon.js passes a Lucide glyph.
export default function Derrick({ size = 24, strokeWidth = 2, ...rest }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth={strokeWidth}
      strokeLinecap="round" strokeLinejoin="round" {...rest}>
      <path d="M12 2 L6 21" />
      <path d="M12 2 L18 21" />
      <path d="M9.6 9.5 H14.4" />
      <path d="M8 15 H16" />
      <path d="M9.6 9.5 L16 15" />
      <path d="M3 21 H21" />
    </svg>
  );
}
