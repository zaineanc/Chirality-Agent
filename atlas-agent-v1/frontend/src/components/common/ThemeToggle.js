import React from "react";
import { Moon, Sun } from "lucide-react";
import Icon from "./Icon";
import { useTheme } from "../../hooks/useTheme";
import { C, R } from "../../styles/theme";

// The light / dark switch: a moon in the light theme (switch to dark), a sun in the dark one (switch to light)
export default function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  const dark = theme === "dark";
  const label = dark ? "Light mode" : "Dark mode";
  return (
    <button type="button" className="icon-button" style={s.button} onClick={() => setTheme(dark ? "light" : "dark")}
      aria-label={label} title={label}>
      <Icon as={dark ? Sun : Moon} size={17} />
    </button>
  );
}

const s = {
  button: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 34, height: 34, padding: 0,
            background: "none", border: "none", borderRadius: R.control, color: C.muted, cursor: "pointer" }
};
