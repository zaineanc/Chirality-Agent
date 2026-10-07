import React, { useState, useEffect } from "react";
import { API, startJob } from "../api/client";
import { ui } from "../styles/theme";
import StatusBand from "../components/status/StatusBand";
import ExportsCard from "../components/status/ExportsCard";
import ReportComposer from "../components/run/ReportComposer";
import JobCard from "../components/run/JobCard";

// Control panel for the menu in main.py: the same actions, run by the backend one at a time.
// Top to bottom: the status band (data freshness with Update data, free requests, the dataset), the next report
// (operators, delivery, write) beside the running or last action, then the exports. A finished report opens on its own
// page (pages/ReportPage.js); the status and job state come from App, which shares them with that page.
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

  return (
    <>
      <div style={ui.page}>
        {statusError && (
          <div style={ui.alert}>
            Can't reach the backend at {API} ({statusError}). Start it with menu option 2, then refresh.
          </div>
        )}

        <section id="overview">
          <StatusBand status={status} running={running} job={job} onUpdate={() => start("update")} />
        </section>
        {startError && !selected && <div style={ui.alert}>{startError}</div>}

        <div style={job ? s.mainWithJob : undefined}>
          {status?.target_operators?.length > 0 && selected ? (
            <ReportComposer id="report" operators={status.target_operators} defaults={status.report_operators}
              selected={selected} onChange={setSelected} max={maxOperators} running={running} job={job} status={status}
              emailOn={emailOn} onEmailChange={setEmail} recipientsText={recipientsText} onRecipientsChange={setRecipientsText}
              recipients={recipients} onStart={start} error={startError} />
          ) : status && (
            <div id="report" style={ui.card}><div style={ui.muted}>No target list yet: add business_context/target_operators.csv
              (see its README) to pick operators for a report.</div></div>
          )}
          {job && <JobCard id="activity" job={job} alertConfigured={!!status?.alert_configured}
            reportReady={reportReady && job.status === "done" && job.result?.report !== undefined} />}
        </div>

        <ExportsCard id="exports" status={status} />
      </div>
    </>
  );
}

const s = {
  // The report beside the running or last action on a wide screen; stacked on a phone
  mainWithJob: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(460px, 100%), 1fr))", gap: 16, alignItems: "start" }
};
