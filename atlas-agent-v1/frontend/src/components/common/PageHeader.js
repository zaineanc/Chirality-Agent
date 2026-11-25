import React from "react";
import { C } from "../../styles/theme";

// A page's title and one muted line under it, with controls (e.g. the operator picker) on the right
// compact: a smaller title and no space under it (a one-screen page)
export default function PageHeader({ title, sub, children, compact = false }) {
  let head = s.head, titleStyle = s.title;
  if (compact) {
    head = { ...s.head, ...s.headCompact };
    titleStyle = { ...s.title, ...s.titleCompact };
  }
  return (
    <div style={head}>
      <div style={s.titleBlock}>
        <h1 style={titleStyle}>{title}</h1>
        {sub && <div style={s.sub}>{sub}</div>}
      </div>
      {children}
    </div>
  );
}

const s = {
  head: { display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: 16, marginBottom: 16 },
  titleBlock: { display: "flex", flexDirection: "column", gap: 4 },
  title: { margin: 0, fontSize: 28, color: C.text, fontWeight: 700 },
  headCompact: { marginBottom: 0, flex: "none" },
  titleCompact: { fontSize: 22 },
  sub: { fontSize: 13, color: C.muted }
};
