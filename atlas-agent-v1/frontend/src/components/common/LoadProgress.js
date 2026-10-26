import React, { useEffect, useState } from "react";
import { C, R } from "../../styles/theme";

// A load in progress: a spinner, what is loading, optional steps (each { label, state: waiting | running | done |
// error }) and a bar (`share` 0–1 fills it; none = a moving bar while the length is unknown). Shown only after
// `delay` ms, so quick loads don't flash. variant "floating" = the app-wide one (a pill at the bottom of the window
// and a thin bar along the top edge); "inline" = placed by its parent (e.g. over the map, in a card).
export default function LoadProgress({ label, steps, share = null, variant = "inline", delay = 300 }) {
  const [shown, setShown] = useState(delay === 0);
  useEffect(() => {
    if (delay === 0) return;
    const t = setTimeout(() => setShown(true), delay);
    return () => clearTimeout(t);
  }, [delay]);
  if (!shown) return null;

  const fill = share == null ? null : Math.max(0.04, Math.min(1, share));
  const bar = (style) => (
    <div style={style} aria-hidden="true">
      {fill == null ? <div className="load-progress-sweep" style={s.sweep} />
        : <div style={{ ...s.fill, width: `${Math.round(fill * 100)}%` }} />}
    </div>
  );
  const pill = (
    <div style={{ ...s.pill, ...(variant === "floating" ? s.floating : {}) }} role="status" aria-live="polite">
      <div style={s.head}>
        <span className="loading-spinner" style={s.spinner} aria-hidden="true" />
        <span style={s.label}>{label}</span>
      </div>
      {steps?.length > 0 && (
        <ul style={s.steps}>
          {steps.map(step => (
            <li key={step.label} style={{ ...s.step, ...(step.state === "waiting" ? s.waiting : {}) }}>
              <Mark state={step.state} />{step.label}
            </li>
          ))}
        </ul>
      )}
      {bar(s.track)}
    </div>
  );
  if (variant !== "floating") return pill;
  return <>{bar(s.edge)}{pill}</>;
}

function Mark({ state }) {
  if (state === "running") return <span className="loading-spinner" style={s.small} aria-hidden="true" />;
  const glyph = state === "done" ? "✓" : state === "error" ? "!" : "•";
  return <span style={{ ...s.mark, color: state === "done" ? C.good : state === "error" ? C.bad : C.muted }}
    aria-hidden="true">{glyph}</span>;
}

const s = {
  pill: { display: "inline-flex", flexDirection: "column", gap: 8, minWidth: 220, maxWidth: "min(520px, calc(100vw - 32px))",
          padding: "10px 14px 12px", background: "rgba(23, 31, 43, 0.96)", border: `1px solid ${C.line}`,
          borderRadius: R.panel, boxShadow: "0 8px 24px rgba(0, 0, 0, 0.35)", color: C.text, fontSize: 13 },
  floating: { position: "fixed", left: "50%", bottom: 20, transform: "translateX(-50%)", zIndex: 60 },
  head: { display: "flex", alignItems: "center", gap: 10 },
  label: { lineHeight: 1.3 },
  spinner: { width: 13, height: 13, flex: "none", borderRadius: "50%", border: `2px solid ${C.raised}`, borderTopColor: C.cyan },
  small: { width: 9, height: 9, flex: "none", borderRadius: "50%", border: `2px solid ${C.raised}`, borderTopColor: C.cyan },
  steps: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexWrap: "wrap", gap: "4px 14px", color: C.textSoft },
  step: { display: "inline-flex", alignItems: "center", gap: 6 },
  waiting: { color: C.muted },
  mark: { fontWeight: 700, width: 11, textAlign: "center" },
  track: { position: "relative", height: 3, borderRadius: R.chip, background: C.raised, overflow: "hidden" },
  edge: { position: "fixed", top: 0, left: 0, right: 0, height: 2, zIndex: 61, overflow: "hidden", pointerEvents: "none" },
  fill: { height: "100%", borderRadius: R.chip, background: C.cyan, transition: "width 400ms ease" },
  sweep: { position: "absolute", top: 0, bottom: 0, width: "35%", borderRadius: R.chip, background: C.cyan }
};
