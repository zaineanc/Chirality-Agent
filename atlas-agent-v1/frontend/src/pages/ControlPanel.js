import React, { useState, useEffect } from "react";
import { API, startJob } from "../api/client";
import { ui } from "../styles/theme";
import SectionNav from "../components/layout/SectionNav";
import StatusTiles from "../components/status/StatusTiles";
import ExportsCard from "../components/status/ExportsCard";
import OperatorPicker from "../components/operators/OperatorPicker";
import RunPanel from "../components/run/RunPanel";
import JobCard from "../components/run/JobCard";

// Control panel for the menu in main.py: the same actions, run by the backend one at a time.
// Sections, top to bottom: Overview, Run, Activity (the running or last job), Exports. A finished report opens on
// its own page (pages/ReportPage.js); the status and job state come from App, which shares them with that page.
export default function ControlPanel({ statusState, jobState, reportReady }) {
  const { status, error: statusError } = statusState;
  const { job, setJob, running } = jobState;
  const [email, setEmail] = useState(true);
  const [selected, setSelected] = useState(null);             // chosen operator names; null until loaded
  const [recipientsText, setRecipientsText] = useState(null);  // this run's recipients, comma-separated
  const [startError, setStartError] = useState(null);

  // Each status load: start from the default operators and the recipients in .env (keeping later edits),
  // and pick up a job that is running or has finished
  useEffect(() => {
    if (!status) return;
    setSelected(prev => prev ?? status.report_operators);
    setRecipientsText(prev => prev ?? status.recipients.join(", "));
    if (status.job) setJob(status.job);
  }, [status, setJob]);

  const emailOn = email && !!status?.email_configured;
  const recipients = (recipientsText || "").split(/[\s,;]+/).filter(Boolean);
  const maxOperators = status?.max_operators ?? 2;

  const start = async (kind) => {
    setStartError(null);
    try {
      setJob(await startJob({ kind, email: emailOn, operators: selected, recipients }));
      setTimeout(() => document.getElementById("activity")?.scrollIntoView({ block: "start" }), 50);
    } catch (err) {
      setStartError(err.message);
    }
  };

  const sections = [
    { id: "overview", label: "Overview" },
    { id: "run", label: "Run" },
    job && { id: "activity", label: "Activity", badge: running ? "Running" : job.failures?.length ? `${job.failures.length} failed` : null },
    { id: "exports", label: "Exports" }
  ].filter(Boolean);

  return (
    <>
      <SectionNav sections={sections} />
      <div style={ui.page}>
        {statusError && (
          <div style={ui.alert}>
            Can't reach the backend at {API} ({statusError}). Start it with menu option 2, then refresh.
          </div>
        )}

        <section id="overview"><StatusTiles status={status} selected={selected} /></section>

        <div id="run" style={s.runRow}>
          {status?.target_operators?.length > 0 && selected ? (
            <OperatorPicker operators={status.target_operators} defaults={status.report_operators}
              selected={selected} onChange={setSelected} max={maxOperators} disabled={running} />
          ) : <div />}
          <RunPanel status={status} job={job} running={running} emailOn={emailOn} onEmailChange={setEmail}
            recipientsText={recipientsText} onRecipientsChange={setRecipientsText} recipients={recipients}
            canReport={selected?.length > 0} onStart={start} error={startError} />
        </div>

        {job && <JobCard id="activity" job={job} alertConfigured={!!status?.alert_configured}
          reportReady={reportReady && job.status === "done" && job.result?.report !== undefined} />}

        <ExportsCard id="exports" status={status} />
      </div>
    </>
  );
}

const s = {
  runRow: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(380px, 100%), 1fr))", gap: 16, alignItems: "start" }
};
