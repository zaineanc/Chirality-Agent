import React from "react";
import { Moon, Sun } from "lucide-react";
import Icon from "./Icon";
import { useTheme } from "../../hooks/useTheme";
import { C, R } from "../../styles/theme";

// The light / dark switch: a moon in the light theme (switch to dark), a sun in the dark one (switch to light)
export default function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  const dark = theme === "dark";
  let label = "Dark mode", next = "dark", icon = Moon;
  if (dark) {
    label = "Light mode";
    next = "light";
    icon = Sun;
  }
  return (
    <button type="button" className="icon-button" style={s.button} onClick={() => setTheme(next)}
      aria-label={label} title={label}>
      <Icon as={icon} size={17} />
    </button>
  );
}

const s = {
  button: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 34, height: 34, padding: 0,
            background: "none", border: "none", borderRadius: R.control, color: C.muted, cursor: "pointer" }
};
