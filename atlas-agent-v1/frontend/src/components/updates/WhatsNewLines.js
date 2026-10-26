import React from "react";
import { CalendarPlus, CircleAlert, CircleCheck, CircleMinus } from "lucide-react";
import { lineKind } from "../../utils/updates";
import { cn } from "../../lib/utils";

// One update's "what's new" lines, each with an icon for its kind (new months, updated, failed, nothing new)
const KIND = {
  months: [CalendarPlus, "text-accent"],
  updated: [CircleCheck, "text-success"],
  failed: [CircleAlert, "text-destructive"],
  none: [CircleMinus, "text-muted-foreground"]
};

export default function WhatsNewLines({ lines, limit, className }) {
  const shown = limit ? lines.slice(0, limit) : lines;
  return (
    <ul className={cn("m-0 flex list-none flex-col gap-2 p-0", className)}>
      {shown.map(line => {
        const [Glyph, colour] = KIND[lineKind(line)];
        return (
          <li key={line} className="flex items-start gap-2 text-sm text-foreground">
            <Glyph size={16} className={cn("mt-0.5 shrink-0", colour)} aria-hidden="true" />
            <span>{line}</span>
          </li>
        );
      })}
      {limit && lines.length > limit && <li className="text-xs text-muted-foreground">+{lines.length - limit} more</li>}
    </ul>
  );
}
