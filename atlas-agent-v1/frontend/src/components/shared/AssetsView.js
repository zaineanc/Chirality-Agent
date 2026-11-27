import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Search, X } from "lucide-react";
import Icon from "../common/Icon";
import useMediaQuery from "../../hooks/useMediaQuery";
import { getSharingAssets } from "../../api/client";
import { C, FONT_DISPLAY, ui, styleIf } from "../../styles/theme";
import { BOE_D } from "../../utils/rate";
import AssetPanel from "./AssetPanel";
import OperatorPicker from "./OperatorPicker";
import { count, titleCase } from "./format";

// The Shared page's Assets view: the operator's wells, facilities and pipelines as the public data has them today, one
// kind at a time. The server filters, sorts and pages (100 rows), so an operator with tens of thousands of wells gets its
// first page as fast as a small one. A row opens its panel (facts, files, upload, Map).
//   account; operators: the target list (the admin picks whose assets); version: bumped after any upload or review;
//   onChanged(): after an upload; onShowOnMap(request): Home on the asset
const KINDS = [["wells", "Wells"], ["facilities", "Facilities"], ["pipelines", "Pipelines"]];
const FILTER_LABEL = { province: "Province", field: "Field", formation: "Formation", type: "Type", status: "Status",
                       substance: "Substance" };
// status groups in words (the map's ticks); a facility or pipeline group's key is its word in lower case
const GROUP_WORD = { producing: "Producing", injection: "Injection", suspended: "Suspended", abandoned: "Abandoned",
                     other: "Other", in_service: "In service", discontinued: "Discontinued", planned: "Planned",
                     active: "Active", closed: "Closed", unknown: "Unknown" };
const groupWord = key => GROUP_WORD[key] || titleCase(String(key || "").replace(/_/g, " "));
// the Rate filter's ranges (12-mo avg boe/d), as the server reads them ("lo-hi", either end open)
const RATES = [["", "Rate: All"], ["0-10", "< 10"], ["10-50", "10–50"], ["50-100", "50–100"], ["100-250", "100–250"],
               ["250-500", "250–500"], ["500-1000", "500–1k"], ["1000-", "1k+"]];
const FILES = [["", "All"], ["with", "With files"], ["without", "No files"]];
const whole = v => Math.round(v).toLocaleString();

// each kind's columns: [row key, header, cell(row)]
const COLUMNS = {
  wells: [["label", "Licence", r => r.licence], ["location", "Location", r => r.location],
          ["field", "Field", r => titleCase(r.field)], ["formation", "Formation", r => r.formation],
          ["province", "Prov.", r => r.province], ["group", "Status", r => groupWord(r.group)],
          ["boe_day", BOE_D, r => numberOr(r.boe_day, whole)], ["uwi", "UWI", r => r.uwi],
          ["files", "Files", r => filesCell(r.files)]],
  facilities: [["licence", "Facility", r => r.licence], ["name", "Name", r => r.name], ["type", "Type", r => r.type],
               ["location", "Location", r => r.location], ["province", "Prov.", r => r.province],
               ["group", "Status", r => r.status], ["files", "Files", r => filesCell(r.files)]],
  pipelines: [["licence", "Licence", r => r.licence], ["type", "Type", r => r.type], ["substance", "Substance", r => r.substance],
              ["province", "Prov.", r => r.province], ["group", "Status", r => r.status],
              ["length_m", "Length (km)", r => numberOr(r.length_m, v => (v / 1000).toFixed(1))],
              ["files", "Files", r => filesCell(r.files)]]
};
const NUMERIC = new Set(["boe_day", "length_m", "files"]);
// what each kind's search matches (sharing_assets._search), and the row fields its example is made of
const SEARCH = {
  wells: { words: "Licence, location or UWI", label: "licence, location or UWI", fields: ["licence", "location", "uwi"] },
  facilities: { words: "Facility ID, name or location", label: "facility ID, name or location",
                fields: ["licence", "location", "name"] },
  pipelines: { words: "Licence", label: "licence", fields: ["licence"] }
};
// "e.g. 0518429, 15-12-041-12W5 or 102/16-24-041-12W5/00" from a row of the kind (its words when there is none)
function searchHint(kind, row) {
  const values = (row && SEARCH[kind].fields.map(f => row[f]).filter(Boolean)) || [];
  if (!values.length) return SEARCH[kind].words;
  if (values.length === 1) return `e.g. ${values[0]}`;
  return `e.g. ${values.slice(0, -1).join(", ")} or ${values[values.length - 1]}`;
}
function numberOr(value, format) {
  if (value == null) return "";
  return format(value);
}
function filesCell(n) {
  if (!n) return "";
  return n;
}

export default function AssetsView({ account, operators, version, onChanged, onShowOnMap }) {
  const phone = useMediaQuery("(max-width: 860px)");
  const admin = account?.role === "admin";
  const [operator, setOperator] = useState(() => {
    if (admin) return operators?.[0]?.name || "";
    return account?.operator || "";
  });
  const [kind, setKind] = useState("wells");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [filters, setFilters] = useState({});
  const [rate, setRate] = useState("");
  const [files, setFiles] = useState("");
  const [sort, setSort] = useState(null);   // [key, desc] or null for the kind's own order
  const [page, setPage] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [picked, setPicked] = useState(null);
  const asked = useRef(0);
  const pickedOperator = useRef(false);   // the admin chose one (else the first on the list, once the list arrives)
  useEffect(() => {
    if (admin && !pickedOperator.current && !operator && operators?.length) setOperator(operators[0].name);
  }, [admin, operators, operator]);

  useEffect(() => {  // the licence search waits for a pause in typing
    const timer = setTimeout(() => setQ(text.trim()), 250);
    return () => clearTimeout(timer);
  }, [text]);
  useEffect(() => { setPage(0); }, [kind, q, filters, rate, files, sort, operator]);
  useEffect(() => {
    // the admin waits for the target list (then opens on its first operator) unless it chose every operator itself
    if (admin && !operator && !pickedOperator.current) return;
    const id = ++asked.current;
    const params = { kind, q, files, page, ...filters };
    if (kind === "wells") params.rate = rate;  // the Rate filter is the wells' own
    if (admin) params.operator = operator;
    if (sort) {
      params.sort = sort[0];
      params.desc = String(sort[1]);
    }
    getSharingAssets(params)
      .then(d => { if (id === asked.current) { setData(d); setError(null); } })
      .catch(e => { if (id === asked.current) setError(e.message); });
  }, [kind, q, filters, rate, files, sort, page, operator, version, admin]);  // eslint-disable-line react-hooks/exhaustive-deps

  const pickKind = k => {
    setKind(k);
    setFilters({});
    setSort(null);
    setPicked(null);
  };
  // a filter changed: the ones after it (cascading values) start over
  const setFilter = (name, value) => {
    const order = Object.keys(data?.options || {});
    const next = {};
    for (const key of order) {
      if (key === name) break;
      if (filters[key]) next[key] = filters[key];
    }
    if (value) next[name] = value;
    setFilters(next);
  };
  const filteredOn = Boolean(text || Object.keys(filters).length || rate || files);
  const clear = () => { setText(""); setQ(""); setFilters({}); setRate(""); setFiles(""); };
  const sortBy = key => {
    if (sort && sort[0] === key) setSort([key, !sort[1]]);
    else setSort([key, NUMERIC.has(key)]);
  };
  const targets = [operator].filter(Boolean);
  const columns = COLUMNS[kind];
  const rows = data?.rows || [];
  // each kind's example comes from the first row it showed (kept, so it doesn't change with the page or sort)
  const examples = useRef({});
  if (data && data.kind === kind && rows[0] && !examples.current[kind]) {  // a row with every part, else the first
    examples.current[kind] = rows.find(r => SEARCH[kind].fields.every(f => r[f])) || rows[0];
  }
  const hint = searchHint(kind, examples.current[kind]);
  const options = data?.options || {};

  let first = 0, last = 0;
  if (data && data.total) {
    first = data.page * data.size + 1;
    last = Math.min(data.total, first + rows.length - 1);
  }
  let bodyStyle = s.body;
  if (picked && !phone) bodyStyle = { ...s.body, gridTemplateColumns: "minmax(0, 1fr) 400px" };

  return (
    <div style={s.view}>
      <div style={s.operatorRow}>
        {admin && !operators?.length && <span style={s.ownLabel}>Loading operators…</span>}
        {admin && operators?.length > 0 && (
          <OperatorPicker value={operator} allLabel="All operators"
            options={(operators || []).map(o => [o.name, o.name])}
            onChange={v => { pickedOperator.current = true; examples.current = {}; setOperator(v); setPicked(null); }} />
        )}
        {!admin && (
          <span style={s.own}><span style={s.ownLabel}>Operator</span><b style={s.ownName}>{operator}</b></span>
        )}
      </div>
      <div style={s.kinds}>
        <div style={s.kinds} role="tablist" aria-label="Kind">
        {KINDS.filter(([k]) => !data || data.counts[k] > 0 || k === kind).map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={kind === k} onClick={() => pickKind(k)}
            style={styleIf(s.kind, kind === k, s.kindOn)}>
            {label}
            {data && <span style={s.kindCount}>{data.counts[k].toLocaleString()}</span>}
          </button>
        ))}
        </div>
      </div>

      <div style={s.tools} role="search">
        <label style={s.search} htmlFor="asset-search">
          <Icon as={Search} />
          <input id="asset-search" style={s.searchInput} value={text} onChange={e => setText(e.target.value)}
            placeholder={hint} aria-label={`Search by ${SEARCH[kind].label}`} autoComplete="off" />
          {text && <button type="button" style={s.clearIcon} onClick={() => setText("")} aria-label="Clear the search">
            <Icon as={X} /></button>}
        </label>
        {Object.entries(options).filter(([name, values]) => values.length > 1 || filters[name]).map(([name, values]) => (
          <select key={name} style={s.select} value={filters[name] || ""} aria-label={FILTER_LABEL[name]}
            onChange={e => setFilter(name, e.target.value)}>
            <option value="">{FILTER_LABEL[name]}: All</option>
            {values.map(v => <option key={v} value={v}>{optionWord(name, v)}</option>)}
          </select>
        ))}
        {kind === "wells" && (
          <select style={s.select} value={rate} onChange={e => setRate(e.target.value)} aria-label={`Rate (${BOE_D})`}>
            {RATES.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
          </select>
        )}
        <div style={s.segmented} role="group" aria-label="Files">
          {FILES.map(([v, label]) => (
            <button key={v} type="button" aria-pressed={files === v} onClick={() => setFiles(v)}
              style={styleIf(s.segment, files === v, ui.chipOn)}>{label}</button>
          ))}
        </div>
        {filteredOn && <button type="button" style={s.clear} onClick={clear}>Clear</button>}
      </div>

      {error && <div style={ui.alert}>{error}</div>}
      <div style={bodyStyle}>
        <div style={s.tableBox}>
          <div style={s.scroll}>
            <table className="atlas-table" style={s.table}>
              <thead>
                <tr>
                  {columns.map(([key, label]) => {
                    let mark = "";
                    if (sort && sort[0] === key) mark = sortMark(sort[1]);
                    let cellStyle = s.th;
                    if (NUMERIC.has(key)) cellStyle = { ...s.th, textAlign: "right" };
                    return (
                      <th key={key} style={cellStyle} scope="col">
                        <button type="button" style={s.sortBtn} onClick={() => sortBy(key)}>{label}{mark}</button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {rows.map(r => {
                  const on = picked && picked.id === r.id && picked.kind === r.kind;
                  let rowStyle = s.tr;
                  if (on) rowStyle = { ...s.tr, background: C.raised };
                  return (
                    <tr key={r.id} style={rowStyle} className="asset-row" tabIndex={0} aria-selected={Boolean(on)}
                      onClick={() => setPicked(r)}
                      onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPicked(r); } }}>
                      {columns.map(([key, , cell]) => {
                        let cellStyle = s.td;
                        if (NUMERIC.has(key)) cellStyle = { ...s.td, textAlign: "right", fontVariantNumeric: "tabular-nums" };
                        return <td key={key} style={cellStyle}>{cell(r)}</td>;
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {data && !rows.length && (
              <div style={s.empty}>
                {emptyText(data, filteredOn)}
              </div>
            )}
            {!data && !error && <div style={s.empty}>Loading…</div>}
          </div>
          {data && data.total > 0 && (
            <div style={s.pager}>
              <span>{first.toLocaleString()}–{last.toLocaleString()} of {count(data.total, kindWord(kind))}</span>
              <button type="button" style={s.pageBtn} disabled={data.page === 0} onClick={() => setPage(data.page - 1)}
                aria-label="Previous page"><Icon as={ChevronLeft} /></button>
              <button type="button" style={s.pageBtn} disabled={data.page >= data.pages - 1}
                onClick={() => setPage(data.page + 1)} aria-label="Next page"><Icon as={ChevronRight} /></button>
            </div>
          )}
        </div>
        {picked && (
          <AssetPanel asset={picked} account={account} targets={targets} phone={phone} onClose={() => setPicked(null)}
            onUploaded={onChanged} onShowOnMap={onShowOnMap} statusWord={groupWord} />
        )}
      </div>
    </div>
  );
}

function sortMark(desc) {
  if (desc) return " ↓";
  return " ↑";
}
function optionWord(name, value) {
  if (name === "status") return groupWord(value);
  if (name === "field") return titleCase(value);
  return value;
}
function kindWord(kind) {
  if (kind === "facilities") return "facility";
  return kind.slice(0, -1);
}
function emptyText(data, filteredOn) {
  if (filteredOn) return "Nothing matches. Clear the filters or search another licence.";
  if (!Object.values(data.counts).some(n => n > 0)) return "Atlas has no assets under this operator.";
  return "None of this kind.";
}

const s = {
  view: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 10 },
  kinds: { display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" },
  operatorRow: { display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" },
  own: { display: "inline-flex", alignItems: "center", gap: 10 },
  ownLabel: { fontSize: 13, color: C.muted },
  ownName: { fontFamily: FONT_DISPLAY, fontSize: 20, color: C.text },
  kind: { ...ui.chip, display: "inline-flex", alignItems: "baseline", gap: 8, padding: "6px 12px", fontSize: 13.5 },
  kindOn: ui.chipOn,
  kindCount: { fontVariantNumeric: "tabular-nums", fontSize: 12.5, opacity: 0.75 },
  tools: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  search: { flex: "1 1 260px", maxWidth: 400, display: "flex", alignItems: "center", gap: 8, ...ui.input, padding: "0 10px",
            height: 34, color: C.muted, minWidth: 0, boxSizing: "border-box" },
  searchInput: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "transparent", color: C.text,
                 fontFamily: "inherit", fontSize: 13.5 },
  clearIcon: { background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 2, display: "inline-flex" },
  select: { ...ui.input, height: 34, padding: "0 8px", fontSize: 13, cursor: "pointer", maxWidth: 200, minWidth: 0 },
  segmented: { display: "inline-flex" },
  segment: { ...ui.chip, height: 34, borderRadius: 0, padding: "0 12px", fontSize: 13 },
  clear: { ...ui.linkBtn, fontSize: 13 },
  body: { flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 20 },
  tableBox: { minHeight: 0, minWidth: 0, display: "flex", flexDirection: "column", borderTop: `1px solid ${C.line}` },
  scroll: { flex: 1, minHeight: 0, overflow: "auto" },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { position: "sticky", top: 0, background: C.bg, borderBottom: `1px solid ${C.line}`, textAlign: "left", padding: 0,
        whiteSpace: "nowrap", zIndex: 1 },
  sortBtn: { background: "none", border: "none", font: "inherit", fontSize: 12, fontWeight: 600, color: C.muted,
             cursor: "pointer", padding: "8px 10px", width: "100%", textAlign: "inherit" },
  tr: { cursor: "pointer", borderBottom: `1px solid ${C.line}` },
  td: { padding: "7px 10px", color: C.text, whiteSpace: "nowrap", maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis" },
  empty: { padding: "28px 10px", color: C.muted, fontSize: 13 },
  pager: { display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 8, padding: "8px 0 0", fontSize: 12.5,
           color: C.muted, borderTop: `1px solid ${C.line}` },
  pageBtn: { ...ui.chip, display: "inline-flex", alignItems: "center", padding: "3px 6px" }
};
