import React, { useState, useEffect, useRef } from "react";
import Card from "../common/Card";
import { C, ui } from "../../styles/theme";
import { ACTION_TITLES } from "../../constants/actions";
import { elapsed } from "../../utils/format";

// The running or last action: status, elapsed time, failed sources and the live log
export default function JobCard({ job }) {
  const [now, setNow] = useState(new Date());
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
      {job.error && <div style={ui.alert}>{job.error}</div>}
      {job.result?.failed?.length > 0 && (
        <div style={ui.warning}>These sources failed and kept their previous data: {job.result.failed.join(", ")}</div>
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
  pillFailed: { background: C.red },
  log: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.textSoft,
    fontFamily: "Consolas, Menlo, monospace", fontSize: 12, lineHeight: 1.5, padding: 12, margin: 0,
    maxHeight: 260, overflowY: "auto", whiteSpace: "pre-wrap"
  }
};
