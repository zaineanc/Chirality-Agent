import React, { useState } from "react";
import { C, ui } from "../../styles/theme";
import { ChevronDown, ChevronRight } from "lucide-react";
import Icon from "../common/Icon";

// The report's cited sources, collapsed until clicked
export default function SourcesList({ sources }) {
  const [open, setOpen] = useState(false);
  const entries = Object.entries(sources);
  let chevron = ChevronRight;
  if (open) chevron = ChevronDown;
  return (
    <div style={s.box}>
      <button style={ui.linkBtn} onClick={() => setOpen(v => !v)}>
        <Icon as={chevron} />{entries.length} sources
      </button>
      {open && (
        <ul style={s.list}>
          {entries.map(([sid, info]) => (
            <li key={sid} style={s.item}>
              <span style={s.badge}>{sid}</span>
              <a href={info.url} target="_blank" rel="noreferrer" style={s.link}>{info.source}</a>
              <span style={ui.muted}>retrieved {info.retrieved_at}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const s = {
  box: { marginTop: 14, borderTop: `1px solid ${C.line}`, paddingTop: 10 },
  list: { listStyle: "none", margin: "8px 0 0", padding: 0 },
  item: { display: "flex", alignItems: "center", gap: 8, padding: "4px 0", flexWrap: "wrap" },
  badge: {
    background: C.surface, border: `1px solid ${C.line}`, borderRadius: 8, color: C.muted, fontSize: 11,
    padding: "1px 5px", flexShrink: 0
  },
  link: { color: C.link, fontSize: 13, textDecoration: "none" }
};
