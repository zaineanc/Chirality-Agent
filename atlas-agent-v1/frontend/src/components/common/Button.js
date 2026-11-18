import React from "react";
import { ui } from "../../styles/theme";

// The main action button, ink (variant "secondary": outlined), dimmed when disabled
export default function Button({ disabled, variant, style, children, ...props }) {
  return (
    <button type="button" disabled={disabled} {...props}
      style={{ ...ui.button, ...(variant === "secondary" ? ui.buttonSecondary : {}), ...(disabled ? ui.buttonDisabled : {}), ...style }}>
      {children}
    </button>
  );
}
