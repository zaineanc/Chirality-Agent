import React, { useEffect, useRef, useState } from "react";
import { C, R } from "../../styles/theme";

// A screen recording of Atlas on the front page, in a plain app window: muted, looping, inline, with its poster as the
// first frame. It plays only while it is on screen (so the clips don't all decode at once) and never with reduced
// motion: then the poster alone stands in. Clips and posters: public/landing/clip-<name>.webm / .jpg (dark theme,
// recorded from the database copy; no target list, account list or client file in any frame).
const src = (name, ext) => `${process.env.PUBLIC_URL}/landing/clip-${name}.${ext}`;

const REDUCED = "(prefers-reduced-motion: reduce)";

export function useReducedMotion() {
  const [reduced, setReduced] = useState(() => window.matchMedia?.(REDUCED).matches || false);
  useEffect(() => {
    const list = window.matchMedia?.(REDUCED);
    if (!list) return undefined;
    const change = () => setReduced(list.matches);
    list.addEventListener("change", change);
    return () => list.removeEventListener("change", change);
  }, []);
  return reduced;
}

// The recording alone, filling its box. `active` false keeps it paused even on screen (the story's stage stacks
// several clips in one window and plays only the one showing)
export function Clip({ name, label, active = true }) {
  const reduced = useReducedMotion();
  const video = useRef(null);
  // play while at least a quarter of it is in view and it is the active one, pause otherwise
  useEffect(() => {
    const el = video.current;
    if (!el || reduced || typeof IntersectionObserver === "undefined") return undefined;
    if (!active) {
      el.pause();
      return undefined;
    }
    const seen = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) el.play().catch(() => {});
      else el.pause();
    }, { threshold: 0.25 });
    seen.observe(el);
    return () => seen.disconnect();
  }, [reduced, active]);

  if (reduced) return <img style={s.media} src={src(name, "jpg")} alt={label} />;
  return (
    <video ref={video} style={s.media} src={src(name, "webm")} poster={src(name, "jpg")} muted loop playsInline
      preload="metadata" aria-label={label} />
  );
}

export default function DemoVideo({ name, title, label }) {
  return (
    <figure style={s.window}>
      <div style={s.bar} aria-hidden="true">
        <span style={s.dots}><span style={s.dot} /><span style={s.dot} /><span style={s.dot} /></span>
        <span style={s.title}>{title}</span>
      </div>
      <div style={s.stage}><Clip name={name} label={label} /></div>
    </figure>
  );
}

const s = {
  window: { margin: 0, background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.float, overflow: "hidden",
            boxShadow: C.shadowDialog },
  bar: { display: "flex", alignItems: "center", gap: 12, height: 30, padding: "0 12px", borderBottom: `1px solid ${C.line}` },
  dots: { display: "inline-flex", gap: 6 },
  dot: { width: 8, height: 8, borderRadius: 999, background: C.lineControl },
  title: { fontSize: 12, color: C.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  // the recordings are 1440 x 900 (16:10): the box keeps that shape before the poster loads, so nothing jumps
  stage: { position: "relative", aspectRatio: "16 / 10", background: C.bg },
  media: { position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", display: "block" }
};
