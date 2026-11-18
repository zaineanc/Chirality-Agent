import React from "react";
import { CalendarPlus, CircleAlert, CircleCheck, CircleMinus } from "lucide-react";
import { lineKind } from "../../utils/updates";
import { C } from "../../styles/theme";

// One update's "what's new" lines, each with an icon for its kind (new months, updated, failed, nothing new)
const KIND = {
  months: [CalendarPlus, C.subject],
  updated: [CircleCheck, C.good],
  failed: [CircleAlert, C.bad],
  none: [CircleMinus, C.muted]
};

export default function WhatsNewLines({ lines, limit, style }) {
  let shown = lines;
  if (limit) shown = lines.slice(0, limit);
  return (
    <ul style={{ ...s.list, ...style }}>
      {shown.map(line => {
        const [Glyph, colour] = KIND[lineKind(line)];
        return (
          <li key={line} style={s.line}>
            <Glyph size={16} style={{ ...s.icon, color: colour }} aria-hidden="true" />
            <span>{line}</span>
          </li>
        );
      })}
      {limit && lines.length > limit && <li style={s.more}>+{lines.length - limit} more</li>}
    </ul>
  );
}

const s = {
  list: { margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 8 },
  line: { display: "flex", alignItems: "flex-start", gap: 8, fontSize: 14, color: C.text },
  icon: { marginTop: 2, flexShrink: 0 },
  more: { fontSize: 12, color: C.muted }
};
