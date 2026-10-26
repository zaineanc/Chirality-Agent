import React, { useEffect, useState } from "react";
import { C, FONT_DISPLAY, R } from "../../styles/theme";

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
  const running = steps.some(s => s.state === "running") ? 0.5 : 0;
  const share = phase === "starting" || !steps.length ? 0.04 : (finished + running) / steps.length;
  const seconds = Math.round((warmup?.elapsed ?? waited / 1000) || 0);

  return (
    <div className={`loading-screen${ready ? " loading-done" : ""}`} style={s.screen} role="status" aria-live="polite"
      aria-label={ready ? "Atlas is ready" : "Atlas is starting"}>
      {phase !== "checking" && (
        <div style={s.box}>
          <div style={s.brand}>
            <span style={s.logo}>ATLAS</span>
            <span style={s.tagline}>by Chirality</span>
          </div>
          <div style={s.track} aria-hidden="true"><div style={{ ...s.bar, width: `${Math.round(share * 100)}%` }} /></div>
          {phase === "starting" ? (
            <div style={s.line}>
              {waited > SLOW_START ? "The backend isn't answering on port 8000: start it with python main.py, option 2."
                : "Starting the backend…"}
            </div>
          ) : (
            <ul style={s.steps}>
              {steps.map(step => (
                <li key={step.key} style={s.step}>
                  <Mark state={step.state} />
                  <span style={{ ...s.label, ...(step.state === "waiting" ? { color: C.muted } : {}) }}>
                    {step.state === "running" ? `Preparing ${step.label.toLowerCase()}` : step.label}
                    {step.state === "error" ? " (no data yet)" : ""}
                  </span>
                  <span style={s.time}>{step.seconds != null ? `${step.seconds.toFixed(1)} s` : ""}</span>
                </li>
              ))}
            </ul>
          )}
          <div style={s.elapsed}>{seconds} s</div>
        </div>
      )}
    </div>
  );
}

function Mark({ state }) {
  if (state === "running") return <span className="loading-spinner" style={s.spinner} aria-hidden="true" />;
  const glyph = state === "done" ? "✓" : state === "error" ? "!" : "•";
  const color = state === "done" ? C.good : state === "error" ? C.bad : C.muted;
  return <span style={{ ...s.mark, color }} aria-hidden="true">{glyph}</span>;
}

const s = {
  screen: { position: "fixed", inset: 0, zIndex: 100, background: C.bg, display: "flex", alignItems: "center",
            justifyContent: "center", padding: 24 },
  box: { width: "min(360px, 100%)", display: "flex", flexDirection: "column", gap: 18 },
  brand: { display: "flex", alignItems: "baseline", gap: 10 },
  logo: { fontFamily: FONT_DISPLAY, fontWeight: 700, fontSize: 44, color: C.gold, letterSpacing: "0.06em", lineHeight: 1 },
  tagline: { fontSize: 15, color: C.muted },
  track: { height: 4, borderRadius: R.chip, background: C.raised, overflow: "hidden" },
  bar: { height: "100%", borderRadius: R.chip, background: C.cyan, transition: "width 400ms ease" },
  line: { fontSize: 14, color: C.textSoft, lineHeight: 1.5 },
  steps: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 },
  step: { display: "flex", alignItems: "center", gap: 10, fontSize: 14 },
  mark: { width: 16, textAlign: "center", fontWeight: 700, flex: "none" },
  spinner: { width: 12, height: 12, margin: "0 2px", flex: "none", borderRadius: "50%", border: `2px solid ${C.raised}`,
             borderTopColor: C.cyan },
  label: { flex: 1, color: C.text },
  time: { color: C.muted, fontVariantNumeric: "tabular-nums", fontSize: 13 },
  elapsed: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" }
};
