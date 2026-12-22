import React, { useEffect, useMemo, useRef, useState } from "react";
import Button from "../common/Button";
import DownloadIcon from "../common/DownloadIcon";
import { FilterEditor, columnKinds, filterTest, describe } from "./TableFilters";
import ColumnList from "./ColumnList";
import { saveBlob } from "../../utils/saveFile";
import { C, R, ui, tint } from "../../styles/theme";
import { changeColor } from "../../utils/units";
import { Check, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Columns3, Eye, ListFilter, Table2, X } from "lucide-react";
import PublicTag from "../common/PublicTag";
import Icon from "../common/Icon";

// "Show as table" under a chart or panel of the Data overview, or a page's main table: the rows with a search box,
// filters (TableFilters.js), sorting (click a header: largest / A–Z first, again to reverse, a third time for the
// table's own order), pages of PAGE_SIZE rows and Export table (CSV) of every row kept (all pages, the columns shown).
// The first column stays in view while scrolling sideways; rows are striped and highlight under the pointer
// (`.data-table` in global.css). Wide tables group their columns: a header band names each group, and Columns shows
// or hides whole groups.
//   columns: [{ key, label, value: row => number | text | null (the CSV's value), format: v => the table's text
//               (none = as is), digits: decimals in the CSV (default 1), csvOnly: in the CSV but not the table,
//               group: the column group's name (optional), tableOnly: shown but left out of the CSV (a button),
//               bar: a bar behind each value, as long as its share of the column's largest (the rows kept),
//               change: a signed change, coloured green / red (upIsGood: false turns that round) }]
//   Number columns are right-aligned.
//   rows: oldest / largest first (the CSV's order); newestFirst shows the table the other way round
//   file: the CSV's name without ".csv"; actions: more buttons beside the export (optional)
//   collapsible: false = always shown, with no "Show as table" toggle (a page that is the table); height: its max height
//   server: the rows live on the backend (a log too large to send whole: Incidents). The table keeps its search,
//     filters, sort, columns and pages, reports them with onQuery({ search, filters, sort, page, columns }) and shows
//     the page it is given: { kinds (each column's filter choices, TableFilters.js), rows (this page), page, matched,
//     total, onQuery, onExport(query, [{ key, label, digits }]) }. `rows` is not used then.
const PAGE_SIZE = 100;
const NO_KIND = { kind: "values", options: [] };  // a column the server sent no filter choices for
const NO_ROWS = [];

// Saves rows (header first) as a CSV file; text with a comma, quote or line break is quoted
export function saveCsv(name, rows) {
  const cell = v => {
    if (v == null) return "";
    const text = String(v);
    if (/[",\n]/.test(text)) return `"${text.replaceAll('"', '""')}"`;  // inner quotes doubled
    return text;
  };
  saveBlob(name, new Blob([rows.map(r => r.map(cell).join(",")).join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" }));
}

// A file name from its parts: lower case, words joined by "_", empty parts left out ("2022-01" keeps its dash)
export const fileName = (...parts) => parts.filter(Boolean)
  .map(p => String(p).toLowerCase().replace(/[^a-z0-9-]+/g, "_").replace(/^_|_$/g, "")).join("_");

// A cell's text: a dash when blank, else the column's format (or the value as is)
const display = (c, v) => {
  if (v == null || v === "") return "—";
  if (c.format) return c.format(v);
  return v;
};
// A cell's contents: its text, coloured when it is a change, over a bar when its column has bars
function CellValue({ c, v, top }) {
  const text = display(c, v);
  let color;
  if (c.change && typeof v === "number") color = changeColor(v, c.upIsGood !== false);
  const look = color && { color, fontWeight: 600 };
  if (c.tag) return <span style={s.tagged}>{text}<PublicTag name={v} /></span>;  // a company name: its ticker when listed
  if (!c.bar || !top || typeof v !== "number") return <span style={look || undefined}>{text}</span>;
  const width = `${Math.min(100, (Math.abs(v) / top) * 100).toFixed(1)}%`;
  return (
    <span style={s.barCell}>
      <span aria-hidden="true" style={{ ...s.cellBar, width }} />
      <span style={{ ...s.barText, ...look }}>{text}</span>
    </span>
  );
}
const ARIA_SORT = { asc: "ascending", desc: "descending" };
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

// Sorts rows by a column: numbers by value, text A–Z (numbers inside text in order); blanks always last
function sortRows(rows, column, dir) {
  const keyed = rows.map(r => [column.value(r), r]);
  const blank = v => v == null || v === "";
  keyed.sort(([a], [b]) => {
    if (blank(a) || blank(b)) return blank(a) - blank(b);
    let order;
    if (typeof a === "number" && typeof b === "number") order = a - b;
    else order = collator.compare(String(a), String(b));
    if (dir === "asc") return order;
    return -order;
  });
  return keyed.map(([, r]) => r);
}

// The first column stays in view while scrolling sideways
function stickyClass(index) {
  if (index === 0) return "sticky-col";
  return undefined;
}

// simple: no search box or Filter button (the page filters the rows itself; Columns and the CSV stay)
export default function DataTable({ columns, rows = NO_ROWS, file, newestFirst = false, actions = null, collapsible = true,
                                    height = 360, simple = false, server = null }) {
  const [opened, setOpen] = useState(false);
  const open = opened || !collapsible;
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState([]);
  const [editing, setEditing] = useState(null);  // null, "new", "columns", or the id of the filter being edited
  const [sort, setSort] = useState(null);        // { key, dir: "asc" | "desc" } or null = the table's own order
  const [hidden, setHidden] = useState([]);      // the keys of the columns hidden with Columns
  const [page, setPage] = useState(0);
  const nextId = useRef(1);
  const tableColumns = columns.filter(c => !c.csvOnly);
  const groups = [...new Set(tableColumns.map(c => c.group).filter(Boolean))];
  const shown = tableColumns.filter(c => !hidden.includes(c.key));
  const localKinds = useMemo(() => {
    if (server) return {};
    return columnKinds(tableColumns, rows);
  }, [rows, columns, server?.kinds]);  // eslint-disable-line react-hooks/exhaustive-deps
  let kinds = localKinds;
  if (server) kinds = Object.fromEntries(tableColumns.map(c => [c.key, server.kinds[c.key] || NO_KIND]));
  const numeric = Object.fromEntries(tableColumns.map(c => [c.key, kinds[c.key].kind === "number"]));
  // A filter on a column the table no longer has (another measure picked) is dropped
  const live = filters.filter(f => tableColumns.some(c => c.key === f.key));
  const sortColumn = sort && tableColumns.find(c => c.key === sort.key);

  // Rows matching the search (any column shown: its text, or its raw value) and every filter, then sorted; on a server
  // table, the page it sent
  const kept = useMemo(() => {
    if (server) return server.rows;
    const tests = live.map(f => filterTest(f, tableColumns.find(c => c.key === f.key), display));
    const needle = search.trim().toLowerCase();
    if (needle) {
      tests.push(r => shown.some(c => {
        const v = c.value(r);
        return String(display(c, v)).toLowerCase().includes(needle) || String(v ?? "").toLowerCase().includes(needle);
      }));
    }
    if (!tests.length) return rows;
    return rows.filter(r => tests.every(t => t(r)));
  }, [rows, columns, filters, search, hidden, server?.rows]);  // eslint-disable-line react-hooks/exhaustive-deps
  const ordered = useMemo(() => {
    if (server) return kept;
    if (sortColumn) return sortRows(kept, sortColumn, sort.dir);
    if (newestFirst) return [...kept].reverse();
    return kept;
  }, [kept, sortColumn, sort, newestFirst]);  // eslint-disable-line react-hooks/exhaustive-deps

  // how many rows in all, and how many the search and filters keep (a server table counts them on the backend)
  let total = rows.length, matched = ordered.length;
  if (server) {
    total = server.total;
    matched = server.matched;
  }
  const pages = Math.max(1, Math.ceil(matched / PAGE_SIZE));
  const current = Math.min(page, pages - 1);  // the rows can shrink under a page (a filter, a shorter range)
  let pageRows = ordered.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE);
  if (server) pageRows = server.rows;
  const narrowed = live.length > 0 || search.trim() !== "";

  // A server table asks for its rows again whenever its search, filters, sort, page or shown columns change
  const query = { search, filters: live, sort, page: current, columns: shown.map(c => c.key) };
  const queryKey = JSON.stringify(query);
  useEffect(() => {
    if (server) server.onQuery(query);
  }, [queryKey]);  // eslint-disable-line react-hooks/exhaustive-deps

  // An edited filter replaces itself; a new one is added with the next id
  const save = f => {
    if (f.id) {
      setFilters(fs => fs.map(x => {
        if (x.id === f.id) return f;
        return x;
      }));
    } else {
      setFilters(fs => [...fs, { ...f, id: nextId.current++ }]);
    }
    setEditing(null);
    setPage(0);
  };
  const remove = id => { setFilters(fs => fs.filter(x => x.id !== id)); setEditing(null); setPage(0); };
  const clearAll = () => { setFilters([]); setSearch(""); setEditing(null); setPage(0); };
  let editingFilter = null;
  if (typeof editing === "number") editingFilter = live.find(f => f.id === editing);
  // Opens a menu ("new", "columns" or a filter's id), or closes it when it is already open
  const toggleEditing = what => {
    if (editing === what) setEditing(null);
    else setEditing(what);
  };
  // Header click: numbers largest first, text A–Z; again: the other way; a third time: back to the table's own order
  const sortBy = c => {
    let first = "asc", second = "desc";
    if (numeric[c.key]) {
      first = "desc";
      second = "asc";
    }
    setSort(s => {
      if (!s || s.key !== c.key) return { key: c.key, dir: first };
      if (s.dir === first) return { key: c.key, dir: second };
      return null;
    });
    setPage(0);
  };
  // Columns: show or hide one column, several at once, or a whole group; at least one column always stays
  const setColumns = (keys, show) => setHidden(h => {
    let next;
    if (show) next = h.filter(k => !keys.includes(k));
    else next = [...new Set([...h, ...keys])];
    if (next.length >= tableColumns.length) return h;
    return next;
  });
  const toggleColumn = key => setColumns([key], hidden.includes(key));
  // the popups' width: wide enough that every column shows without scrolling (the list flows into side-by-side columns),
  // never wider than the table
  let popWidth = "min(400px, 100%)";
  if (tableColumns.length > 24) popWidth = "min(880px, 100%)";
  else if (tableColumns.length > 10) popWidth = "min(640px, 100%)";
  // the columns a filter can use: not a button column (its value is a key, not data)
  const filterColumns = tableColumns.filter(c => !c.tableOnly);
  // the Columns popup closes on a click outside it (its own button toggles it) or Esc; the filter editor does the same
  const columnsBox = useRef(null);
  const filterBox = useRef(null);
  // an opened popup scrolls into view whole (a phone, where the page scrolls and the table sits low)
  useEffect(() => {
    if (editing == null) return;
    const box = columnsBox.current || filterBox.current;
    box?.scrollIntoView?.({ block: "nearest" });
  }, [editing]);
  useEffect(() => {
    if (editing !== "columns") return;
    const away = e => {
      if (columnsBox.current && !columnsBox.current.contains(e.target) && !e.target.closest("[data-filter-trigger]")) {
        setEditing(null);
      }
    };
    const esc = e => { if (e.key === "Escape") setEditing(null); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [editing]);

  const exportCsv = () => {
    const out = columns.filter(c => !c.tableOnly && (c.csvOnly || !hidden.includes(c.key)));
    if (server) {
      server.onExport(query, out.map(c => ({ key: c.key, label: c.label, digits: c.digits ?? 1 })));
      return;
    }
    // Numbers rounded to the column's decimals; text as is
    const raw = (c, v) => {
      if (typeof v === "number") return Number(v.toFixed(c.digits ?? 1));
      return v;
    };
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
    <button type="button" style={{ ...ui.linkBtn, ...(off && s.off) }} disabled={off} aria-label={aria}
      onClick={() => setPage(to)}>{label}</button>
  );
  // Number columns are right-aligned
  const headStyle = c => {
    if (numeric[c.key]) return s.thNum;
    return s.th;
  };
  // Each bar column's largest absolute value among the rows kept: a full-length bar
  const barTop = {};
  for (const c of shown) {
    if (!c.bar) continue;
    let top = 0;
    for (const r of kept) {
      const v = c.value(r);
      if (typeof v === "number" && Math.abs(v) > top) top = Math.abs(v);
    }
    barTop[c.key] = top;
  }
  const cellStyle = c => {
    if (numeric[c.key]) return s.tdNum;
    return s.td;
  };
  let toggleLabel = "Table";
  if (open) toggleLabel = "Hide table";
  let rowCount = `${total.toLocaleString()} rows`;
  if (narrowed) rowCount = `${matched.toLocaleString()} of ${total.toLocaleString()} rows`;

  return (
    <>
      {collapsible && (
        <div style={s.bar}>
          <button type="button" style={ui.linkBtn} onClick={() => setOpen(v => !v)} aria-expanded={open}>
            <Icon as={Table2} />{toggleLabel}
          </button>
        </div>
      )}
      {open && (
        <>
          <div style={s.tools}>
          <div style={s.toolbar}>
            {!simple && (
              <input type="search" style={s.search} value={search} placeholder="Search"
                onChange={e => { setSearch(e.target.value); setPage(0); }} aria-label="Search the table" />
            )}
            {!simple && (
              <button type="button" data-filter-trigger
                style={{ ...s.tool, ...ui.iconRow, ...(editing === "new" && s.on) }}
                onClick={() => toggleEditing("new")} aria-expanded={editing === "new"}>
                <Icon as={ListFilter} />Filter</button>
            )}
            {tableColumns.length > 1 && (
              <button type="button" data-filter-trigger
                style={{ ...s.tool, ...ui.iconRow, ...(editing === "columns" && s.on) }}
                onClick={() => toggleEditing("columns")} aria-expanded={editing === "columns"}>
                <Icon as={Columns3} />Columns{hidden.length > 0 && ` (${shown.length} of ${tableColumns.length})`}
              </button>
            )}
            {live.map(f => (
              <span key={f.id} style={{ ...s.chip, ...(editing === f.id && s.on) }}>
                <button type="button" data-filter-trigger style={s.chipText} title="Edit filter"
                  onClick={() => toggleEditing(f.id)}>
                  {describe(f, tableColumns.find(c => c.key === f.key))}
                </button>
                <button type="button" style={s.chipX} onClick={() => remove(f.id)} aria-label="Remove filter"><Icon as={X} size={12} /></button>
              </span>
            ))}
            <span style={s.count}>
              {rowCount}
              {narrowed && <button type="button" style={ui.linkBtn} onClick={clearAll}><Icon as={X} />Clear</button>}
            </span>
          </div>
          {editing === "columns" && (
            <div ref={columnsBox} style={{ ...s.pop, width: popWidth }} role="dialog" aria-label="Columns shown">
              <ColumnList mode="checks" columns={tableColumns} selected={shown.map(c => c.key)} onToggle={toggleColumn}
                onSetMany={(keys, on) => setColumns(keys, on)} />
              <span style={s.panelEnd}>
                {hidden.length > 0 && <button type="button" style={ui.linkBtn} onClick={() => setHidden([])}><Icon as={Eye} />Show all</button>}
                <button type="button" style={ui.linkBtn} onClick={() => setEditing(null)}><Icon as={Check} />Done</button>
              </span>
            </div>
          )}
          {editing != null && editing !== "columns" && (editing === "new" || editingFilter) && (
            <div ref={filterBox} style={{ ...s.pop, width: popWidth }}>
              <FilterEditor key={editing} columns={filterColumns} kinds={kinds} initial={editingFilter}
                onApply={save} onRemove={() => remove(editing)} onCancel={() => setEditing(null)} />
            </div>
          )}
          </div>
          <div style={{ ...s.wrap, maxHeight: height }}>
            <table className="data-table atlas-table" style={s.table}>
              <thead style={s.thead}>
                {groups.length > 0 && (
                  <tr>
                    {bands.map((b, i) => (
                      <th key={i} colSpan={b.span}
                        style={{ ...s.band, ...(!b.group && s.bandEmpty) }}>{b.group}</th>
                    ))}
                  </tr>
                )}
                <tr>
                  {shown.map((c, i) => {
                    const on = sort?.key === c.key;
                    // An unsorted column shows a faint ▼; the sorted one its direction at full strength
                    let ariaSort = "none", arrow = "▼", arrowOpacity = 0.25;
                    if (on) {
                      ariaSort = ARIA_SORT[sort.dir];
                      arrowOpacity = 1;
                      if (sort.dir === "asc") arrow = "▲";
                    }
                    return (
                      <th key={c.key} className={stickyClass(i)} style={headStyle(c)} aria-sort={ariaSort}>
                        <button type="button" style={{ ...s.sortBtn, ...(numeric[c.key] && s.sortRight) }}
                          onClick={() => sortBy(c)} title={`Sort by ${c.label}`}>
                          {c.label}<span aria-hidden="true" style={{ ...s.arrow, opacity: arrowOpacity }}>{arrow}</span>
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
                      <td key={c.key} className={stickyClass(j)} style={cellStyle(c)}>
                        <CellValue c={c} v={c.value(r)} top={barTop[c.key]} />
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
                {pageButton(<Icon as={ChevronsLeft} />, 0, current === 0, "First page")}
                {pageButton(<><Icon as={ChevronLeft} />Prev</>, current - 1, current === 0, "Previous page")}
                <span style={s.pageText}>
                  {(current * PAGE_SIZE + 1).toLocaleString()}–{(current * PAGE_SIZE + pageRows.length).toLocaleString()} of{" "}
                  {matched.toLocaleString()} · page {current + 1} of {pages}
                </span>
                {pageButton(<>Next<Icon as={ChevronRight} /></>, current + 1, current === pages - 1, "Next page")}
                {pageButton(<Icon as={ChevronsRight} />, pages - 1, current === pages - 1, "Last page")}
              </span>
            )}
            <span style={s.actions}>
              {actions}
              <Button variant="secondary" style={s.exportButton} disabled={!matched} onClick={exportCsv}>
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
  tagged: { display: "inline-flex", alignItems: "center", gap: 6 },
  bar: { display: "flex", justifyContent: "flex-end", alignItems: "center", gap: "10px 24px", flexWrap: "wrap", marginTop: 10 },
  // the toolbar, and its Filter / Columns popups floating under it (over the rows, which stay where they are)
  tools: { position: "relative" },
  toolbar: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8, marginTop: 10 },
  // no scroll inside (navigation fits its popup, user 2026-11-25): its width follows the table's columns (popWidth)
  pop: { position: "absolute", top: "calc(100% + 6px)", left: 0, zIndex: 40,
         boxSizing: "border-box", padding: 12, display: "flex",
         flexDirection: "column", gap: 10, background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.float,
         boxShadow: C.shadowFloat },
  search: { ...ui.input, minWidth: 0, width: 200, fontSize: 13, padding: "6px 10px" },
  tool: {
    background: "transparent", color: C.textSoft, border: `1px solid ${C.line}`, borderRadius: 2, padding: "5px 12px",
    fontFamily: "inherit", fontSize: 13, fontWeight: 500, cursor: "pointer", whiteSpace: "nowrap"
  },
  chip: { display: "inline-flex", alignItems: "stretch", border: `1px solid ${C.line}`, borderRadius: 2,
          background: tint(C.text, 8), maxWidth: "100%" },
  chipText: {
    background: "none", border: "none", color: C.text, fontFamily: "inherit", fontSize: 13, padding: "5px 4px 5px 10px",
    cursor: "pointer", textAlign: "left", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap"
  },
  chipX: { background: "none", border: "none", color: C.muted, fontFamily: "inherit", fontSize: 16, lineHeight: 1,
           padding: "0 8px", cursor: "pointer" },
  on: { border: `1px solid ${C.textSoft}` },  // the menu that is open
  count: { marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 12, fontSize: 12, color: C.muted,
           whiteSpace: "nowrap" },
  panelEnd: { display: "flex", justifyContent: "flex-end", gap: 16 },
  check: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: C.textSoft, cursor: "pointer" },
  actions: { display: "inline-flex", alignItems: "center", gap: 16, flexWrap: "wrap" },
  pager: { display: "inline-flex", alignItems: "center", gap: 14, flexWrap: "wrap", marginRight: "auto" },
  off: { opacity: 0.35, cursor: "default" },
  pageText: { fontSize: 12, color: C.textSoft, fontVariantNumeric: "tabular-nums" },
  exportButton: { padding: "7px 12px" },
  wrap: { overflow: "auto", marginTop: 12, borderRadius: 2, background: C.bg },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  thead: { position: "sticky", top: 0, zIndex: 2, background: C.bg },
  band: { background: C.bg, color: C.muted, textAlign: "left", padding: "5px 10px", fontSize: 12, fontWeight: 600, borderLeft: `1px solid ${C.line}`, whiteSpace: "nowrap" },
  bandEmpty: { borderLeft: "none" },
  th: { background: C.bg, color: C.muted, textAlign: "left", padding: 0, fontWeight: 600, verticalAlign: "bottom",
        boxShadow: `inset 0 -1px 0 ${C.line}` },
  thNum: { background: C.bg, color: C.muted, textAlign: "right", padding: 0, fontWeight: 600, verticalAlign: "bottom",
           boxShadow: `inset 0 -1px 0 ${C.line}` },
  sortBtn: {
    display: "flex", alignItems: "flex-end", gap: 4, width: "100%", background: "none", border: "none", color: "inherit",
    font: "inherit", padding: "6px 10px", cursor: "pointer", textAlign: "left"
  },
  sortRight: { justifyContent: "flex-end", textAlign: "right" },
  arrow: { fontSize: 9, lineHeight: "16px", flex: "none" },
  td: { padding: "5px 10px", color: C.textSoft, whiteSpace: "nowrap" },
  // a bar behind a number: from the cell's right edge (numbers are right-aligned), in a faint tint of the series blue
  barCell: { position: "relative", display: "block", minWidth: 80 },
  cellBar: { position: "absolute", right: 0, top: 1, bottom: 1, borderRadius: 2, background: tint(C.subject, 22) },
  barText: { position: "relative" },
  tdNum: { padding: "5px 10px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" }
};
