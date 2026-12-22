import React, { useRef } from "react";
import Sparkline from "../charts/Sparkline";
import { C, FONT_DISPLAY, R } from "../../styles/theme";

// The Data overview's list of views (tabs): each with its headline figure, a line under it and, for a series, a small
// trend. Picking one shows it in the stage beside the list. ↑ ↓ (or ← → on a phone, where the list is a row) move
// between views. views: [{ key, label, value (false: no figure line), sub, trend }]
export default function ViewList({ views, value, onChange, horizontal = false, controls = "data-stage", label = "Views" }) {
  const refs = useRef({});
  const onKey = e => {
    let back = "ArrowUp", forward = "ArrowDown";
    if (horizontal) {
      back = "ArrowLeft";
      forward = "ArrowRight";
    }
    let step = 0;
    if (e.key === forward) step = 1;
    else if (e.key === back) step = -1;
    if (!step) return;
    e.preventDefault();
    const i = views.findIndex(v => v.key === value);
    const next = views[(i + step + views.length) % views.length];
    onChange(next.key);
    refs.current[next.key]?.focus();
  };
  // The phone's row of chips, or the list of views
  let orientation = "vertical", rowClass, listStyle = s.list;
  if (horizontal) {
    orientation = "horizontal";
    rowClass = "data-views-row";
    listStyle = s.row;
  }
  return (
    <div role="tablist" aria-label={label} aria-orientation={orientation} onKeyDown={onKey}
      className={rowClass} style={listStyle}>
      {views.map(v => {
        const on = v.key === value;
        // Only the picked tab is in the Tab order (arrows move between tabs); its trend takes the subject colour
        let tabIndex = -1, accent = C.muted;
        if (on) {
          tabIndex = 0;
          accent = C.subject;
        }
        return (
          <button key={v.key} ref={el => { refs.current[v.key] = el; }} type="button" role="tab" id={`view-${v.key}`}
            aria-selected={on} aria-controls={controls} tabIndex={tabIndex} onClick={() => onChange(v.key)}
            style={{ ...s.item, ...(horizontal && s.itemRow), ...(on && s.itemOn) }}>
            <span style={s.text}>
              <span style={{ ...s.label, ...(on && { color: C.text }) }}>{v.label}</span>
              {!horizontal && v.value !== false && <span style={s.value}>{v.value ?? "—"}</span>}
              {!horizontal && v.sub && <span style={s.sub}>{v.sub}</span>}
            </span>
            {!horizontal && v.trend && <Sparkline values={v.trend} width={72} height={28} zero={false}
              accent={accent} />}
          </button>
        );
      })}
    </div>
  );
}

const s = {
  list: { display: "flex", flexDirection: "column", gap: 2 },
  row: { display: "flex", gap: 6, overflowX: "auto", scrollbarWidth: "none" },
  item: {
    display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, width: "100%", textAlign: "left",
    background: "transparent", border: "1px solid transparent", borderRadius: R.control, padding: "8px 12px",
    cursor: "pointer", fontFamily: "inherit", color: C.textSoft
  },
  itemRow: { width: "auto", flex: "none", borderRadius: R.chip, padding: "7px 14px", background: "transparent",
             border: `1px solid ${C.line}` },
  itemOn: { background: C.raised },
  text: { display: "flex", flexDirection: "column", gap: 2, minWidth: 0 },
  label: { fontSize: 13, fontWeight: 600, color: C.textSoft, whiteSpace: "nowrap" },
  value: { fontFamily: FONT_DISPLAY, fontSize: 18, fontWeight: 700, color: C.text, lineHeight: 1.15, whiteSpace: "nowrap",
           overflow: "hidden", textOverflow: "ellipsis", fontVariantNumeric: "tabular-nums" },
  sub: { fontSize: 12, color: C.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }
};
