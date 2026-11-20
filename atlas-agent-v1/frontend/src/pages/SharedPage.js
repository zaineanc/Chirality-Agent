import React, { Suspense, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Activity, Box, Download, Drill, FileText, Gauge, Layers, MapPin, Mountain, Search, Trash2, Upload, X } from "lucide-react";
import Icon from "../components/common/Icon";
import InfoTip from "../components/common/InfoTip";
import useRemembered from "../hooks/useRemembered";
import { isAdmin } from "../hooks/useAccount";
import useMediaQuery from "../hooks/useMediaQuery";
import lazyWithReload from "../utils/lazyWithReload";
import {
  getSharedFiles, getShareCategories, uploadShared, reviewShared, removeShared, downloadShared,
  getMapSearch, getWells3d
} from "../api/client";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../styles/theme";

// MOCK data sharing (backend/app/pages/sharing.py). Three views:
//   Showcase — every operator that has shared public files (its profile: what, where, which formations), the files
//              grouped by well or by formation, each with its well's licence, location, field and formation; download,
//              show the well on the map, or open its 3D view when Atlas has one;
//   Uploads  — the signed-in organization's files (pending, approved, rejected; public or private) and the upload form:
//              a file tied to one of its wells, a type, public or private;
//   Review   — the admin's queue: approve or reject what operators uploaded, with any flag to check.
const Well3DView = lazyWithReload(() => import("../components/map/Well3DView"));
const STATUS = { pending: "Pending", approved: "Approved", rejected: "Rejected" };
const ACCESS = { public: "Public", private: "Private" };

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
  return `${n} ${word}s`;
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
  if (admin) {
    let label = "Review";
    if (pending) label = `Review (${pending})`;
    views.push(["review", label]);
  }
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
        <div style={s.chips} role="group" aria-label="View">
          {views.map(([k, label]) => (
            <button key={k} type="button" aria-pressed={shown === k} onClick={() => setView(k)}
              style={styleIf(s.chip, shown === k, ui.chipOn)}>{label}</button>
          ))}
        </div>
      </div>
      {body}
    </div>
  );
}

// ---------- Showcase ----------

const PHONE = "(max-width: 860px)";   // under this, the rail and the stage stack
// each file type's icon
const TYPE_ICON = { Logs: Activity, Drilling: Drill, Completion: Layers, Production: Gauge, Geology: Mountain, Other: FileText };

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
  if (error) return <div style={{ ...ui.alert, margin: 20 }}>{error}</div>;
  if (!files) return <div style={{ ...ui.muted, padding: 20 }}>Loading…</div>;
  if (!files.length) return <div style={{ ...ui.statusLine, padding: 20 }}>Nothing shared yet.</div>;

  const filtered = files.filter(f => matches(f, query.trim()) && (!province || f.well.province === province)
    && (!category || f.category === category) && (!formation || f.formation === formation));
  const profiles = profilesOf(filtered);
  const profile = profiles.find(p => p.name === picked) || profiles[0];
  const filteredOn = Boolean(query.trim() || province || category || formation);
  const clear = () => { setQuery(""); setProvince(""); setCategory(""); setFormation(""); };
  const summary = [["Operators", profiles.length], ["Files", filtered.length],
                   ["Wells", new Set(filtered.map(f => f.well.id)).size],
                   ["Formations", new Set(filtered.map(f => f.formation).filter(Boolean)).size]];
  const showWell = well => onShowOnMap?.({ targets: [], province: well.province,
                                           pick: { kind: "well", id: well.id, lat: well.lat, lon: well.lon } });
  let bodyStyle = s.body;
  if (phone) bodyStyle = s.bodySingle;

  return (
    <>
      <div style={s.summary}>
        {summary.map(([label, value]) => (
          <div key={label} style={s.tile}><span style={s.tileValue}>{value.toLocaleString()}</span>
            <span style={s.tileLabel}>{label}</span></div>
        ))}
      </div>
      <div style={s.filters} role="search">
        <label style={s.searchBox} htmlFor="shared-search">
          <Icon as={Search} />
          <input id="shared-search" style={s.searchInput} value={query} onChange={e => setQuery(e.target.value)}
            placeholder="Operator, well, location, field or formation" autoComplete="off" />
          {query && <button type="button" style={s.clearIcon} onClick={() => setQuery("")} aria-label="Clear the search">
            <Icon as={X} /></button>}
        </label>
        <FilterSelect label="Province" value={province} onChange={setProvince} options={distinct(files, f => f.well.province)} />
        <FilterSelect label="Type" value={category} onChange={setCategory} options={distinct(files, f => f.category)} />
        <FilterSelect label="Formation" value={formation} onChange={setFormation} options={distinct(files, f => f.formation)} />
        {filteredOn && <button type="button" style={s.action} onClick={clear}><Icon as={X} />Clear</button>}
      </div>

      {!profiles.length && <div style={{ ...ui.statusLine, padding: "8px 2px" }}>No shared files match.</div>}
      {profile && (
        <div style={bodyStyle}>
          <nav style={s.rail} aria-label="Operators">
            {profiles.map(p => {
              const on = p.name === profile.name;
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
          <Profile profile={profile} groupBy={groupBy} onGroupBy={setGroupBy} category={category} onCategory={setCategory}
            wells3d={wells3d} onShowWell={onShowOnMap && showWell} onOpen3d={setOpen3d} />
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

// A filter's select: "All" and the values the shared files have
function FilterSelect({ label, value, onChange, options }) {
  if (options.length < 2) return null;   // one value only: nothing to filter
  return (
    <select style={s.select} value={value} onChange={e => onChange(e.target.value)} aria-label={label}>
      <option value="">{label}: All</option>
      {options.map(o => <option key={o} value={o}>{o}</option>)}
    </select>
  );
}

// One operator's profile: its monogram and name, what it has shared (files, wells, provinces, formations, latest), its
// file types (a click filters to one), then the files grouped by well or by formation
function Profile({ profile, groupBy, onGroupBy, category, onCategory, wells3d, onShowWell, onOpen3d }) {
  const groups = groupFiles(profile.files, groupBy);
  const facts = [["Files", profile.files.length], ["Wells", profile.wells.size], ["Provinces", [...profile.provinces].join(", ") || "—"],
                 ["Formations", profile.formations.size], ["Latest", day(profile.latest)]];
  return (
    <section style={s.stage} aria-label={profile.name}>
      <div style={s.profileHead}>
        <span style={s.monogramLarge}>{initials(profile.name)}</span>
        <div style={{ minWidth: 0, flex: 1 }}>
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
            {g.sub && <span style={s.formationTag}>{g.sub}</span>}
          </div>
          {g.files.map(f => (
            <FileRow key={f.id} file={f} showWell={groupBy === "formation"}>
              <button type="button" style={s.action} onClick={() => downloadShared(f.id, f.file_name).catch(e => toast.error(e.message))}>
                <Icon as={Download} />Download</button>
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

// One shared file: its type icon, title (and a Mock tag on demo data), what it holds, its well (when not grouped by
// well) and the file; the actions on the right
function FileRow({ file, showWell, children }) {
  return (
    <div style={s.file}>
      <span style={s.fileIcon} aria-hidden="true"><Icon as={TYPE_ICON[file.category] || FileText} /></span>
      <div style={s.fileMain}>
        <div style={s.fileTitle}>{file.title}
          <span style={s.type}>{file.category}</span>
          {file.mock && <span style={s.mockTag} title="Demo data: synthetic, not a real operator's">Mock</span>}
        </div>
        {file.description && <div style={s.fileDesc}>{file.description}</div>}
        {showWell && <div style={s.fileMeta}><Icon as={MapPin} />{wellLine(file.well)}{file.formation && ` · ${file.formation}`}</div>}
        <div style={s.fileMeta}>{file.file_name} · {fileSize(file.size)} · {day(file.uploaded_at)}</div>
      </div>
      <div style={s.actions}>{children}</div>
    </div>
  );
}

// ---------- Uploads ----------

function Uploads({ account, version, onChanged }) {
  const phone = useMediaQuery(PHONE);
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    getSharedFiles("mine").then(setRows).catch(e => setError(e.message));
  }, [version]);
  const remove = f => {
    if (!window.confirm(`Remove "${f.title}"? It leaves the showcase and the well's history.`)) return;
    removeShared(f.id).then(() => { toast.success("Removed"); onChanged(); }).catch(e => toast.error(e.message));
  };
  let bodyStyle = s.bodyUploads;
  if (phone) bodyStyle = s.bodySingle;
  return (
    <div style={bodyStyle}>
      <UploadForm account={account} onDone={onChanged} />
      <section style={s.stage} aria-label="Your uploads">
        <div style={s.stageHead}><h2 style={s.stageTitle}>{titleCase(account?.organization)}</h2></div>
        {error && <div style={ui.alert}>{error}</div>}
        {rows && !rows.length && <div style={ui.statusLine}>No uploads yet.</div>}
        {(rows || []).map(f => (
          <FileRow key={f.id} file={f} showWell>
            <span style={styleIf(s.status, f.status === "rejected", s.statusBad)}>{STATUS[f.status]}</span>
            <span style={s.status}>{ACCESS[f.access]}</span>
            <button type="button" style={s.action} onClick={() => downloadShared(f.id, f.file_name).catch(e => toast.error(e.message))}>
              <Icon as={Download} />Download</button>
            <button type="button" style={s.action} onClick={() => remove(f)}><Icon as={Trash2} />Remove</button>
          </FileRow>
        ))}
        {(rows || []).filter(f => f.review_note).map(f => (
          <div key={`n${f.id}`} style={s.note}>{f.title}: {f.review_note}</div>
        ))}
      </section>
    </div>
  );
}

// The upload form: a well of the organization's (searched by licence, name or location), the file, its type, public or
// private, a title and what it holds; the formation is the well's in Atlas unless given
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
  const [busy, setBusy] = useState(false);
  const [inputKey, setInputKey] = useState(0);   // a new key empties the file input after an upload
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
  const ready = well && file && category && !busy;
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
        setInputKey(k => k + 1);
        onDone();
      })
      .catch(err => toast.error(err.message))
      .finally(() => setBusy(false));
  };
  let submitStyle = { ...ui.button, width: "100%" };
  if (!ready) submitStyle = { ...submitStyle, ...ui.buttonDisabled };
  return (
    <form style={s.form} onSubmit={submit} aria-label="Upload a file">
      <h2 style={s.stageTitle}>Upload</h2>
      <label style={s.field} htmlFor="share-well"><span style={ui.label}>Well</span>
        {well && (
          <span style={s.picked}>
            <span style={{ minWidth: 0 }}>{wellLine({ ...well, name: well.label, location: well.sub })}</span>
            <button type="button" style={s.mini} onClick={() => setWell(null)}>Change</button>
          </span>
        )}
        {!well && (
          <input id="share-well" style={s.input} value={query} placeholder="Licence, name or location"
            onChange={e => setQuery(e.target.value)} autoComplete="off" />
        )}
      </label>
      {found.length > 0 && (
        <ul style={s.results} aria-label="Wells found">
          {found.map(w => (
            <li key={w.id}>
              <button type="button" style={s.result} className="bench-row" onClick={() => { setWell(w); setFound([]); }}>
                <b>{w.label}</b><span style={s.railSub}>{w.sub}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <label style={s.field} htmlFor="share-file"><span style={ui.label}>File</span>
        <input key={inputKey} id="share-file" type="file" style={s.fileInput} onChange={e => setFile(e.target.files[0] || null)} />
      </label>
      <div style={s.row2}>
        <label style={s.field} htmlFor="share-type"><span style={ui.label}>Type</span>
          <select id="share-type" style={s.input} value={category} onChange={e => setCategory(e.target.value)}>
            {categories.map(c => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <div style={s.field}><span style={ui.label}>Access
          <InfoTip label="About access">Public: every operator can see and download it. Private: only your organization and
            Chirality; it feeds the anonymous benchmarks.</InfoTip></span>
          <div style={s.chips} role="group" aria-label="Access">
            {[["public", "Public"], ["private", "Private"]].map(([k, label]) => (
              <button key={k} type="button" aria-pressed={access === k} onClick={() => setAccess(k)}
                style={styleIf(s.chip, access === k, ui.chipOn)}>{label}</button>
            ))}
          </div>
        </div>
      </div>
      <label style={s.field} htmlFor="share-title"><span style={ui.label}>Title</span>
        <input id="share-title" style={s.input} value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. Completion summary" />
      </label>
      <label style={s.field} htmlFor="share-desc"><span style={ui.label}>Description</span>
        <textarea id="share-desc" style={{ ...s.input, minHeight: 64, resize: "vertical" }} value={description}
          onChange={e => setDescription(e.target.value)} />
      </label>
      <label style={s.field} htmlFor="share-formation"><span style={ui.label}>Formation</span>
        <input id="share-formation" style={s.input} value={formation} onChange={e => setFormation(e.target.value)}
          placeholder="The well's, from Atlas" />
      </label>
      <button type="submit" style={submitStyle} disabled={!ready}><Icon as={Upload} />Upload</button>
    </form>
  );
}

// ---------- Review ----------

function Review({ version, onChanged }) {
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
    <div style={s.bodySingle}>
      <section style={s.stage} aria-label="Waiting for review">
        {error && <div style={ui.alert}>{error}</div>}
        {rows && !rows.length && <div style={ui.statusLine}>Nothing waiting.</div>}
        {(rows || []).map(f => (
          <div key={f.id} style={s.reviewCard}>
            <div style={s.reviewHead}>
              <b style={s.fileTitle}>{titleCase(f.organization)}</b>
              <span style={s.status}>{ACCESS[f.access]}</span>
            </div>
            <FileRow file={f} showWell>
              <button type="button" style={s.action} onClick={() => downloadShared(f.id, f.file_name).catch(e => toast.error(e.message))}>
                <Icon as={Download} />Download</button>
            </FileRow>
            {f.flags.map(flag => <div key={flag} style={s.flag}>{flag}</div>)}
            <div style={s.reviewActions}>
              <input style={{ ...s.input, flex: 1 }} placeholder="Note to the operator" value={notes[f.id] || ""}
                onChange={e => setNotes(n => ({ ...n, [f.id]: e.target.value }))} aria-label="Note to the operator" />
              <button type="button" style={ui.button} onClick={() => decide(f, true)}>Approve</button>
              <button type="button" style={s.action} onClick={() => decide(f, false)}>Reject</button>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}

const s = {
  page: { width: "100%", maxWidth: 1480, margin: "0 auto", padding: "14px 20px 24px", boxSizing: "border-box",
          display: "flex", flexDirection: "column", gap: 14 },
  bar: { display: "flex", alignItems: "center", gap: "8px 20px", flexWrap: "wrap" },
  title: { margin: 0, display: "inline-flex", alignItems: "center", gap: 6, fontFamily: FONT_DISPLAY, fontSize: 24, color: C.text },
  chips: { display: "flex", flexWrap: "wrap", gap: 5, alignItems: "center" },
  chip: { ...ui.chip, padding: "3px 10px", fontSize: 12.5 },
  // the showcase's summary tiles and its search and filters
  summary: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10 },
  tile: { background: C.surface, borderRadius: R.panel, padding: "12px 16px", display: "flex", flexDirection: "column", gap: 2 },
  tileValue: { fontFamily: FONT_DISPLAY, fontSize: 26, fontWeight: 700, color: C.text, lineHeight: 1.1,
               fontVariantNumeric: "tabular-nums" },
  tileLabel: { fontSize: 12.5, color: C.muted },
  filters: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  searchBox: { flex: "1 1 320px", display: "flex", alignItems: "center", gap: 8, ...ui.input, padding: "0 10px",
               color: C.muted, minWidth: 0, boxSizing: "border-box" },
  searchInput: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "transparent", color: C.text,
                 fontFamily: "inherit", fontSize: 14, padding: "8px 0" },
  clearIcon: { background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 2, display: "inline-flex" },
  select: { ...ui.input, padding: "7px 10px", fontSize: 13, cursor: "pointer", maxWidth: "100%" },
  body: { display: "grid", gridTemplateColumns: "minmax(220px, 290px) minmax(0, 1fr)", gap: 14, alignItems: "start" },
  bodyUploads: { display: "grid", gridTemplateColumns: "minmax(260px, 360px) minmax(0, 1fr)", gap: 14, alignItems: "start" },
  bodySingle: { display: "flex", flexDirection: "column", gap: 14 },
  // the operator cards
  rail: { display: "flex", flexDirection: "column", gap: 6 },
  card: { display: "flex", alignItems: "center", gap: 10, padding: "10px 12px", background: C.surface,
          border: `1px solid ${C.line}`, borderRadius: R.panel, cursor: "pointer", fontFamily: "inherit", textAlign: "left" },
  cardOn: { background: C.raised, borderColor: C.lineControl },
  monogram: { width: 34, height: 34, flex: "none", borderRadius: "50%", background: C.raised, color: C.text,
              display: "inline-flex", alignItems: "center", justifyContent: "center", fontFamily: FONT_DISPLAY,
              fontWeight: 700, fontSize: 13.5, border: `1px solid ${C.line}` },
  monogramLarge: { width: 52, height: 52, flex: "none", borderRadius: "50%", background: C.raised, color: C.text,
                   display: "inline-flex", alignItems: "center", justifyContent: "center", fontFamily: FONT_DISPLAY,
                   fontWeight: 700, fontSize: 19, border: `1px solid ${C.line}` },
  cardName: { display: "block", fontSize: 13.5, fontWeight: 600, color: C.text, overflow: "hidden", textOverflow: "ellipsis",
              whiteSpace: "nowrap" },
  cardSub: { display: "block", fontSize: 12, color: C.muted },
  railSub: { fontSize: 12, color: C.muted },
  // the profile
  stage: { background: C.surface, borderRadius: R.panel, padding: "16px 18px", display: "flex", flexDirection: "column", gap: 12,
           minWidth: 0 },
  stageHead: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" },
  stageTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 21, color: C.text },
  profileHead: { display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" },
  facts: { display: "flex", flexWrap: "wrap", gap: "2px 18px", marginTop: 4 },
  figure: { display: "inline-flex", alignItems: "baseline", gap: 6 },
  figLabel: { fontSize: 12, color: C.muted },
  figValue: { fontSize: 14, color: C.text },
  typeRow: { display: "flex", flexWrap: "wrap", gap: 6 },
  typeChip: { ...ui.chip, display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", fontSize: 12.5 },
  typeCount: { fontVariantNumeric: "tabular-nums", opacity: 0.7 },
  group: { display: "flex", flexDirection: "column", gap: 6, paddingTop: 12, borderTop: `1px solid ${C.line}` },
  groupHead: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" },
  groupTitle: { fontSize: 14, fontWeight: 600, color: C.text },
  groupSub: { fontSize: 12.5, color: C.muted },
  formationTag: { fontSize: 12, color: C.textSoft, background: C.raised, borderRadius: R.chip, padding: "1px 8px" },
  // a file
  file: { display: "flex", alignItems: "center", gap: 12, padding: "10px 12px", border: `1px solid ${C.line}`,
          borderRadius: R.control, flexWrap: "wrap" },
  fileIcon: { width: 34, height: 34, flex: "none", borderRadius: R.control, background: C.raised, color: C.textSoft,
              display: "inline-flex", alignItems: "center", justifyContent: "center" },
  fileMain: { flex: "1 1 260px", minWidth: 0 },
  fileTitle: { fontSize: 13.5, fontWeight: 600, color: C.text, display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  type: { fontSize: 11.5, fontWeight: 600, color: C.textSoft, border: `1px solid ${C.lineControl}`, borderRadius: R.chip,
          padding: "0 6px" },
  mockTag: { fontSize: 11, fontWeight: 600, color: C.caution, border: `1px solid ${C.caution}`, borderRadius: R.chip,
             padding: "0 6px" },
  fileDesc: { fontSize: 12.5, color: C.textSoft, marginTop: 2 },
  fileMeta: { fontSize: 12, color: C.muted, marginTop: 3, display: "flex", alignItems: "center", gap: 5, flexWrap: "wrap" },
  actions: { display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" },
  action: { ...ui.chip, padding: "3px 10px", fontSize: 12.5 },
  status: { fontSize: 12, fontWeight: 600, color: C.textSoft, padding: "2px 8px", borderRadius: R.chip, background: C.surface,
            border: `1px solid ${C.line}` },
  statusBad: { color: C.bad },
  note: { fontSize: 12.5, color: C.textSoft },
  form: { background: C.surface, borderRadius: R.panel, padding: "14px 16px", display: "flex", flexDirection: "column", gap: 10 },
  field: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  row2: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 },
  input: { ...ui.input, width: "100%", boxSizing: "border-box", minWidth: 0, fontFamily: "inherit" },
  fileInput: { fontSize: 13, color: C.textSoft, maxWidth: "100%" },
  picked: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "6px 10px",
            background: C.raised, borderRadius: R.control, fontSize: 13, color: C.text },
  mini: { background: "none", border: "none", color: C.link, fontFamily: "inherit", fontSize: 12.5, cursor: "pointer", padding: 0 },
  results: { listStyle: "none", margin: "-4px 0 0", padding: 4, border: `1px solid ${C.line}`, borderRadius: R.control,
             display: "flex", flexDirection: "column", gap: 2, maxHeight: 220, overflowY: "auto" },
  result: { display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 1, width: "100%", padding: "6px 8px",
            background: "none", border: "none", borderRadius: R.control, cursor: "pointer", fontFamily: "inherit",
            fontSize: 13, color: C.text, textAlign: "left" },
  reviewCard: { display: "flex", flexDirection: "column", gap: 8, paddingBottom: 12, borderBottom: `1px solid ${C.line}` },
  reviewHead: { display: "flex", alignItems: "center", gap: 10 },
  reviewActions: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  flag: { ...ui.warning, fontSize: 12.5 }
};
