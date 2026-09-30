import React from "react";
import { ui } from "../../styles/theme";

// A panel with a gold title and, optionally, something on the right of the title (tools, a status pill)
export default function Card({ title, aside, children, style }) {
  return (
    <section style={{ ...ui.card, ...style }}>
      {(title || aside) && (
        <div style={ui.cardHeader}>
          {title && <h2 style={ui.cardTitle}>{title}</h2>}
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}
