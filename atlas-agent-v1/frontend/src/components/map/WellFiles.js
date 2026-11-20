import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { toast } from "sonner";
import { Download, Table2, X } from "lucide-react";
import Icon from "../common/Icon";
import DataTable, { fileName } from "../data/DataTable";
import { downloadShared, getSharedPreview, getWellShared } from "../../api/client";
import { typeIcon, typePurpose } from "../../constants/sharing";
import { C, FONT_DISPLAY, R, ui, tint, styleIf } from "../../styles/theme";

// The files shared on a well (the Shared page's uploads, GET /sharing/well/<id>), in the map's Details panel: each with
// what its kind of data is for, the uploader's description, a Table view (a CSV, or a workbook a sheet at a time) and
// Download. Left out when the account may see none (approved public files, plus its own organization's of any status).
export default function WellFiles({ wellId }) {
  const [files, setFiles] = useState([]);
  const [open, setOpen] = useState(null);  // the file shown as a table
  useEffect(() => {
    let live = true;  // a reply for a well no longer shown is dropped
    setFiles([]);
    setOpen(null);
    getWellShared(wellId).then(rows => { if (live) setFiles(rows || []); }).catch(() => {});
    return () => { live = false; };
  }, [wellId]);
  if (!files.length) return null;
  return (
    <div style={s.block}>
      <div style={ui.label}>Files ({files.length})</div>
      {files.map(f => <FileItem key={f.id} file={f} onTable={() => setOpen(f)} />)}
      {open && <TableWindow file={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

// "2026-11-19" from an ISO time
function day(iso) {
  return (iso || "").slice(0, 10);
}

// A file's state when it isn't simply public and approved (only its own organization or the admin sees these)
function stateTags(file) {
  const tags = [];
  if (file.status === "pending") tags.push("Pending");
  if (file.status === "rejected") tags.push("Rejected");
  if (file.access === "private") tags.push("Private");
  return tags;
}

async function save(file) {
  try {
    await downloadShared(file.id, file.file_name);
  } catch (e) {
    toast.error(`Download failed: ${e.message}`);
  }
}

function FileItem({ file, onTable }) {
  return (
    <article style={s.file}>
      <div style={s.fileHead}>
        <span style={s.icon} aria-hidden="true"><Icon as={typeIcon(file.category)} /></span>
        <div style={{ minWidth: 0 }}>
          <div style={s.title}>
            {file.title}
            {file.mock && <span style={s.mock} title="Demo data: synthetic, not a real operator's">Mock</span>}
            {stateTags(file).map(t => <span key={t} style={s.tag}>{t}</span>)}
          </div>
          <div style={s.meta}>{file.category} · {file.organization} · {day(file.uploaded_at)}</div>
        </div>
      </div>
      <p style={s.purpose}>{typePurpose(file.category)}</p>
      {file.description && <p style={s.description}>{file.description}</p>}
      <div style={s.actions}>
        <button type="button" style={s.button} onClick={onTable}><Icon as={Table2} />Table</button>
        <button type="button" style={s.button} onClick={() => save(file)}><Icon as={Download} />Download</button>
      </div>
    </article>
  );
}

// A cell as the table shows and sorts it: a number when the text is one (a CSV's cells arrive as text)
function cellValue(v) {
  if (typeof v === "string" && v.trim() !== "" && !Number.isNaN(Number(v))) return Number(v);
  return v;
}

// The file as a table in a window: a workbook's sheets as chips, the table with its search, filters and CSV export.
// Esc, the close button or a click outside closes it.
function TableWindow({ file, onClose }) {
  const [sheet, setSheet] = useState(null);  // null = the backend's first sheet
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const box = useRef(null);
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    box.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    let live = true;
    setError(null);
    getSharedPreview(file.id, sheet)
      .then(d => { if (live) setData(d); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [file.id, sheet]);

  let body = <div style={ui.muted}>Loading…</div>;
  if (error) body = <div style={ui.alert}>{error}</div>;
  else if (data && data.unsupported) body = <div style={ui.muted}>No table view for this file type. Download it instead.</div>;
  else if (data) {
    const columns = data.columns.map((label, i) => ({ key: `c${i}`, label, value: r => cellValue(r[i]) }));
    let note = null;
    if (data.truncated) note = `First ${data.rows.length.toLocaleString()} of ${data.total.toLocaleString()} rows`;
    body = (
      <>
        {note && <div style={ui.muted}>{note}</div>}
        <DataTable columns={columns} rows={data.rows} collapsible={false} height="100%"
          file={fileName(file.title, data.sheet || "")} />
      </>
    );
  }
  const sheets = (data && data.sheets) || [];
  return createPortal(
    <div style={s.backdrop} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label={file.title} tabIndex={-1} style={s.dialog}>
        <div style={s.dialogHead}>
          <div style={{ minWidth: 0 }}>
            <h2 style={s.dialogTitle}>{file.title}</h2>
            <div style={s.meta}>{file.file_name} · {file.well?.label || file.well?.id} · {file.organization}</div>
          </div>
          <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={20} /></button>
        </div>
        <p style={s.purpose}>{typePurpose(file.category)}{file.description && ` ${file.description}`}</p>
        {sheets.length > 1 && (
          <div style={s.sheets} role="group" aria-label="Sheets">
            {sheets.map(name => {
              const on = name === data.sheet;
              return (
                <button key={name} type="button" aria-pressed={on} style={styleIf(s.chip, on, ui.chipOn)}
                  onClick={() => setSheet(name)}>{name}</button>
              );
            })}
          </div>
        )}
        <div style={s.tableArea}>{body}</div>
      </div>
    </div>,
    document.body
  );
}

const s = {
  block: { display: "flex", flexDirection: "column", gap: 8 },
  file: { display: "flex", flexDirection: "column", gap: 6, padding: "10px 12px", border: `1px solid ${C.line}`,
          borderRadius: R.panel, background: C.surface },
  fileHead: { display: "flex", gap: 10, alignItems: "flex-start" },
  icon: { flex: "none", display: "inline-flex", alignItems: "center", justifyContent: "center", width: 28, height: 28,
          borderRadius: R.control, background: C.raised, color: C.textSoft },
  title: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6, fontSize: 14, fontWeight: 600, color: C.text,
           overflowWrap: "anywhere" },
  meta: { fontSize: 12, color: C.muted, overflowWrap: "anywhere" },
  purpose: { margin: 0, fontSize: 13, color: C.textSoft, lineHeight: 1.45 },
  description: { margin: 0, fontSize: 13, color: C.text, lineHeight: 1.45 },
  actions: { display: "flex", flexWrap: "wrap", gap: 8 },
  button: { ...ui.button, ...ui.buttonSecondary, padding: "5px 10px", fontSize: 13 },
  mock: { fontSize: 11, fontWeight: 600, color: C.caution, border: `1px solid ${tint(C.caution, 60)}`, borderRadius: R.chip,
          padding: "0 6px" },
  tag: { fontSize: 11, color: C.textSoft, background: C.raised, borderRadius: R.chip, padding: "0 6px", fontWeight: 500 },
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: C.scrim, display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  dialog: { width: "min(1100px, 100%)", height: "min(760px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: C.shadowDialog, display: "flex", flexDirection: "column", gap: 10, padding: "16px 20px",
            outline: "none", minWidth: 0, overflow: "hidden" },
  dialogHead: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 },
  dialogTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, color: C.text, overflowWrap: "anywhere" },
  close: { background: "none", border: "none", color: C.muted, lineHeight: 1, cursor: "pointer", padding: 0 },
  sheets: { display: "flex", gap: 6, overflowX: "auto", flex: "none", paddingBottom: 2 },
  chip: { ...ui.chip, padding: "3px 10px", fontSize: 12 },
  tableArea: { flex: "1 1 0", minHeight: 0, display: "flex", flexDirection: "column", gap: 6, overflow: "auto" }
};
