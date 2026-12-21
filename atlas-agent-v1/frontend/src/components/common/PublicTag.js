import React from "react";
import usePublicCompanies from "../../hooks/usePublicCompanies";
import { demoOn } from "../../demo/anonymize";
import { C, R } from "../../styles/theme";

// A listed company's ticker after its name (user, 2026-12-21: public = the company itself is listed; private companies
// carry no mark). Hovering names the exchange and the listed name. Never on an anonymous peer ("Operator 3") and never
// while the guided demo makes names up: a ticker would give the company away.
const ANONYMOUS = /^Operator \d+$/;

export default function PublicTag({ name }) {
  const listed = usePublicCompanies();
  const found = listed[name];
  if (!found || demoOn() || ANONYMOUS.test(name || "")) return null;
  return <span style={s.tag} title={`${found.exchange} · ${found.listed_name}`}>{found.ticker}</span>;
}

// The Type filter's test: "all", "public" or "private" against the listed companies
export function kindMatches(listed, name, kind) {
  if (kind === "public") return Boolean(listed[name]);
  if (kind === "private") return !listed[name];
  return true;
}

const s = {
  tag: { flex: "none", display: "inline-block", padding: "0 5px", fontSize: 10.5, fontWeight: 600, lineHeight: "16px",
         letterSpacing: 0.3, color: C.textSoft, border: `1px solid ${C.lineControl}`, borderRadius: R.chip,
         fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" }
};
