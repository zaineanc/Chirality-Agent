import React from "react";
import Logo from "../common/Logo";
import { C, ui } from "../../styles/theme";

// The side rail's About panel (its last button): what Atlas is, what each part does (a link to its page) and whose data
// it is built on. Page links are address hashes (constants/pages.js paths).
const PARTS = [
  ["Benchmarks", "benchmarks", "Your wells against anonymous peers, by quartile."],
  ["Shared", "shared", "Operators share files tied to their wells; private files feed anonymous benchmarks only."],
  ["Operators", "data", "Production, wells, facilities, fracs and emissions by operator."],
  ["Exports", "exports", "Ready-made CSV files with every column described."]
];

export default function AboutPanel() {
  return (
    <div style={s.stack}>
      <Logo size={22} fontSize={18} byline />
      <p style={s.lead}>
        A research and benchmarking tool for oil and gas operators, and a platform for sharing their data.
      </p>
      <p style={s.text}>
        Each operator sees its own data in full and others only as anonymous aggregates, so no one gains a competitive
        advantage. Public regulator data across Alberta, BC and Saskatchewan gives the context.
      </p>
      <dl style={s.parts}>
        {PARTS.map(([label, path, text]) => (
          <React.Fragment key={path}>
            <dt><a href={`#/${path}`} style={s.link}>{label}</a></dt>
            <dd style={s.dd}>{text}</dd>
          </React.Fragment>
        ))}
      </dl>
      <div style={s.foot}>
        <span style={ui.label}>Data</span>
        <span style={s.small}>
          Petrinex, Alberta Energy Regulator, BC Energy Regulator, Government of Saskatchewan, Environment and Climate
          Change Canada. <a href="#/sources" style={s.link}>Sources</a>
        </span>
      </div>
    </div>
  );
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 12, padding: "14px 16px 18px" },
  lead: { margin: 0, fontSize: 15, fontWeight: 600, color: C.text, lineHeight: 1.4 },
  text: { margin: 0, fontSize: 13, color: C.textSoft, lineHeight: 1.5 },
  parts: { display: "grid", gridTemplateColumns: "auto 1fr", gap: "6px 12px", margin: 0, fontSize: 13,
           paddingTop: 10, borderTop: `1px solid ${C.line}` },
  dd: { margin: 0, color: C.textSoft, lineHeight: 1.45 },
  link: { color: C.link, fontWeight: 500, textDecoration: "none" },
  foot: { display: "flex", flexDirection: "column", gap: 4, paddingTop: 10, borderTop: `1px solid ${C.line}` },
  small: { fontSize: 12, color: C.muted, lineHeight: 1.45 }
};
