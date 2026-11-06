import React from "react";
import { C, FONT, R } from "../../styles/theme";

// A small rounded state label: success (green), destructive (red), warning (gold), accent (cyan), secondary (neutral)
const VARIANTS = {
  success: { color: C.good, background: "rgba(127, 217, 155, 0.15)", borderColor: "rgba(127, 217, 155, 0.3)" },
  destructive: { color: C.bad, background: "rgba(255, 154, 143, 0.15)", borderColor: "rgba(255, 154, 143, 0.3)" },
  warning: { color: C.gold, background: "rgba(255, 215, 87, 0.15)", borderColor: "rgba(255, 215, 87, 0.3)" },
  accent: { color: C.cyanText, background: C.cyanTint, borderColor: "rgba(72, 184, 200, 0.3)" },
  secondary: { color: C.muted, background: C.raised, borderColor: C.line }
};

export default function Badge({ variant = "secondary", style, children }) {
  return (
    <span style={{ ...base, ...(VARIANTS[variant] || VARIANTS.secondary), ...style }}>{children}</span>
  );
}

const base = {
  display: "inline-flex", alignItems: "center", gap: 4, borderRadius: R.chip, border: "1px solid", padding: "2px 10px",
  fontFamily: FONT, fontSize: 12, fontWeight: 600, whiteSpace: "nowrap", lineHeight: "16px"
};
