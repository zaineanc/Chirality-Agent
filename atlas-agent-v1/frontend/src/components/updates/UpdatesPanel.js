import React, { useEffect, useRef, useState } from "react";
import useAccount, { isAdmin } from "../../hooks/useAccount";
import { Check, ChevronDown, ChevronRight, RefreshCw } from "lucide-react";
import { startJob } from "../../api/client";
import Badge from "../common/Badge";
import WhatsNewLines from "./WhatsNewLines";
import { ago, rhythm, sourceState, when } from "../../utils/updates";
import { C, FONT, R } from "../../styles/theme";

// The Sources page's two update sections (GET /updates). UpdateHistory: what the last update brought and the updates
// before it. UpdateSources: every source's freshness (its state, last change, usual rhythm) with the updates that can be
// started from here: "Update failed and unchecked" (the sources whose last update failed and those never checked,
// `retry`), the sources ticked, or all. Each starts an update of those sources only (the summaries are rebuilt after
// it), shown in the shared job (Home's activity card too) and in the log under the buttons.
const HISTORY = 10;

function Counts({ run }) {
  return (
    <span style={st.counts}>
      {run.changed > 0 && <Badge variant="success">{run.changed} updated</Badge>}
      {run.failed > 0 && <Badge variant="destructive">{run.failed} failed</Badge>}
      {!run.changed && !run.failed && <Badge variant="secondary">No changes</Badge>}
    </span>
  );
}

const UPDATING = ["update", "update_report"];
// an action button: gold (the main one) or quiet, faded when it can't be used
const button = (main, disabled) => ({ ...st.button, ...(main ? st.buttonMain : st.buttonQuiet), ...(disabled ? st.disabled : {}) });

// "2 min 05 s" from seconds
function duration(seconds) {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m} min ${String(s % 60).padStart(2, "0")} s` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}
const clock = iso => new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" });

// The update started from here (or the panel's last one): its state, when it started, how long it has run or took, which
// sources it covers, and its log (what the update prints), kept scrolled to the newest line while it runs
function UpdateLog({ job, scope }) {
  const [now, setNow] = useState(() => Date.now());
  const [open, setOpen] = useState(true);
  const box = useRef(null);
  const running = job.status === "running";
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [running]);
  useEffect(() => {
    if (running && open && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [job.log.length, running, open]);
  const started = new Date(job.started_at).getTime();
  const ended = job.finished_at ? new Date(job.finished_at).getTime() : now;
  const failed = job.status === "failed" || (job.failures || []).length > 0;
  const state = running ? { label: "Running", variant: "accent" }
    : failed ? { label: job.status === "failed" ? "Stopped" : `${job.failures.length} failed`, variant: "destructive" }
    : { label: "Finished", variant: "success" };
  return (
    <div style={st.log} aria-label="Update log">
      <div style={st.logHead}>
        <Badge variant={state.variant}>{state.label}</Badge>
        <span style={{ ...st.small, fontVariantNumeric: "tabular-nums" }}>
          Started {clock(job.started_at)}
          {running ? ` · running for ${duration((now - started) / 1000)}`
            : ` · took ${duration((ended - started) / 1000)} · finished ${clock(job.finished_at)}`}
        </span>
        <span style={{ ...st.small, ...st.truncate }} title={scope}>{scope}</span>
        <button type="button" aria-expanded={open} onClick={() => setOpen(o => !o)}
          style={{ ...st.link, fontSize: 12, marginLeft: "auto" }}>
          {open ? "Hide log" : "Log"}
        </button>
      </div>
      {open && (
        <pre ref={box} style={st.logText}>
          {job.log.join("\n") || "Starting…"}
        </pre>
      )}
    </div>
  );
}

export function UpdateHistory({ runs, loaded }) {
  const [open, setOpen] = useState(null);
  const latest = runs[0];
  return (
    <div style={{ ...st.column, gap: 16 }}>
      <section aria-label="What's new" style={st.news}>
        <div style={st.newsHead}>
          <span style={{ fontSize: 14, fontWeight: 600, color: C.text }}>What's new</span>
          {latest && <Counts run={latest} />}
          <span style={{ ...st.small, marginLeft: "auto" }}>
            {latest ? `Finished ${when(latest.finished_at)} (${ago(latest.finished_at)})` : loaded ? "No update yet" : "Loading…"}
          </span>
        </div>
        {latest && <WhatsNewLines lines={latest.lines} />}
      </section>
      <ul style={st.list} aria-label="Update history">
        {runs.slice(0, HISTORY).map(run => (
          <li key={run.run_id} style={st.rule}>
            <button type="button" aria-expanded={open === run.run_id}
              onClick={() => setOpen(open === run.run_id ? null : run.run_id)}
              className="history-row" style={st.historyRow}>
              {open === run.run_id ? <ChevronDown size={16} aria-hidden="true" /> : <ChevronRight size={16} aria-hidden="true" />}
              <span style={{ fontSize: 14, fontWeight: 500, fontVariantNumeric: "tabular-nums" }}>{when(run.finished_at || run.started_at)}</span>
              <Counts run={run} />
              <span style={{ ...st.small, ...st.truncate, marginLeft: "auto" }}>{run.lines[0]}</span>
            </button>
            {open === run.run_id && <WhatsNewLines lines={run.lines} style={{ padding: "0 40px 12px" }} />}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function UpdateSources({ sources, retry = [], jobState: given }) {
  const jobState = isAdmin(useAccount()) ? given : null;   // updates are the admin's (mock sign-in): a member only reads
  const [ticked, setTicked] = useState(() => new Set());
  const [error, setError] = useState(null);
  const job = jobState?.job;
  const busy = job?.status === "running";
  const updating = busy && UPDATING.includes(job.kind);
  useEffect(() => { if (!busy) setTicked(new Set()); }, [busy]);  // a finished update clears the ticks
  const [scope, setScope] = useState(null);  // {started_at, text}: which sources the panel's update covers
  const label = k => sources.find(x => x.source === k)?.label || k;
  const start = keys => {
    setError(null);
    // no keys = every source (the same as Home's Update data and menu 3)
    const text = keys ? keys.map(label).join(", ") : "All sources";
    startJob({ kind: "update", email: false, sources: keys || null })
      .then(j => { jobState.setJob(j); setScope({ started_at: j.started_at, text }); })
      .catch(e => setError(e.message));
  };
  // the log shows for an update job (started here or on Home); its sources: as picked here, else every source
  const logJob = job && UPDATING.includes(job.kind) ? job : null;
  const logScope = !logJob ? null
    : scope && scope.started_at === logJob.started_at ? scope.text
    : logJob.result?.sources ? logJob.result.sources.map(label).join(", ")
    : logJob.kind === "update_report" ? "All sources + report" : "All sources";
  const tick = key => setTicked(t => { const n = new Set(t); if (n.has(key)) n.delete(key); else n.add(key); return n; });
  return (
    <div style={{ ...st.column, gap: 12 }}>
      {jobState && (
        <div style={st.actions}>
          <button type="button" style={button(true, busy || !retry.length)}
            disabled={busy || !retry.length} onClick={() => start(retry)}
            title={retry.length ? retry.map(label).join(", ") : undefined}>
            <RefreshCw size={14} aria-hidden="true" />Update failed/unchecked ({retry.length})
          </button>
          <button type="button" style={button(false, busy || !ticked.size)}
            disabled={busy || !ticked.size} onClick={() => start(sources.filter(s => ticked.has(s.source)).map(s => s.source))}>
            <RefreshCw size={14} aria-hidden="true" />Update selected ({ticked.size})
          </button>
          <button type="button" style={button(false, busy)}
            disabled={busy} onClick={() => start(null)}>
            <RefreshCw size={14} aria-hidden="true" />Update all
          </button>
          {ticked.size > 0 && !busy && (
            <button type="button" style={{ ...st.link, fontSize: 14, padding: 4 }}
              onClick={() => setTicked(new Set())}>Clear</button>
          )}
          {busy && (
            <span style={{ fontSize: 14, color: C.muted }} role="status">
              {updating ? "Updating…" : "Busy"}
            </span>
          )}
          {error && <span style={{ fontSize: 14, color: C.bad }} role="alert">{error}</span>}
        </div>
      )}
      {logJob && <UpdateLog job={logJob} scope={logScope} />}
      <ul style={st.list} aria-label="Sources">
        {sources.map(s => {
          const state = sourceState(s);
          const on = ticked.has(s.source);
          const off = busy || !jobState;
          return (
            <li key={s.source} className="source-row" style={st.rule}>
              <button type="button" role="checkbox" aria-checked={on} aria-label={`Update ${s.label}`} disabled={off}
                onClick={() => tick(s.source)}
                style={{ ...st.tick, ...(on ? st.tickOn : {}), ...(off ? st.disabled : {}) }}>
                {on && <Check size={11} strokeWidth={3} aria-hidden="true" />}
              </button>
              <span style={{ ...st.truncate, fontSize: 14, fontWeight: 500, color: C.text }} title={s.label}>{s.label}</span>
              <span style={{ justifySelf: "start" }}><Badge variant={state.variant}>{state.label}</Badge></span>
              <span className="source-changed" style={st.small} title={s.last_changed ? when(s.last_changed) : undefined}>
                Changed {ago(s.last_changed)}
              </span>
              <span style={st.small}>Usually {rhythm(s.expected_days)}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

const st = {
  counts: { display: "flex", flexWrap: "wrap", gap: 6 },
  column: { display: "flex", flexDirection: "column" },
  small: { fontSize: 12, color: C.muted },
  truncate: { minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  link: { background: "none", border: 0, padding: 0, color: C.cyanText, fontFamily: FONT, cursor: "pointer" },
  button: { display: "inline-flex", alignItems: "center", gap: 6, borderRadius: R.control, border: "1px solid",
            padding: "6px 12px", fontFamily: FONT, fontSize: 14, fontWeight: 500, cursor: "pointer" },
  buttonMain: { background: C.gold, borderColor: C.gold, color: C.ink },
  buttonQuiet: { background: C.raised, borderColor: C.line, color: C.text },
  disabled: { opacity: 0.45, cursor: "not-allowed" },
  actions: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 },
  log: { borderRadius: R.panel, border: `1px solid ${C.line}`, background: "rgba(18, 24, 33, 0.4)" },
  logHead: { display: "flex", flexWrap: "wrap", alignItems: "center", columnGap: 12, rowGap: 4, padding: "8px 12px" },
  logText: { margin: 0, maxHeight: 224, overflow: "auto", whiteSpace: "pre-wrap", overflowWrap: "anywhere",
             borderTop: `1px solid ${C.line}`, padding: "8px 12px", fontFamily: "Consolas, 'Courier New', monospace",
             fontSize: 11.5, lineHeight: 1.6, color: C.muted },
  news: { borderRadius: R.panel, border: `1px solid ${C.line}`, padding: "12px 16px" },
  newsHead: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12, marginBottom: 4 },
  list: { margin: 0, padding: 0, listStyle: "none" },
  rule: { borderTop: `1px solid ${C.line}` },
  historyRow: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12, width: "100%", border: 0,
                background: "transparent", padding: "10px 8px", textAlign: "left", color: C.text, fontFamily: FONT,
                cursor: "pointer" },
  tick: { display: "flex", alignItems: "center", justifyContent: "center", width: 16, height: 16, padding: 0,
          borderRadius: 4, border: `1.5px solid ${C.muted}`, background: "transparent", color: C.bg, cursor: "pointer" },
  tickOn: { borderColor: C.cyan, background: C.cyan }
};
