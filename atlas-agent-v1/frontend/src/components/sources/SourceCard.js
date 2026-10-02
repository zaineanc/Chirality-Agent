import React from "react";
import Card from "../common/Card";
import { C, ui } from "../../styles/theme";

// One data source: what it is, how reports cite it and its links; the details (contents, use, update rhythm,
// caveats) are in the info tip
export default function SourceCard({ source }) {
  const details = (
    <>
      <ul style={s.tipList}>{source.contains.map(item => <li key={item}>{item}</li>)}</ul>
      <div><b>Used for:</b> {source.usedFor}</div>
      <div style={s.tipLine}><b>Updates:</b> {source.updates}</div>
      {source.notes && <div style={s.tipLine}><b>Note:</b> {source.notes}</div>}
    </>
  );
  return (
    <Card title={source.name} info={details} style={s.card}>
      <div style={s.provider}>{source.provider} · {source.regions.join(", ")}</div>
      <p style={s.summary}>{source.summary}</p>
      <div style={s.ids}>{source.citedAs.map(id => <code key={id} style={s.id}>{id}</code>)}</div>
      <div style={s.links}>
        <a href={source.site} target="_blank" rel="noreferrer" style={s.siteLink}>Site ↗</a>
        {source.files.map(file => (
          <a key={file.url} href={file.url} target="_blank" rel="noreferrer" style={s.fileLink}>{file.label}</a>
        ))}
      </div>
    </Card>
  );
}

const s = {
  card: { display: "flex", flexDirection: "column" },
  provider: { ...ui.label, fontSize: 10, marginTop: -6, marginBottom: 8 },
  summary: { margin: "0 0 12px", fontSize: 14, color: C.textSoft, lineHeight: 1.5, flex: 1 },
  ids: { display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 12 },
  id: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.gold, fontSize: 12,
    padding: "1px 6px", whiteSpace: "nowrap"
  },
  links: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 14px", borderTop: `1px solid ${C.border}`, paddingTop: 10 },
  siteLink: { ...ui.linkBtn, textDecoration: "none" },
  fileLink: { color: C.muted, fontSize: 12, textDecoration: "underline" },
  tipList: { margin: "0 0 6px", paddingLeft: 16 },
  tipLine: { marginTop: 4 }
};
