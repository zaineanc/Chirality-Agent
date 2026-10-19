import React, { useMemo, useRef, useState } from "react";
import Button from "../common/Button";
import DownloadIcon from "../common/DownloadIcon";
import { FilterEditor, columnKinds, filterTest, describe } from "./TableFilters";
import { C, ui } from "../../styles/theme";

// "Show as table" under a chart or panel of the Data overview: the numbers it draws, as a table with a search box and
// filters (TableFilters.js) and pages of PAGE_SIZE rows, and Export table (CSV) for every row the search and filters
// keep (all pages), saved in the browser (no backend call).
//   columns: [{ key, label, value: row => number | text | null (the CSV's value), format: v => the table's text
//               (none = as is), digits: decimals in the CSV (default 1), csvOnly: in the CSV but not the table }]
//   Number columns are right-aligned.
//   rows: oldest / largest first (the CSV's order); newestFirst shows the table the other way round
//   file: the CSV's name without ".csv"; actions: more buttons beside the export (optional)
//   collapsible: false = always shown, with no "Show as table" toggle (a page that is the table); height: its max height
const PAGE_SIZE = 100;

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

const display = (c, v) => (v == null || v === "" ? "—" : c.format ? c.format(v) : v);

export default function DataTable({ columns, rows, file, newestFirst = false, actions = null, collapsible = true,
                                    height = 360 }) {
  const [opened, setOpen] = useState(false);
  const open = opened || !collapsible;
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState([]);
  const [editing, setEditing] = useState(null);  // null, "new", or the id of the filter being edited
  const [page, setPage] = useState(0);
  const nextId = useRef(1);
  const shown = columns.filter(c => !c.csvOnly);
  const kinds = useMemo(() => columnKinds(shown, rows), [rows, columns]);  // eslint-disable-line react-hooks/exhaustive-deps
  const numeric = Object.fromEntries(shown.map(c => [c.key, kinds[c.key].kind === "number"]));
  // A filter on a column the table no longer has (another measure picked) is dropped
  const live = filters.filter(f => shown.some(c => c.key === f.key));

  // Rows matching the search (any column's text as shown, or its raw value) and every filter
  const kept = useMemo(() => {
    const tests = live.map(f => filterTest(f, shown.find(c => c.key === f.key), display));
    const needle = search.trim().toLowerCase();
    if (needle) {
      tests.push(r => shown.some(c => {
        const v = c.value(r);
        return String(display(c, v)).toLowerCase().includes(needle) || String(v ?? "").toLowerCase().includes(needle);
      }));
    }
    return tests.length ? rows.filter(r => tests.every(t => t(r))) : rows;
  }, [rows, columns, filters, search]);  // eslint-disable-line react-hooks/exhaustive-deps

  const ordered = newestFirst ? [...kept].reverse() : kept;
  const pages = Math.max(1, Math.ceil(ordered.length / PAGE_SIZE));
  const current = Math.min(page, pages - 1);  // the rows can shrink under a page (a filter, a shorter range)
  const pageRows = ordered.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE);
  const narrowed = live.length > 0 || search.trim() !== "";

  const save = f => {
    setFilters(fs => (f.id ? fs.map(x => (x.id === f.id ? f : x)) : [...fs, { ...f, id: nextId.current++ }]));
    setEditing(null);
    setPage(0);
  };
  const remove = id => { setFilters(fs => fs.filter(x => x.id !== id)); setEditing(null); setPage(0); };
  const clearAll = () => { setFilters([]); setSearch(""); setEditing(null); setPage(0); };
  const editingFilter = typeof editing === "number" ? live.find(f => f.id === editing) : null;

  const exportCsv = () => {
    const raw = (c, v) => (typeof v === "number" ? Number(v.toFixed(c.digits ?? 1)) : v);
    saveCsv(`${file}.csv`, [columns.map(c => c.label), ...kept.map(r => columns.map(c => raw(c, c.value(r))))]);
  };
  return (
    <>
      {collapsible && (
        <div style={s.bar}>
          <button type="button" style={ui.linkBtn} onClick={() => setOpen(v => !v)} aria-expanded={open}>
            {open ? "▾ Hide table" : "▸ Show as table"}
          </button>
        </div>
      )}
      {open && (
        <>
          <div style={s.toolbar}>
            <input type="search" style={s.search} value={search} placeholder="Search"
              onChange={e => { setSearch(e.target.value); setPage(0); }} aria-label="Search the table" />
            <button type="button" data-filter-trigger style={{ ...s.addFilter, ...(editing === "new" ? s.on : {}) }}
              onClick={() => setEditing(editing === "new" ? null : "new")} aria-expanded={editing === "new"}>+ Filter</button>
            {live.map(f => (
              <span key={f.id} style={{ ...s.chip, ...(editing === f.id ? s.on : {}) }}>
                <button type="button" data-filter-trigger style={s.chipText} title="Edit filter"
                  onClick={() => setEditing(editing === f.id ? null : f.id)}>
                  {describe(f, shown.find(c => c.key === f.key))}
                </button>
                <button type="button" style={s.chipX} onClick={() => remove(f.id)} aria-label="Remove filter">×</button>
              </span>
            ))}
            <span style={s.count}>
              {narrowed ? `${kept.length.toLocaleString()} of ${rows.length.toLocaleString()} rows` : `${rows.length.toLocaleString()} rows`}
              {narrowed && <button type="button" style={ui.linkBtn} onClick={clearAll}>Clear all</button>}
            </span>
          </div>
          {editing != null && (editing === "new" || editingFilter) && (
            <FilterEditor key={editing} columns={shown} kinds={kinds} initial={editingFilter}
              onApply={save} onRemove={() => remove(editing)} onCancel={() => setEditing(null)} />
          )}
          <div style={{ ...s.wrap, maxHeight: height }}>
            <table style={s.table}>
              <thead style={s.thead}>
                <tr>{shown.map(c => <th key={c.key} style={numeric[c.key] ? s.thNum : s.th}>{c.label}</th>)}</tr>
              </thead>
              <tbody>
                {pageRows.map((r, i) => (
                  <tr key={i}>
                    {shown.map(c => <td key={c.key} style={numeric[c.key] ? s.tdNum : s.td}>{display(c, c.value(r))}</td>)}
                  </tr>
                ))}
                {!pageRows.length && (
                  <tr><td colSpan={shown.length} style={{ ...s.td, color: C.muted }}>No rows match.</td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div style={s.bar}>
            {pages > 1 && (
              <span style={s.pager} role="navigation" aria-label="Table pages">
                <button type="button" style={{ ...ui.linkBtn, ...(current === 0 ? s.off : {}) }} disabled={current === 0}
                  onClick={() => setPage(current - 1)}>‹ Prev</button>
                <span style={s.pageText}>
                  {(current * PAGE_SIZE + 1).toLocaleString()}–{(current * PAGE_SIZE + pageRows.length).toLocaleString()} of{" "}
                  {ordered.length.toLocaleString()} · page {current + 1} of {pages}
                </span>
                <button type="button" style={{ ...ui.linkBtn, ...(current === pages - 1 ? s.off : {}) }}
                  disabled={current === pages - 1} onClick={() => setPage(current + 1)}>Next ›</button>
              </span>
            )}
            <span style={s.actions}>
              {actions}
              <Button variant="secondary" style={s.exportButton} disabled={!kept.length} onClick={exportCsv}>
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
  bar: { display: "flex", justifyContent: "flex-end", alignItems: "center", gap: "10px 24px", flexWrap: "wrap", marginTop: 10 },
  toolbar: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8, marginTop: 10 },
  search: { ...ui.input, minWidth: 0, width: 180, fontSize: 13, padding: "5px 8px" },
  addFilter: {
    background: "transparent", color: C.gold, border: `1px dashed ${C.gold}`, borderRadius: 2, padding: "5px 10px",
    fontFamily: "inherit", fontSize: 13, fontWeight: 700, cursor: "pointer", whiteSpace: "nowrap"
  },
  chip: { display: "inline-flex", alignItems: "stretch", border: `1px solid ${C.border}`, borderRadius: 2, background: C.panelAlt,
          maxWidth: "100%" },
  chipText: {
    background: "none", border: "none", color: C.text, fontFamily: "inherit", fontSize: 13, padding: "5px 4px 5px 10px",
    cursor: "pointer", textAlign: "left", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap"
  },
  chipX: { background: "none", border: "none", color: C.muted, fontFamily: "inherit", fontSize: 16, lineHeight: 1,
           padding: "0 8px", cursor: "pointer" },
  on: { border: `1px solid ${C.gold}` },  // the filter being added or edited
  count: { marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 12, fontSize: 12, color: C.muted,
           whiteSpace: "nowrap" },
  actions: { display: "inline-flex", alignItems: "center", gap: 16, flexWrap: "wrap" },
  pager: { display: "inline-flex", alignItems: "center", gap: 14, flexWrap: "wrap", marginRight: "auto" },
  off: { opacity: 0.35, cursor: "default" },
  pageText: { fontSize: 12, color: C.textSoft, fontVariantNumeric: "tabular-nums" },
  exportButton: { padding: "7px 12px" },
  wrap: { overflow: "auto", marginTop: 10, border: `1px solid ${C.border}` },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  thead: { position: "sticky", top: 0, zIndex: 1, background: C.nav },
  th: { background: C.nav, color: C.gold, textAlign: "left", padding: "6px 10px", fontWeight: 700 },
  thNum: { background: C.nav, color: C.gold, textAlign: "right", padding: "6px 10px", fontWeight: 700 },
  td: { padding: "4px 10px", color: C.textSoft, borderTop: `1px solid ${C.panelAlt}`, whiteSpace: "nowrap" },
  tdNum: { padding: "4px 10px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums",
           borderTop: `1px solid ${C.panelAlt}`, whiteSpace: "nowrap" }
};
