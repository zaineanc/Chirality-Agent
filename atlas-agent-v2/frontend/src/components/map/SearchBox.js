import React, { useEffect, useRef, useState } from "react";
import { Search } from "lucide-react";
import { getMapSearch } from "../../api/client";
import Icon from "../common/Icon";
import { C, ui } from "../../styles/theme";

// The Map page's search: wells and facilities of every province by name, WA or licence number, facility code or survey
// location (asked of the backend, which holds every point; the map itself only has the points in view); the first 20
// matches, picking one flies there and opens it.
const WAIT = 220;  // ms after the last key before asking

// target: target-list names, or operator: a company group's name (Snapshot), keeps one operator's wells and facilities
// preset: { text, at } typed into the box with its matches open (the guided demo); null clears what it typed
export default function SearchBox({ target, operator, province, onChoose, preset }) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (preset) setText(preset.text);
    else setText("");
    setOpen(!!preset);
  }, [preset]);
  const [matches, setMatches] = useState([]);
  const [busy, setBusy] = useState(false);
  const asked = useRef(0);
  const q = text.trim();

  useEffect(() => {
    if (q.length < 2) return setMatches([]);
    const n = ++asked.current;
    setBusy(true);
    const timer = setTimeout(() => {
      getMapSearch(q, target || null, province || null, operator || null)
        .then(found => { if (n === asked.current) setMatches(found); })
        .catch(() => { if (n === asked.current) setMatches([]); })
        .finally(() => { if (n === asked.current) setBusy(false); });
    }, WAIT);
    return () => clearTimeout(timer);
  }, [q, target, operator, province]);

  const choose = item => {
    setOpen(false);
    setText(item.label || item.id);
    onChoose(item);
  };
  // the matches, or one line saying none came back yet
  let noneText = "No matches";
  if (busy) noneText = "Searching…";
  let options = <li style={s.none}>{noneText}</li>;
  if (matches.length) {
    options = matches.map(m => (
      <li key={`${m.kind}${m.id}`}>
        <button type="button" style={s.option} onClick={() => choose(m)}>
          <span style={s.name}>{m.label || m.id}</span>
          <span style={s.id}>{m.sub || m.id}</span>
        </button>
      </li>
    ));
  }
  return (
    <div className="search-box" style={s.box} onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <span style={s.icon} aria-hidden="true"><Icon as={Search} size={15} /></span>
      <input type="search" value={text} placeholder="Search" aria-label="Search wells and facilities"
        style={s.input} onChange={e => { setText(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
        onKeyDown={e => {
          if (e.key === "Enter" && matches[0]) choose(matches[0]);
          if (e.key === "Escape") setOpen(false);
        }} />
      {open && q.length >= 2 && (
        <ul style={s.list} role="listbox" aria-label="Matches">
          {options}
        </ul>
      )}
    </div>
  );
}

const s = {
  box: { position: "relative", minWidth: 0, width: "100%" },
  input: { ...ui.input, minWidth: 0, width: "100%", boxSizing: "border-box", padding: "6px 10px 6px 32px" },
  icon: { position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: C.muted, display: "flex",
          pointerEvents: "none" },
  list: { position: "absolute", zIndex: 20, top: "100%", left: 0, right: 0, margin: 0, padding: 0, listStyle: "none",
          background: C.surface, border: `1px solid ${C.line}`, maxHeight: 360, overflowY: "auto",
          boxShadow: C.shadowFloat },
  option: { display: "flex", justifyContent: "space-between", gap: 10, width: "100%", background: "none", border: "none",
            borderBottom: `1px solid ${C.surface}`, color: C.text, fontFamily: "inherit", fontSize: 13, padding: "6px 10px",
            textAlign: "left", cursor: "pointer" },
  name: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  id: { color: C.muted, flex: "none", maxWidth: "50%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  none: { padding: "6px 10px", fontSize: 13, color: C.muted }
};
