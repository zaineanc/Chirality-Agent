import React, { useState } from "react";
import { C, ui } from "../../styles/theme";

// One data source as a row: name, provinces, how fresh it is, what it is and how reports cite it, with its links.
// "Details" opens what it contains, what Atlas uses it for, how it updates and its caveats, in place.
export default function SourceRow({ source, freshness, briefLabels }) {
  const [open, setOpen] = useState(false);
  return (
    <article style={s.row}>
      <div style={s.main}>
        <div style={s.top}>
          <h3 style={s.name}>{source.name}</h3>
          {source.regions.map(r => <span key={r} style={s.region}>{r}</span>)}
          {freshness && <span style={s.fresh}><span style={s.freshDot} aria-hidden="true" />{freshness}</span>}
        </div>
        <p style={s.summary}>{source.summary}</p>
        <div style={s.meta}>
          {briefLabels.length > 0 && <span style={s.feeds}>Feeds: {briefLabels.join(" · ")}</span>}
          {source.citedAs.length > 0 && (
            <span style={s.ids}>{source.citedAs.map(id => <code key={id} style={s.id}>{id}</code>)}</span>
          )}
        </div>
        {open && (
          <div style={s.details}>
            <ul style={s.list}>{source.contains.map(item => <li key={item}>{item}</li>)}</ul>
            <div><b style={s.term}>Used for</b> {source.usedFor}</div>
            <div><b style={s.term}>Updates</b> {source.updates}</div>
            {source.notes && <div><b style={s.term}>Note</b> {source.notes}</div>}
          </div>
        )}
      </div>
      <div style={s.side}>
        <a href={source.site} target="_blank" rel="noreferrer" style={s.site}>Site ↗</a>
        {source.files.map(file => (
          <a key={file.url} href={file.url} target="_blank" rel="noreferrer" style={s.file}>{file.label}</a>
        ))}
        <button type="button" style={{ ...ui.linkBtn, marginTop: "auto" }} onClick={() => setOpen(v => !v)} aria-expanded={open}>
          {open ? "▾ Less" : "▸ Details"}
        </button>
      </div>
    </article>
  );
}

const s = {
  row: { display: "flex", flexWrap: "wrap", gap: "10px 24px", padding: "14px 0", borderTop: `1px solid ${C.panelAlt}` },
  main: { flex: "1 1 420px", minWidth: 0, display: "flex", flexDirection: "column", gap: 6 },
  top: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 8px" },
  name: { margin: 0, fontSize: 16, fontWeight: 700, color: C.text, marginRight: 4 },
  region: { fontSize: 11, color: C.textSoft, border: `1px solid ${C.border}`, borderRadius: 10, padding: "1px 8px" },
  fresh: { display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: C.muted },
  freshDot: { width: 7, height: 7, borderRadius: "50%", background: C.green },
  summary: { margin: 0, fontSize: 14, color: C.textSoft, lineHeight: 1.5 },
  meta: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 16px" },
  feeds: { fontSize: 12, color: C.muted },
  ids: { display: "inline-flex", flexWrap: "wrap", gap: 6 },
  id: { background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.gold, fontSize: 12, padding: "1px 6px",
        whiteSpace: "nowrap" },
  details: { marginTop: 6, padding: "10px 12px", background: C.header, border: `1px solid ${C.border}`, borderRadius: 2,
             fontSize: 13, color: C.textSoft, lineHeight: 1.5, display: "flex", flexDirection: "column", gap: 4 },
  list: { margin: "0 0 4px", paddingLeft: 18 },
  term: { color: C.text, marginRight: 4 },
  side: { flex: "0 0 200px", display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 6 },
  site: { ...ui.linkBtn, textDecoration: "none" },
  file: { color: C.muted, fontSize: 12, textDecoration: "underline" }
};
