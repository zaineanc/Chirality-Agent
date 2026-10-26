import React, { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../ui/card";
import { Badge } from "../ui/badge";
import WhatsNewLines from "./WhatsNewLines";
import { ago, rhythm, sourceState, when } from "../../utils/updates";

// The Data sources page's update section (GET /updates): on the left what the last update brought and the history of
// updates, on the right every source's freshness (its state, last change, usual rhythm).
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

export default function UpdatesPanel({ runs, sources, loaded }) {
  const [open, setOpen] = useState(null);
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
        </CardHeader>
        <CardContent className="p-0 pb-2">
          <ul className="m-0 list-none p-0">
            {sources.map(s => {
              const state = sourceState(s);
              return (
                <li key={s.source}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 border-0 border-t border-solid border-border px-5 py-2.5 sm:grid-cols-[minmax(0,1.4fr)_auto_minmax(0,1fr)_minmax(0,1fr)]">
                  <span className="truncate text-sm font-medium text-foreground" title={s.label}>{s.label}</span>
                  <Badge variant={state.variant} className="justify-self-end sm:justify-self-start">{state.label}</Badge>
                  <span className="text-xs text-muted-foreground" title={s.last_changed ? when(s.last_changed) : undefined}>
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
