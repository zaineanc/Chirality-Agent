import React from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import Icon from "../common/Icon";
import useRemembered from "../../hooks/useRemembered";
import { C, R } from "../../styles/theme";

// A group of Home's Filters under a heading that folds it away (remembered per group: atlas.map.section.<id>), with
// how many of its filters differ from the defaults, so a folded group still shows that it narrows the map.
//   id: the group's key; title: its heading; changed: how many of its filters are set; children: the filters
export default function FilterSection({ id, title, changed = 0, children }) {
  const [open, setOpen] = useRemembered(`atlas.map.section.${id}`, true);
  let chevron = ChevronRight;
  if (open) chevron = ChevronDown;
  return (
    <section style={s.section}>
      <button type="button" style={s.head} onClick={() => setOpen(!open)} aria-expanded={open}>
        <Icon as={chevron} />
        <span style={s.title}>{title}</span>
        {changed > 0 && <span style={s.badge} aria-label={`${changed} set`}>{changed}</span>}
      </button>
      {open && <div style={s.body}>{children}</div>}
    </section>
  );
}

const s = {
  section: { display: "flex", flexDirection: "column", borderTop: `1px solid ${C.line}`, paddingTop: 8 },
  head: { display: "flex", alignItems: "center", gap: 6, width: "100%", padding: "2px 0", background: "none",
          border: "none", cursor: "pointer", color: C.text, textAlign: "left" },
  title: { fontSize: 13, fontWeight: 600, flex: 1 },
  badge: { minWidth: 18, height: 18, padding: "0 5px", borderRadius: R.chip, background: C.raised, color: C.text,
           fontSize: 11, fontWeight: 600, display: "inline-flex", alignItems: "center", justifyContent: "center",
           boxSizing: "border-box" },
  body: { display: "flex", flexDirection: "column", gap: 12, paddingTop: 10 }
};
