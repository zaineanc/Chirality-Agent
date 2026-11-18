import React, { useState, useEffect, useRef } from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import { sendErrorReport } from "../../api/client";
import { C, R, ui, tint } from "../../styles/theme";
import { ACTION_TITLES } from "../../constants/actions";
import { elapsed } from "../../utils/format";
import { Mail, ScrollText } from "lucide-react";
import Icon from "../common/Icon";

// The running or last action: status, elapsed time, failures with their error codes (and the option to email
// the error report), and its log, which fills the card's height. With no action yet, an empty card of the same size.
export default function JobCard({ id, job, alertConfigured, reportReady, style, compact = false }) {
  const [logOpen, setLogOpen] = useState(false);
  const [now, setNow] = useState(new Date());
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(null);  // a message after trying to email the error report
  const logRef = useRef(null);
  const running = job?.status === "running";
  const failures = job?.failures || [];

  useEffect(() => { setSent(null); }, [job?.started_at]);  // a new job

  useEffect(() => {  // tick the elapsed timer while the job runs
    if (!running) return;
    const tick = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(tick);
  }, [running]);

  useEffect(() => {  // keep the newest log line in view
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [job?.log.length]);

  if (!job && compact) return null;
  if (!job) {
    return (
      <Card id={id} title="Activity" style={{ ...s.card, ...style }}>
        <div style={s.empty}>None yet</div>
      </Card>
    );
  }

  const emailReport = async () => {
    setSending(true);
    try {
      const res = await sendErrorReport();
      setSent(`Sent to ${res.sent_to}`);
    } catch (err) {
      setSent(err.message);
    } finally {
      setSending(false);
    }
  };

  let pillStyle = s.pill;  // running: ink
  if (job.status === "failed") pillStyle = { ...s.pill, ...s.pillFailed };
  else if (job.status === "done") pillStyle = { ...s.pill, ...s.pillDone };
  const pill = (
    <span style={pillStyle}>
      {job.status} · {elapsed(job, now)}
    </span>
  );
  let compactStyle = {};
  if (compact) compactStyle = s.compact;
  let codePrefix = "";
  if (job.error_code) codePrefix = `[${job.error_code}] `;
  let emailLabel = "Email errors";
  if (sending) emailLabel = "Sending…";
  let logLabel = "Log";
  if (logOpen) logLabel = "Hide log";
  // compact (Home's panel): the log opens as a fixed-height box instead of filling the card
  let logStyle = s.log;
  if (compact) logStyle = { ...s.log, flex: "none", height: 180, marginTop: 8 };

  return (
    <Card id={id} title={ACTION_TITLES[job.kind] || job.kind} aside={pill}
      style={{ ...s.card, ...compactStyle, ...style }}>
      {job.error && <div style={{ ...ui.alert, marginTop: 0, marginBottom: 10 }}>{codePrefix}{job.error}</div>}
      {!running && failures.length > 0 && (
        <div style={s.failures}>
          <ul style={s.failList}>
            {failures.map((f, i) => <li key={i}><b style={{ color: C.caution }}>{f.code}</b> {f.source}: {f.title}</li>)}
          </ul>
          {alertConfigured && (
            <Button variant="secondary" disabled={sending || !!sent} onClick={emailReport}>
              <Icon as={Mail} />{emailLabel}
            </Button>
          )}
          {sent && <div style={{ ...ui.muted, marginTop: 6 }}>{sent}</div>}
        </div>
      )}
      {compact && !logOpen && <div style={s.lastLine}>{job.log[job.log.length - 1] || "Starting…"}</div>}
      {compact && (
        <button type="button" style={{ ...ui.linkBtn, alignSelf: "flex-start", marginTop: 6 }} onClick={() => setLogOpen(o => !o)}>
          <Icon as={ScrollText} />{logLabel}
        </button>
      )}
      {(!compact || logOpen) && (
        <pre ref={logRef} style={logStyle}>
          {job.log.join("\n") || "Starting…"}
        </pre>
      )}
      {reportReady && <a href="#/report" style={s.openReport}>Open report</a>}
    </Card>
  );
}

const s = {
  card: { display: "flex", flexDirection: "column" },
  compact: { background: "transparent", padding: 0, borderRadius: 0 },
  lastLine: { fontSize: 12, color: C.muted, fontFamily: "Consolas, Menlo, monospace", overflow: "hidden", textOverflow: "ellipsis",
              whiteSpace: "nowrap" },
  empty: { flex: 1, display: "flex", alignItems: "center", justifyContent: "center", minHeight: 120, ...ui.muted },
  pill: { fontSize: 12, color: C.onInk, background: C.text, borderRadius: 4, padding: "2px 10px", fontWeight: 600 },
  pillDone: { background: C.good },
  pillFailed: { background: C.bad },
  openReport: { ...ui.button, alignSelf: "flex-start", marginTop: 14, textDecoration: "none" },
  failures: { background: C.cautionTint, border: `1px solid ${tint(C.caution, 45)}`, borderRadius: R.control,
              padding: "10px 12px", marginBottom: 10 },
  failList: { margin: "0 0 10px", paddingLeft: 18, fontSize: 13, color: C.textSoft, lineHeight: 1.5 },
  // The log takes the card's remaining height (the card is as tall as the report card beside it)
  log: {
    flex: "1 1 160px", minHeight: 160, background: C.bg, borderRadius: 6, color: C.textSoft,
    fontFamily: "Consolas, Menlo, monospace", fontSize: 12, lineHeight: 1.5, padding: 12, margin: 0,
    overflowY: "auto", overflowX: "hidden", whiteSpace: "pre-wrap", overflowWrap: "anywhere"  // long URLs wrap too
  }
};
