import React from "react";
import { C } from "../../styles/theme";

// A page's title and one muted line under it, with controls (e.g. the operator picker) on the right
export default function PageHeader({ title, sub, children }) {
  return (
    <div style={s.head}>
      <div style={s.titleBlock}>
        <h1 style={s.title}>{title}</h1>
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
  sub: { fontSize: 13, color: C.muted }
};
