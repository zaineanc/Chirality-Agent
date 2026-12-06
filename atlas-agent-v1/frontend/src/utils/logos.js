import { useEffect, useState } from "react";
import { API, getLogos } from "../api/client";

// Operator logos (backend app/pages/logos.py): fetched once per session, then matched to a name by its key.
const SUFFIXES = new Set(["LTD", "LIMITED", "INC", "INCORPORATED", "CORP", "CORPORATION", "ULC", "CO", "COMPANY",
                          "PARTNERSHIP", "THE", "LP", "LLC"]);

// The same key as the backend's logos.key(): keep them in step. "Peyto Exploration & Development Corp." and
// "PEYTO EXPLORATION AND DEVELOPMENT" are one operator.
function logoKey(name) {
  const words = String(name || "").toUpperCase().replace(/&/g, " AND ").replace(/[^A-Z0-9 ]/g, " ").split(/\s+/)
    .filter(Boolean);
  while (words.length && SUFFIXES.has(words[words.length - 1])) words.pop();
  return words.join(" ");
}

let cache = null;      // {key: address} once loaded
let pending = null;    // the one request in flight

function load() {
  if (!pending) {
    pending = getLogos()
      .then(found => { cache = found || {}; return cache; })
      .catch(() => { cache = {}; return cache; });
  }
  return pending;
}

// A logo for a name: the exact key, else the longest key that starts the other at a word break (either way round),
// when the shorter of the two has two words or more ("SHELL" alone would also match "SHELL LAKE ...").
export function logoFor(name, logos) {
  const k = logoKey(name);
  if (!k || !logos) return null;
  if (logos[k]) return API + logos[k];
  let best = null;
  for (const other of Object.keys(logos)) {
    const shorter = Math.min(other.length, k.length);
    const starts = k.startsWith(other + " ") || other.startsWith(k + " ");
    const twoWords = (other.length === shorter && other.includes(" ")) || (k.length === shorter && k.includes(" "));
    if (starts && twoWords && (!best || other.length > best.length)) best = other;
  }
  if (!best) return null;
  return API + logos[best];
}

// Every logo, loaded once for the whole app; null until it arrives
export function useLogos() {
  const [logos, setLogos] = useState(cache);
  useEffect(() => {
    if (cache) return undefined;
    let live = true;
    load().then(found => { if (live) setLogos(found); });
    return () => { live = false; };
  }, []);
  return logos;
}
