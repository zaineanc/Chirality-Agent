import React from "react";
import { C, FONT_DISPLAY } from "../../styles/theme";
import { FrameBand } from "../layout/Frame";
import { FilterBar } from "../layout/FilterBar";

// A page's title and one muted line under it, with controls (e.g. the operator picker) on the right
// compact: a smaller title and no space under it (a one-screen page)
// band: the Operators page's top, for a page that is a <ViewFrame full>: the title band (title and its line side by
//   side, the page's `actions` at the right end), then the filter bar with the page's filters (children: <Filter>s)
export default function PageHeader({ title, sub, children, actions, compact = false, band = false }) {
  if (band) {
    return (
      <>
        <FrameBand style={s.band}>
          <div style={s.bandTitle}>
            <h1 style={s.titleBand}>{title}</h1>
            {sub && <span style={s.sub}>{sub}</span>}
          </div>
          {actions && <div style={s.bandControls}>{actions}</div>}
        </FrameBand>
        {children && <FilterBar>{children}</FilterBar>}
      </>
    );
  }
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
  sub: { fontSize: 13, color: C.muted },
  band: { display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "8px 16px", flex: "none" },
  bandTitle: { display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 12px", minWidth: 0 },
  titleBand: { margin: 0, display: "inline-flex", alignItems: "center", gap: 6, fontFamily: FONT_DISPLAY, fontSize: 22,
               fontWeight: 700, color: C.text },
  bandControls: { display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }
};
