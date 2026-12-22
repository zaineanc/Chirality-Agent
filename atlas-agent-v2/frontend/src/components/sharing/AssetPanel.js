import React, { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Download, MapPin, Upload, X } from "lucide-react";
import Icon from "../common/Icon";
import InfoTip from "../common/InfoTip";
import { downloadContractFile, downloadContractTemplate, getAssetShared, getContracts, getShareCategories, uploadShared } from "../../api/client";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../../styles/theme";
import { BOE_D } from "../../utils/rate";
import { ACCESS_WORD, KIND_WORD, STATUS_WORD, day, download, fileSize, mapRequestFor, titleCase } from "./format";

// One asset from the Assets view: what Atlas knows of it, Map, the files on it the account may see, and the upload form
// (the file goes to Chirality's review). Beside the table on a desktop, over it on a phone.
//   asset: the row (kind, id, licence, ...); targets: the operator for Home's map; statusWord(group);
//   onClose(); onUploaded(); onShowOnMap(request)
export default function AssetPanel({ asset, account, targets, phone, statusWord, onClose, onUploaded, onShowOnMap }) {
  const [files, setFiles] = useState(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    setFiles(null);
    getAssetShared(asset.kind, asset.id).then(setFiles).catch(() => setFiles([]));
  }, [asset.kind, asset.id, version]);
  const facts = factsOf(asset, statusWord);
  const placed = asset.lat != null && asset.lon != null;
  const showOnMap = () => onShowOnMap?.({ ...mapRequestFor(asset, asset), targets });
  let panelStyle = s.panel;
  if (phone) panelStyle = s.sheet;
  return (
    <aside style={panelStyle} aria-label={`${KIND_WORD[asset.kind]} ${asset.licence}`}>
      <div style={s.head}>
        <div style={{ minWidth: 0 }}>
          <div style={s.kind}>{KIND_WORD[asset.kind]}</div>
          <h2 style={s.title}>{asset.licence}</h2>
          {asset.name && <div style={s.sub}>{titleCase(asset.name)}</div>}
        </div>
        <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} /></button>
      </div>
      {placed && onShowOnMap && (
        <button type="button" style={s.mapBtn} onClick={showOnMap}><Icon as={MapPin} />Map</button>
      )}
      <dl style={s.facts}>
        {facts.map(([label, value]) => (
          <React.Fragment key={label}>
            <dt style={s.dt}>{label}</dt>
            <dd style={s.dd}>{value}</dd>
          </React.Fragment>
        ))}
      </dl>

      <section style={s.section} aria-label="Files">
        <h3 style={s.h3}>Files{files && files.length > 0 && <span style={s.n}>{files.length}</span>}</h3>
        {!files && <div style={ui.muted}>Loading…</div>}
        {files && !files.length && <div style={ui.muted}>None yet.</div>}
        {files && files.length > 0 && (
          <table style={s.files}>
            <tbody>
              {files.map(f => (
                <tr key={f.id} style={s.fileRow}>
                  <td style={s.fileCell}>
                    <div style={s.fileTitle}>{f.title}</div>
                    <div style={s.fileMeta}>{metaOf(f, account)}</div>
                  </td>
                  <td style={{ ...s.fileCell, textAlign: "right" }}>
                    <button type="button" style={s.link} onClick={() => download(f)} aria-label={`Download ${f.title}`}>
                      <Icon as={Download} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <UploadForm asset={asset} onDone={() => { setVersion(v => v + 1); onUploaded?.(); }} />
    </aside>
  );
}

// a file's second line in the panel: its type, then (the account's own files) where it stands
function metaOf(file, account) {
  const parts = [file.category];
  if (file.organization === account?.organization) {
    parts.push(STATUS_WORD[file.status], ACCESS_WORD[file.access]);
  } else {
    parts.push(titleCase(file.organization));
  }
  parts.push(day(file.uploaded_at));
  return parts.join(", ");
}

// what the panel says about each kind of asset (only what Atlas has)
function factsOf(a, statusWord) {
  const rows = [];
  const add = (label, value) => { if (value != null && value !== "") rows.push([label, value]); };
  add("Province", a.province);
  add("Location", a.location);
  add("UWI", (a.uwis || []).join(", ") || a.uwi);
  if (a.kind === "well") {
    add("Field", titleCase(a.field));
    add("Formation", a.formation);
    add("Status", statusWord(a.group));
    if (a.boe_day != null) add(`Rate (${BOE_D})`, Math.round(a.boe_day).toLocaleString());
  } else if (a.kind === "facility") {
    add("Type", a.type);
    add("Status", a.status);
  } else {
    add("Type", a.type);
    add("Substance", a.substance);
    add("Status", a.status);
    if (a.length_m != null) add("Length", `${(a.length_m / 1000).toFixed(2)} km`);
  }
  return rows;
}

// The upload form: the file (dropped or chosen), its format (Auto = guessed from its header; Document = not checked; or
// one of the data contracts, with its template to download), type, public or private, title, description, formation (a
// well's from Atlas unless changed). With no asset it is the operator's file over several wells: contracts only, each
// row naming its well. After the upload the toast says how the file did against its contract.
export function UploadForm({ asset = null, onDone }) {
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState("");
  const [contracts, setContracts] = useState([]);
  const [fmt, setFmt] = useState("");
  const [access, setAccess] = useState("public");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [formation, setFormation] = useState(asset?.formation || "");
  const [file, setFile] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const picker = useRef(null);
  useEffect(() => { getShareCategories().then(c => { setCategories(c); setCategory(c[0]); }).catch(() => {}); }, []);
  useEffect(() => {
    getContracts().then(c => {
      setContracts(c);
      if (!asset && c.length) pickFormat(c[0].name, c);
    }).catch(() => {});
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {  // another asset: start over
    setFormation(asset?.formation || "");
    setTitle("");
    setDescription("");
    setFile(null);
  }, [asset?.kind, asset?.id, asset?.formation]);
  // a contract brings its type with it
  function pickFormat(name, list = contracts) {
    setFmt(name);
    const contract = list.find(c => c.name === name);
    if (contract) setCategory(contract.category);
  }
  const contract = contracts.find(c => c.name === fmt);
  const ready = Boolean(file && category && !busy && (asset || contract));
  const submit = e => {
    e.preventDefault();
    if (!ready) return;
    const form = new FormData();
    form.append("file", file);
    if (asset) {
      form.append("asset_kind", asset.kind);
      form.append("asset_id", asset.id);
    }
    form.append("format", fmt);
    form.append("category", category);
    form.append("access", access);
    form.append("title", title);
    form.append("description", description);
    form.append("formation", formation);
    setBusy(true);
    uploadShared(form)
      .then(record => {
        toast.success("Uploaded for review", { description: checkLine(record) });
        setTitle(""); setDescription(""); setFile(null);
        onDone();
      })
      .catch(err => toast.error(err.message))
      .finally(() => setBusy(false));
  };
  const onDrop = e => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
  };
  let submitStyle = { ...ui.button, width: "100%", justifyContent: "center" };
  if (!ready) submitStyle = { ...submitStyle, ...ui.buttonDisabled };
  let dropStyle = s.drop;
  if (dragging) dropStyle = { ...s.drop, ...s.dropOn };
  let label = "Upload for review";
  if (busy) label = "Uploading…";
  const formats = contracts.map(c => [c.name, c.label]);
  if (asset) formats.unshift(["", "Auto"], ["document", "Document"]);
  return (
    <form style={s.section} onSubmit={submit} aria-label="Upload a file">
      {asset && <h3 style={s.h3}>Upload</h3>}
      <div style={dropStyle} onDragOver={e => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)}
        onDrop={onDrop} onClick={() => picker.current?.click()} role="button" tabIndex={0}
        onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); picker.current?.click(); } }}
        aria-label="Choose a file to upload">
        <Icon as={Upload} />
        {file && (
          <span style={s.dropText}><b>{file.name}</b> {fileSize(file.size)}
            <button type="button" style={s.mini} onClick={e => { e.stopPropagation(); setFile(null); }}>Remove</button>
          </span>
        )}
        {!file && <span style={s.dropText}>Drop a file or <u>choose one</u> (50 MB max)</span>}
        <input ref={picker} type="file" hidden onChange={e => { setFile(e.target.files[0] || null); e.target.value = ""; }} />
      </div>
      <div style={s.row2}>
        <div style={s.field}><span style={ui.label}>Format
          <InfoTip label="About formats">Auto: a table whose columns match a contract is checked against it. Document: kept
            as filed. Stages, Monthly, Drilling: checked row by row; failed rows go to review.</InfoTip></span>
          <div style={s.withLink}>
            <select id="asset-format" style={s.input} value={fmt} onChange={e => pickFormat(e.target.value)} aria-label="Format">
              {formats.map(([k, text]) => <option key={k} value={k}>{text}</option>)}
            </select>
            {contract && (
              <button type="button" style={s.mini} onClick={() => downloadContractTemplate(contract.name)}
                title={`${contract.title} v${contract.version}: ${contract.what}`}>Template</button>
            )}
            {contract && (
              <button type="button" style={s.mini} onClick={() => downloadContractFile(contract.name)}
                title="The contract (Open Data Contract Standard YAML)">Contract</button>
            )}
          </div>
        </div>
        <label style={s.field} htmlFor="asset-type"><span style={ui.label}>Type</span>
          <select id="asset-type" style={s.input} value={category} onChange={e => setCategory(e.target.value)}>
            {categories.map(c => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <div style={s.field}><span style={ui.label}>Access
          <InfoTip label="About access">Public: every operator can see and download it. Private: only your organization and
            Chirality; it feeds the anonymous benchmarks.</InfoTip></span>
          <div style={s.segmented} role="group" aria-label="Access">
            {[["public", "Public"], ["private", "Private"]].map(([k, text]) => (
              <button key={k} type="button" aria-pressed={access === k} onClick={() => setAccess(k)}
                style={styleIf(s.segment, access === k, ui.chipOn)}>{text}</button>
            ))}
          </div>
        </div>
      </div>
      <label style={s.field} htmlFor="asset-title"><span style={ui.label}>Title</span>
        <input id="asset-title" style={s.input} value={title} onChange={e => setTitle(e.target.value)}
          placeholder={file?.name || ""} />
      </label>
      <label style={s.field} htmlFor="asset-desc"><span style={ui.label}>Description</span>
        <textarea id="asset-desc" style={{ ...s.input, height: 56, resize: "vertical", padding: "6px 8px" }} value={description}
          onChange={e => setDescription(e.target.value)} />
      </label>
      {asset && (
        <label style={s.field} htmlFor="asset-formation"><span style={ui.label}>Formation</span>
          <input id="asset-formation" style={s.input} value={formation} onChange={e => setFormation(e.target.value)} />
        </label>
      )}
      <button type="submit" style={submitStyle} disabled={!ready}><Icon as={Upload} />{label}</button>
    </form>
  );
}

// the upload toast's second line: how the file did against its contract
export function checkLine(record) {
  if (!record || record.validation === "none" || !record.validation) return undefined;
  if (record.validation === "failed") return (record.file_errors || []).join(" ") || "The file failed its contract";
  let line = `${(record.rows_valid || 0).toLocaleString()} of ${(record.rows_total || 0).toLocaleString()} rows passed`;
  if (record.rows_dead) line += `; ${record.rows_dead.toLocaleString()} sent to review`;
  return line;
}

const s = {
  panel: { minHeight: 0, overflowY: "auto", borderLeft: `1px solid ${C.line}`, padding: "0 0 16px 20px",
           display: "flex", flexDirection: "column", gap: 14 },
  // a phone: the panel covers the page, under the top bar
  sheet: { position: "fixed", inset: "56px 0 0 0", zIndex: 40, background: C.bg, overflowY: "auto", padding: "14px 16px 24px",
           display: "flex", flexDirection: "column", gap: 14 },
  head: { display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 10 },
  kind: { fontSize: 12, color: C.muted },
  title: { margin: "2px 0 0", fontFamily: FONT_DISPLAY, fontSize: 21, color: C.text, overflowWrap: "anywhere" },
  sub: { fontSize: 13, color: C.textSoft, marginTop: 2 },
  close: { background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 4, display: "inline-flex" },
  mapBtn: { ...ui.button, ...ui.buttonSecondary, alignSelf: "flex-start", display: "inline-flex", alignItems: "center", gap: 6,
            padding: "5px 12px", fontSize: 13 },
  facts: { display: "grid", gridTemplateColumns: "max-content minmax(0, 1fr)", gap: "5px 14px", margin: 0, fontSize: 13 },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
  section: { display: "flex", flexDirection: "column", gap: 10, borderTop: `1px solid ${C.line}`, paddingTop: 12 },
  h3: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text, display: "flex", alignItems: "baseline", gap: 8 },
  n: { fontSize: 12.5, color: C.muted, fontWeight: 400 },
  files: { width: "100%", borderCollapse: "collapse" },
  fileRow: { borderBottom: `1px solid ${C.line}` },
  fileCell: { padding: "6px 0", verticalAlign: "top" },
  fileTitle: { fontSize: 13, color: C.text, fontWeight: 500 },
  fileMeta: { fontSize: 12, color: C.muted, marginTop: 1 },
  link: { background: "none", border: "none", color: C.textSoft, cursor: "pointer", padding: 4, display: "inline-flex" },
  drop: { display: "flex", alignItems: "center", gap: 10, padding: "12px", border: `1px dashed ${C.lineControl}`,
          borderRadius: R.control, color: C.muted, cursor: "pointer", fontSize: 13, minWidth: 0 },
  dropOn: { border: `1px dashed ${C.text}`, background: C.hover, color: C.text },
  dropText: { minWidth: 0, overflowWrap: "anywhere", color: C.textSoft },
  mini: { background: "none", border: "none", color: C.link, fontFamily: "inherit", fontSize: 12.5, cursor: "pointer",
          padding: "0 0 0 8px" },
  withLink: { display: "flex", alignItems: "center", gap: 2, minWidth: 0 },
  row2: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10 },
  field: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  input: { ...ui.input, width: "100%", height: 34, boxSizing: "border-box", minWidth: 0, fontFamily: "inherit", fontSize: 13 },
  segmented: { display: "flex" },
  segment: { ...ui.chip, flex: 1, height: 34, borderRadius: 0, fontSize: 13 }
};
