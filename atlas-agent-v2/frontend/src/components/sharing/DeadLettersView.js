import React, { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { X } from "lucide-react";
import Icon from "../common/Icon";
import FillTable from "../tables/FillTable";
import { fileName } from "../tables/DataTable";
import useMediaQuery from "../../hooks/useMediaQuery";
import { decideDeadLetter, getDeadLetters } from "../../api/client";
import { C, FONT_DISPLAY, ui } from "../../styles/theme";
import { LETTER_WORD, ORIGIN_WORD, day } from "./format";

// The dead-letter queue under Review (backend/db/dead_queue.py): rows a public source dropped or blanked, loads that
// failed their checks, and shared files' rows that broke their contract, each with why. Filtered on the server (Origin,
// Source, Status, Check; each select only with values), 200 a page, newest first. A row's Open shows the letter beside:
// the row as filed, and for a reviewer who may decide it, Dismiss (rightly dropped) or Send back (a shared file's row,
// back to its uploader with the note). Decisions survive every reload of the source or new version of the file.
const PAGE_ROWS = 200;
const KIND_WORD = { row: "Row", field: "Value", file: "File", load: "Load" };

export default function DeadLettersView({ version, onChanged }) {
  const phone = useMediaQuery("(max-width: 860px)");
  const [picks, setPicks] = useState({ status: "open" });
  const [page, setPage] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    getDeadLetters({ ...picks, page }).then(d => { setData(d); setError(null); }).catch(e => setError(e.message));
  }, [picks, page, version, reload]);
  const titles = data?.titles || {};
  const sourceWord = key => titles[key] || key;
  const columns = useMemo(() => [
    { key: "open", label: "", tableOnly: true, value: r => r.id,
      format: id => <button type="button" style={s.open} onClick={() => setOpenId(id)}>Open</button> },
    { key: "origin", label: "Origin", value: r => ORIGIN_WORD[r.origin] || r.origin },
    { key: "source", label: "Source", value: r => r.record_title || r.origin_key },
    { key: "check", label: "Check", value: r => r.check_name },
    { key: "kind", label: "Kind", value: r => KIND_WORD[r.kind] || r.kind },
    { key: "column", label: "Column", value: r => r.column_name },
    { key: "detail", label: "Detail", value: r => r.detail },
    { key: "count", label: "Count", value: r => r.occurrences, digits: 0 },
    { key: "row", label: "Row", value: r => r.row_number, digits: 0 },
    { key: "status", label: "Status", value: r => LETTER_WORD[r.status] },
    { key: "seen", label: "Seen", value: r => (r.last_seen || "").slice(0, 10) }
  ], []);
  if (error) return <div style={ui.alert}>{error}</div>;
  if (!data) return <div style={ui.muted}>Loading…</div>;
  const options = data.options || {};
  const selects = [
    ["origin", "Origin", options.origin || [], v => ORIGIN_WORD[v] || v],
    ["key", "Source", options.key || [], sourceWord],
    ["status", "Status", options.status || [], v => LETTER_WORD[v] || v],
    ["check", "Check", options.check || [], v => v]
  ].filter(([key, , values]) => values.length > 1 || picks[key]);
  const pick = (key, value) => { setPage(0); setOpenId(null); setPicks(p => ({ ...p, [key]: value })); };
  const opened = data.rows.find(r => r.id === openId) || null;
  let bodyStyle = s.body;
  if (opened && !phone) bodyStyle = { ...s.body, gridTemplateColumns: "minmax(0, 1fr) 400px" };
  const first = page * PAGE_ROWS;
  const pages = Math.ceil(data.total / PAGE_ROWS);
  return (
    <div style={s.view}>
      <div style={s.tools}>
        {selects.map(([key, label, values, word]) => (
          <select key={key} style={s.select} value={picks[key] || ""} aria-label={label}
            onChange={e => pick(key, e.target.value)}>
            <option value="">{label}: All</option>
            {values.map(v => <option key={v} value={v}>{word(v)}</option>)}
          </select>
        ))}
        {pages > 1 && (
          <span style={s.pager}>
            <button type="button" style={s.step} disabled={page === 0} onClick={() => setPage(p => p - 1)}
              aria-label="Previous page">‹</button>
            {(first + 1).toLocaleString()}–{Math.min(first + PAGE_ROWS, data.total).toLocaleString()} of {data.total.toLocaleString()}
            <button type="button" style={s.step} disabled={page >= pages - 1} onClick={() => setPage(p => p + 1)}
              aria-label="Next page">›</button>
          </span>
        )}
      </div>
      <div style={bodyStyle}>
        <div style={s.tableBox}>
          {!data.rows.length && <div style={s.empty}>Nothing here.</div>}
          {data.rows.length > 0 && (
            <FillTable fill={!phone} key={JSON.stringify(picks) + page} columns={columns} rows={data.rows}
              collapsible={false} simple file={fileName("dead_letters", picks.status || "all")} />
          )}
        </div>
        {opened && (
          <LetterPanel letter={opened} source={sourceWord(opened.origin_key)} phone={phone} onClose={() => setOpenId(null)}
            onDecided={() => { setReload(n => n + 1); onChanged?.(); }} />
        )}
      </div>
    </div>
  );
}

// One letter beside the table: why, where it came from, the row as filed, and the decision
function LetterPanel({ letter, source, phone, onClose, onDecided }) {
  const [note, setNote] = useState(letter.note || "");
  useEffect(() => { setNote(letter.note || ""); }, [letter.id, letter.note]);
  const row = parseRow(letter.row_json);
  const facts = [["Origin", ORIGIN_WORD[letter.origin]], ["Source", source], ["Table", letter.target],
                 ["Column", letter.column_name], ["Row", letter.row_number], ["Count", letter.occurrences],
                 ["First seen", day(letter.first_seen)], ["Last seen", day(letter.last_seen)],
                 ["Status", LETTER_WORD[letter.status]]];
  if (letter.decided_by) facts.push(["Decided", `${letter.decided_by}, ${day(letter.decided_at)}`]);
  const decide = status => {
    decideDeadLetter(letter.id, status, note)
      .then(() => { toast.success(LETTER_WORD[status]); onDecided(); })
      .catch(e => toast.error(e.message));
  };
  let panelStyle = s.panel;
  if (phone) panelStyle = s.sheet;
  return (
    <aside style={panelStyle} aria-label={letter.check_name}>
      <div style={s.head}>
        <div style={{ minWidth: 0 }}>
          <h2 style={s.title}>{letter.check_name}</h2>
          {letter.detail && letter.detail !== letter.check_name && <div style={s.sub}>{letter.detail}</div>}
        </div>
        <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} /></button>
      </div>
      <dl style={s.facts}>
        {facts.filter(([, v]) => v != null && v !== "").map(([label, value]) => (
          <React.Fragment key={label}>
            <dt style={s.dt}>{label}</dt>
            <dd style={s.dd}>{value}</dd>
          </React.Fragment>
        ))}
      </dl>
      {letter.note && !letter.can_decide && <div style={s.note}><b>Reviewer:</b> {letter.note}</div>}
      {row && (
        <section style={s.section} aria-label="The row as filed">
          <h3 style={s.h3}>Row</h3>
          <dl style={s.facts}>
            {Object.entries(row).map(([key, value]) => (
              <React.Fragment key={key}>
                <dt style={{ ...s.dt, ...markIf(key === letter.column_name) }}>{key}</dt>
                <dd style={{ ...s.dd, ...markIf(key === letter.column_name) }}>{shown(value)}</dd>
              </React.Fragment>
            ))}
          </dl>
        </section>
      )}
      {letter.can_decide && (
        <section style={s.section} aria-label="Decision">
          <input style={s.input} placeholder="Note" value={note} onChange={e => setNote(e.target.value)} aria-label="Note" />
          <div style={s.actions}>
            <button type="button" style={s.action} onClick={() => decide("dismissed")}>Dismiss</button>
            {letter.origin === "submission" && (
              <button type="button" style={ui.button} onClick={() => decide("sent_back")}>Send back</button>
            )}
          </div>
        </section>
      )}
    </aside>
  );
}

// the stored row (sorted JSON, maybe cut at 4,000 characters) as an object, or null
function parseRow(text) {
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch (e) {
    return { row: text };
  }
}

function shown(value) {
  if (value == null || value === "") return "—";
  return String(value);
}

// the column a check blanked stands out in the row
function markIf(on) {
  if (!on) return {};
  return { color: C.caution, fontWeight: 600 };
}

const s = {
  view: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 },
  tools: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  select: { ...ui.input, height: 34, padding: "0 8px", fontSize: 13, cursor: "pointer", maxWidth: 240, minWidth: 0 },
  pager: { marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: C.textSoft },
  step: { ...ui.button, ...ui.buttonSecondary, padding: "2px 10px", fontSize: 14 },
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
  sub: { fontSize: 13, color: C.textSoft, marginTop: 4, overflowWrap: "anywhere" },
  close: { background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 4, display: "inline-flex" },
  facts: { display: "grid", gridTemplateColumns: "max-content minmax(0, 1fr)", gap: "5px 14px", margin: 0, fontSize: 13 },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
  section: { display: "flex", flexDirection: "column", gap: 10, borderTop: `1px solid ${C.line}`, paddingTop: 12 },
  h3: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text },
  note: { fontSize: 13, color: C.textSoft, borderTop: `1px solid ${C.line}`, paddingTop: 10 },
  input: { ...ui.input, width: "100%", height: 34, boxSizing: "border-box", fontFamily: "inherit", fontSize: 13 },
  actions: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  action: { ...ui.button, ...ui.buttonSecondary, padding: "5px 12px", fontSize: 13 }
};
