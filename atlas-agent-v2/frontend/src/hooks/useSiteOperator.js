import React, { createContext, useContext } from "react";
import useRemembered from "./useRemembered";

// The one operator chosen across the site (user, 2026-12-31: "have that information on the operator apply to the entire
// site not just one page. This will synchronize their analysis"). It is a company group's name ("" = none), as the
// Snapshot, Water, Areas, Facilities and Well Rankings pages list them; the target-list pages (Operators, Benchmarks,
// Transfers, Incidents) translate with targetFor / groupFor (each target carries its `group` in status). A page
// whose list doesn't have it shows All (or its first operator) without clearing it, so the next page still gets it.
// Remembered in this browser (localStorage atlas.operator).
const SiteOperatorContext = createContext(["", () => {}]);

export function SiteOperatorProvider({ children }) {
  const pair = useRemembered("atlas.operator", "");
  return <SiteOperatorContext.Provider value={pair}>{children}</SiteOperatorContext.Provider>;
}

// [operator, setOperator]
export default function useSiteOperator() {
  return useContext(SiteOperatorContext);
}

// the target-list name for the site's operator ("" when it isn't on the list)
export function targetFor(targets, operator) {
  if (!operator) return "";
  const hit = (targets || []).find(t => t.group === operator || t.name === operator);
  if (hit) return hit.name;
  return "";
}

// the company group a target-list name stands for
export function groupFor(targets, name) {
  if (!name) return "";
  const hit = (targets || []).find(t => t.name === name);
  if (hit && hit.group) return hit.group;
  return name;
}

// the site's operator when this page's list has it, else ""
export function shownIn(names, operator) {
  if (operator && (names || []).includes(operator)) return operator;
  return "";
}
