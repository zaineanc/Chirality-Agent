import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, ChevronRight, RefreshCw } from "lucide-react";
import { startJob } from "../../api/client";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../ui/card";
import { Badge } from "../ui/badge";
import WhatsNewLines from "./WhatsNewLines";
import { ago, rhythm, sourceState, when } from "../../utils/updates";

// The Data sources page's update section (GET /updates): on the left what the last update brought and the history of
// updates, on the right every source's freshness (its state, last change, usual rhythm) with the updates that can be
// started from here: "Update failed and unchecked" (the sources whose last update failed and those never checked,
// `retry`) or the sources ticked. Either starts an update of those sources only (the summaries are rebuilt after it),
// shown in the shared job (Home's activity card too).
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
    <div className="mt-3 rounded-lg border border-solid border-border bg-background/40" aria-label="Update log">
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

export default function UpdatesPanel({ runs, sources, retry = [], loaded, jobState }) {
  const [open, setOpen] = useState(null);
  const [ticked, setTicked] = useState(() => new Set());
  const [error, setError] = useState(null);
  const job = jobState?.job;
  const busy = job?.status === "running";
  const updating = busy && UPDATING.includes(job.kind);
  useEffect(() => { if (!busy) setTicked(new Set()); }, [busy]);  // a finished update clears the ticks
  const [scope, setScope] = useState(null);  // {started_at, text}: which sources the panel's update covers
  const start = keys => {
    setError(null);
    // no keys = every source (the same as Home's Update data and menu 3)
    const text = keys ? keys.map(k => sources.find(x => x.source === k)?.label || k).join(", ") : "Every source";
    startJob({ kind: "update", email: false, sources: keys || null })
      .then(j => { jobState.setJob(j); setScope({ started_at: j.started_at, text }); })
      .catch(e => setError(e.message));
  };
  // the log shows for an update job (started here or on Home); its sources: as picked here, else every source
  const logJob = job && UPDATING.includes(job.kind) ? job : null;
  const logScope = !logJob ? null
    : scope && scope.started_at === logJob.started_at ? scope.text
    : logJob.result?.sources ? logJob.result.sources.map(k => sources.find(x => x.source === k)?.label || k).join(", ")
    : logJob.kind === "update_report" ? "Every source, then the report" : "Every source";
  const tick = key => setTicked(t => { const n = new Set(t); if (n.has(key)) n.delete(key); else n.add(key); return n; });
  const latest = runs[0];
  const overdue = sources.filter(s => s.overdue).length;
  return (
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
      <div className="flex flex-col gap-5">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-3">
              <CardTitle>What's new</CardTitle>
              {latest && <Counts run={latest} />}
            </div>
            <CardDescription>
              {latest ? `Last update finished ${when(latest.finished_at)} (${ago(latest.finished_at)})`
                : loaded ? "No update recorded yet" : "Loading…"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {latest ? <WhatsNewLines lines={latest.lines} />
              : <p className="m-0 text-sm text-muted-foreground">The next Update data run is recorded here.</p>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Update history</CardTitle>
            <CardDescription>The last {Math.min(HISTORY, runs.length) || HISTORY} updates</CardDescription>
          </CardHeader>
          <CardContent className="p-0 pb-2">
            {runs.length === 0 && <p className="m-0 px-5 pb-3 text-sm text-muted-foreground">No updates recorded yet.</p>}
            <ul className="m-0 list-none p-0">
              {runs.slice(0, HISTORY).map(run => (
                <li key={run.run_id} className="border-0 border-t border-solid border-border">
                  <button type="button" aria-expanded={open === run.run_id}
                    onClick={() => setOpen(open === run.run_id ? null : run.run_id)}
                    className="flex w-full cursor-pointer flex-wrap items-center gap-3 border-0 bg-transparent px-5 py-3 text-left text-foreground hover:bg-secondary">
                    {open === run.run_id ? <ChevronDown size={16} aria-hidden="true" /> : <ChevronRight size={16} aria-hidden="true" />}
                    <span className="text-sm font-medium tabular-nums">{when(run.finished_at || run.started_at)}</span>
                    <Counts run={run} />
                    <span className="ml-auto truncate text-xs text-muted-foreground">{run.lines[0]}</span>
                  </button>
                  {open === run.run_id && <WhatsNewLines lines={run.lines} className="px-12 pb-4" />}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between gap-3">
            <CardTitle>Sources</CardTitle>
            {overdue > 0 && <Badge variant="warning">{overdue} overdue</Badge>}
          </div>
          <CardDescription>When each source last changed, against how often it usually does</CardDescription>
          {jobState && (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <button type="button" className={`${button} border-primary bg-primary text-primary-foreground`}
                disabled={busy || !retry.length} onClick={() => start(retry)}
                title={retry.length ? retry.map(k => sources.find(s => s.source === k)?.label || k).join(", ") : undefined}>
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
        </CardHeader>
        <CardContent className="p-0 pb-2">
          <ul className="m-0 list-none p-0">
            {sources.map(s => {
              const state = sourceState(s);
              const on = ticked.has(s.source);
              return (
                <li key={s.source}
                  className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 border-0 border-t border-solid border-border px-5 py-2.5 sm:grid-cols-[auto_minmax(0,1.4fr)_auto_minmax(0,1fr)_minmax(0,1fr)]">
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
        </CardContent>
      </Card>
    </div>
  );
}
