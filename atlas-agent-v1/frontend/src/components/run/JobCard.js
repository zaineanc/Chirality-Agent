import React, { useState, useEffect, useRef } from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import { sendErrorReport } from "../../api/client";
import { C, ui } from "../../styles/theme";
import { ACTION_TITLES } from "../../constants/actions";
import { elapsed } from "../../utils/format";

// The running or last action: status, elapsed time, failures with their error codes (and the option to email
// the error report), and its log: shown while it runs, folded away once it has finished
export default function JobCard({ id, job, alertConfigured, reportReady }) {
  const [now, setNow] = useState(new Date());
  const [showLog, setShowLog] = useState(false);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(null);  // a message after trying to email the error report
  const logRef = useRef(null);
  const running = job.status === "running";
  const failures = job.failures || [];

  useEffect(() => { setSent(null); setShowLog(false); }, [job.started_at]);  // a new job

  useEffect(() => {  // tick the elapsed timer while the job runs
    if (!running) return;
    const tick = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(tick);
  }, [running]);

  useEffect(() => {  // keep the newest log line in view
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [job.log.length, showLog]);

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

  const pill = (
    <span style={{ ...s.pill, ...(job.status === "failed" ? s.pillFailed : job.status === "done" ? s.pillDone : {}) }}>
      {job.status} · {elapsed(job, now)}
    </span>
  );

  return (
    <Card id={id} title={ACTION_TITLES[job.kind] || job.kind} aside={pill}
      info="The running or last action. Only one runs at a time. A data source that fails keeps its previous data and the run carries on; each failure gets an error code (listed in the README).">
      {job.error && <div style={ui.alert}>{job.error_code ? `[${job.error_code}] ` : ""}{job.error}</div>}
      {!running && failures.length > 0 && (
        <div style={s.failures}>
          <div style={s.failTitle}>{failures.length} failure{failures.length > 1 ? "s" : ""} · a failed data source keeps its previous data</div>
          <ul style={s.failList}>
            {failures.map((f, i) => <li key={i}><b style={{ color: C.gold }}>{f.code}</b> {f.source}: {f.title}</li>)}
          </ul>
          {alertConfigured && (
            <Button variant="secondary" disabled={sending || !!sent} onClick={emailReport}>
              {sending ? "Sending…" : "Email error report"}
            </Button>
          )}
          {sent && <div style={{ ...ui.muted, marginTop: 6 }}>{sent}</div>}
        </div>
      )}
      {!running && job.status === "done" && failures.length === 0 && <div style={ui.ok}>Finished without errors.</div>}
      {reportReady && <a href="#/report" style={s.openReport}>Open the report</a>}
      {!running && (
        <button type="button" style={{ ...ui.linkBtn, marginTop: 10 }} onClick={() => setShowLog(v => !v)} aria-expanded={showLog}>
          {showLog ? "▾ Hide log" : "▸ Show log"}
        </button>
      )}
      {(running || showLog) && <pre ref={logRef} style={s.log}>{job.log.join("\n") || "Starting…"}</pre>}
    </Card>
  );
}

const s = {
  pill: {
    fontSize: 12, color: C.black, background: C.gold, borderRadius: 2, padding: "2px 10px", fontWeight: 700,
    textTransform: "uppercase", letterSpacing: "0.04em"
  },
  pillDone: { background: C.green },
  openReport: { ...ui.button, display: "inline-block", marginTop: 12, textDecoration: "none" },
  pillFailed: { background: C.red },
  failures: { background: C.header, border: `1px solid ${C.border}`, borderLeft: `3px solid ${C.gold}`, borderRadius: 2, padding: "10px 12px" },
  failTitle: { fontSize: 14, fontWeight: 700, color: C.text },
  failList: { margin: "6px 0 10px", paddingLeft: 18, fontSize: 13, color: C.textSoft, lineHeight: 1.5 },
  log: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.textSoft,
    fontFamily: "Consolas, Menlo, monospace", fontSize: 12, lineHeight: 1.5, padding: 12, margin: "10px 0 0",
    maxHeight: 280, overflowY: "auto", whiteSpace: "pre-wrap"
  }
};
