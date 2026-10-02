import React, { useState, useEffect, useRef } from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import { sendErrorReport } from "../../api/client";
import { C, ui } from "../../styles/theme";
import { ACTION_TITLES } from "../../constants/actions";
import { elapsed } from "../../utils/format";

// The running or last action: status, elapsed time, failures with their error codes (and the option to email
// the error report) and the live log
export default function JobCard({ job, alertConfigured }) {
  const [now, setNow] = useState(new Date());
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(null);  // a message after trying to email the error report
  const failures = job.failures || [];

  useEffect(() => setSent(null), [job.started_at]);  // a new job: offer the email again

  const emailReport = async () => {
    setSending(true);
    try {
      const res = await sendErrorReport();
      setSent(`Error report emailed to ${res.sent_to}.`);
    } catch (err) {
      setSent(err.message);
    } finally {
      setSending(false);
    }
  };
  const logRef = useRef(null);
  const running = job.status === "running";

  useEffect(() => {  // tick the elapsed timer while the job runs
    if (!running) return;
    const tick = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(tick);
  }, [running]);

  useEffect(() => {  // keep the newest log line in view
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [job.log.length]);

  const pill = (
    <span style={{ ...s.pill, ...(job.status === "failed" ? s.pillFailed : job.status === "done" ? s.pillDone : {}) }}>
      {job.status} · {elapsed(job, now)}
    </span>
  );

  return (
    <Card title={ACTION_TITLES[job.kind] || job.kind} aside={pill}>
      {job.error && <div style={ui.alert}>{job.error_code ? `[${job.error_code}] ` : ""}{job.error}</div>}
      {!running && failures.length > 0 && (
        <div style={ui.warning}>
          <b>{failures.length} failure(s) (a failed data source keeps its previous data):</b>
          <ul style={s.failures}>
            {failures.map((f, i) => <li key={i}><b>{f.code}</b> {f.source}: {f.title}</li>)}
          </ul>
          {alertConfigured && (
            <Button disabled={sending || !!sent} onClick={emailReport}>
              {sending ? "Sending…" : "Email error report"}
            </Button>
          )}
          {sent && <div style={s.sent}>{sent}</div>}
        </div>
      )}
      <pre ref={logRef} style={s.log}>{job.log.join("\n") || "Starting…"}</pre>
    </Card>
  );
}

const s = {
  pill: {
    fontSize: 12, color: C.black, background: C.gold, borderRadius: 2, padding: "2px 10px", fontWeight: 700,
    textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 10
  },
  pillDone: { background: C.green },
  failures: { margin: "6px 0 8px", paddingLeft: 18 },
  sent: { marginTop: 6 },
  pillFailed: { background: C.red },
  log: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.textSoft,
    fontFamily: "Consolas, Menlo, monospace", fontSize: 12, lineHeight: 1.5, padding: 12, margin: 0,
    maxHeight: 260, overflowY: "auto", whiteSpace: "pre-wrap"
  }
};
