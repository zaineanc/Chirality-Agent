import React, { useState } from "react";
import { PRODUCTION_COVERAGE } from "../../constants/sources";
import { C, ui } from "../../styles/theme";
import { ChevronDown, ChevronRight } from "lucide-react";
import Icon from "../common/Icon";

// What the production numbers cover: a one-line summary that is always shown, and the details with their sources
// (included / not included / how to read them) behind a toggle. `open` starts it expanded (the Source info page).
export default function CoverageNote({ open: startOpen = false }) {
  const [open, setOpen] = useState(startOpen);
  let chevron = ChevronRight, toggleLabel = "Details";
  if (open) {
    chevron = ChevronDown;
    toggleLabel = "Hide";
  }
  return (
    <section style={s.box} aria-label="What these production numbers cover">
      <div style={s.head}>
        <ul style={s.summary}>
          {PRODUCTION_COVERAGE.summary.map(line => <li key={line} style={s.summaryItem}>{line}</li>)}
        </ul>
        <button type="button" style={{ ...ui.linkBtn, marginLeft: "auto" }} onClick={() => setOpen(v => !v)} aria-expanded={open}>
          <Icon as={chevron} />{toggleLabel}
        </button>
      </div>
      {open && (
        <div style={s.columns}>
          <Column title="Included" items={PRODUCTION_COVERAGE.included} />
          <Column title="Not included" items={PRODUCTION_COVERAGE.excluded} />
          <Column title="Reading" items={PRODUCTION_COVERAGE.reading} />
        </div>
      )}
    </section>
  );
}

// One list; each statement ends with its source links, or "Atlas" when it describes how Atlas calculates
function Column({ title, items }) {
  return (
    <div style={s.column}>
      <div style={ui.label}>{title}</div>
      <ul style={s.list}>
        {items.map(item => {
          let sources = "Atlas";
          if (item.sources.length) {
            sources = item.sources.map((src, i) => (
              <React.Fragment key={src.url}>{i > 0 && " · "}<a href={src.url} target="_blank" rel="noreferrer" style={s.link}>{src.label}</a></React.Fragment>
            ));
          }
          return (
            <li key={item.text} style={s.item}>
              {item.text}{" "}
              <span style={s.sources}>{sources}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

const s = {
  box: { ...ui.card, padding: "12px 16px" },
  head: { display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "6px 14px" },
  title: { ...ui.label, color: C.caution, flexBasis: "100%" },
  summary: { margin: 0, paddingLeft: 18 },
  summaryItem: { fontSize: 13, color: C.textSoft, lineHeight: 1.6 },
  columns: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(300px, 100%), 1fr))", gap: "12px 24px", marginTop: 12 },
  column: { display: "flex", flexDirection: "column", gap: 6, minWidth: 0 },
  list: { margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6 },
  item: { fontSize: 13, color: C.text, lineHeight: 1.45 },
  sources: { fontSize: 12, color: C.muted, whiteSpace: "nowrap" },
  link: { color: C.link }
};
