import { useEffect, useState } from "react";

// Pinned operators (the sidebar's Pinned list; the Operators page's Pin button), kept in localStorage atlas.pins. Every
// component using it hears a change made by another (a window event), so pinning on the page updates the sidebar.
const KEY = "atlas.pins";
const EVENT = "atlas-pins";
export const MAX_PINS = 5;

function readPins() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "[]");
    if (Array.isArray(saved)) return saved.filter(name => typeof name === "string").slice(0, MAX_PINS);
  } catch (e) {
    // a broken or blocked store: no pins
  }
  return [];
}

function writePins(pins) {
  try {
    localStorage.setItem(KEY, JSON.stringify(pins));
  } catch (e) {
    // private browsing or a full store: the pins last until the page reloads
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: pins }));
}

// [pins, toggle(name)]: toggle pins an operator (the newest first; the oldest drops off past MAX_PINS) or unpins it
export default function usePins() {
  const [pins, setPins] = useState(readPins);
  useEffect(() => {
    const onChange = e => setPins(e.detail);
    window.addEventListener(EVENT, onChange);
    return () => window.removeEventListener(EVENT, onChange);
  }, []);
  const toggle = name => {
    let next;
    if (pins.includes(name)) next = pins.filter(p => p !== name);
    else next = [name, ...pins].slice(0, MAX_PINS);
    setPins(next);
    writePins(next);
  };
  return [pins, toggle];
}
