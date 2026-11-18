import React from "react";
import { C, FONT, R, tint } from "../../styles/theme";

// A small rounded state label: success (green), destructive (red), warning (amber), accent (ink outline), secondary (neutral)
const VARIANTS = {
  success: { color: C.good, background: tint(C.good, 12), borderColor: tint(C.good, 40) },
  destructive: { color: C.bad, background: tint(C.bad, 12), borderColor: tint(C.bad, 40) },
  warning: { color: C.caution, background: C.cautionTint, borderColor: tint(C.caution, 45) },
  accent: { color: C.text, background: "transparent", borderColor: C.textSoft },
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
