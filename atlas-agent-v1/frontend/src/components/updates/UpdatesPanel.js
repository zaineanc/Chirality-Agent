import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, ChevronRight, RefreshCw } from "lucide-react";
import { startJob } from "../../api/client";
import { Badge } from "../ui/badge";
import WhatsNewLines from "./WhatsNewLines";
import { ago, rhythm, sourceState, when } from "../../utils/updates";

// The Sources page's two update sections (GET /updates). UpdateHistory: what the last update brought and the updates
// before it. UpdateSources: every source's freshness (its state, last change, usual rhythm) with the updates that can be
// started from here: "Update failed and unchecked" (the sources whose last update failed and those never checked,
// `retry`), the sources ticked, or all. Each starts an update of those sources only (the summaries are rebuilt after
// it), shown in the shared job (Home's activity card too) and in the log under the buttons.
const HISTORY = 10;

function Counts({ run }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      {run.changed > 0 && <Badge variant="success">{run.changed} updated</Badge>}
      {run.failed > 0 && <Badge variant="destructive">{run.failed} failed</Badge>}
      {!run.changed && !run.failed && <Badge variant="secondary">No changes</Badge>}
    </span>
  );
}

const UPDATING = ["update", "update_report"];
const button = "inline-flex items-center gap-1.5 rounded-lg border border-solid px-3 py-1.5 text-sm font-medium " +
  "cursor-pointer disabled:cursor-not-allowed disabled:opacity-45";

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
    : failed ? { label: job.status === "failed" ? "Stopped" : `Finished with ${job.failures.length} failure${job.failures.length > 1 ? "s" : ""}`, variant: "destructive" }
    : { label: "Finished", variant: "success" };
  return (
    <div className="rounded-lg border border-solid border-border bg-background/40" aria-label="Update log">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
        <Badge variant={state.variant}>{state.label}</Badge>
        <span className="text-xs text-muted-foreground tabular-nums">
          Started {clock(job.started_at)}
          {running ? ` · running for ${duration((now - started) / 1000)}`
            : ` · took ${duration((ended - started) / 1000)} · finished ${clock(job.finished_at)}`}
        </span>
        <span className="truncate text-xs text-muted-foreground" title={scope}>{scope}</span>
        <button type="button" aria-expanded={open} onClick={() => setOpen(o => !o)}
          className="ml-auto cursor-pointer border-0 bg-transparent p-0 text-xs text-[#7fd3de]">
          {open ? "Hide log" : "Show log"}
        </button>
      </div>
      {open && (
        <pre ref={box} className="m-0 max-h-56 overflow-auto whitespace-pre-wrap break-words border-0 border-t border-solid border-border px-3 py-2 font-mono text-[11.5px] leading-relaxed text-muted-foreground">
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
    <div className="flex flex-col gap-4">
      <section aria-label="What's new" className="rounded-lg border border-solid border-border px-4 py-3">
        <div className="mb-1 flex flex-wrap items-center gap-3">
          <span className="text-sm font-semibold text-foreground">What's new</span>
          {latest && <Counts run={latest} />}
          <span className="ml-auto text-xs text-muted-foreground">
            {latest ? `Finished ${when(latest.finished_at)} (${ago(latest.finished_at)})` : loaded ? "No update recorded yet" : "Loading…"}
          </span>
        </div>
        {latest && <WhatsNewLines lines={latest.lines} />}
      </section>
      <ul className="m-0 list-none p-0" aria-label="Update history">
        {runs.slice(0, HISTORY).map(run => (
          <li key={run.run_id} className="border-0 border-t border-solid border-border">
            <button type="button" aria-expanded={open === run.run_id}
              onClick={() => setOpen(open === run.run_id ? null : run.run_id)}
              className="flex w-full cursor-pointer flex-wrap items-center gap-3 border-0 bg-transparent px-2 py-2.5 text-left text-foreground hover:bg-secondary">
              {open === run.run_id ? <ChevronDown size={16} aria-hidden="true" /> : <ChevronRight size={16} aria-hidden="true" />}
              <span className="text-sm font-medium tabular-nums">{when(run.finished_at || run.started_at)}</span>
              <Counts run={run} />
              <span className="ml-auto truncate text-xs text-muted-foreground">{run.lines[0]}</span>
            </button>
            {open === run.run_id && <WhatsNewLines lines={run.lines} className="px-10 pb-3" />}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function UpdateSources({ sources, retry = [], jobState }) {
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
    const text = keys ? keys.map(label).join(", ") : "Every source";
    startJob({ kind: "update", email: false, sources: keys || null })
      .then(j => { jobState.setJob(j); setScope({ started_at: j.started_at, text }); })
      .catch(e => setError(e.message));
  };
  // the log shows for an update job (started here or on Home); its sources: as picked here, else every source
  const logJob = job && UPDATING.includes(job.kind) ? job : null;
  const logScope = !logJob ? null
    : scope && scope.started_at === logJob.started_at ? scope.text
    : logJob.result?.sources ? logJob.result.sources.map(label).join(", ")
    : logJob.kind === "update_report" ? "Every source, then the report" : "Every source";
  const tick = key => setTicked(t => { const n = new Set(t); if (n.has(key)) n.delete(key); else n.add(key); return n; });
  return (
    <div className="flex flex-col gap-3">
      {jobState && (
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={`${button} border-primary bg-primary text-primary-foreground`}
            disabled={busy || !retry.length} onClick={() => start(retry)}
            title={retry.length ? retry.map(label).join(", ") : undefined}>
            <RefreshCw size={14} aria-hidden="true" />Update failed and unchecked ({retry.length})
          </button>
          <button type="button" className={`${button} border-border bg-secondary text-foreground`}
            disabled={busy || !ticked.size} onClick={() => start(sources.filter(s => ticked.has(s.source)).map(s => s.source))}>
            <RefreshCw size={14} aria-hidden="true" />Update selected ({ticked.size})
          </button>
          <button type="button" className={`${button} border-border bg-secondary text-foreground`}
            disabled={busy} onClick={() => start(null)}>
            <RefreshCw size={14} aria-hidden="true" />Update all
          </button>
          {ticked.size > 0 && !busy && (
            <button type="button" className="cursor-pointer border-0 bg-transparent p-1 text-sm text-[#7fd3de]"
              onClick={() => setTicked(new Set())}>Clear selection</button>
          )}
          {busy && (
            <span className="text-sm text-muted-foreground" role="status">
              {updating ? "Updating…" : "Another action is running"}
            </span>
          )}
          {error && <span className="text-sm text-destructive" role="alert">{error}</span>}
        </div>
      )}
      {logJob && <UpdateLog job={logJob} scope={logScope} />}
      <ul className="m-0 list-none p-0" aria-label="Sources">
        {sources.map(s => {
          const state = sourceState(s);
          const on = ticked.has(s.source);
          return (
            <li key={s.source}
              className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 border-0 border-t border-solid border-border px-2 py-2 sm:grid-cols-[auto_minmax(0,1.4fr)_auto_minmax(0,1fr)_minmax(0,1fr)]">
              <button type="button" role="checkbox" aria-checked={on} aria-label={`Update ${s.label}`} disabled={busy || !jobState}
                onClick={() => tick(s.source)}
                className={`flex h-4 w-4 cursor-pointer items-center justify-center rounded border-[1.5px] border-solid p-0 disabled:cursor-not-allowed disabled:opacity-45 ${on ? "border-accent bg-accent text-background" : "border-muted-foreground bg-transparent"}`}>
                {on && <Check size={11} strokeWidth={3} aria-hidden="true" />}
              </button>
              <span className="truncate text-sm font-medium text-foreground" title={s.label}>{s.label}</span>
              <Badge variant={state.variant} className="justify-self-end sm:justify-self-start">{state.label}</Badge>
              <span className="col-start-2 text-xs text-muted-foreground sm:col-start-auto" title={s.last_changed ? when(s.last_changed) : undefined}>
                Changed {ago(s.last_changed)}
              </span>
              <span className="text-xs text-muted-foreground">Usually {rhythm(s.expected_days)}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
