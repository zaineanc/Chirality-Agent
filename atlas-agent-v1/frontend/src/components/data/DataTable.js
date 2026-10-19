import React, { useState } from "react";
import Button from "../common/Button";
import DownloadIcon from "../common/DownloadIcon";
import { C, ui } from "../../styles/theme";

// "Show as table" under a chart or panel of the Data overview: the numbers it draws, as a table, and Export table (CSV)
// for exactly those rows, saved in the browser (no backend call).
//   columns: [{ key, label, value: row => number | text | null (the CSV's value), format: v => the table's text
//               (none = as is), digits: decimals in the CSV (default 1), csvOnly: in the CSV but not the table }]
//   Number columns are right-aligned.
//   rows: oldest / largest first (the CSV's order); newestFirst shows the table the other way round
//   file: the CSV's name without ".csv"; actions: more buttons beside the export (optional)

// Saves rows (header first) as a CSV file; text with a comma, quote or line break is quoted
export function saveCsv(name, rows) {
  const cell = v => (v == null ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replaceAll('"', '""')}"` : String(v));
  const blob = new Blob([rows.map(r => r.map(cell).join(",")).join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

// A file name from its parts: lower case, words joined by "_", empty parts left out ("2022-01" keeps its dash)
export const fileName = (...parts) => parts.filter(Boolean)
  .map(p => String(p).toLowerCase().replace(/[^a-z0-9-]+/g, "_").replace(/^_|_$/g, "")).join("_");

export default function DataTable({ columns, rows, file, newestFirst = false, actions = null }) {
  const [open, setOpen] = useState(false);
  const shown = columns.filter(c => !c.csvOnly);
  const numeric = Object.fromEntries(shown.map(c => [c.key, rows.some(r => typeof c.value(r) === "number")]));
  const ordered = newestFirst ? [...rows].reverse() : rows;
  const display = (c, v) => (v == null || v === "" ? "—" : c.format ? c.format(v) : v);
  const exportCsv = () => {
    const raw = (c, v) => (typeof v === "number" ? Number(v.toFixed(c.digits ?? 1)) : v);
    saveCsv(`${file}.csv`, [columns.map(c => c.label), ...rows.map(r => columns.map(c => raw(c, c.value(r))))]);
  };
  return (
    <>
      <div style={s.bar}>
        <button type="button" style={ui.linkBtn} onClick={() => setOpen(v => !v)} aria-expanded={open}>
          {open ? "▾ Hide table" : "▸ Show as table"}
        </button>
      </div>
      {open && (
        <>
          <div style={s.wrap}>
            <table style={s.table}>
              <thead>
                <tr>{shown.map(c => <th key={c.key} style={numeric[c.key] ? s.thNum : s.th}>{c.label}</th>)}</tr>
              </thead>
              <tbody>
                {ordered.map((r, i) => (
                  <tr key={i}>
                    {shown.map(c => <td key={c.key} style={numeric[c.key] ? s.tdNum : s.td}>{display(c, c.value(r))}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={s.bar}>
            <span style={s.actions}>
              {actions}
              <Button variant="secondary" style={s.exportButton} disabled={!rows.length} onClick={exportCsv}>
                <DownloadIcon />Export table (CSV)
              </Button>
            </span>
          </div>
        </>
      )}
    </>
  );
}

const s = {
  bar: { display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 10 },
  actions: { display: "inline-flex", alignItems: "center", gap: 16, flexWrap: "wrap" },
  exportButton: { padding: "7px 12px" },
  wrap: { maxHeight: 360, overflow: "auto", marginTop: 10, border: `1px solid ${C.border}` },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { position: "sticky", top: 0, background: C.nav, color: C.gold, textAlign: "left", padding: "6px 10px", fontWeight: 700 },
  thNum: { position: "sticky", top: 0, background: C.nav, color: C.gold, textAlign: "right", padding: "6px 10px", fontWeight: 700 },
  td: { padding: "4px 10px", color: C.textSoft, borderTop: `1px solid ${C.panelAlt}`, whiteSpace: "nowrap" },
  tdNum: { padding: "4px 10px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums",
           borderTop: `1px solid ${C.panelAlt}`, whiteSpace: "nowrap" }
};
