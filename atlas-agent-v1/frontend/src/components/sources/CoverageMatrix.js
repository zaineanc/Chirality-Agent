import React, { useState } from "react";
import { C, tint } from "../../styles/theme";

// The brief's variables (rows) against the data sources (columns, grouped by provider): a dot where a source feeds a
// variable, and each variable's status. Hovering a row or a column lights it up; a variable's note (what exactly is
// covered) is its row's tooltip. Wide, so it scrolls sideways inside its card on a phone.
export const STATUS = {
  covered: { label: "Covered", icon: "●", color: C.good },
  partial: { label: "Partial", icon: "◐", color: C.caution },
  limited: { label: "Limited", icon: "○", color: C.muted }
};

export default function CoverageMatrix({ brief, sources }) {
  const [hover, setHover] = useState({ row: null, col: null });
  const providers = [];
  for (const src of sources) {
    const last = providers[providers.length - 1];
    if (last && last.name === src.provider) last.count += 1;
    else providers.push({ name: src.provider, count: 1 });
  }
  const lit = (row, col) => hover.row === row || hover.col === col;

  return (
    <div style={s.wrap} onPointerLeave={() => setHover({ row: null, col: null })}>
      <table style={s.table}>
        <thead>
          <tr>
            <th className="matrix-var" style={s.corner} rowSpan={2}>Variable</th>
            {providers.map((p, i) => (
              <th key={p.name} colSpan={p.count} style={{ ...s.provider, ...(i ? s.groupStart : {}) }}>{p.name}</th>
            ))}
          </tr>
          <tr>
            {sources.map((src, c) => (
              <th key={src.name} title={src.name} onPointerEnter={() => setHover({ row: null, col: c })}
                style={{ ...s.colHead, ...(c && src.provider !== sources[c - 1].provider ? s.groupStart : {}),
                         ...(hover.col === c ? s.lit : {}) }}>
                {src.short}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {brief.map((v, r) => {
            const st = STATUS[v.status];
            return (
              <tr key={v.key}>
                <th scope="row" className="matrix-var" style={{ ...s.rowHead, ...(hover.row === r ? s.litSolid : {}) }}
                  onPointerEnter={() => setHover({ row: r, col: null })} title={v.note}>
                  <span style={s.rowTop}>
                    <span style={s.varName}>{v.label}</span>
                    <span style={{ ...s.status, color: st.color, borderColor: st.color }}>
                      <span aria-hidden="true">{st.icon}</span> {st.label}
                    </span>
                  </span>
                </th>
                {sources.map((src, c) => {
                  const on = src.feeds.includes(v.key);
                  return (
                    <td key={src.name} onPointerEnter={() => setHover({ row: r, col: c })}
                      title={on ? `${src.name} feeds ${v.label.toLowerCase()}` : undefined}
                      style={{ ...s.cell, ...(c && src.provider !== sources[c - 1].provider ? s.groupStart : {}),
                               ...(lit(r, c) ? s.lit : {}) }}>
                      {on ? <span style={s.dot} aria-label={`${src.short}: yes`} /> : <span style={s.empty} aria-hidden="true" />}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const s = {
  wrap: { overflowX: "auto" },
  table: { width: "100%", borderCollapse: "collapse", minWidth: 940 },
  // The variable column stays in place while the sources scroll sideways (phones); it needs a solid background
  corner: { textAlign: "left", verticalAlign: "bottom", padding: "0 12px 8px 0", fontSize: 12, fontWeight: 600, color: C.muted, borderBottom: `1px solid ${C.line}`, width: 260,
            position: "sticky", left: 0, background: C.surface, zIndex: 1 },
  provider: { fontSize: 12, fontWeight: 600, color: C.text,
              padding: "0 6px 4px", textAlign: "center", borderBottom: `1px solid ${C.line}` },
  colHead: { fontSize: 12, fontWeight: 700, color: C.textSoft, padding: "6px 4px 8px", textAlign: "center", verticalAlign: "bottom",
             borderBottom: `1px solid ${C.line}`, lineHeight: 1.2, minWidth: 64 },
  groupStart: { borderLeft: `1px solid ${C.line}` },
  rowHead: { textAlign: "left", padding: "8px 12px 8px 0", borderBottom: `1px solid ${C.raised}`, fontWeight: 400,
             position: "sticky", left: 0, background: C.surface, zIndex: 1 },
  rowTop: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 },
  varName: { fontSize: 14, fontWeight: 700, color: C.text },
  status: { fontSize: 12, fontWeight: 600, border: "1px solid", borderRadius: 6, padding: "1px 8px", whiteSpace: "nowrap" },
  cell: { textAlign: "center", borderBottom: `1px solid ${C.raised}`, padding: 4 },
  lit: { background: tint(C.subject, 8) },
  litSolid: { background: `color-mix(in srgb, ${C.subject} 8%, ${C.surface})` },  // the same highlight, opaque, for the pinned column
  dot: { display: "inline-block", width: 12, height: 12, borderRadius: "50%", background: C.text, boxShadow: `0 0 0 2px ${C.surface}` },
  empty: { display: "inline-block", width: 4, height: 4, borderRadius: "50%", background: C.line }
};
