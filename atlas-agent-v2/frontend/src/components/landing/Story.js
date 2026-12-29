import React, { useEffect, useRef, useState } from "react";
import { C, FONT_DISPLAY, R } from "../../styles/theme";
import { Clip } from "./DemoVideo";

// The front page's story (2026-12-29, user: "avoid a boring grid", "get creative with how the application scrolls"):
// one app window pinned beside the words while the page scrolls past one step per page of Atlas. Each step's screen
// wipes up over the last as its words reach the reading line; scrolling back wipes it away again. Under the window, one
// segment per step fills as the page scrolls through it (a button: it scrolls to that step). On a phone the window pins
// under the top bar and the words pass beneath it. With reduced motion the screens swap without the wipe and the
// recordings show their posters. Styles and the wipe: global.css .landing-story-*, .landing-layer.
// A step: { id, label, window, title, lead, points?, note?, video? | image?, alt }

const PHONE = "(max-width: 900px)";

// The reading line: half way down the window; on a phone, a little under the pinned window instead
function readingLine(stage) {
  const height = window.innerHeight;
  if (!window.matchMedia?.(PHONE).matches || !stage) return height * 0.5;
  const below = stage.getBoundingClientRect().bottom;
  return Math.max(height * 0.5, below + (height - below) * 0.3);
}

// Which step's words are on the reading line, and how far through the steps the page is (--story-step, a fractional
// step index the segments fill from). Re-renders only when the step changes
function useStoryStep(section, stage, count) {
  const [active, setActive] = useState(0);
  useEffect(() => {
    const root = section.current;
    if (!root) return undefined;
    let frame = 0;
    const write = () => {
      frame = 0;
      const line = readingLine(stage.current);
      const steps = root.querySelectorAll(".landing-story-step");
      let index = 0;
      let through = 0;
      steps.forEach((el, i) => {
        const box = el.getBoundingClientRect();
        if (box.top < line) {
          index = i;
          through = Math.min(1, (line - box.top) / Math.max(1, box.height));
        }
      });
      if (steps.length && steps[0].getBoundingClientRect().top >= line) through = 0;
      root.style.setProperty("--story-step", (index + through).toFixed(3));
      setActive(index);
    };
    const onScroll = () => {
      if (!frame) frame = window.requestAnimationFrame(write);
    };
    write();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [section, stage, count]);
  return active;
}

// A layer's place in the stack: shown, under the shown one (dimmed), or still to come (clipped away below)
function layerClass(index, active) {
  if (index === active) return "landing-layer is-on";
  if (index < active) return "landing-layer is-past";
  return "landing-layer";
}

export default function Story({ steps, theme, smooth }) {
  const section = useRef(null);
  const stage = useRef(null);
  const active = useStoryStep(section, stage, steps.length);
  const current = steps[active];
  // a segment: bring its step's words to the reading line
  const jump = id => {
    const el = document.getElementById(id);
    if (!el) return;
    const box = el.getBoundingClientRect();
    const target = window.scrollY + box.top + box.height * 0.35 - readingLine(stage.current);
    window.scrollTo({ top: target, behavior: smooth });
  };
  return (
    <section ref={section} style={s.story} className="landing-story" aria-label="What's in Atlas">
      <div ref={stage} style={s.stageCol} className="landing-story-stage">
        <figure style={s.window}>
          <div style={s.bar} aria-hidden="true">
            <span style={s.dots}><span style={s.dot} /><span style={s.dot} /><span style={s.dot} /></span>
            <span style={s.title}>{current.window}</span>
          </div>
          <div style={s.screen}>
            {steps.map((step, i) => (
              <div key={step.id} className={layerClass(i, active)} style={{ ...s.layer, zIndex: i + 1 }}
                aria-hidden={i !== active}>
                <Layer step={step} theme={theme} on={i === active} />
              </div>
            ))}
          </div>
        </figure>
        <nav style={s.segments} aria-label="Pages">
          {steps.map((step, i) => {
            let labelStyle = s.segLabel;
            if (i === active) labelStyle = { ...s.segLabel, ...s.segLabelOn };
            return (
              <button key={step.id} type="button" style={s.seg} onClick={() => jump(step.id)}
                aria-current={i === active} aria-label={step.label}>
                <span style={labelStyle} className="landing-seg-label">{step.label}</span>
                <span style={s.track}>
                  <span style={{ ...s.fill, "--i": i }} className="landing-seg-fill" />
                </span>
              </button>
            );
          })}
        </nav>
      </div>
      <div style={s.steps}>
        {steps.map((step, i) => {
          let className = "landing-story-step";
          if (i === active) className = "landing-story-step is-on";
          return (
            <article key={step.id} id={step.id} style={s.step} className={className}
              aria-labelledby={`${step.id}-title`}>
              <span style={s.kicker}>{step.label}</span>
              <h2 id={`${step.id}-title`} style={s.stepTitle}>{step.title}</h2>
              <p style={s.lead}>{step.lead}</p>
              {step.points && (
                <ul style={s.points}>
                  {step.points.map(point => <li key={point} style={s.point}>{point}</li>)}
                </ul>
              )}
              {step.note && <p style={s.note}>{step.note}</p>}
            </article>
          );
        })}
      </div>
    </section>
  );
}

// One screen in the window: a recording (playing only while showing) or a still of the page in the current theme
function Layer({ step, theme, on }) {
  if (step.video) return <Clip name={step.video} label={step.alt} active={on} />;
  const src = `${process.env.PUBLIC_URL}/landing/${step.image}-${theme}.jpg`;
  return <img style={s.still} src={src} alt={step.alt} loading="lazy" />;
}

const s = {
  // words on the left, the pinned window on the right (global.css .landing-story stacks them on a phone)
  story: { display: "grid", gridTemplateColumns: "minmax(0, 5fr) minmax(0, 8fr)", gap: 56, alignItems: "start" },
  stageCol: { gridColumn: 2, gridRow: 1, position: "sticky", top: "var(--bar-h, 64px)",
              height: "calc(100vh - var(--bar-h, 64px))", display: "flex", flexDirection: "column",
              justifyContent: "center", gap: 14, zIndex: 2 },
  window: { margin: 0, background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.float, overflow: "hidden",
            boxShadow: C.shadowDialog },
  bar: { display: "flex", alignItems: "center", gap: 12, height: 30, padding: "0 12px", borderBottom: `1px solid ${C.line}` },
  dots: { display: "inline-flex", gap: 6 },
  dot: { width: 8, height: 8, borderRadius: 999, background: C.lineControl },
  title: { fontSize: 12, color: C.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  // 16:10, the recordings' and stills' own shape, so nothing is letterboxed
  screen: { position: "relative", aspectRatio: "16 / 10", background: C.bg, overflow: "hidden" },
  layer: { position: "absolute", inset: 0 },
  still: { position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", objectPosition: "top",
           display: "block" },
  segments: { display: "flex", gap: 6 },
  seg: { flex: "1 1 0", minWidth: 0, display: "flex", flexDirection: "column", gap: 6, background: "none",
         border: "none", padding: "4px 0", cursor: "pointer", fontFamily: "inherit", textAlign: "left" },
  segLabel: { fontSize: 12, color: C.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  segLabelOn: { color: C.text, fontWeight: 600 },
  track: { position: "relative", height: 2, background: C.line, borderRadius: 999, overflow: "hidden" },
  fill: { position: "absolute", inset: 0, background: C.brand, transformOrigin: "left center" },
  steps: { gridColumn: 1, gridRow: 1, display: "flex", flexDirection: "column" },
  step: { minHeight: "78vh", display: "flex", flexDirection: "column", justifyContent: "center", gap: 14,
          scrollMarginTop: "var(--bar-h, 64px)" },
  kicker: { alignSelf: "flex-start", fontSize: 13, fontWeight: 600, color: C.muted },
  stepTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: "clamp(28px, 3.4vw, 42px)", fontWeight: 700,
               color: C.text, lineHeight: 1.08, letterSpacing: "-0.025em" },
  lead: { margin: 0, fontSize: 16.5, lineHeight: 1.6, maxWidth: 460 },
  points: { margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", maxWidth: 460 },
  point: { fontSize: 14, lineHeight: 1.45, padding: "9px 0", borderTop: `1px solid ${C.line}` },
  note: { margin: 0, fontSize: 12.5, lineHeight: 1.5, color: C.muted, maxWidth: 460 }
};
