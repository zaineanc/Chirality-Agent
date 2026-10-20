import React from "react";
import { C } from "../../styles/theme";

// The footer under every page: the brand on the left, the data's owners on the right (Petrinex data is Crown
// copyright, which its terms ask users to acknowledge), linking to the Data sources page
export default function Footer() {
  return (
    <footer style={s.bar}>
      <div style={s.inner}>
        <span><b style={s.brand}>Atlas</b> by Chirality Research</span>
        <a href="#/sources" style={s.link}>Data: Petrinex © Government of Alberta · AER · BC Energy Regulator · Government of Canada</a>
      </div>
    </footer>
  );
}

const s = {
  bar: { background: C.header, borderTop: `1px solid ${C.border}` },
  // The same width and side padding as the pages above it
  inner: {
    maxWidth: 1320, margin: "0 auto", padding: "14px 24px", display: "flex", flexWrap: "wrap", alignItems: "center",
    justifyContent: "space-between", gap: "6px 24px", fontSize: 13, color: C.muted
  },
  brand: { color: C.gold, textTransform: "uppercase", letterSpacing: "0.08em" },
  link: { color: C.muted, textDecoration: "none" }
};
