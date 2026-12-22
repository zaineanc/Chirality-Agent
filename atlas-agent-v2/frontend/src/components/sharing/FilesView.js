import React, { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, Box, Download, MapPin, Search, Upload, X } from "lucide-react";
import Icon from "../common/Icon";
import FillTable from "../tables/FillTable";
import OperatorPicker from "./OperatorPicker";
import { fileName } from "../tables/DataTable";
import useMediaQuery from "../../hooks/useMediaQuery";
import lazyWithReload from "../../utils/lazyWithReload";
import { typePurpose } from "../../constants/sharing";
import { UploadForm, checkLine } from "./AssetPanel";
import { getDeadLetters, getSharedFiles, getWells3d, removeShared, reviewShared, uploadSharedVersion } from "../../api/client";
import { C, FONT_DISPLAY, ui, styleIf } from "../../styles/theme";
import {
  ACCESS_WORD, CHECK_WORD, KIND_WORD, LETTER_WORD, STATUS_WORD, assetName, assetOf, day, download, fileSize,
  mapRequestFor, titleCase
} from "./format";

// The Shared page's file lists, one table each under the same filter bar as Assets (search titles and assets; Asset,
// Type, Status, Access, Province, Formation, each only with more than one value; Columns and CSV from DataTable), a
// row's Open showing it beside:
//   files   — the organization's uploads, any status or access: Remove, New version, Chirality's note, and Upload for
//             a file covering several wells (a data contract's table, each row naming its well);
//   library — approved public files from every operator: Download, Map, 3D when Atlas has the well's workbook;
//   review  — the admin's queue: flags to check, a note, Reject / Approve.
const Well3DView = lazyWithReload(() => import("../map/Well3DView"));
const SCOPE = { files: "mine", library: "public", review: "review" };
const EMPTY = { files: "No uploads yet. Pick an asset under Assets to upload a file.",
                library: "Nothing shared yet.", review: "Nothing waiting." };

const asset = f => assetOf(f);
const COLUMN = {
  title: { key: "title", label: "Title", value: f => f.title },
  type: { key: "type", label: "Type", value: f => f.category },
  operator: { key: "operator", label: "Operator", value: f => titleCase(f.organization) },
  kind: { key: "kind", label: "Asset", value: f => KIND_WORD[asset(f).kind] },
  asset: { key: "asset", label: "Licence", value: f => assetName(asset(f)) },
  formation: { key: "formation", label: "Formation", value: f => f.formation },
  province: { key: "province", label: "Prov.", value: f => asset(f).province },
  access: { key: "access", label: "Access", value: f => ACCESS_WORD[f.access] },
  status: { key: "status", label: "Status", value: f => STATUS_WORD[f.status] },
  by: { key: "by", label: "By", value: f => f.uploaded_by },
  date: { key: "date", label: "Date", value: f => (f.uploaded_at || "").slice(0, 10) },
  flags: { key: "flags", label: "Flags", value: f => (f.flags || []).length || null, digits: 0 },
  check: { key: "check", label: "Check", value: f => CHECK_WORD[f.validation || "none"] }
};
// the filter bar's selects: [key, label, the file's value, the value's word]
const FILTERS = [
  ["kind", "Asset", f => asset(f).kind, v => KIND_WORD[v] || v],
  ["type", "Type", f => f.category, v => v],
  ["status", "Status", f => f.status, v => STATUS_WORD[v] || v],
  ["check", "Check", f => f.validation || "none", v => CHECK_WORD[v] || v],
  ["access", "Access", f => f.access, v => ACCESS_WORD[v] || v],
  ["province", "Province", f => asset(f).province, v => v],
  ["formation", "Formation", f => f.formation, v => v]
];
// what the search looks through: the title, what it holds, the file, and its asset's licence, name, location and UWIs
const plain = text => String(text || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
function searchText(f) {
  const a = asset(f);
  const words = [f.title, f.description, f.file_name, f.category, f.formation, f.organization, a.licence, a.label, a.id,
                 a.name, a.location, a.field, ...(a.uwis || [])].filter(Boolean);
  return { words: words.join(" ").toLowerCase(), plain: words.map(plain).join(" ") };
}
function matches(f, text) {
  const needle = text.trim().toLowerCase();
  if (!needle) return true;
  const hay = searchText(f);
  if (needle.split(/\s+/).every(word => hay.words.includes(word))) return true;
  const code = plain(needle);
  return code.length > 2 && hay.plain.includes(code);   // a licence, location or UWI in any spelling
}
const SEARCH_HINT = { files: "Title, licence, location or UWI", library: "Title, operator, licence or location",
                      review: "Title, operator, licence or location" };

const COLUMNS = {
  files: ["title", "type", "kind", "asset", "formation", "province", "access", "status", "check", "date"],
  library: ["title", "type", "operator", "kind", "asset", "formation", "province", "date"],
  review: ["title", "type", "operator", "kind", "asset", "access", "check", "by", "date", "flags"]
};

export default function FilesView({ mode, version, onChanged, onShowOnMap, canUpload = false }) {
  const phone = useMediaQuery("(max-width: 860px)");
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [wells3d, setWells3d] = useState(() => new Set());
  const [open3d, setOpen3d] = useState(null);
  const [operator, setOperator] = useState("");   // Library and Review: one operator's files ("" = every one)
  const [text, setText] = useState("");
  const [picks, setPicks] = useState({});   // the filter bar's choices, {key: value}
  const [uploading, setUploading] = useState(false);   // Files: the upload panel for a file covering several wells
  useEffect(() => { setText(""); setPicks({}); setOperator(""); setOpenId(null); setUploading(false); }, [mode]);
  useEffect(() => {
    getSharedFiles(SCOPE[mode]).then(r => { setRows(r); setError(null); }).catch(e => setError(e.message));
  }, [mode, version]);
  useEffect(() => {
    if (mode !== "library") return;
    getWells3d().then(d => setWells3d(new Set(d.wells || []))).catch(() => {});
  }, [mode]);
  const columns = useMemo(() => {
    const open = { key: "open", label: "", tableOnly: true, value: f => f.id,
                   format: id => <button type="button" style={s.open} onClick={() => { setOpenId(id); setUploading(false); }}>Open</button> };
    return [open, ...COLUMNS[mode].map(k => COLUMN[k])];
  }, [mode]);
  if (error) return <div style={ui.alert}>{error}</div>;
  if (!rows) return <div style={ui.muted}>Loading…</div>;
  const uploadButton = canUpload && mode === "files" && (
    <button type="button" style={s.action} onClick={() => { setUploading(true); setOpenId(null); }}>
      <Icon as={Upload} />Upload</button>
  );
  let sideStyle = s.panel;
  if (phone) sideStyle = s.sheet;
  let wideBody = s.body;   // the table (or the empty line) with a 380 px panel beside it
  if (!phone) wideBody = { ...s.body, gridTemplateColumns: "minmax(0, 1fr) 380px" };
  const uploadPanel = uploading && (
    <aside style={sideStyle} aria-label="Upload a file covering several wells">
      <div style={s.head}>
        <h2 style={s.title}>Upload</h2>
        <button type="button" style={s.close} onClick={() => setUploading(false)} aria-label="Close"><Icon as={X} /></button>
      </div>
      <UploadForm onDone={() => { setUploading(false); onChanged(); }} />
    </aside>
  );
  if (!rows.length) {
    return (
      <div style={s.view}>
        {uploadButton && <div style={s.tools}>{uploadButton}</div>}
        <div style={styleIf(s.body, uploading, wideBody)}>
          <div style={s.empty}>{EMPTY[mode]}</div>
          {uploadPanel}
        </div>
      </div>
    );
  }
  const organizations = [...new Set(rows.map(f => f.organization))].sort();
  const pickable = mode !== "files" && organizations.length > 1;
  let mine = rows;
  if (pickable && operator) mine = rows.filter(f => f.organization === operator);
  // each select offers the values of the files the other choices keep, and shows only with more than one
  const keep = (f, except) => FILTERS.every(([key, , value]) => key === except || !picks[key] || value(f) === picks[key]);
  const selects = FILTERS.map(([key, label, value, word]) => {
    const values = [...new Set(mine.filter(f => keep(f, key) && matches(f, text)).map(value).filter(Boolean))].sort();
    return { key, label, values, word };
  }).filter(x => x.values.length > 1 || picks[x.key]);
  const shownRows = mine.filter(f => keep(f, null) && matches(f, text));
  const filteredOn = Boolean(text.trim() || Object.values(picks).some(Boolean));
  const pick = (key, value) => setPicks(p => ({ ...p, [key]: value }));
  const opened = shownRows.find(f => f.id === openId) || null;
  let bodyStyle = s.body;
  if (opened || uploading) bodyStyle = wideBody;
  return (
    <div style={s.view}>
      {pickable && (
        <OperatorPicker value={operator} allLabel="All operators" onChange={setOperator}
          options={organizations.map(o => [o, titleCase(o)])} />
      )}
      <div style={s.tools} role="search">
        <label style={s.search} htmlFor="file-search">
          <Icon as={Search} />
          <input id="file-search" style={s.searchInput} value={text} onChange={e => setText(e.target.value)}
            placeholder={SEARCH_HINT[mode]} aria-label={`Search by ${SEARCH_HINT[mode].toLowerCase()}`} autoComplete="off" />
          {text && <button type="button" style={s.clearIcon} onClick={() => setText("")} aria-label="Clear the search">
            <Icon as={X} /></button>}
        </label>
        {selects.map(({ key, label, values, word }) => (
          <select key={key} style={s.select} value={picks[key] || ""} aria-label={label}
            onChange={e => pick(key, e.target.value)}>
            <option value="">{label}: All</option>
            {values.map(v => <option key={v} value={v}>{word(v)}</option>)}
          </select>
        ))}
        {filteredOn && <button type="button" style={s.clear} onClick={() => { setText(""); setPicks({}); }}>Clear</button>}
        {uploadButton && <span style={s.push}>{uploadButton}</span>}
      </div>
      <div style={bodyStyle}>
      <div style={s.tableBox}>
        {!shownRows.length && <div style={s.empty}>No file matches. Clear the filters or search another title.</div>}
        {shownRows.length > 0 && (
          <FillTable fill={!phone} key={`${mode}|${operator}`} columns={columns} rows={shownRows} collapsible={false}
            simple file={fileName("shared", mode, operator)} />
        )}
      </div>
      {uploadPanel}
      {opened && !uploading && (
        <FilePanel file={opened} mode={mode} phone={phone} wells3d={wells3d} onClose={() => setOpenId(null)}
          onChanged={() => { setOpenId(null); onChanged(); }} onShowOnMap={onShowOnMap} onOpen3d={setOpen3d} />
      )}
      {open3d && (
        <Suspense fallback={null}>
          <Well3DView id={open3d.id} name={open3d.name || open3d.label} onClose={() => setOpen3d(null)} />
        </Suspense>
      )}
      </div>
    </div>
  );
}

// One file beside its table: what it is and holds, its asset and who shared it, then what this list lets you do
function FilePanel({ file, mode, phone, wells3d, onClose, onChanged, onShowOnMap, onOpen3d }) {
  const [note, setNote] = useState("");
  const [confirming, setConfirming] = useState(false);
  useEffect(() => { setNote(""); setConfirming(false); }, [file.id]);
  const a = assetOf(file);
  const facts = [["Type", file.category], [KIND_WORD[a.kind], assetName(a)], ["Location", a.location],
                 ["Formation", file.formation], ["Province", a.province], ["Operator", titleCase(file.organization)],
                 ["File", `${file.file_name} (${fileSize(file.size)})`], ["Shared", `${day(file.uploaded_at)}, ${file.uploaded_by || ""}`],
                 ["Access", ACCESS_WORD[file.access]], ["Status", STATUS_WORD[file.status]]]
    .filter(([, v]) => v != null && v !== "");
  const decide = approve => {
    reviewShared(file.id, approve, note)
      .then(() => {
        let word = "Rejected";
        if (approve) word = "Approved";
        toast.success(word);
        onChanged();
      })
      .catch(e => toast.error(e.message));
  };
  const remove = () => {
    removeShared(file.id).then(() => { toast.success("Removed"); onChanged(); }).catch(e => toast.error(e.message));
  };
  const placed = a.lat != null && a.lon != null;
  let panelStyle = s.panel;
  if (phone) panelStyle = s.sheet;
  return (
    <aside style={panelStyle} aria-label={file.title}>
      <div style={s.head}>
        <div style={{ minWidth: 0 }}>
          <h2 style={s.title}>{file.title}</h2>
          <div style={s.purpose}>{file.description || typePurpose(file.category)}</div>
        </div>
        <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} /></button>
      </div>
      <div style={s.actions}>
        <button type="button" style={s.action} onClick={() => download(file)}><Icon as={Download} />Download</button>
        {placed && onShowOnMap && (
          <button type="button" style={s.action} onClick={() => onShowOnMap(mapRequestFor(a))}><Icon as={MapPin} />Map</button>
        )}
        {mode === "library" && a.kind === "well" && wells3d.has(a.id) && (
          <button type="button" style={s.action} onClick={() => onOpen3d(a)}><Icon as={Box} />3D</button>
        )}
      </div>
      <dl style={s.facts}>
        {facts.map(([label, value]) => (
          <React.Fragment key={label}>
            <dt style={s.dt}>{label}</dt>
            <dd style={s.dd}>{value}</dd>
          </React.Fragment>
        ))}
      </dl>
      <CheckSection file={file} />
      {file.review_note && <div style={s.note}><b>Reviewer:</b> {file.review_note}</div>}
      {mode === "review" && (file.flags || []).map(flag => (
        <div key={flag} style={s.flag}><Icon as={AlertTriangle} />{flag}</div>
      ))}
      {mode === "review" && (
        <div style={s.review}>
          <input style={s.input} placeholder="Note to the operator" value={note} onChange={e => setNote(e.target.value)}
            aria-label="Note to the operator" />
          <div style={s.actions}>
            <button type="button" style={s.action} onClick={() => decide(false)}>Reject</button>
            <button type="button" style={ui.button} onClick={() => decide(true)}>Approve</button>
          </div>
        </div>
      )}
      {mode === "files" && <NewVersion file={file} onDone={onChanged} />}
      {mode === "files" && !confirming && (
        <button type="button" style={s.remove} onClick={() => setConfirming(true)}>Remove</button>
      )}
      {mode === "files" && confirming && (
        <div style={s.actions} role="group" aria-label="Remove this file?">
          <span style={s.ask}>Remove this file?</span>
          <button type="button" style={s.danger} onClick={remove}>Remove</button>
          <button type="button" style={s.action} onClick={() => setConfirming(false)}>Keep</button>
        </div>
      )}
    </aside>
  );
}

// How a contract file did: the result, its rows, what failed the whole file, flags, and the rows sent to review (each
// with its check, and the reviewer's decision and note once there is one). Nothing for a document.
const ROWS_SHOWN = 25;
function CheckSection({ file }) {
  const [letters, setLetters] = useState(null);
  const checked = file.validation && file.validation !== "none";
  useEffect(() => {
    setLetters(null);
    if (!checked || !(file.rows_dead || (file.file_errors || []).length)) return;
    getDeadLetters({ origin: "submission", key: file.id }).then(d => setLetters(d.rows)).catch(() => setLetters([]));
  }, [file.id, file.version, checked, file.rows_dead, file.file_errors]);
  if (!checked) return null;
  const facts = [["Check", `${CHECK_WORD[file.validation]} (v${file.contract_version || 1})`], ["Rows", checkLine(file)],
                 ["Version", file.version]];
  const rows = (letters || []).filter(l => l.kind === "row").sort((a, b) => (a.row_number || 0) - (b.row_number || 0));
  return (
    <section style={s.check} aria-label="Contract check">
      <dl style={s.facts}>
        {facts.filter(([, v]) => v != null && v !== "").map(([label, value]) => (
          <React.Fragment key={label}>
            <dt style={s.dt}>{label}</dt>
            <dd style={s.dd}>{value}</dd>
          </React.Fragment>
        ))}
      </dl>
      {(file.row_flags || []).map(flag => <div key={flag} style={s.flag}><Icon as={AlertTriangle} />{flag}</div>)}
      {rows.length > 0 && (
        <table className="atlas-table" style={s.rows}>
          <thead><tr><th style={s.th}>Row</th><th style={s.th}>Problem</th><th style={s.th}>Status</th></tr></thead>
          <tbody>
            {rows.slice(0, ROWS_SHOWN).map(l => (
              <tr key={l.id}>
                <td style={s.td}>{l.row_number}</td>
                <td style={s.td}>{l.detail || l.check_name}{l.note && <div style={s.letterNote}>{l.note}</div>}</td>
                <td style={s.td}>{LETTER_WORD[l.status]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {rows.length > ROWS_SHOWN && <div style={ui.muted}>+{(rows.length - ROWS_SHOWN).toLocaleString()} more rows</div>}
    </section>
  );
}

// The organization sends a fixed file for this record: it takes the same place, is checked again and waits for review
function NewVersion({ file, onDone }) {
  const picker = useRef(null);
  const [busy, setBusy] = useState(false);
  const send = chosen => {
    if (!chosen) return;
    setBusy(true);
    uploadSharedVersion(file.id, chosen)
      .then(record => { toast.success(`Version ${record.version} sent for review`, { description: checkLine(record) }); onDone(); })
      .catch(e => toast.error(e.message))
      .finally(() => setBusy(false));
  };
  let label = "New version";
  if (busy) label = "Sending…";
  return (
    <>
      <button type="button" style={{ ...s.action, alignSelf: "flex-start" }} disabled={busy} onClick={() => picker.current?.click()}>
        <Icon as={Upload} />{label}</button>
      <input ref={picker} type="file" hidden onChange={e => { send(e.target.files[0]); e.target.value = ""; }} />
    </>
  );
}

const s = {
  check: { display: "flex", flexDirection: "column", gap: 10 },
  rows: { width: "100%", borderCollapse: "collapse", fontSize: 12.5 },
  th: { textAlign: "left", padding: "4px 6px", fontWeight: 600 },
  td: { padding: "4px 6px", borderBottom: `1px solid ${C.line}`, verticalAlign: "top", color: C.text },
  letterNote: { color: C.muted, marginTop: 2 },
  push: { marginLeft: "auto" },
  view: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 },
  // the filter bar, as the Assets tab's
  tools: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  search: { flex: "1 1 260px", maxWidth: 400, display: "flex", alignItems: "center", gap: 8, ...ui.input, padding: "0 10px",
            height: 34, color: C.muted, minWidth: 0, boxSizing: "border-box" },
  searchInput: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "transparent", color: C.text,
                 fontFamily: "inherit", fontSize: 13.5 },
  clearIcon: { background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 2, display: "inline-flex" },
  select: { ...ui.input, height: 34, padding: "0 8px", fontSize: 13, cursor: "pointer", maxWidth: 200, minWidth: 0 },
  clear: { ...ui.linkBtn, fontSize: 13 },
  body: { flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 20 },
  tableBox: { minHeight: 0, minWidth: 0, display: "flex", flexDirection: "column" },
  empty: { padding: "28px 0", color: C.muted, fontSize: 13.5, borderTop: `1px solid ${C.line}` },
  open: { ...ui.linkBtn, fontSize: 12.5 },
  panel: { minHeight: 0, overflowY: "auto", borderLeft: `1px solid ${C.line}`, padding: "0 0 16px 20px",
           display: "flex", flexDirection: "column", gap: 14 },
  sheet: { position: "fixed", inset: "56px 0 0 0", zIndex: 40, background: C.bg, overflowY: "auto", padding: "14px 16px 24px",
           display: "flex", flexDirection: "column", gap: 14 },
  head: { display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 10 },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 20, color: C.text, overflowWrap: "anywhere" },
  purpose: { fontSize: 13, color: C.textSoft, marginTop: 4 },
  close: { background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 4, display: "inline-flex" },
  actions: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  action: { ...ui.button, ...ui.buttonSecondary, display: "inline-flex", alignItems: "center", gap: 6, padding: "5px 12px",
            fontSize: 13 },
  facts: { display: "grid", gridTemplateColumns: "max-content minmax(0, 1fr)", gap: "5px 14px", margin: 0, fontSize: 13,
           borderTop: `1px solid ${C.line}`, paddingTop: 12 },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
  note: { fontSize: 13, color: C.textSoft, borderTop: `1px solid ${C.line}`, paddingTop: 10 },
  flag: { display: "flex", alignItems: "flex-start", gap: 8, fontSize: 13, color: C.caution },
  review: { display: "flex", flexDirection: "column", gap: 8, borderTop: `1px solid ${C.line}`, paddingTop: 12 },
  input: { ...ui.input, width: "100%", height: 34, boxSizing: "border-box", fontFamily: "inherit", fontSize: 13 },
  remove: { ...ui.linkBtn, alignSelf: "flex-start", fontSize: 13, color: C.bad },
  ask: { fontSize: 13, color: C.text },
  danger: { ...ui.button, background: C.bad, border: `1px solid ${C.bad}`, padding: "5px 12px", fontSize: 13 }
};
