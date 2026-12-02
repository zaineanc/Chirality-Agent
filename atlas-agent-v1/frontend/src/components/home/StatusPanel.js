import React, { useState } from "react";
import useAccount, { isAdmin } from "../../hooks/useAccount";
import JobCard from "../run/JobCard";
import ExportsCard from "../status/ExportsCard";
import { C, FONT_DISPLAY, ui } from "../../styles/theme";
import { Download, RefreshCw } from "lucide-react";
import Icon from "../common/Icon";
import InfoTip from "../common/InfoTip";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthName = ym => `${MONTHS[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;

// Home's Data panel, floating over the map: the data's age and the dataset in one row, the admin's update, exports on
// demand, the running or last update (condensed; its log on demand), and the data's credit line.
export default function StatusPanel({ status, statusError, running, job, onUpdate, error }) {
  const account = useAccount();   // updates are the admin's (mock sign-in)
  const [exportsOpen, setExportsOpen] = useState(false);
  let parts = [];
  if (status) parts = status.data_note.replace(/^Data: /, "").split("; ");
  const through = (parts.find(p => p.includes("volumetric")) || "").match(/to (\d{4}-\d{2})/)?.[1];
  const warnings = status?.warnings || [];
  const notes = status?.notes || [];  // a regulator that hasn't published the latest month yet: nothing to fix
  const summary = status?.summary;
  const updating = running && job?.kind === "update";
  const jobCard = job && <JobCard job={job} alertConfigured={!!status?.alert_configured} compact />;

  // Data: the last volumetric month; its dot grey while loading, amber when an update is due, green otherwise
  let dataValue = "…";
  let dataDot = C.muted;
  if (status) {
    dataValue = "None";
    if (through) dataValue = monthName(through);
    dataDot = C.good;
    if (warnings.length) dataDot = C.caution;
  }
  let dataNote = null;
  if (warnings.length) {
    dataNote = <span style={{ color: C.caution }} title={warnings.join("\n")}>Update due</span>;
  } else if (notes.length) {
    dataNote = (
      <span style={s.lag}>
        <InfoTip label="Why the latest month is partial">{notes.join(" ")}</InfoTip>
      </span>
    );
  }
  let operatorsValue = "…";
  if (summary) operatorsValue = summary.rows.toLocaleString();
  let updateLabel = "Update data";
  if (updating) updateLabel = "Updating…";
  let exportsLabel = "Exports";
  if (exportsOpen) exportsLabel = "Hide";

  return (
    <div style={s.panel}>
      {statusError && <div style={{ ...ui.alert, marginTop: 0 }}>Backend unreachable ({statusError}). Run menu 2, then refresh.</div>}
      <div style={s.figures}>
        <Figure label="Data" value={dataValue} note={dataNote} dot={dataDot} />
        <Figure label="Operators" value={operatorsValue} />
      </div>
      <div style={s.quiet}>
        {isAdmin(account) && (
          <button type="button" style={{ ...s.quietBtn, ...ui.iconRow }} disabled={running || !status} onClick={onUpdate}>
            <Icon as={RefreshCw} />{updateLabel}
          </button>
        )}
        <button type="button" style={{ ...s.quietBtn, ...ui.iconRow }} aria-expanded={exportsOpen} onClick={() => setExportsOpen(o => !o)}>
          <Icon as={Download} />{exportsLabel}
        </button>
      </div>
      {error && <div style={{ ...ui.alert, marginTop: 0 }}>{error}</div>}
      {exportsOpen && <ExportsCard status={status} compact />}
      {job && <><div style={s.rule} />{jobCard}</>}

      <a href="#/sources" style={s.credit}>Data: Petrinex (© Government of Alberta), AER, BCER, Gov. of SK, Gov. of Canada</a>
    </div>
  );
}

function Figure({ label, value, note, dot }) {
  return (
    <div style={s.figure}>
      <span style={s.label}>{dot && <span style={{ ...s.dot, background: dot }} aria-hidden="true" />}{label}</span>
      <span style={s.value}>{value}</span>
      {note && <span style={s.note}>{note}</span>}
    </div>
  );
}

const s = {
  lag: { display: "inline-flex", alignItems: "center", gap: 4 },
  panel: { display: "flex", flexDirection: "column", gap: 14, padding: 18 },
  figures: { display: "grid", gridTemplateColumns: "1.3fr 1fr", gap: 12 },
  figure: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  label: { ...ui.label, display: "inline-flex", alignItems: "center", gap: 6, whiteSpace: "nowrap" },
  dot: { width: 7, height: 7, borderRadius: "50%", flex: "none" },
  value: { fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text, lineHeight: 1.1, whiteSpace: "nowrap" },
  note: { fontSize: 12, color: C.muted, whiteSpace: "nowrap" },
  quiet: { display: "flex", gap: 8 },
  quietBtn: { ...ui.chip, padding: "5px 12px" },
  rule: { height: 1, background: C.line },
  credit: { fontSize: 11.5, color: C.muted, textDecoration: "none", lineHeight: 1.4 }
};
