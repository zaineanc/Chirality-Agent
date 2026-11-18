import React from "react";
import InfoTip from "./InfoTip";
import { ui } from "../../styles/theme";

// A panel with a title, an optional info tip (more about the section, on hover) and, optionally,
// something on the right of the title (tools, a status pill). `id` lets the section bar jump to it.
export default function Card({ id, title, info, aside, children, style }) {
  // the info tip's label names the section when the title is plain text
  let about = "this section";
  if (typeof title === "string") about = title;
  return (
    <section id={id} style={{ ...ui.card, ...style }}>
      {(title || aside) && (
        <div style={ui.cardHeader}>
          {title && (
            <h2 style={ui.cardTitle}>
              {title}
              {info && <InfoTip label={`About ${about}`}>{info}</InfoTip>}
            </h2>
          )}
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}
