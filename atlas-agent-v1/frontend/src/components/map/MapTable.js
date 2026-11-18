import React, { useEffect, useRef, useState } from "react";
import { BOE_D } from "../../utils/rate";
import { ArrowDown, ArrowUp, ChevronDown, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, ChevronUp, Download, Table2 } from "lucide-react";
import { getMapTable, downloadMapTable, postMapTable, downloadMapTableSelection } from "../../api/client";
import { STATUS } from "../../constants/map";
import { avgAtRate } from "../../utils/rate";
import Icon from "../common/Icon";
import { C, R, ui } from "../../styles/theme";

// Home's table: the wells or facilities the map's filters keep, 100 a page (GET /map/table), in the stepper's order
// (best producers first) until a header is clicked (sorts by it, again reverses, a third time back). Show: all the
// filtered points, only those in the map's view, or the selection's (points picked + inside drawn areas; POST
// /map/table), which it switches to when a selection is made (and back when it's cleared). Export CSV saves every row
// shown that way. The well / facility, name and location cells fly the
// map to the point and open its details. `docked` = Home's bottom drawer: a pull-up bar when closed, a drag handle on
// its top edge to resize; on a phone it sits in its tab instead.
const COLUMNS = {
  wells: [["label", "Well", "go"], ["name", "Name", "go"], ["operator_name", "Operator"], ["status", "Status"],
          ["spud", "Spud"], ["direction", "Dir."], ["fluid", "Fluid"], ["field", "Field"], ["formation", "Formation"],
          ["pool", "Pool"], ["province", "Province"], ["boe_day", BOE_D, "number"], ["boe_12m", "12-mo boe", "number"],
          ["inactive", "Inactive"], ["location", "Location", "go"]],
  facilities: [["id", "Facility", "go"], ["name", "Name", "go"], ["type", "Type"], ["operator_name", "Operator"],
               ["status", "Status"], ["province", "Province"], ["location", "Location", "go"]]
};
const NOUN = { wells: "wells", facilities: "facilities" };
const LARGEST_FIRST = ["boe_day", "boe_12m", "spud"];   // the first click sorts these largest / latest first
const STATUS_OF = Object.fromEntries(STATUS.map(([k, label, colour]) => [k, [label, colour]]));
const WAIT = 200;  // ms after the view stops moving before asking again (only with "Only what's in view")

export default function MapTable({ kinds, query, view, onGo, picked, dataVersion, docked = true, open = true, onOpen,
                                   height, onHeight, closedLabel, selection = null, showSelection = 0, rate = "day" }) {
  const [kind, setKind] = useState(kinds[0] || "wells");
  const [page, setPage] = useState(0);
  const [sort, setSort] = useState(null);           // { field, desc }
  const [scope, setScope] = useState("all");       // all | view | selection
  const selected = !!selection && (selection.wells.length + selection.facilities.length + selection.shapes.length) > 0;
  useEffect(() => { setScope(v => (selected ? "selection" : v === "selection" ? "all" : v)); }, [selected]);
  useEffect(() => { if (showSelection && selected) setScope("selection"); }, [showSelection]);  // eslint-disable-line react-hooks/exhaustive-deps
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [exporting, setExporting] = useState(false);
  const body = useRef(null);
  useEffect(() => { if (kinds.length && !kinds.includes(kind)) setKind(kinds[0]); }, [kinds.join()]);  // eslint-disable-line react-hooks/exhaustive-deps

  const bbox = scope === "view" && view ? view.bbox.join(",") : null;
  const params = { kind, sort: sort?.field, desc: sort?.desc || undefined, ...query, bbox };
  const picked_ = scope === "selection" && selected ? selection : null;
  // the selection's request: the map's filters as a selection takes them (statuses as a list), plus the table's picks
  const selectionBody = picked_ && { ...picked_, kind, sort: sort?.field || null, desc: !!sort?.desc, target: query.target,
    statuses: query.statuses ? query.statuses.split(",") : null, province: query.province, formation: query.formation,
    field: query.field, facility_statuses: query.facility_statuses ? query.facility_statuses.split(",") : null };
  const filterKey = JSON.stringify({ kind, sort, query, bbox, dataVersion, picked_ });
  const lastKey = useRef(null);
  useEffect(() => {  // any change but the page starts at page 1 again
    if (lastKey.current !== null && lastKey.current !== filterKey && page !== 0) setPage(0);
    lastKey.current = filterKey;
  }, [filterKey]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if ((docked && !open) || !kinds.length) return;
    const control = new AbortController();
    const timer = setTimeout(() => {
      (selectionBody ? postMapTable({ ...selectionBody, page }, control.signal) : getMapTable({ ...params, page, signal: control.signal }))
        .then(d => { setData(d); setError(null); if (body.current) body.current.scrollTop = 0; })
        .catch(e => { if (e?.name !== "AbortError") setError(e.message); });
    }, bbox ? WAIT : 0);
    return () => { control.abort(); clearTimeout(timer); };
  }, [filterKey, page, open, kinds.length]);  // eslint-disable-line react-hooks/exhaustive-deps

  const noun = NOUN[kind];
  const total = data?.kind === kind ? data.total : null;
  if (docked && !open) {
    return (
      <button type="button" className="home-table-tab float-panel" onClick={() => onOpen(true)} aria-label="Show the table">
        <Icon as={Table2} /> Table{closedLabel ? ` · ${closedLabel}` : ""} <Icon as={ChevronUp} size={16} />
      </button>
    );
  }

  const rows = data?.kind === kind ? data.rows : [];
  const at = f => data.fields.indexOf(f);
  // a column blank on every row of the page is left out (Alberta's wells have no names; Saskatchewan's no fields)
  const columns = COLUMNS[kind].filter(([field], i) => i === 0 || !rows.length
    || rows.some(r => r[at(field)] != null && r[at(field)] !== "" && !(field === "inactive" && !r[at(field)])));
  const clickSort = field => setSort(s => (!s || s.field !== field ? { field, desc: LARGEST_FIRST.includes(field) }
    : s.desc === LARGEST_FIRST.includes(field) ? { field, desc: !s.desc } : null));
  const go = row => onGo(kind === "wells" ? "well" : "facility", row[at("id")], row[at("lat")], row[at("lon")]);
  const first = data ? data.page * data.size + 1 : 0;
  const last = data ? Math.min(data.total, (data.page + 1) * data.size) : 0;
  const exportCsv = () => {
    setExporting(true);
    (selectionBody ? downloadMapTableSelection(selectionBody) : downloadMapTable(params))
      .catch(e => setError(e.message)).finally(() => setExporting(false));
  };
  // drag the top edge to resize (docked only)
  const startResize = e => {
    e.preventDefault();
    const startY = e.clientY, startH = height;
    const move = ev => onHeight(Math.min(Math.max(startH + startY - ev.clientY, 160), window.innerHeight * 0.75));
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const cell = (row, [field, , role]) => {
    const value = row[at(field)];
    if (field === "status") {
      const [label, colour] = STATUS_OF[value] || [value || "", null];
      return <span style={s.status}>{colour && <span style={{ ...s.dot, background: colour }} aria-hidden="true" />}{label}</span>;
    }
    if (field === "boe_day") {  // a 12-month average: per day, or the average month
      const v = avgAtRate(value, rate);
      return v == null ? "" : v.toLocaleString(undefined, { maximumFractionDigits: rate === "month" ? 0 : 1 });
    }
    if (field === "inactive") return value ? "Yes" : "";
    if (field === "boe_12m") return value == null ? "" : Math.round(value).toLocaleString();
    if (role === "number") return value == null ? "" : value.toLocaleString(undefined, { maximumFractionDigits: 1 });
    if (role === "go" && value) {
      return <button type="button" style={s.go} onClick={() => go(row)} title="Show on the map">{value}</button>;
    }
    return value ?? "";
  };

  return (
    <section className={docked ? "home-table float-panel" : undefined} style={docked ? { height } : s.inline}
      aria-label="Table of the filtered points">
      {docked && <div className="home-table-handle" onPointerDown={startResize} role="separator" aria-orientation="horizontal"
        aria-label="Resize the table" />}
      <div style={s.bar}>
        <span style={s.title}><Icon as={Table2} />Table</span>
        {kinds.length > 1 && (
          <div style={s.segmented} role="group" aria-label="Show">
            {kinds.map(k => (
              <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}
                style={{ ...s.segment, ...(kind === k ? s.segmentOn : {}) }}>{k === "wells" ? "Wells" : "Facilities"}</button>
            ))}
          </div>
        )}
        <div style={s.segmented} role="group" aria-label="Rows">
          {[["all", "All"], ["view", "In view"], ...(selected ? [["selection", "Selection"]] : [])].map(([k, label]) => (
            <button key={k} type="button" aria-pressed={scope === k} onClick={() => setScope(k)}
              style={{ ...s.segment, ...(scope === k ? s.segmentOn : {}) }}>{label}</button>
          ))}
        </div>
        <span style={s.count}>{total == null ? "…" : `${total.toLocaleString()} ${noun}`}</span>
        <span style={{ flex: 1 }} />
        <button type="button" style={ui.chip} onClick={exportCsv} disabled={exporting || !total}>
          <Icon as={Download} />{exporting ? "Exporting…" : "Export CSV"}
        </button>
        {docked && <button type="button" style={ui.chip} onClick={() => onOpen(false)} aria-label="Hide the table">
          <Icon as={ChevronDown} />Hide</button>}
      </div>
      {error && <div style={s.error} role="alert">{error}</div>}
      {!kinds.length ? <div style={s.empty}>Turn on Wells or Facilities.</div> : (
        <div ref={body} style={s.body}>
          <table style={s.table}>
            <thead>
              <tr>
                {columns.map(([field, label, role]) => {
                  const on = sort?.field === field;
                  return (
                    <th key={field} style={{ ...s.th, ...(role === "number" ? s.num : {}) }}
                      aria-sort={on ? (sort.desc ? "descending" : "ascending") : "none"}>
                      <button type="button" style={s.sort} onClick={() => clickSort(field)}>
                        {field === "boe_day" ? (rate === "month" ? "boe/mo" : BOE_D) : label}
                        {on && <Icon as={sort.desc ? ArrowDown : ArrowUp} size={12} />}
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {rows.map(row => {
                const id = row[at("id")];
                const current = picked && picked.id === id && picked.kind === (kind === "wells" ? "well" : "facility");
                return (
                  <tr key={id} className="map-table-row" style={current ? s.current : undefined}>
                    {columns.map(col => (
                      <td key={col[0]} style={{ ...s.td, ...(col[2] === "number" ? s.num : {}) }}>{cell(row, col)}</td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
          {data && !rows.length && <div style={s.empty}>No {noun} match.</div>}
        </div>
      )}
      {data && data.total > data.size && (
        <div style={s.pager}>
          <button type="button" style={s.page} disabled={data.page === 0} onClick={() => setPage(0)} aria-label="First page"><Icon as={ChevronsLeft} size={15} /></button>
          <button type="button" style={s.page} disabled={data.page === 0} onClick={() => setPage(data.page - 1)} aria-label="Previous page"><Icon as={ChevronLeft} size={15} /></button>
          <span style={s.pageText}>{first.toLocaleString()}–{last.toLocaleString()} of {data.total.toLocaleString()} · p. {(data.page + 1).toLocaleString()}/{data.pages.toLocaleString()}</span>
          <button type="button" style={s.page} disabled={data.page >= data.pages - 1} onClick={() => setPage(data.page + 1)} aria-label="Next page"><Icon as={ChevronRight} size={15} /></button>
          <button type="button" style={s.page} disabled={data.page >= data.pages - 1} onClick={() => setPage(data.pages - 1)} aria-label="Last page"><Icon as={ChevronsRight} size={15} /></button>
        </div>
      )}
    </section>
  );
}

const s = {
  inline: { display: "flex", flexDirection: "column", minHeight: 0, height: "70vh" },
  bar: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", padding: "10px 14px 8px" },
  title: { ...ui.iconRow, fontWeight: 600, fontSize: 14, color: C.text },
  segmented: { display: "flex", padding: 2, borderRadius: R.control, background: C.raised },
  segment: { padding: "4px 10px", border: "none", borderRadius: 6, background: "none", color: C.textSoft, fontFamily: "inherit",
             fontSize: 13, cursor: "pointer" },
  segmentOn: { background: C.textSoft, color: C.ink, fontWeight: 600 },
  count: { fontSize: 13, color: C.muted, fontVariantNumeric: "tabular-nums" },
  error: { padding: "0 14px 6px", fontSize: 13, color: C.bad },
  body: { flex: 1, minHeight: 0, overflow: "auto", borderTop: `1px solid ${C.line}` },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { position: "sticky", top: 0, zIndex: 1, background: C.surface, textAlign: "left", padding: 0,
        borderBottom: `1px solid ${C.line}`, whiteSpace: "nowrap" },
  sort: { display: "inline-flex", alignItems: "center", gap: 4, width: "100%", padding: "7px 10px", border: "none",
          background: "none", color: C.muted, fontFamily: "inherit", fontSize: 12, fontWeight: 600, cursor: "pointer",
          textAlign: "inherit", justifyContent: "inherit" },
  td: { padding: "6px 10px", borderBottom: `1px solid ${C.line}`, color: C.textSoft, whiteSpace: "nowrap", maxWidth: 260,
        overflow: "hidden", textOverflow: "ellipsis" },
  num: { textAlign: "right", fontVariantNumeric: "tabular-nums", justifyContent: "flex-end" },
  current: { background: C.raised },
  go: { border: "none", background: "none", padding: 0, color: C.cyanText, fontFamily: "inherit", fontSize: 13,
        cursor: "pointer", textAlign: "left", maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis" },
  status: { display: "inline-flex", alignItems: "center", gap: 6 },
  dot: { width: 8, height: 8, borderRadius: "50%", flex: "none" },
  empty: { padding: "18px 14px", fontSize: 13, color: C.muted },
  pager: { display: "flex", alignItems: "center", justifyContent: "center", gap: 4, padding: "6px 10px",
           borderTop: `1px solid ${C.line}` },
  page: { display: "flex", alignItems: "center", justifyContent: "center", width: 30, height: 26, border: "none",
          borderRadius: R.control, background: "none", color: C.text, cursor: "pointer" },
  pageText: { fontSize: 12, color: C.muted, padding: "0 8px", fontVariantNumeric: "tabular-nums" }
};
