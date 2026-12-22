import { createContext, useContext } from "react";

// The map page is dark in both themes (user, 2026-12-04: "keep the map components in dark mode no matter what").
// HomePage puts its panels inside .nav-chrome (tokens.css: the dark colours) and provides DarkZone; the windows and tips
// it opens render in a portal outside that box, so they read DarkZone and put .nav-chrome on their own root.
export const DarkZone = createContext(false);

// "nav-chrome" inside the map page, else nothing (the window follows the theme, e.g. opened from the Shared page)
export function useDarkClass() {
  if (useContext(DarkZone)) return "nav-chrome";
  return undefined;
}
