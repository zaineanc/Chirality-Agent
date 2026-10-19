import React, { useMemo, useRef, useState } from "react";
import Button from "../common/Button";
import DownloadIcon from "../common/DownloadIcon";
import { FilterEditor, columnKinds, filterTest, describe } from "./TableFilters";
import { saveBlob } from "../../utils/saveFile";
import { C, ui } from "../../styles/theme";

// "Show as table" under a chart or panel of the Data overview, or a page's main table: the rows with a search box,
// filters (TableFilters.js), sorting (click a header: largest / A–Z first, again to reverse, a third time for the
// table's own order), pages of PAGE_SIZE rows and Export table (CSV) of every row kept (all pages, the columns shown).
// The first column stays in view while scrolling sideways; rows are striped and highlight under the pointer
// (`.data-table` in global.css). Wide tables group their columns: a header band names each group, and Columns shows
// or hides whole groups.
//   columns: [{ key, label, value: row => number | text | null (the CSV's value), format: v => the table's text
//               (none = as is), digits: decimals in the CSV (default 1), csvOnly: in the CSV but not the table,
//               group: the column group's name (optional) }]
//   Number columns are right-aligned.
//   rows: oldest / largest first (the CSV's order); newestFirst shows the table the other way round
//   file: the CSV's name without ".csv"; actions: more buttons beside the export (optional)
//   collapsible: false = always shown, with no "Show as table" toggle (a page that is the table); height: its max height
const PAGE_SIZE = 100;

// Saves rows (header first) as a CSV file; text with a comma, quote or line break is quoted
export function saveCsv(name, rows) {
  const cell = v => (v == null ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replaceAll('"', '""')}"` : String(v));
  saveBlob(name, new Blob([rows.map(r => r.map(cell).join(",")).join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" }));
}

// A file name from its parts: lower case, words joined by "_", empty parts left out ("2022-01" keeps its dash)
export const fileName = (...parts) => parts.filter(Boolean)
  .map(p => String(p).toLowerCase().replace(/[^a-z0-9-]+/g, "_").replace(/^_|_$/g, "")).join("_");

const display = (c, v) => (v == null || v === "" ? "—" : c.format ? c.format(v) : v);
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

// Sorts rows by a column: numbers by value, text A–Z (numbers inside text in order); blanks always last
function sortRows(rows, column, dir) {
  const keyed = rows.map(r => [column.value(r), r]);
  const blank = v => v == null || v === "";
  keyed.sort(([a], [b]) => {
    if (blank(a) || blank(b)) return blank(a) - blank(b);
    const order = typeof a === "number" && typeof b === "number" ? a - b : collator.compare(String(a), String(b));
    return dir === "asc" ? order : -order;
  });
  return keyed.map(([, r]) => r);
}

export default function DataTable({ columns, rows, file, newestFirst = false, actions = null, collapsible = true,
                                    height = 360 }) {
  const [opened, setOpen] = useState(false);
  const open = opened || !collapsible;
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState([]);
  const [editing, setEditing] = useState(null);  // null, "new", "columns", or the id of the filter being edited
  const [sort, setSort] = useState(null);        // { key, dir: "asc" | "desc" } or null = the table's own order
  const [hidden, setHidden] = useState([]);      // column groups hidden with Columns
  const [page, setPage] = useState(0);
  const nextId = useRef(1);
  const tableColumns = columns.filter(c => !c.csvOnly);
  const groups = [...new Set(tableColumns.map(c => c.group).filter(Boolean))];
  const shown = tableColumns.filter(c => !hidden.includes(c.group));
  const kinds = useMemo(() => columnKinds(tableColumns, rows), [rows, columns]);  // eslint-disable-line react-hooks/exhaustive-deps
  const numeric = Object.fromEntries(tableColumns.map(c => [c.key, kinds[c.key].kind === "number"]));
  // A filter on a column the table no longer has (another measure picked) is dropped
  const live = filters.filter(f => tableColumns.some(c => c.key === f.key));
  const sortColumn = sort && tableColumns.find(c => c.key === sort.key);

  // Rows matching the search (any column shown: its text, or its raw value) and every filter, then sorted
  const kept = useMemo(() => {
    const tests = live.map(f => filterTest(f, tableColumns.find(c => c.key === f.key), display));
    const needle = search.trim().toLowerCase();
    if (needle) {
      tests.push(r => shown.some(c => {
        const v = c.value(r);
        return String(display(c, v)).toLowerCase().includes(needle) || String(v ?? "").toLowerCase().includes(needle);
      }));
    }
    return tests.length ? rows.filter(r => tests.every(t => t(r))) : rows;
  }, [rows, columns, filters, search, hidden]);  // eslint-disable-line react-hooks/exhaustive-deps
  const ordered = useMemo(() => (sortColumn ? sortRows(kept, sortColumn, sort.dir) : newestFirst ? [...kept].reverse() : kept),
    [kept, sortColumn, sort, newestFirst]);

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
  // Header click: numbers largest first, text A–Z; again: the other way; a third time: back to the table's own order
  const sortBy = c => {
    const first = numeric[c.key] ? "desc" : "asc";
    setSort(s => (!s || s.key !== c.key ? { key: c.key, dir: first }
      : s.dir === first ? { key: c.key, dir: first === "asc" ? "desc" : "asc" } : null));
    setPage(0);
  };
  const toggleGroup = g => setHidden(h => (h.includes(g) ? h.filter(x => x !== g) : [...h, g]));

  const exportCsv = () => {
    const out = columns.filter(c => c.csvOnly || !hidden.includes(c.group));
    const raw = (c, v) => (typeof v === "number" ? Number(v.toFixed(c.digits ?? 1)) : v);
    saveCsv(`${file}.csv`, [out.map(c => c.label), ...ordered.map(r => out.map(c => raw(c, c.value(r))))]);
  };

  // The group band: one cell per run of columns in the same group
  const bands = [];
  for (const c of shown) {
    const last = bands[bands.length - 1];
    if (last && last.group === (c.group || "")) last.span += 1;
    else bands.push({ group: c.group || "", span: 1 });
  }
  const pageButton = (label, to, off, aria) => (
    <button type="button" style={{ ...ui.linkBtn, ...(off ? s.off : {}) }} disabled={off} aria-label={aria}
      onClick={() => setPage(to)}>{label}</button>
  );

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
            <button type="button" data-filter-trigger style={{ ...s.tool, ...(editing === "new" ? s.on : {}) }}
              onClick={() => setEditing(editing === "new" ? null : "new")} aria-expanded={editing === "new"}>+ Filter</button>
            {groups.length > 1 && (
              <button type="button" style={{ ...s.tool, ...(editing === "columns" ? s.on : {}) }}
                onClick={() => setEditing(editing === "columns" ? null : "columns")} aria-expanded={editing === "columns"}>
                Columns{hidden.length ? ` (${groups.length - hidden.length} of ${groups.length})` : ""}
              </button>
            )}
            {live.map(f => (
              <span key={f.id} style={{ ...s.chip, ...(editing === f.id ? s.on : {}) }}>
                <button type="button" data-filter-trigger style={s.chipText} title="Edit filter"
                  onClick={() => setEditing(editing === f.id ? null : f.id)}>
                  {describe(f, tableColumns.find(c => c.key === f.key))}
                </button>
                <button type="button" style={s.chipX} onClick={() => remove(f.id)} aria-label="Remove filter">×</button>
              </span>
            ))}
            <span style={s.count}>
              {narrowed ? `${kept.length.toLocaleString()} of ${rows.length.toLocaleString()} rows` : `${rows.length.toLocaleString()} rows`}
              {narrowed && <button type="button" style={ui.linkBtn} onClick={clearAll}>Clear all</button>}
            </span>
          </div>
          {editing === "columns" && (
            <div style={s.panel} role="group" aria-label="Column groups shown">
              {groups.map(g => (
                <label key={g} style={s.check}>
                  <input type="checkbox" checked={!hidden.includes(g)} onChange={() => toggleGroup(g)}
                    disabled={!hidden.includes(g) && hidden.length === groups.length - 1} />{g}
                </label>
              ))}
              <span style={s.panelEnd}>
                {hidden.length > 0 && <button type="button" style={ui.linkBtn} onClick={() => setHidden([])}>Show all</button>}
                <button type="button" style={ui.linkBtn} onClick={() => setEditing(null)}>Done</button>
              </span>
            </div>
          )}
          {editing != null && editing !== "columns" && (editing === "new" || editingFilter) && (
            <FilterEditor key={editing} columns={tableColumns} kinds={kinds} initial={editingFilter}
              onApply={save} onRemove={() => remove(editing)} onCancel={() => setEditing(null)} />
          )}
          <div style={{ ...s.wrap, maxHeight: height }}>
            <table className="data-table" style={s.table}>
              <thead style={s.thead}>
                {groups.length > 0 && (
                  <tr>
                    {bands.map((b, i) => (
                      <th key={i} colSpan={b.span}
                        style={{ ...s.band, ...(b.group ? {} : s.bandEmpty) }}>{b.group}</th>
                    ))}
                  </tr>
                )}
                <tr>
                  {shown.map((c, i) => {
                    const on = sort?.key === c.key;
                    return (
                      <th key={c.key} className={i === 0 ? "sticky-col" : undefined}
                        style={numeric[c.key] ? s.thNum : s.th}
                        aria-sort={on ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
                        <button type="button" style={{ ...s.sortBtn, ...(numeric[c.key] ? s.sortRight : {}) }}
                          onClick={() => sortBy(c)} title={`Sort by ${c.label}`}>
                          {c.label}<span aria-hidden="true" style={{ ...s.arrow, opacity: on ? 1 : 0.25 }}>{on && sort.dir === "asc" ? "▲" : "▼"}</span>
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {pageRows.map((r, i) => (
                  <tr key={i}>
                    {shown.map((c, j) => (
                      <td key={c.key} className={j === 0 ? "sticky-col" : undefined} style={numeric[c.key] ? s.tdNum : s.td}>
                        {display(c, c.value(r))}
                      </td>
                    ))}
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
                {pageButton("«", 0, current === 0, "First page")}
                {pageButton("‹ Prev", current - 1, current === 0)}
                <span style={s.pageText}>
                  {(current * PAGE_SIZE + 1).toLocaleString()}–{(current * PAGE_SIZE + pageRows.length).toLocaleString()} of{" "}
                  {ordered.length.toLocaleString()} · page {current + 1} of {pages}
                </span>
                {pageButton("Next ›", current + 1, current === pages - 1)}
                {pageButton("»", pages - 1, current === pages - 1, "Last page")}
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
  tool: {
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
  on: { border: `1px solid ${C.gold}` },  // the menu that is open
  count: { marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 12, fontSize: 12, color: C.muted,
           whiteSpace: "nowrap" },
  panel: { marginTop: 8, padding: "10px 12px", background: C.header, border: `1px solid ${C.border}`, display: "flex",
           flexWrap: "wrap", alignItems: "center", gap: "8px 18px" },
  panelEnd: { marginLeft: "auto", display: "inline-flex", gap: 16 },
  check: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: C.textSoft, cursor: "pointer" },
  actions: { display: "inline-flex", alignItems: "center", gap: 16, flexWrap: "wrap" },
  pager: { display: "inline-flex", alignItems: "center", gap: 14, flexWrap: "wrap", marginRight: "auto" },
  off: { opacity: 0.35, cursor: "default" },
  pageText: { fontSize: 12, color: C.textSoft, fontVariantNumeric: "tabular-nums" },
  exportButton: { padding: "7px 12px" },
  wrap: { overflow: "auto", marginTop: 10, border: `1px solid ${C.border}` },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  thead: { position: "sticky", top: 0, zIndex: 2, background: C.nav },
  band: { background: C.header, color: C.muted, textAlign: "left", padding: "5px 10px", fontSize: 11, fontWeight: 700,
          textTransform: "uppercase", letterSpacing: "0.06em", borderLeft: `1px solid ${C.border}`, whiteSpace: "nowrap" },
  bandEmpty: { borderLeft: "none" },
  th: { background: C.nav, color: C.gold, textAlign: "left", padding: 0, fontWeight: 700, verticalAlign: "bottom" },
  thNum: { background: C.nav, color: C.gold, textAlign: "right", padding: 0, fontWeight: 700, verticalAlign: "bottom" },
  sortBtn: {
    display: "flex", alignItems: "flex-end", gap: 4, width: "100%", background: "none", border: "none", color: "inherit",
    font: "inherit", padding: "6px 10px", cursor: "pointer", textAlign: "left"
  },
  sortRight: { justifyContent: "flex-end", textAlign: "right" },
  arrow: { fontSize: 9, lineHeight: "16px", flex: "none" },
  td: { padding: "4px 10px", color: C.textSoft, borderTop: `1px solid ${C.panelAlt}`, whiteSpace: "nowrap" },
  tdNum: { padding: "4px 10px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums",
           borderTop: `1px solid ${C.panelAlt}`, whiteSpace: "nowrap" }
};
