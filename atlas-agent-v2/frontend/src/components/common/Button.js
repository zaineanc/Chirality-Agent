import React from "react";
import { ui } from "../../styles/theme";

// The main action button, ink (variant "secondary": outlined), dimmed when disabled
export default function Button({ disabled, variant, style, children, ...props }) {
  let variantStyle = {};
  if (variant === "secondary") variantStyle = ui.buttonSecondary;
  let disabledStyle = {};
  if (disabled) disabledStyle = ui.buttonDisabled;
  return (
    <button type="button" disabled={disabled} {...props}
      style={{ ...ui.button, ...variantStyle, ...disabledStyle, ...style }}>
      {children}
    </button>
  );
}
