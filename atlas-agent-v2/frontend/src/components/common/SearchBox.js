import React from "react";
import { Search } from "lucide-react";
import Icon from "./Icon";
import { C, ui } from "../../styles/theme";

// The title band's search field (Snapshot, Water): a magnifier and the field, the placeholder naming what it finds.
// `list` ties it to a <datalist> passed as children (suggested names); onChange gets the text typed.
export default function SearchBox({ value, onChange, placeholder, label, list, children, width = 170 }) {
  return (
    <label style={{ ...s.box, width }}>
      <Icon as={Search} />
      <input type="search" list={list} value={value} onChange={e => onChange(e.target.value)} placeholder={placeholder}
        aria-label={label} style={s.input} />
      {children}
    </label>
  );
}

const s = {
  box: { ...ui.input, minWidth: 0, maxWidth: "100%", padding: "4px 9px", display: "inline-flex", alignItems: "center",
         gap: 6, color: C.muted },
  input: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "none", color: C.text, font: "inherit",
           fontSize: 13 }
};
