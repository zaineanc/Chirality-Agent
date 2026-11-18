import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ChevronLeft, ChevronRight, Pause, Play, X } from "lucide-react";
import Icon from "../components/common/Icon";
import { C, FONT, FONT_DISPLAY, R, ui, tint } from "../styles/theme";
import { STEPS } from "./steps";

// The guided demo's card: the step's title and text, Back / Next (→ ← keys), Play (moves on by itself every AUTO_MS) and
// Exit (Esc, when no window is open). The part of the screen the step describes gets a focus ring. Sits above every window.
// "{op}" in a step's text is the operator the demo runs as (never written into steps.js: the target list is confidential).
const AUTO_MS = 9000;

export default function DemoTour({ step, onStep, onExit, busy, operator }) {
  const [playing, setPlaying] = useState(false);
  const [ring, setRing] = useState(null);
  const current = STEPS[step];
  const last = step === STEPS.length - 1;
  // the latest onStep, so the Play timer isn't restarted each time the app re-renders (it passes a new function each time)
  const stepTo = useRef(onStep);
  stepTo.current = onStep;

  useEffect(() => {
    const key = e => {
      if (e.target.closest?.("input, textarea, select")) return;
      if (e.key === "ArrowRight") onStep(Math.min(step + 1, STEPS.length - 1));
      else if (e.key === "ArrowLeft") onStep(Math.max(step - 1, 0));
      else if (e.key === "Escape" && !document.querySelector("[role=dialog]")) onExit();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [step, onStep, onExit]);

  useEffect(() => {
    if (!playing || busy) return undefined;
    if (last) { setPlaying(false); return undefined; }
    const timer = setTimeout(() => stepTo.current(step + 1), AUTO_MS);
    return () => clearTimeout(timer);
  }, [playing, busy, step, last]);

  // the ring follows its element (panels open and the map moves after the step starts)
  useLayoutEffect(() => {
    if (!current.ring) return setRing(null);
    let frame;
    const place = () => {
      const el = [...document.querySelectorAll(current.ring)].find(e => e.offsetParent || e.getClientRects().length);
      const r = el?.getBoundingClientRect();
      // a ring 4 px outside the element; none while it isn't on screen
      if (r && r.width) setRing({ left: r.left - 4, top: r.top - 4, width: r.width + 8, height: r.height + 8 });
      else setRing(null);
      frame = setTimeout(place, 250);
    };
    place();
    return () => clearTimeout(frame);
  }, [current.ring, step]);

  // Play / Pause, and Next (Finish on the last step)
  let playIcon = Play, playLabel = "Play";
  if (playing) { playIcon = Pause; playLabel = "Pause"; }
  let next = <>Next<Icon as={ChevronRight} /></>;
  if (last) next = "Finish";
  const onNext = () => {
    if (last) onExit();
    else onStep(step + 1);
  };

  return createPortal(
    <>
      {ring && <div aria-hidden="true" style={{ ...s.ring, ...ring }} />}
      <section className="demo-card" aria-label="Demo" aria-live="polite" style={s.card}>
        <div style={s.head}>
          <span style={s.count}>Demo · {step + 1} of {STEPS.length}</span>
          <button type="button" style={s.close} onClick={onExit} aria-label="Exit the demo"><Icon as={X} size={16} /></button>
        </div>
        <div style={s.bar}><div style={{ ...s.fill, width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>
        <h2 style={s.title}>{current.title}</h2>
        {current.text.map(t => <p key={t} style={s.text}>{t.replace(/\{op\}/g, operator || "Your company").replace(/\.\./g, ".")}</p>)}
        <div style={s.actions}>
          <button type="button" style={ui.chip} onClick={() => setPlaying(p => !p)} aria-pressed={playing}>
            <Icon as={playIcon} />{playLabel}</button>
          <span style={{ flex: 1 }} />
          <button type="button" style={ui.chip} disabled={step === 0} onClick={() => onStep(step - 1)}>
            <Icon as={ChevronLeft} />Back</button>
          <button type="button" style={ui.button} onClick={onNext}>
            {next}</button>
        </div>
        {/* while playing: the time until the next step, filling over AUTO_MS (keyed on the step, so it starts over) */}
        {playing && !last && (
          <div style={s.timer} role="progressbar" aria-label="Time until the next step">
            <div key={step} className="demo-timer-fill" style={{ ...s.timerFill, animationDuration: `${AUTO_MS}ms` }} />
          </div>
        )}
      </section>
    </>,
    document.body
  );
}

const s = {
  card: { position: "fixed", right: 20, bottom: 20, width: "min(380px, calc(100vw - 32px))", zIndex: 1000,
          background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.floating, padding: "12px 16px 14px",
          boxShadow: C.shadowFloat, fontFamily: FONT, color: C.textSoft, boxSizing: "border-box" },
  head: { display: "flex", alignItems: "center", justifyContent: "space-between" },
  count: { fontSize: 12, color: C.muted },
  close: { display: "flex", alignItems: "center", justifyContent: "center", width: 26, height: 26, border: "none",
           borderRadius: R.chip, background: C.raised, color: C.textSoft, cursor: "pointer" },
  bar: { height: 3, background: C.raised, borderRadius: 2, margin: "8px 0 10px", overflow: "hidden" },
  fill: { height: "100%", background: C.text, transition: "width 200ms" },
  title: { margin: "0 0 6px", fontFamily: FONT_DISPLAY, fontSize: 20, fontWeight: 600, color: C.text },
  text: { margin: "0 0 8px", fontSize: 13.5, lineHeight: 1.5 },
  actions: { display: "flex", alignItems: "center", gap: 8, marginTop: 10 },
  timer: { height: 3, background: C.raised, borderRadius: 2, marginTop: 10, overflow: "hidden" },
  timerFill: { height: "100%", width: "100%", background: C.textSoft, transformOrigin: "left" },
  ring: { position: "fixed", zIndex: 999, border: `2px solid ${C.focus}`, borderRadius: R.panel, pointerEvents: "none",
          boxShadow: `0 0 0 4px ${tint(C.focus, 25)}`, transition: "all 180ms" }
};
