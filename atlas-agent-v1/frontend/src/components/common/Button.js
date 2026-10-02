import React from "react";
import { ui } from "../../styles/theme";

// The gold action button (variant "secondary": gold outline), dimmed when disabled
export default function Button({ disabled, variant, style, children, ...props }) {
  return (
    <button type="button" disabled={disabled} {...props}
      style={{ ...ui.button, ...(variant === "secondary" ? ui.buttonSecondary : {}), ...(disabled ? ui.buttonDisabled : {}), ...style }}>
      {children}
    </button>
  );
}
