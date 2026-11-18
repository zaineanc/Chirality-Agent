import React, { useEffect, useState } from "react";
import { C, R } from "../../styles/theme";
import Logo from "../common/Logo";

// The loading screen over the app while the backend starts and prepares the pages' data (useWarmup): the wordmark, a
// progress bar and each step with its state and time. The app loads behind it and is shown (a short fade) once every
// step has finished. While the first answer is pending ("checking") only the background shows, so a refresh of an
// already-warm app doesn't flash it.
const SLOW_START = 60_000;  // ms without an answer: say how to start the backend

export default function LoadingScreen({ phase, warmup, waited, first }) {
  const [gone, setGone] = useState(false);
  const ready = phase === "ready" || phase === "refreshing";  // a refresh after an update: the app stays (LoadProgress)
  useEffect(() => {
    if (!ready) return;
    const t = setTimeout(() => setGone(true), 320);
    return () => clearTimeout(t);
  }, [ready]);
  if (gone || (ready && first)) return null;  // already warm on the first answer (a refresh): no screen

  const steps = warmup?.steps || [];
  const finished = steps.filter(s => s.state === "done" || s.state === "error").length;
  let running = 0;  // a step under way counts as half done
  if (steps.some(s => s.state === "running")) running = 0.5;
  // a sliver while the backend isn't answering yet (or has no steps to show)
  let share = 0.04;
  if (phase !== "starting" && steps.length) share = (finished + running) / steps.length;
  const seconds = Math.round((warmup?.elapsed ?? waited / 1000) || 0);

  let screenClass = "loading-screen", screenLabel = "Atlas is starting";
  if (ready) {
    screenClass = "loading-screen loading-done";  // fades out
    screenLabel = "Atlas is ready";
  }
  // no answer yet: a line (how to start the backend once it's slow); then the warm-up's steps
  let body;
  if (phase === "starting") {
    let message = "Starting…";
    if (waited > SLOW_START) message = "No backend on :8000. Run python main.py, option 2.";
    body = <div style={s.line}>{message}</div>;
  } else {
    body = <ul style={s.steps}>{steps.map(step => <StepRow key={step.key} step={step} />)}</ul>;
  }

  return (
    <div className={screenClass} style={s.screen} role="status" aria-live="polite"
      aria-label={screenLabel}>
      {phase !== "checking" && (
        <div style={s.box}>
          <div style={s.brand}><Logo size={46} fontSize={40} byline /></div>
          <div style={s.track} aria-hidden="true"><div style={{ ...s.bar, width: `${Math.round(share * 100)}%` }} /></div>
          {body}
          <div style={s.elapsed}>{seconds} s</div>
        </div>
      )}
    </div>
  );
}

// One warm-up step: its mark, what it prepares and how long it took
function StepRow({ step }) {
  let labelStyle = s.label;
  if (step.state === "waiting") labelStyle = { ...s.label, color: C.muted };
  let text = step.label;
  if (step.state === "running") text = `Preparing ${step.label.toLowerCase()}`;
  let note = "";
  if (step.state === "error") note = " (no data yet)";
  let time = "";
  if (step.seconds != null) time = `${step.seconds.toFixed(1)} s`;
  return (
    <li style={s.step}>
      <Mark state={step.state} />
      <span style={labelStyle}>
        {text}
        {note}
      </span>
      <span style={s.time}>{time}</span>
    </li>
  );
}

function Mark({ state }) {
  if (state === "running") return <span className="loading-spinner" style={s.spinner} aria-hidden="true" />;
  let glyph = "•", color = C.muted;  // waiting
  if (state === "done") {
    glyph = "✓";
    color = C.good;
  } else if (state === "error") {
    glyph = "!";
    color = C.bad;
  }
  return <span style={{ ...s.mark, color }} aria-hidden="true">{glyph}</span>;
}

const s = {
  screen: { position: "fixed", inset: 0, zIndex: 100, background: C.bg, display: "flex", alignItems: "center",
            justifyContent: "center", padding: 24 },
  box: { width: "min(360px, 100%)", display: "flex", flexDirection: "column", gap: 18 },
  brand: { display: "flex", alignItems: "baseline", gap: 10 },
  track: { height: 4, borderRadius: R.chip, background: C.raised, overflow: "hidden" },
  bar: { height: "100%", borderRadius: R.chip, background: C.textSoft, transition: "width 400ms ease" },
  line: { fontSize: 14, color: C.textSoft, lineHeight: 1.5 },
  steps: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 },
  step: { display: "flex", alignItems: "center", gap: 10, fontSize: 14 },
  mark: { width: 16, textAlign: "center", fontWeight: 700, flex: "none" },
  spinner: { width: 12, height: 12, margin: "0 2px", flex: "none", borderRadius: "50%", border: `2px solid ${C.raised}`,
             borderTopColor: C.textSoft },
  label: { flex: 1, color: C.text },
  time: { color: C.muted, fontVariantNumeric: "tabular-nums", fontSize: 13 },
  elapsed: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" }
};
