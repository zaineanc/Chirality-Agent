import React, { useState, useEffect } from "react";
import useStatus from "../hooks/useStatus";
import useJob from "../hooks/useJob";
import { API, startJob } from "../api/client";
import { ui } from "../styles/theme";
import DataCard from "../components/status/DataCard";
import RequestsCard from "../components/status/RequestsCard";
import NextReportCard from "../components/status/NextReportCard";
import SummaryCard from "../components/status/SummaryCard";
import OperatorPicker from "../components/operators/OperatorPicker";
import RunPanel from "../components/run/RunPanel";
import JobCard from "../components/run/JobCard";
import ReportCard from "../components/report/ReportCard";

// Control panel for the menu in main.py: the same actions, run by the backend one at a time
export default function ControlPanel() {
  const { status, error: statusError, reload } = useStatus();
  const { job, setJob, running } = useJob(reload);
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
    } catch (err) {
      setStartError(err.message);
    }
  };

  return (
    <div style={ui.page}>
      {statusError && (
        <div style={ui.alert}>
          Can't reach the backend at {API} ({statusError}). Start it with menu option 2, then refresh.
        </div>
      )}

      <div style={s.cardRow}>
        <DataCard status={status} />
        <RequestsCard status={status} />
        <NextReportCard status={status} selected={selected} />
        <SummaryCard status={status} />
      </div>

      {status?.target_operators?.length > 0 && selected && (
        <OperatorPicker operators={status.target_operators} defaults={status.report_operators}
          selected={selected} onChange={setSelected} max={maxOperators} disabled={running} />
      )}

      <RunPanel status={status} job={job} running={running} emailOn={emailOn} onEmailChange={setEmail}
        recipientsText={recipientsText} onRecipientsChange={setRecipientsText} recipients={recipients}
        canReport={selected?.length > 0} onStart={start} error={startError} />

      {job && <JobCard job={job} alertConfigured={!!status?.alert_configured} />}

      {/* Keyed by the job, so a new report starts with its sources collapsed */}
      {job?.status === "done" && job.result?.report !== undefined &&
        <ReportCard key={job.started_at} result={job.result} />}
    </div>
  );
}

const s = {
  cardRow: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16 }
};
