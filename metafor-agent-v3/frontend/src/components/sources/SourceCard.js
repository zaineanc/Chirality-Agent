import React from "react";
import Card from "../common/Card";
import { C, ui } from "../../styles/theme";

// One data source: what it is, what Atlas uses it for, how often it changes, how reports cite it, and links
export default function SourceCard({ source }) {
  return (
    <Card title={source.name} aside={<span style={s.provider}>{source.provider}</span>}>
      <p style={s.summary}>{source.summary}</p>
      <ul style={s.contains}>
        {source.contains.map(item => <li key={item}>{item}</li>)}
      </ul>
      <dl style={s.facts}>
        <dt style={s.term}>Used for</dt><dd style={s.value}>{source.usedFor}</dd>
        <dt style={s.term}>Updates</dt><dd style={s.value}>{source.updates}</dd>
        <dt style={s.term}>Cited as</dt>
        <dd style={{ ...s.value, ...s.ids }}>{source.citedAs.map(id => <code key={id} style={s.id}>{id}</code>)}</dd>
        {source.notes && <><dt style={s.term}>Note</dt><dd style={s.value}>{source.notes}</dd></>}
      </dl>
      <div style={s.links}>
        <a href={source.site} target="_blank" rel="noreferrer" style={s.siteLink}>Visit the site ↗</a>
        {source.files.map(file => (
          <a key={file.url} href={file.url} target="_blank" rel="noreferrer" style={s.fileLink}>{file.label}</a>
        ))}
      </div>
    </Card>
  );
}

const s = {
  provider: { ...ui.muted, marginBottom: 10, textTransform: "uppercase", letterSpacing: "0.06em", fontSize: 11 },
  summary: { margin: "0 0 8px", fontSize: 15, color: C.text },
  contains: { margin: "0 0 12px", paddingLeft: 18, fontSize: 14, color: C.textSoft, lineHeight: 1.5 },
  // minmax(0, 1fr): the value column may shrink below its content, so long IDs wrap instead of overflowing
  facts: { display: "grid", gridTemplateColumns: "90px minmax(0, 1fr)", gap: "6px 12px", margin: "0 0 14px", fontSize: 14 },
  term: { color: C.gold, fontWeight: 700, textTransform: "uppercase", fontSize: 12, letterSpacing: "0.04em", paddingTop: 2 },
  value: { margin: 0, color: C.textSoft, lineHeight: 1.45 },
  ids: { display: "flex", flexWrap: "wrap", gap: 6 },
  id: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.gold, fontSize: 12,
    padding: "1px 6px", whiteSpace: "nowrap"
  },
  links: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 16px", borderTop: `1px solid ${C.border}`, paddingTop: 12 },
  siteLink: { ...ui.linkBtn, textDecoration: "none" },
  fileLink: { color: C.muted, fontSize: 13, textDecoration: "underline" }
};
