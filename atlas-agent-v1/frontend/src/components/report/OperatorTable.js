import React from "react";
import { C } from "../../styles/theme";
import { OPERATOR_FIELDS, NOT_IN_SOURCES } from "../../constants/operatorFields";
import { toHeader } from "../../utils/format";

// The report's operator table; columns with no evidence for any operator are hidden
export default function OperatorTable({ rows }) {
  const keys = OPERATOR_FIELDS.filter(k => rows.some(row => row[k] && String(row[k]).trim() !== NOT_IN_SOURCES));
  return (
    <div style={s.wrapper}>
      <table className="atlas-table" style={s.table}>
        <thead>
          <tr>{keys.map(k => <th key={k} style={s.th}>{toHeader(k)}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => {
            let background = C.raised;  // striped rows
            if (i % 2 === 0) background = C.surface;
            return (
              <tr key={i} style={{ background }}>
                {keys.map(k => <td key={k} style={s.td}>{row[k]}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const s = {
  wrapper: { overflowX: "auto", marginTop: 8, borderRadius: 4, border: `1px solid ${C.line}` },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: {
    background: C.surface, color: C.text, fontWeight: 700, padding: "8px 12px", textAlign: "left",
    whiteSpace: "nowrap", borderBottom: `1px solid ${C.line}`
  },
  td: { padding: "8px 12px", color: C.textSoft, borderBottom: `1px solid ${C.line}`, verticalAlign: "top" }
};
