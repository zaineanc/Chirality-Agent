import { useState } from "react";

// useState that this browser remembers between visits (localStorage, a per-viewer convenience: a page's last pick).
// Storage can be missing or blocked (private windows, previews): then it is plain useState.
export default function useRemembered(key, initial) {
  const [value, setValue] = useState(() => {
    try {
      const saved = window.localStorage.getItem(key);
      if (saved === null) return initial;
      return JSON.parse(saved);
    } catch {
      return initial;
    }
  });
  const remember = next => {
    setValue(next);
    try {
      window.localStorage.setItem(key, JSON.stringify(next));
    } catch {
      // not remembered this time; the page still works
    }
  };
  return [value, remember];
}
