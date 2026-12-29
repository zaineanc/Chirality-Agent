import React, { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import Button from "../components/common/Button";
import Chips from "../components/common/Chips";
import DownloadIcon from "../components/common/DownloadIcon";
import Figures from "../components/common/Figures";
import { Filter } from "../components/layout/FilterBar";
import PageHeader from "../components/common/PageHeader";
import { ViewFrame } from "../components/layout/Frame";
import { fileName } from "../components/tables/DataTable";
import FillTable from "../components/tables/FillTable";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import { namedRows } from "../utils/rows";
import { downloadTable, getTable, getTables, postTableRows } from "../api/client";
import { C, R, ui } from "../styles/theme";

// Tables: the stored silver, conformed and gold tables (GET /tables), one at a time as a table with search, the filter
// menu, sorting and pages run on the backend (POST /tables/{name}/rows), and every row the search and filters keep,
// the columns shown, saved as CSV (the table's export) or Parquet. Column names as stored.
const SEARCH_WAIT = 250;  // ms after the last key typed before the search is sent
const count = v => v.toLocaleString();

// a cell: whole numbers as stored (ids, years, counts), others to 4 decimals
function cellText(v) {
  if (typeof v !== "number" || Number.isInteger(v)) return v;
  return v.toLocaleString(undefined, { maximumFractionDigits: 4 });
}

export default function TablesPage({ dataVersion }) {
  const phone = useMediaQuery("(max-width: 860px)");
  const [list, setList] = useState(null);
  const [error, setError] = useState(null);
  const [layer, setLayer] = useRemembered("atlas.tables.layer", "Silver");
  const [chosen, setChosen] = useRemembered("atlas.tables.table", "");
  const [narrow, setNarrow] = useState("");

  useEffect(() => {
    getTables().then(setList).catch(e => setError(e.message));
  }, [dataVersion]);

  const tables = list?.tables || [];
  const layers = [...new Set(tables.map(t => t.layer))];
  let shownLayer = layer;
  if (layers.length && !layers.includes(layer)) shownLayer = layers[0];
  const needle = narrow.trim().toLowerCase();
  const inLayer = tables.filter(t => t.layer === shownLayer && (!needle || t.name.includes(needle)
                                                                || t.purpose.toLowerCase().includes(needle)));
  let name = chosen;
  if (!tables.some(t => t.name === chosen)) name = inLayer[0]?.name || "";

  let body = <div style={ui.muted}>Loading…</div>;
  if (error) body = <div style={ui.alert}>{error}</div>;
  else if (list && !tables.length) body = <div style={ui.muted}>No tables yet.</div>;
  else if (list) {
    let bodyStyle = s.body;
    if (phone) bodyStyle = s.bodyPhone;
    body = (
      <div style={bodyStyle}>
        <TableList tables={inLayer} value={name} onChange={setChosen} narrow={narrow} onNarrow={setNarrow} phone={phone} />
        {name && <OneTable key={name} name={name} phone={phone} dataVersion={dataVersion} />}
      </div>
    );
  }

  let pageStyle = s.page;
  if (phone) pageStyle = s.pagePhone;
  const picked = tables.find(t => t.name === name);
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Tables" sub={picked?.purpose}>
        {layers.length > 1 && (
          <Filter label="Layer">
            <Chips label="Layer" options={layers.map(l => [l, l])} value={shownLayer} onChange={setLayer} />
          </Filter>
        )}
      </PageHeader>
      {body}
    </ViewFrame>
  );
}

// The layer's tables (type to narrow by name or purpose), each with its rows; the chosen one picked
function TableList({ tables, value, onChange, narrow, onNarrow, phone }) {
  let boxStyle = s.list;
  if (phone) boxStyle = s.listPhone;
  return (
    <div style={boxStyle}>
      <input type="search" value={narrow} onChange={e => onNarrow(e.target.value)} placeholder="Type to narrow"
        aria-label="Narrow the tables" style={{ ...ui.input, ...s.narrow }} />
      <div style={s.listRows}>
        <table className="atlas-table" style={s.listTable}>
          <tbody>
            {tables.map(t => {
              let rowStyle = s.row;
              if (t.name === value) rowStyle = { ...s.row, ...s.rowPicked };
              return (
                <tr key={t.name} style={rowStyle} onClick={() => onChange(t.name)} title={t.purpose}>
                  <td style={s.name}>{t.name}</td>
                  <td style={s.rows}>{count(t.rows)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// One table: its figures and its rows a page at a time. Each query gets a number; an answer to an older one is dropped.
function OneTable({ name, phone, dataVersion }) {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState(null);
  const [page, setPage] = useState(null);
  const asked = useRef(0);
  const last = useRef(null);
  const timer = useRef(null);

  useEffect(() => {
    let live = true;
    getTable(name).then(d => { if (live) setSummary(d); }).catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [name, dataVersion]);

  const fetchPage = query => {
    const id = ++asked.current;
    last.current = query;
    postTableRows(name, query)
      .then(answer => { if (id === asked.current) { setPage(answer); setError(null); } })
      .catch(e => { if (id === asked.current) setError(e.message); });
  };
  const onQuery = query => {
    clearTimeout(timer.current);
    if (last.current && last.current.search !== query.search) {
      timer.current = setTimeout(() => fetchPage(query), SEARCH_WAIT);
    } else {
      fetchPage(query);
    }
  };
  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => {
    if (last.current) fetchPage(last.current);
  }, [dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  const columns = useMemo(() => (summary?.fields || []).map(key => ({ key, label: key, value: r => r.get(key),
                                                                       format: cellText })), [summary]);
  const rows = useMemo(() => namedRows(page), [page]);
  const save = (query, format) => {
    downloadTable(name, query, format, `${fileName(name)}.${format}`)
      .catch(e => toast.error(`Download failed: ${e.message}`));
  };
  const onExport = (query, exported) => save({ ...query, columns: exported.map(c => c.key) }, "csv");

  let main = <div style={ui.muted}>Loading…</div>;
  if (error) main = <div style={ui.alert}>{error}</div>;
  else if (summary) {
    let server = { kinds: summary.kinds, rows: [], page: 0, matched: 0, total: summary.rows, onQuery, onExport };
    if (page) server = { ...server, rows, page: page.page, matched: page.matched, total: page.total };
    const parquet = (
      <Button variant="secondary" style={s.exportButton} disabled={!page?.matched}
        onClick={() => save(last.current || {}, "parquet")}>
        <DownloadIcon />Export table (Parquet)
      </Button>
    );
    main = (
      <FillTable fill={!phone} fallback={560} columns={columns} server={server} collapsible={false} file={fileName(name)}
        actions={parquet} />
    );
  }
  let figures = null;
  if (summary) {
    const items = [{ label: "Rows", value: count(summary.rows) }, { label: "Columns", value: count(summary.fields.length) }];
    if (page && page.matched !== page.total) items.push({ label: "Kept", value: count(page.matched) });
    if (summary.updated) items.push({ label: "Loaded", value: summary.updated.slice(0, 10) });
    figures = <Figures compact items={items} />;
  }
  return (
    <div style={s.table}>
      {figures}
      {main}
    </div>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%", display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  body: { flex: 1, minHeight: 0, display: "flex", gap: 12 },
  bodyPhone: { display: "flex", flexDirection: "column", gap: 12 },
  list: { width: 280, flex: "none", minHeight: 0, display: "flex", flexDirection: "column", gap: 8, ...ui.card },
  listPhone: { display: "flex", flexDirection: "column", gap: 8, maxHeight: 320, ...ui.card },
  narrow: { borderRadius: R.control, padding: "4px 8px" },
  listRows: { flex: 1, minHeight: 0, overflowY: "auto" },
  listTable: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  row: { cursor: "pointer" },
  rowPicked: { background: C.raised, fontWeight: 600 },
  name: { padding: "4px 6px", color: C.text, overflowWrap: "anywhere" },
  rows: { padding: "4px 6px", color: C.muted, textAlign: "right", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  exportButton: { padding: "7px 12px" },
  table: { flex: 1, minWidth: 0, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 }
};
