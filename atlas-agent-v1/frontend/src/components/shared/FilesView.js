import React, { Suspense, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, Box, Download, MapPin, X } from "lucide-react";
import Icon from "../common/Icon";
import FillTable from "../data/FillTable";
import { fileName } from "../data/DataTable";
import useMediaQuery from "../../hooks/useMediaQuery";
import lazyWithReload from "../../utils/lazyWithReload";
import { typePurpose } from "../../constants/sharing";
import { getSharedFiles, getWells3d, removeShared, reviewShared } from "../../api/client";
import { C, FONT_DISPLAY, ui } from "../../styles/theme";
import {
  ACCESS_WORD, KIND_WORD, STATUS_WORD, assetName, assetOf, day, download, fileSize, mapRequestFor, titleCase
} from "./format";

// The Shared page's file lists, one table each (search, filters, CSV from DataTable), a row's Open showing it beside:
//   files   — the organization's uploads, any status or access: Remove, and Chirality's note;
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
  flags: { key: "flags", label: "Flags", value: f => (f.flags || []).length || null, digits: 0 }
};
const COLUMNS = {
  files: ["title", "type", "kind", "asset", "formation", "province", "access", "status", "date"],
  library: ["title", "type", "operator", "kind", "asset", "formation", "province", "date"],
  review: ["title", "type", "operator", "kind", "asset", "access", "by", "date", "flags"]
};

export default function FilesView({ mode, version, onChanged, onShowOnMap }) {
  const phone = useMediaQuery("(max-width: 860px)");
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [wells3d, setWells3d] = useState(() => new Set());
  const [open3d, setOpen3d] = useState(null);
  useEffect(() => {
    getSharedFiles(SCOPE[mode]).then(r => { setRows(r); setError(null); }).catch(e => setError(e.message));
  }, [mode, version]);
  useEffect(() => {
    if (mode !== "library") return;
    getWells3d().then(d => setWells3d(new Set(d.wells || []))).catch(() => {});
  }, [mode]);
  const columns = useMemo(() => {
    const open = { key: "open", label: "", tableOnly: true, value: f => f.id,
                   format: id => <button type="button" style={s.open} onClick={() => setOpenId(id)}>Open</button> };
    return [open, ...COLUMNS[mode].map(k => COLUMN[k])];
  }, [mode]);
  if (error) return <div style={ui.alert}>{error}</div>;
  if (!rows) return <div style={ui.muted}>Loading…</div>;
  if (!rows.length) return <div style={s.empty}>{EMPTY[mode]}</div>;
  const opened = rows.find(f => f.id === openId) || null;
  let bodyStyle = s.body;
  if (opened && !phone) bodyStyle = { ...s.body, gridTemplateColumns: "minmax(0, 1fr) 380px" };
  return (
    <div style={bodyStyle}>
      <div style={s.tableBox}>
        <FillTable fill={!phone} key={mode} columns={columns} rows={rows} collapsible={false}
          file={fileName("shared", mode)} />
      </div>
      {opened && (
        <FilePanel file={opened} mode={mode} phone={phone} wells3d={wells3d} onClose={() => setOpenId(null)}
          onChanged={() => { setOpenId(null); onChanged(); }} onShowOnMap={onShowOnMap} onOpen3d={setOpen3d} />
      )}
      {open3d && (
        <Suspense fallback={null}>
          <Well3DView id={open3d.id} name={open3d.name || open3d.label} onClose={() => setOpen3d(null)} />
        </Suspense>
      )}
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
      {file.review_note && <div style={s.note}><b>Chirality:</b> {file.review_note}</div>}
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

const s = {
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
