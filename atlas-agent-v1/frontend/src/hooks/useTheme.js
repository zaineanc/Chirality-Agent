import { createContext, useCallback, useContext, useEffect, useState } from "react";

// Light or dark (styles/tokens.css): the choice is remembered in localStorage "atlas.theme"; with none, the computer's
// setting decides. The theme is <html data-theme>, set before the first paint (index.js) and on every switch, so every
// colour (a CSS custom property) follows at once. ThemeContext carries it to the parts that need it in JavaScript
// (the toggle, the map's base map, the 3D view's scene).
const KEY = "atlas.theme";
const THEMES = ["light", "dark"];

export function initialTheme() {
  try {
    const saved = localStorage.getItem(KEY);
    if (THEMES.includes(saved)) return saved;
  } catch (e) { /* storage blocked: follow the computer */ }
  if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) return "dark";
  return "light";
}

export const applyTheme = theme => { document.documentElement.dataset.theme = theme; };

export const ThemeContext = createContext({ theme: "light", setTheme: () => {} });
export const useTheme = () => useContext(ThemeContext);

// The app's theme state (App.js provides it)
export function useThemeState() {
  const [theme, setThemeState] = useState(initialTheme);
  useEffect(() => { applyTheme(theme); }, [theme]);
  const setTheme = useCallback(next => {
    applyTheme(next);  // at once, so what reads a colour on the re-render (the 3D scene) gets the new one
    setThemeState(next);
    try { localStorage.setItem(KEY, next); } catch (e) { /* not remembered */ }
  }, []);
  return { theme, setTheme };
}

// A colour token's value right now ("var(--surface-panel)" → "#ffffff"), for what can't read CSS (three.js)
export function cssColor(value) {
  const m = /^var\((--[\w-]+)\)$/.exec(value || "");
  if (!m) return value;  // already a plain colour
  return getComputedStyle(document.documentElement).getPropertyValue(m[1]).trim() || "#000000";
}
