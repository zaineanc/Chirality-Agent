import React, { useState } from "react";
import useAccount, { isAdmin } from "../../hooks/useAccount";
import JobCard from "../run/JobCard";
import ExportsCard from "../status/ExportsCard";
import { C, FONT_DISPLAY, R, ui } from "../../styles/theme";
import { resetTime } from "../../utils/format";
import { Download, RefreshCw } from "lucide-react";
import Icon from "../common/Icon";
import InfoTip from "../common/InfoTip";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthName = ym => `${MONTHS[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;

// Home's left panel, floating over the map: the data's age, today's free requests and the dataset in one row, the next
// report, the running or last action (condensed; its log on demand), exports on demand, and the data's credit line.
export default function StatusPanel({ status, statusError, running, job, onUpdate, composer, reportReady }) {
  const account = useAccount();   // updates are the admin's (mock sign-in)
  const [exportsOpen, setExportsOpen] = useState(false);
  const parts = status ? status.data_note.replace(/^Data: /, "").split("; ") : [];
  const through = (parts.find(p => p.includes("volumetric")) || "").match(/to (\d{4}-\d{2})/)?.[1];
  const warnings = status?.warnings || [];
  const notes = status?.notes || [];  // a regulator that hasn't published the latest month yet: nothing to fix
  const requests = status?.requests;
  const summary = status?.summary;
  const updating = running && job?.kind?.startsWith("update");
  const low = requests && requests.remaining <= Math.max(3, requests.limit * 0.1);
  // the running or last action: above the next report while it runs (its progress in view), under it once done
  const jobCard = job && (
    <>{running && <div style={s.rule} />}
      <JobCard job={job} alertConfigured={!!status?.alert_configured} compact
        reportReady={reportReady && job?.status === "done" && job?.result?.report !== undefined} /></>
  );

  return (
    <div style={s.panel}>
      {statusError && <div style={{ ...ui.alert, marginTop: 0 }}>Backend unreachable ({statusError}). Run menu 2, then refresh.</div>}
      <div style={s.figures}>
        <Figure label="Data" value={status ? (through ? monthName(through) : "None") : "…"}
          note={warnings.length ? <span style={{ color: C.caution }} title={warnings.join("\n")}>Update due</span>
            : notes.length ? (
              <span style={s.lag}>
                <InfoTip label="Why the latest month is partial">{notes.join(" ")}</InfoTip>
              </span>
            ) : null}
          dot={!status ? C.muted : warnings.length ? C.caution : C.good} />
        <Figure label="Requests" value={requests ? <>{requests.remaining}<span style={s.of}>/{requests.limit}</span></> : "…"}
          note={requests ? `Resets ${resetTime()}` : null} />
        <Figure label="Operators" value={summary ? summary.rows.toLocaleString() : "…"} />
      </div>
      {requests && (
        <div style={s.meter} role="meter" aria-valuemin={0} aria-valuemax={requests.limit} aria-valuenow={requests.remaining}
          aria-label="Free requests left">
          <div style={{ ...s.fill, width: `${(requests.remaining / requests.limit) * 100}%`, background: low ? C.bad : C.textSoft }} />
        </div>
      )}
      <div style={s.quiet}>
        {isAdmin(account) && (
          <button type="button" style={{ ...s.quietBtn, ...ui.iconRow }} disabled={running || !status} onClick={onUpdate}>
            <Icon as={RefreshCw} />{updating ? "Updating…" : "Update data"}
          </button>
        )}
        <button type="button" style={{ ...s.quietBtn, ...ui.iconRow }} aria-expanded={exportsOpen} onClick={() => setExportsOpen(o => !o)}>
          <Icon as={Download} />{exportsOpen ? "Hide" : "Exports"}
        </button>
      </div>
      {exportsOpen && <ExportsCard status={status} compact />}

      {running && jobCard}
      <div style={s.rule} />
      {composer}
      {job && !running && <><div style={s.rule} />{jobCard}</>}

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
  figures: { display: "grid", gridTemplateColumns: "1.3fr 1fr 1fr", gap: 12 },
  figure: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  label: { ...ui.label, display: "inline-flex", alignItems: "center", gap: 6, whiteSpace: "nowrap" },
  dot: { width: 7, height: 7, borderRadius: "50%", flex: "none" },
  value: { fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text, lineHeight: 1.1, whiteSpace: "nowrap" },
  of: { fontSize: 14, fontWeight: 500, color: C.muted, marginLeft: 1 },
  note: { fontSize: 12, color: C.muted, whiteSpace: "nowrap" },
  meter: { height: 5, background: C.raised, borderRadius: R.chip, overflow: "hidden" },
  fill: { height: "100%", borderRadius: R.chip, transition: "width 300ms" },
  quiet: { display: "flex", gap: 8 },
  quietBtn: { ...ui.chip, padding: "5px 12px" },
  rule: { height: 1, background: C.line },
  credit: { fontSize: 11.5, color: C.muted, textDecoration: "none", lineHeight: 1.4 }
};
