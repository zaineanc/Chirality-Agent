import React, { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import {
  AlertTriangle, Box, Download, FileText, MapPin, Search, Trash2, Upload, X
} from "lucide-react";
import Icon from "../components/common/Icon";
import { TYPE_ICON } from "../constants/sharing";
import InfoTip from "../components/common/InfoTip";
import useRemembered from "../hooks/useRemembered";
import { isAdmin } from "../hooks/useAccount";
import useMediaQuery from "../hooks/useMediaQuery";
import lazyWithReload from "../utils/lazyWithReload";
import {
  getSharedFiles, getShareCategories, uploadShared, reviewShared, removeShared, downloadShared,
  getMapSearch, getWells3d
} from "../api/client";
import { C, FONT_DISPLAY, R, ui, tint, styleIf } from "../styles/theme";

// MOCK data sharing (backend/app/pages/sharing.py). Three views:
//   Showcase — every operator that has shared public files: search and filter them, pick one, see its profile (what,
//              where, which formations) and its files grouped by well or by formation, each with its well's licence,
//              location, field and formation; download, show the well on the map, or open its 3D view when Atlas has one;
//   Uploads  — the signed-in organization's files (pending, approved, rejected; public or private) and the upload form:
//              a file tied to one of its wells, a type, public or private;
//   Review   — the admin's queue: approve or reject what operators uploaded, with any flag to check.
const Well3DView = lazyWithReload(() => import("../components/map/Well3DView"));
const PHONE = "(max-width: 860px)";   // under this, everything stacks and the operator list becomes a menu
const ACCESS = { public: "Public", private: "Private" };
// each status's word and colour (pending waits, approved is shared, rejected came back with a note)
const STATUS = {
  pending: { label: "Pending", colour: C.caution },
  approved: { label: "Approved", colour: C.good },
  rejected: { label: "Rejected", colour: C.bad }
};
// each file type's icon
// "1.4 MB", "320 KB"
function fileSize(bytes) {
  if (bytes == null) return "";
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1e3))} KB`;
}
const day = iso => {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
};
// "1 file", "3 files"
const count = (n, word) => {
  if (n === 1) return `1 ${word}`;
  return `${n.toLocaleString()} ${word}s`;
};
// an operator's name in title case, its legal abbreviations kept in capitals ("OVINTIV CANADA ULC" → "Ovintiv Canada ULC")
const KEEP_CAPS = new Set(["ULC", "LP", "LLC", "II", "III"]);
const titleCase = text => String(text || "").split(" ").map(word => {
  if (KEEP_CAPS.has(word.toUpperCase().replace(/[.,]/g, ""))) return word.toUpperCase();
  return word.toLowerCase().replace(/\b\w/g, c => c.toUpperCase());
}).join(" ");
// a well's line: its name (or licence label), surface location, field and province
function wellLine(well) {
  const name = well.name || well.label || well.id;
  const parts = [name];
  // BC well names already carry the location ("CNRL HZ SEPTIMUS P16-05-081-18"): not twice
  if (well.location && !String(name).includes(well.location)) parts.push(well.location);
  if (well.field) parts.push(titleCase(well.field));
  if (well.province) parts.push(well.province);
  return parts.join(" · ");
}
// a search result's second line without the name it repeats ("Licence 0100234 · 13-17-050-11W5" under "Licence 0100234")
function subLine(found) {
  const sub = String(found.sub || "");
  if (found.label && sub.startsWith(found.label)) return sub.slice(found.label.length).replace(/^\s*·\s*/, "");
  return sub;
}
// a file handed to the viewer to save, any failure shown as a toast
const download = f => downloadShared(f.id, f.file_name).catch(e => toast.error(e.message));

export default function SharedPage({ account, onShowOnMap }) {
  const admin = isAdmin(account);
  const [view, setView] = useRemembered("atlas.shared.view", "showcase");
  const [version, setVersion] = useState(0);   // bumped after an upload, review or removal: every view reloads
  const changed = () => setVersion(v => v + 1);
  const [pending, setPending] = useState(0);
  useEffect(() => {
    if (!admin) return;
    getSharedFiles("review").then(rows => setPending(rows.length)).catch(() => {});
  }, [admin, version]);
  const views = [["showcase", "Showcase"], ["uploads", "Uploads"]];
  if (admin) views.push(["review", "Review"]);
  let shown = view;
  if (!views.some(([k]) => k === view)) shown = "showcase";

  let body = <Showcase version={version} onShowOnMap={onShowOnMap} />;
  if (shown === "uploads") body = <Uploads account={account} version={version} onChanged={changed} />;
  else if (shown === "review") body = <Review version={version} onChanged={changed} />;
  return (
    <div style={s.page}>
      <div style={s.bar}>
        <h1 style={s.title}>Shared
          <InfoTip label="About shared data">
            Operators share files tied to their wells. Chirality reviews each one; public files appear here under their
            operator, well, location and formation. Private files are only used for anonymous benchmarks.
          </InfoTip>
        </h1>
        <div style={s.tabs} role="tablist" aria-label="View">
          {views.map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={shown === k} onClick={() => setView(k)}
              style={styleIf(s.tab, shown === k, s.tabOn)}>
              {label}
              {k === "review" && pending > 0 && <span style={s.badge}>{pending}</span>}
            </button>
          ))}
        </div>
      </div>
      {body}
    </div>
  );
}

// ---------- Showcase ----------

// An operator's initials for its monogram ("Canadian Natural Resources Limited" → "CN"), legal words left out
function initials(name) {
  const words = String(name || "").replace(/[.,]/g, "").split(/\s+/)
    .filter(w => w && !/^(ltd|inc|corp|limited|ulc|co|the|of)$/i.test(w));
  return words.slice(0, 2).map(w => w[0].toUpperCase()).join("") || "?";
}

// Whether a file matches the search text: its operator, title, description, file name, well, location, field, formation
function matches(file, text) {
  if (!text) return true;
  const hay = [file.organization, file.title, file.description, file.file_name, file.category, file.formation,
               file.well.name, file.well.label, file.well.licence, file.well.location, file.well.field, file.well.province]
    .filter(Boolean).join(" ").toLowerCase();
  return text.toLowerCase().split(/\s+/).every(word => hay.includes(word));
}

// The operators the filtered files belong to, most files first: { name, files, wells, provinces, formations, types, latest }
function profilesOf(files) {
  const byName = new Map();
  files.forEach(f => {
    if (!byName.has(f.organization)) {
      byName.set(f.organization, { name: f.organization, files: [], wells: new Set(), provinces: new Set(),
                                   formations: new Set(), types: new Map(), latest: "" });
    }
    const p = byName.get(f.organization);
    p.files.push(f);
    p.wells.add(f.well.id);
    if (f.well.province) p.provinces.add(f.well.province);
    if (f.formation) p.formations.add(f.formation);
    p.types.set(f.category, (p.types.get(f.category) || 0) + 1);
    if (f.uploaded_at > p.latest) p.latest = f.uploaded_at;
  });
  return [...byName.values()].sort((a, b) => b.files.length - a.files.length || a.name.localeCompare(b.name));
}
// the distinct values of a field across the files, sorted (for a filter's options: no data, no option)
const distinct = (files, pick) => [...new Set(files.map(pick).filter(Boolean))].sort();

function Showcase({ version, onShowOnMap }) {
  const phone = useMediaQuery(PHONE);
  const [files, setFiles] = useState(null);
  const [error, setError] = useState(null);
  const [picked, setPicked] = useRemembered("atlas.shared.operator", "");
  const [groupBy, setGroupBy] = useState("well");
  const [query, setQuery] = useState("");
  const [province, setProvince] = useState("");
  const [category, setCategory] = useState("");
  const [formation, setFormation] = useState("");
  const [wells3d, setWells3d] = useState(() => new Set());
  const [open3d, setOpen3d] = useState(null);
  useEffect(() => {
    getSharedFiles("public").then(setFiles).catch(e => setError(e.message));
    getWells3d().then(d => setWells3d(new Set(d.wells || []))).catch(() => {});
  }, [version]);
  if (error) return <div style={ui.alert}>{error}</div>;
  if (!files) return <div style={ui.muted}>Loading…</div>;
  if (!files.length) return <Empty title="Nothing shared yet" text="Approved public files appear here." />;

  const filtered = files.filter(f => matches(f, query.trim()) && (!province || f.well.province === province)
    && (!category || f.category === category) && (!formation || f.formation === formation));
  const profiles = profilesOf(filtered);
  const profile = profiles.find(p => p.name === picked) || profiles[0];
  const filteredOn = Boolean(query.trim() || province || category || formation);
  const clear = () => { setQuery(""); setProvince(""); setCategory(""); setFormation(""); };
  const wells = new Set(filtered.map(f => f.well.id)).size;
  const formations = new Set(filtered.map(f => f.formation).filter(Boolean)).size;
  const showWell = well => onShowOnMap?.({ targets: [], province: well.province,
                                           pick: { kind: "well", id: well.id, lat: well.lat, lon: well.lon } });

  // the operators: cards beside the profile on a desktop (they stay in view while the files scroll), a menu on a phone
  let operators = (
    <nav style={s.rail} aria-label="Operators">
      {profiles.map(p => {
        const on = p.name === profile?.name;
        return (
          <button key={p.name} type="button" aria-pressed={on} className="bench-row" onClick={() => setPicked(p.name)}
            style={styleIf(s.card, on, s.cardOn)}>
            <span style={s.monogram}>{initials(p.name)}</span>
            <span style={{ minWidth: 0 }}>
              <span style={s.cardName}>{titleCase(p.name)}</span>
              <span style={s.cardSub}>{count(p.files.length, "file")} · {[...p.provinces].join(", ")}</span>
            </span>
          </button>
        );
      })}
    </nav>
  );
  if (phone) {
    operators = (
      <label style={s.field} htmlFor="shared-operator"><span style={ui.label}>Operator</span>
        <select id="shared-operator" style={s.selectField} value={profile?.name || ""} onChange={e => setPicked(e.target.value)}>
          {profiles.map(p => <option key={p.name} value={p.name}>{titleCase(p.name)} ({p.files.length})</option>)}
        </select>
      </label>
    );
  }
  let bodyStyle = s.body;
  if (phone) bodyStyle = s.stack;

  return (
    <>
      <div style={s.filters} role="search">
        <label style={s.searchBox} htmlFor="shared-search">
          <Icon as={Search} />
          <input id="shared-search" style={s.searchInput} value={query} onChange={e => setQuery(e.target.value)}
            placeholder="Operator, well, location, field or formation" autoComplete="off" />
          {query && <button type="button" style={s.clearIcon} onClick={() => setQuery("")} aria-label="Clear the search">
            <Icon as={X} /></button>}
        </label>
        <div style={s.selects}>
          <FilterSelect label="Province" value={province} onChange={setProvince} options={distinct(files, f => f.well.province)} />
          <FilterSelect label="Type" value={category} onChange={setCategory} options={distinct(files, f => f.category)} />
          <FilterSelect label="Formation" value={formation} onChange={setFormation} options={distinct(files, f => f.formation)} />
          {filteredOn && <button type="button" style={s.action} onClick={clear}><Icon as={X} />Clear</button>}
        </div>
      </div>
      <div style={s.summary} aria-live="polite">
        <b>{count(filtered.length, "file")}</b> from <b>{count(profiles.length, "operator")}</b> · {count(wells, "well")} ·{" "}
        {count(formations, "formation")}
        {filteredOn && <span style={s.summaryMuted}> of {count(files.length, "file")} shared</span>}
      </div>

      {!profiles.length && <Empty title="No shared files match" text="Try fewer words or clear the filters." />}
      {profile && (
        <div style={bodyStyle}>
          {operators}
          <Profile profile={profile} groupBy={groupBy} onGroupBy={setGroupBy} category={category} onCategory={setCategory}
            wells3d={wells3d} onShowWell={onShowOnMap && showWell} onOpen3d={setOpen3d} phone={phone} />
        </div>
      )}
      {open3d && (
        <Suspense fallback={null}>
          <Well3DView id={open3d.id} name={open3d.name || open3d.label} onClose={() => setOpen3d(null)} />
        </Suspense>
      )}
    </>
  );
}

// A filter's select: "All" and the values the shared files have (left out when there is only one)
function FilterSelect({ label, value, onChange, options }) {
  if (options.length < 2) return null;
  return (
    <select style={s.select} value={value} onChange={e => onChange(e.target.value)} aria-label={label}>
      <option value="">{label}: All</option>
      {options.map(o => <option key={o} value={o}>{o}</option>)}
    </select>
  );
}

// An empty state: what's missing and what to do
function Empty({ title, text }) {
  return (
    <div style={s.empty}>
      <b style={s.emptyTitle}>{title}</b>
      <span>{text}</span>
    </div>
  );
}

// One operator's profile: its monogram and name, what it has shared, its file types (a click filters to one), then the
// files grouped by well or by formation
function Profile({ profile, groupBy, onGroupBy, category, onCategory, wells3d, onShowWell, onOpen3d, phone }) {
  const groups = groupFiles(profile.files, groupBy);
  const facts = [["Files", profile.files.length], ["Wells", profile.wells.size],
                 ["Provinces", [...profile.provinces].join(", ") || "—"], ["Formations", profile.formations.size],
                 ["Latest", day(profile.latest)]];
  return (
    <section className="rail-stage" style={s.stage} aria-label={profile.name}>
      <div style={s.profileHead}>
        {!phone && <span style={s.monogramLarge}>{initials(profile.name)}</span>}
        <div style={s.profileName}>
          <h2 style={s.stageTitle}>{titleCase(profile.name)}</h2>
          <div style={s.facts}>
            {facts.map(([label, value]) => (
              <span key={label} style={s.figure}><span style={s.figLabel}>{label}</span><b style={s.figValue}>{value}</b></span>
            ))}
          </div>
        </div>
        <div style={s.chips} role="group" aria-label="Group by">
          {[["well", "Wells"], ["formation", "Formations"]].map(([k, label]) => (
            <button key={k} type="button" aria-pressed={groupBy === k} onClick={() => onGroupBy(k)}
              style={styleIf(s.chip, groupBy === k, ui.chipOn)}>{label}</button>
          ))}
        </div>
      </div>
      <div style={s.typeRow} role="group" aria-label="File types">
        {[...profile.types.entries()].map(([type, n]) => {
          const on = category === type;
          let next = type;
          if (on) next = "";
          return (
            <button key={type} type="button" aria-pressed={on} onClick={() => onCategory(next)} style={styleIf(s.typeChip, on, ui.chipOn)}>
              <Icon as={TYPE_ICON[type] || FileText} />{type}<span style={s.typeCount}>{n}</span>
            </button>
          );
        })}
      </div>
      {groups.map(g => (
        <div key={g.key} style={s.group}>
          <div style={s.groupHead}>
            <span style={s.groupTitle}>{g.title}</span>
            {g.sub && <span style={s.tag}>{g.sub}</span>}
          </div>
          {g.files.map(f => (
            <FileRow key={f.id} file={f} showWell={groupBy === "formation"} phone={phone}>
              <button type="button" style={s.action} onClick={() => download(f)}><Icon as={Download} />Download</button>
              {f.well.lat != null && onShowWell && (
                <button type="button" style={s.action} onClick={() => onShowWell(f.well)}><Icon as={MapPin} />Map</button>
              )}
              {wells3d.has(f.well.id) && (
                <button type="button" style={s.action} onClick={() => onOpen3d(f.well)}><Icon as={Box} />3D</button>
              )}
            </FileRow>
          ))}
        </div>
      ))}
    </section>
  );
}

// The profile's files in groups: by well (its line, its formation as a tag) or by formation (how many wells)
function groupFiles(files, groupBy) {
  const groups = new Map();
  files.forEach(f => {
    let key = f.well.id, title = wellLine(f.well), sub = f.formation || "";
    if (groupBy === "formation") {
      key = f.formation || "—";
      title = f.formation || "No formation";
      sub = "";
    }
    if (!groups.has(key)) groups.set(key, { key, title, sub, files: [], wells: new Set() });
    const g = groups.get(key);
    g.files.push(f);
    g.wells.add(f.well.id);
  });
  return [...groups.values()].map(g => {
    if (groupBy === "formation") return { ...g, sub: count(g.wells.size, "well") };
    return g;
  });
}

// One shared file: its type icon (left out on a phone), title, a Mock tag on demo data, what it holds, its well (when not
// grouped by well) and the file; the actions on the right (underneath on a phone); `footer` under it (a review note)
function FileRow({ file, showWell, phone = false, footer = null, children }) {
  return (
    <div style={s.file}>
      <div style={s.fileTop}>
        {!phone && <span style={s.fileIcon} aria-hidden="true"><Icon as={TYPE_ICON[file.category] || FileText} /></span>}
        <div style={s.fileMain}>
          <div style={s.fileTitle}>{file.title}
            <span style={s.type}>{file.category}</span>
            {file.mock && <span style={s.mockTag} title="Demo data: synthetic, not a real operator's">Mock</span>}
          </div>
          {file.description && <div style={s.fileDesc}>{file.description}</div>}
          {showWell && (
            <div style={s.fileMeta}><Icon as={MapPin} />
              <span style={s.metaText}>{wellLine(file.well)}{file.formation && ` · ${file.formation}`}</span>
            </div>
          )}
          <div style={s.fileMeta}>{file.file_name} · {fileSize(file.size)} · {day(file.uploaded_at)}</div>
        </div>
        <div style={s.actions}>{children}</div>
      </div>
      {footer}
    </div>
  );
}

// ---------- Uploads ----------

function Uploads({ account, version, onChanged }) {
  const phone = useMediaQuery(PHONE);
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [confirming, setConfirming] = useState(null);   // the file whose Remove asks "are you sure"
  useEffect(() => {
    getSharedFiles("mine").then(setRows).catch(e => setError(e.message));
  }, [version]);
  const remove = f => {
    removeShared(f.id).then(() => { toast.success("Removed"); setConfirming(null); onChanged(); })
      .catch(e => toast.error(e.message));
  };
  let bodyStyle = s.bodyUploads;
  if (phone) bodyStyle = s.stack;
  return (
    <div style={bodyStyle}>
      <UploadForm account={account} onDone={onChanged} />
      <section style={s.stage} aria-label="Your uploads">
        <div style={s.stageHead}>
          <h2 style={s.stageTitle}>{titleCase(account?.organization)}</h2>
          {rows && rows.length > 0 && <span style={s.summaryMuted}>{count(rows.length, "file")}</span>}
        </div>
        {error && <div style={ui.alert}>{error}</div>}
        {rows && !rows.length && <Empty title="No uploads yet" text="Files you upload wait here until Chirality reviews them." />}
        {(rows || []).map(f => {
          const status = STATUS[f.status];
          let footer = null;
          if (f.review_note) footer = <div style={s.reviewNote}><b>Chirality:</b> {f.review_note}</div>;
          let actions = (
            <>
              <button type="button" style={s.action} onClick={() => download(f)}><Icon as={Download} />Download</button>
              <button type="button" style={s.action} onClick={() => setConfirming(f.id)}><Icon as={Trash2} />Remove</button>
            </>
          );
          if (confirming === f.id) {
            actions = (
              <span style={s.confirm} role="group" aria-label="Remove this file?">
                Remove?
                <button type="button" style={s.danger} onClick={() => remove(f)}>Yes</button>
                <button type="button" style={s.action} onClick={() => setConfirming(null)}>Cancel</button>
              </span>
            );
          }
          return (
            <FileRow key={f.id} file={f} showWell phone={phone} footer={footer}>
              <span style={{ ...s.pill, color: status.colour, borderColor: tint(status.colour, 45),
                             background: tint(status.colour, 10) }}>{status.label}</span>
              <span style={s.pill}>{ACCESS[f.access]}</span>
              {actions}
            </FileRow>
          );
        })}
      </section>
    </div>
  );
}

// The upload form: a well of the organization's (searched by licence, name or location), the file (dropped or chosen),
// its type, public or private, a title and what it holds; the formation is the well's in Atlas unless given
function UploadForm({ account, onDone }) {
  const [categories, setCategories] = useState([]);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState([]);
  const [well, setWell] = useState(null);
  const [category, setCategory] = useState("");
  const [access, setAccess] = useState("public");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [formation, setFormation] = useState("");
  const [file, setFile] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const picker = useRef(null);
  useEffect(() => { getShareCategories().then(c => { setCategories(c); setCategory(c[0]); }).catch(() => {}); }, []);
  // a member searches its own operator's wells; the admin any well
  const targets = useMemo(() => {
    if (isAdmin(account) || !account?.operator) return undefined;
    return [account.operator];
  }, [account]);
  useEffect(() => {
    if (query.trim().length < 2 || well) {
      setFound([]);
      return undefined;
    }
    const timer = setTimeout(() => {
      getMapSearch(query.trim(), targets).then(r => setFound(r.filter(x => x.kind === "well").slice(0, 8))).catch(() => setFound([]));
    }, 250);
    return () => clearTimeout(timer);
  }, [query, targets, well]);
  // what is still missing before the upload can go (shown under the button)
  const missing = [];
  if (!well) missing.push("a well");
  if (!file) missing.push("a file");
  const ready = missing.length === 0 && category && !busy;
  const submit = e => {
    e.preventDefault();
    if (!ready) return;
    const form = new FormData();
    form.append("file", file);
    form.append("well_id", well.id);
    form.append("category", category);
    form.append("access", access);
    form.append("title", title);
    form.append("description", description);
    form.append("formation", formation);
    setBusy(true);
    uploadShared(form)
      .then(() => {
        toast.success("Uploaded: waiting for Chirality's review");
        setWell(null); setQuery(""); setTitle(""); setDescription(""); setFormation(""); setFile(null);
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
  let submitStyle = { ...ui.button, width: "100%" };
  if (!ready) submitStyle = { ...submitStyle, ...ui.buttonDisabled };
  let dropStyle = s.drop;
  if (dragging) dropStyle = { ...s.drop, ...s.dropOn };
  let uploadLabel = "Upload";
  if (busy) uploadLabel = "Uploading…";
  return (
    <form style={s.form} onSubmit={submit} aria-label="Upload a file">
      <h2 style={s.stageTitle}>Upload</h2>
      <div style={s.field}><span style={ui.label}>Well</span>
        {well && (
          <span style={s.picked}>
            <span style={{ minWidth: 0 }}><b>{well.label}</b><span style={s.pickedSub}>{subLine(well)}</span></span>
            <button type="button" style={s.mini} onClick={() => setWell(null)}>Change</button>
          </span>
        )}
        {!well && (
          <div style={s.searchWrap}>
            <label style={s.searchBox} htmlFor="share-well">
              <Icon as={Search} />
              <input id="share-well" style={s.searchInput} value={query} placeholder="Licence, name or location"
                onChange={e => setQuery(e.target.value)} autoComplete="off" role="combobox" aria-expanded={found.length > 0}
                aria-controls="share-well-list" />
            </label>
            {found.length > 0 && (
              <ul id="share-well-list" style={s.results} role="listbox" aria-label="Wells found">
                {found.map(w => (
                  <li key={w.id} role="option" aria-selected="false">
                    <button type="button" style={s.result} className="bench-row" onClick={() => { setWell(w); setFound([]); }}>
                      <b>{w.label}</b><span style={s.pickedSub}>{subLine(w)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
      <div style={s.field}><span style={ui.label}>File</span>
        <div style={dropStyle} onDragOver={e => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)}
          onDrop={onDrop} onClick={() => picker.current?.click()} role="button" tabIndex={0}
          onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); picker.current?.click(); } }}
          aria-label="Choose a file to upload">
          <Icon as={Upload} />
          {file && (
            <span style={s.dropText}><b>{file.name}</b> · {fileSize(file.size)}
              <button type="button" style={s.mini} onClick={e => { e.stopPropagation(); setFile(null); }}>Remove</button>
            </span>
          )}
          {!file && <span style={s.dropText}>Drop a file here or <u>choose one</u> · up to 50 MB</span>}
          <input ref={picker} type="file" hidden onChange={e => { setFile(e.target.files[0] || null); e.target.value = ""; }} />
        </div>
      </div>
      <div style={s.row2}>
        <label style={s.field} htmlFor="share-type"><span style={ui.label}>Type</span>
          <select id="share-type" style={s.selectField} value={category} onChange={e => setCategory(e.target.value)}>
            {categories.map(c => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <div style={s.field}><span style={ui.label}>Access
          <InfoTip label="About access">Public: every operator can see and download it. Private: only your organization and
            Chirality; it feeds the anonymous benchmarks.</InfoTip></span>
          <div style={s.segmented} role="group" aria-label="Access">
            {[["public", "Public"], ["private", "Private"]].map(([k, label]) => (
              <button key={k} type="button" aria-pressed={access === k} onClick={() => setAccess(k)}
                style={styleIf(s.segment, access === k, ui.chipOn)}>{label}</button>
            ))}
          </div>
        </div>
      </div>
      <label style={s.field} htmlFor="share-title"><span style={ui.label}>Title</span>
        <input id="share-title" style={s.input} value={title} onChange={e => setTitle(e.target.value)} placeholder="The file's name if left blank" />
      </label>
      <label style={s.field} htmlFor="share-desc"><span style={ui.label}>Description</span>
        <textarea id="share-desc" style={{ ...s.input, minHeight: 64, resize: "vertical" }} value={description}
          onChange={e => setDescription(e.target.value)} placeholder="What it holds" />
      </label>
      <label style={s.field} htmlFor="share-formation"><span style={ui.label}>Formation</span>
        <input id="share-formation" style={s.input} value={formation} onChange={e => setFormation(e.target.value)}
          placeholder="The well's, from Atlas" />
      </label>
      <button type="submit" style={submitStyle} disabled={!ready}><Icon as={Upload} />{uploadLabel}</button>
      {missing.length > 0 && <span style={s.hint}>Pick {missing.join(" and ")} to upload.</span>}
    </form>
  );
}

// ---------- Review ----------

function Review({ version, onChanged }) {
  const phone = useMediaQuery(PHONE);
  const [rows, setRows] = useState(null);
  const [notes, setNotes] = useState({});
  const [error, setError] = useState(null);
  useEffect(() => { getSharedFiles("review").then(setRows).catch(e => setError(e.message)); }, [version]);
  const decide = (f, approve) => {
    reviewShared(f.id, approve, notes[f.id] || "")
      .then(() => {
        let word = "Rejected";
        if (approve) word = "Approved";
        toast.success(`${word}: ${f.title}`);
        onChanged();
      })
      .catch(e => toast.error(e.message));
  };
  return (
    <section style={s.stage} aria-label="Waiting for review">
      <div style={s.stageHead}>
        <h2 style={s.stageTitle}>Waiting for review</h2>
        {rows && rows.length > 0 && <span style={s.summaryMuted}>{count(rows.length, "file")}</span>}
      </div>
      {error && <div style={ui.alert}>{error}</div>}
      {rows && !rows.length && <Empty title="Nothing waiting" text="New uploads from operators appear here." />}
      {(rows || []).map(f => (
        <div key={f.id} style={s.reviewCard}>
          <div style={s.reviewHead}>
            <span style={s.monogram}>{initials(f.organization)}</span>
            <b style={s.cardName}>{titleCase(f.organization)}</b>
            <span style={s.pill}>{ACCESS[f.access]}</span>
            <span style={s.summaryMuted}>{f.uploaded_by} · {day(f.uploaded_at)}</span>
          </div>
          <FileRow file={f} showWell phone={phone}>
            <button type="button" style={s.action} onClick={() => download(f)}><Icon as={Download} />Download</button>
          </FileRow>
          {f.flags.map(flag => (
            <div key={flag} style={s.flag}><Icon as={AlertTriangle} />{flag}</div>
          ))}
          <div style={s.reviewActions}>
            <input style={{ ...s.input, flex: "1 1 240px" }} placeholder="Note to the operator (optional)" value={notes[f.id] || ""}
              onChange={e => setNotes(n => ({ ...n, [f.id]: e.target.value }))} aria-label="Note to the operator" />
            <button type="button" style={s.action} onClick={() => decide(f, false)}>Reject</button>
            <button type="button" style={ui.button} onClick={() => decide(f, true)}>Approve</button>
          </div>
        </div>
      ))}
    </section>
  );
}

const s = {
  page: { width: "100%", maxWidth: 1480, margin: "0 auto", padding: "14px 20px 28px", boxSizing: "border-box",
          display: "flex", flexDirection: "column", gap: 14 },
  bar: { display: "flex", alignItems: "flex-end", gap: "8px 24px", flexWrap: "wrap", borderBottom: `1px solid ${C.line}` },
  title: { margin: "0 0 8px", display: "inline-flex", alignItems: "center", gap: 6, fontFamily: FONT_DISPLAY, fontSize: 24,
           color: C.text },
  // the views as tabs along the title's rule, like the well view's
  tabs: { display: "flex", gap: 2 },
  tab: { display: "inline-flex", alignItems: "center", gap: 6, background: "none", border: "none",
         borderBottom: "2px solid transparent", color: C.muted, cursor: "pointer", fontFamily: "inherit", fontSize: 14,
         padding: "6px 12px 9px", marginBottom: -1 },
  // the whole border, not just its colour: React drops a lone borderBottomColor without restoring the transparent one
  tabOn: { color: C.text, borderBottom: `2px solid ${C.text}`, fontWeight: 600 },
  badge: { fontSize: 11, fontWeight: 700, color: C.onInk, background: C.text, borderRadius: R.chip, padding: "0 6px",
           lineHeight: "16px" },
  chips: { display: "flex", flexWrap: "wrap", gap: 5, alignItems: "center" },
  chip: { ...ui.chip, padding: "3px 10px", fontSize: 12.5 },
  // search and filters, then the one-line summary
  filters: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  selects: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", flex: "1 1 auto" },
  searchBox: { flex: "2 1 320px", display: "flex", alignItems: "center", gap: 8, ...ui.input, padding: "0 10px", height: 36,
               color: C.muted, minWidth: 0, boxSizing: "border-box" },
  searchInput: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "transparent", color: C.text,
                 fontFamily: "inherit", fontSize: 14 },
  clearIcon: { background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 2, display: "inline-flex" },
  select: { ...ui.input, height: 36, padding: "0 10px", fontSize: 13, cursor: "pointer", flex: "1 1 140px", minWidth: 0,
            maxWidth: "100%", boxSizing: "border-box" },
  // a select inside a form field (stacked label): full width, no flex (a flex basis would set its height there)
  selectField: { ...ui.input, height: 36, padding: "0 10px", fontSize: 13, cursor: "pointer", width: "100%", minWidth: 0,
                 boxSizing: "border-box" },
  summary: { fontSize: 13, color: C.textSoft, marginTop: -4 },
  summaryMuted: { fontSize: 12.5, color: C.muted, fontWeight: 400 },
  // the two-column bodies; a phone stacks them
  body: { display: "grid", gridTemplateColumns: "264px minmax(0, 1fr)", gap: 16, alignItems: "start" },
  bodyUploads: { display: "grid", gridTemplateColumns: "minmax(280px, 380px) minmax(0, 1fr)", gap: 14, alignItems: "start" },
  stack: { display: "flex", flexDirection: "column", gap: 12 },
  // the operator cards: they stay in view while the files scroll
  // the operator rows, level with the stage's first line; they stay in view while the files scroll
  rail: { display: "flex", flexDirection: "column", gap: 2, paddingTop: 16, position: "sticky", top: 74,
          maxHeight: "calc(100vh - 96px)",
          overflowY: "auto" },
  // a row, no box; the picked one a light fill (the whole border is set: React drops a lone borderColor override)
  card: { display: "flex", alignItems: "center", gap: 10, padding: "8px 12px", background: "transparent",
          border: "1px solid transparent", borderRadius: R.control, cursor: "pointer", fontFamily: "inherit", textAlign: "left" },
  cardOn: { background: C.raised, border: "1px solid transparent" },
  monogram: { width: 32, height: 32, flex: "none", borderRadius: "50%", background: C.raised, color: C.text,
              display: "inline-flex", alignItems: "center", justifyContent: "center", fontFamily: FONT_DISPLAY,
              fontWeight: 700, fontSize: 13, border: `1px solid ${C.line}` },
  monogramLarge: { width: 52, height: 52, flex: "none", borderRadius: "50%", background: C.raised, color: C.text,
                   display: "inline-flex", alignItems: "center", justifyContent: "center", fontFamily: FONT_DISPLAY,
                   fontWeight: 700, fontSize: 19, border: `1px solid ${C.line}` },
  cardName: { display: "block", fontSize: 13.5, fontWeight: 600, color: C.text, lineHeight: 1.3 },
  cardSub: { display: "block", fontSize: 12, color: C.muted, marginTop: 1 },
  // the profile
  stage: { borderLeft: `1px solid ${C.line}`, padding: "16px 0 16px 24px", display: "flex", flexDirection: "column", gap: 12,
           minWidth: 0 },
  stageHead: { display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 10, flexWrap: "wrap" },
  stageTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 21, color: C.text, lineHeight: 1.2 },
  profileHead: { display: "flex", alignItems: "center", gap: "10px 14px", flexWrap: "wrap" },
  profileName: { flex: "1 1 260px", minWidth: 0 },
  facts: { display: "flex", flexWrap: "wrap", gap: "2px 16px", marginTop: 4 },
  figure: { display: "inline-flex", alignItems: "baseline", gap: 6, whiteSpace: "nowrap" },
  figLabel: { fontSize: 12, color: C.muted },
  figValue: { fontSize: 14, color: C.text },
  typeRow: { display: "flex", flexWrap: "wrap", gap: 6 },
  typeChip: { ...ui.chip, display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", fontSize: 12.5 },
  typeCount: { fontVariantNumeric: "tabular-nums", opacity: 0.7 },
  group: { display: "flex", flexDirection: "column", gap: 6, paddingTop: 12, borderTop: `1px solid ${C.line}` },
  groupHead: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" },
  groupTitle: { fontSize: 14, fontWeight: 600, color: C.text, overflowWrap: "anywhere" },
  tag: { fontSize: 12, color: C.textSoft, background: C.raised, borderRadius: R.chip, padding: "1px 8px" },
  // a file
  file: { display: "flex", flexDirection: "column", gap: 8, padding: "10px 12px", border: `1px solid ${C.line}`,
          borderRadius: R.control },
  fileTop: { display: "flex", alignItems: "center", gap: "8px 12px", flexWrap: "wrap" },
  fileIcon: { width: 34, height: 34, flex: "none", borderRadius: R.control, background: C.raised, color: C.textSoft,
              display: "inline-flex", alignItems: "center", justifyContent: "center", alignSelf: "flex-start" },
  fileMain: { flex: "1 1 260px", minWidth: 0 },
  fileTitle: { fontSize: 13.5, fontWeight: 600, color: C.text, display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  type: { fontSize: 11.5, fontWeight: 600, color: C.textSoft, border: `1px solid ${C.lineControl}`, borderRadius: R.chip,
          padding: "0 6px" },
  mockTag: { fontSize: 11, fontWeight: 600, color: C.caution, border: `1px solid ${tint(C.caution, 60)}`, borderRadius: R.chip,
             padding: "0 6px" },
  fileDesc: { fontSize: 12.5, color: C.textSoft, marginTop: 2 },
  fileMeta: { fontSize: 12, color: C.muted, marginTop: 3, display: "flex", alignItems: "flex-start", gap: 5,
              overflowWrap: "anywhere" },
  metaText: { flex: 1, minWidth: 0 },
  actions: { display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" },
  action: { ...ui.chip, display: "inline-flex", alignItems: "center", gap: 5, padding: "4px 10px", fontSize: 12.5 },
  danger: { ...ui.chip, padding: "4px 10px", fontSize: 12.5, color: C.bad, borderColor: tint(C.bad, 50) },
  confirm: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, color: C.text },
  pill: { fontSize: 12, fontWeight: 600, color: C.textSoft, padding: "2px 8px", borderRadius: R.chip,
          border: `1px solid ${C.line}`, background: C.surface },
  reviewNote: { fontSize: 12.5, color: C.textSoft, background: C.raised, borderRadius: R.control, padding: "6px 10px" },
  empty: { display: "flex", flexDirection: "column", gap: 4, padding: "28px 20px", alignItems: "center", textAlign: "center",
           color: C.muted, fontSize: 13, background: C.surface, borderRadius: R.panel },
  emptyTitle: { fontSize: 15, color: C.text },
  // the upload form
  form: { borderTop: `1px solid ${C.line}`, padding: "16px 0", display: "flex", flexDirection: "column", gap: 12 },
  field: { display: "flex", flexDirection: "column", gap: 5, minWidth: 0 },
  row2: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 12 },
  input: { ...ui.input, width: "100%", boxSizing: "border-box", minWidth: 0, fontFamily: "inherit" },
  searchWrap: { position: "relative" },
  results: { position: "absolute", top: "calc(100% + 4px)", left: 0, right: 0, zIndex: 20, listStyle: "none", margin: 0,
             padding: 4, background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.control,
             boxShadow: C.shadowFloat, display: "flex", flexDirection: "column", gap: 2, maxHeight: 260, overflowY: "auto" },
  result: { display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 1, width: "100%", padding: "7px 9px",
            background: "none", border: "none", borderRadius: R.control, cursor: "pointer", fontFamily: "inherit",
            fontSize: 13, color: C.text, textAlign: "left" },
  picked: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "8px 10px",
            background: C.raised, borderRadius: R.control, fontSize: 13, color: C.text },
  pickedSub: { display: "block", fontSize: 12, color: C.muted, marginTop: 1 },
  mini: { background: "none", border: "none", color: C.link, fontFamily: "inherit", fontSize: 12.5, cursor: "pointer",
          padding: "0 0 0 8px" },
  drop: { display: "flex", alignItems: "center", gap: 10, padding: "14px 12px", border: `1px dashed ${C.lineControl}`,
          borderRadius: R.control, color: C.muted, cursor: "pointer", fontSize: 13, minWidth: 0 },
  dropOn: { border: `1px dashed ${C.text}`, background: C.hover, color: C.text },
  dropText: { minWidth: 0, overflowWrap: "anywhere", color: C.textSoft },
  segmented: { display: "flex", gap: 0 },
  segment: { ...ui.chip, flex: 1, height: 36, borderRadius: 0, fontSize: 13 },
  hint: { fontSize: 12.5, color: C.muted, textAlign: "center", marginTop: -4 },
  // the review queue
  reviewCard: { display: "flex", flexDirection: "column", gap: 8, paddingTop: 12, borderTop: `1px solid ${C.line}` },
  reviewHead: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" },
  reviewActions: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  flag: { display: "flex", alignItems: "flex-start", gap: 8, fontSize: 12.5, color: C.caution, background: C.cautionTint,
          border: `1px solid ${tint(C.caution, 45)}`, borderRadius: R.control, padding: "7px 10px" }
};
