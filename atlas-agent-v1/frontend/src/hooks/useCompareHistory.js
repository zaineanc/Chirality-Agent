import { useState } from "react";

// The Compare page's recent comparisons, kept only in this browser (localStorage; user, 2026-12-21: no history on the
// server): [{ ops: [names], at: ISO date }], newest first, at most MAX. A comparison made again moves to the top.
// Anything unreadable (old or hand-edited storage) counts as no history.
export const KEY = "atlas.compare.history";
const MAX = 20;

export function readHistory() {
  try {
    const saved = JSON.parse(window.localStorage.getItem(KEY));
    if (!Array.isArray(saved)) return [];
    return saved.filter(h => h && Array.isArray(h.ops) && h.ops.every(o => typeof o === "string") && typeof h.at === "string");
  } catch {
    return [];
  }
}

const sameOps = (a, b) => a.length === b.length && a.every((name, i) => name === b[i]);

export default function useCompareHistory() {
  const [history, setHistory] = useState(readHistory);
  const remember = ops => {
    const next = [{ ops, at: new Date().toISOString() }, ...readHistory().filter(h => !sameOps(h.ops, ops))].slice(0, MAX);
    setHistory(next);
    try {
      window.localStorage.setItem(KEY, JSON.stringify(next));
    } catch {
      // not remembered this time; the page still works
    }
  };
  return { history, remember };
}

// The page's address for these operators ("#/compare?op=A&op=B") and back: a shared link opens the same comparison
export const hashFor = ops => `#/compare?${ops.map(o => `op=${encodeURIComponent(o)}`).join("&")}`;

export function opsFromHash() {
  const query = window.location.hash.split("?")[1];
  if (!query) return [];
  return new URLSearchParams(query).getAll("op").filter(Boolean);
}
