import React, { useMemo, useState } from "react";
import { namedRows } from "../../utils/rows";
import { C, ui } from "../../styles/theme";

// The Map page's search: wells and facilities shown on the map by name, WA number or facility code, or survey location
// (spaces ignored, e.g. "094-B-16" or "16-12-084"); the first 20 matches, picking one flies there and opens it.
const LIMIT = 20;
const key = text => (text || "").toLowerCase().replace(/\s+/g, "");

export default function SearchBox({ data, onChoose }) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const index = useMemo(() => {
    if (!data) return [];
    const entry = kind => r => ({ kind, id: r.get("id"), name: r.get("name"), lat: r.get("lat"), lon: r.get("lon"),
                                  text: key(`${r.get("name")}|${r.get("id")}|${r.get("location")}`) });
    return [...namedRows(data.wells).map(entry("well")), ...namedRows(data.facilities).map(entry("facility"))];
  }, [data]);
  const q = key(text);
  const matches = useMemo(() => {
    if (q.length < 2) return [];
    const out = [];
    for (const item of index) {
      if (item.text.includes(q)) out.push(item);
      if (out.length === LIMIT) break;
    }
    return out;
  }, [index, q]);
  const choose = item => {
    setOpen(false);
    setText(item.name || item.id);
    onChoose(item);
  };
  return (
    <div style={s.box} onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <input type="search" value={text} placeholder="Search wells and facilities" aria-label="Search wells and facilities"
        style={s.input} onChange={e => { setText(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
        onKeyDown={e => {
          if (e.key === "Enter" && matches[0]) choose(matches[0]);
          if (e.key === "Escape") setOpen(false);
        }} />
      {open && q.length >= 2 && (
        <ul style={s.list} role="listbox" aria-label="Matches">
          {matches.length ? matches.map(m => (
            <li key={`${m.kind}${m.id}`}>
              <button type="button" style={s.option} onClick={() => choose(m)}>
                <span style={s.name}>{m.name || m.id}</span>
                <span style={s.id}>{m.kind === "well" ? `WA ${m.id}` : m.id}</span>
              </button>
            </li>
          )) : <li style={s.none}>No matches</li>}
        </ul>
      )}
    </div>
  );
}

const s = {
  box: { position: "relative", minWidth: 0, flex: "0 1 300px" },
  input: { ...ui.input, minWidth: 0, width: "100%", boxSizing: "border-box", padding: "6px 10px" },
  list: { position: "absolute", zIndex: 20, top: "100%", left: 0, right: 0, margin: 0, padding: 0, listStyle: "none",
          background: C.header, border: `1px solid ${C.border}`, maxHeight: 360, overflowY: "auto",
          boxShadow: "0 4px 10px rgba(0,0,0,0.35)" },
  option: { display: "flex", justifyContent: "space-between", gap: 10, width: "100%", background: "none", border: "none",
            borderBottom: `1px solid ${C.panel}`, color: C.text, fontFamily: "inherit", fontSize: 13, padding: "6px 10px",
            textAlign: "left", cursor: "pointer" },
  name: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  id: { color: C.muted, flex: "none" },
  none: { padding: "6px 10px", fontSize: 13, color: C.muted }
};
