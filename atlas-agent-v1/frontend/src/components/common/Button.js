import React from "react";
import { ui } from "../../styles/theme";

// The gold action button, dimmed when disabled
export default function Button({ disabled, style, children, ...props }) {
  return (
    <button style={{ ...ui.button, ...(disabled ? ui.buttonDisabled : {}), ...style }} disabled={disabled} {...props}>
      {children}
    </button>
  );
}
