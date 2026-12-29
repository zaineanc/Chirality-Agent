import React, { useEffect, useMemo } from "react";

// The front page's motion (user, 2026-12-08: "keep the background livelier", "something interactive when you scroll").
// useScrollMotion writes the scroll position into CSS variables on the page's root, once per frame while scrolling:
//   --scroll-p  0 → 1 down the whole page (the progress bar under the top bar)
//   --scroll-y  px scrolled, unitless (the backdrop's parallax)
//   --hero-p    0 → 1 over the first HERO_PX (the hero video tilts flat and grows as it comes up)
//   --bar-h     the sticky top bar's height in px (the story's window pins just under it)
// Every transform reading them lives in global.css (.landing-progress, .landing-backdrop, .landing-tilt) and stops
// with prefers-reduced-motion. Nothing re-renders on scroll.
const HERO_PX = 420;

export function useScrollMotion(rootRef) {
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;
    let frame = 0;
    const write = () => {
      frame = 0;
      const y = window.scrollY;
      const room = document.documentElement.scrollHeight - window.innerHeight;
      let progress = 0;
      if (room > 0) progress = Math.min(1, y / room);
      root.style.setProperty("--scroll-p", progress.toFixed(4));
      root.style.setProperty("--scroll-y", y.toFixed(0));
      root.style.setProperty("--hero-p", Math.min(1, y / HERO_PX).toFixed(4));
      const bar = root.querySelector("header");
      if (bar) root.style.setProperty("--bar-h", `${bar.offsetHeight}px`);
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
  }, [rootRef]);
}

// The thin bar along the top bar's bottom edge, as long as the share of the page scrolled
export function ScrollProgress() {
  return <div className="landing-progress" aria-hidden="true" />;
}

// Contour lines around two highs, like a structure map: rings of a gently wobbling radius (fixed shapes, no randomness,
// so the page looks the same on every visit)
const RINGS = 9, RING_STEP = 46, POINTS = 96;
function contour(cx, cy, radius, phase) {
  const parts = [];
  for (let k = 0; k <= POINTS; k++) {
    const a = (k / POINTS) * Math.PI * 2;
    const wobble = 1 + 0.11 * Math.sin(3 * a + phase) + 0.06 * Math.sin(5 * a + phase * 1.7);
    const x = cx + Math.cos(a) * radius * wobble * 1.25;
    const y = cy + Math.sin(a) * radius * wobble;
    let verb = "L";
    if (k === 0) verb = "M";
    parts.push(`${verb}${x.toFixed(1)},${y.toFixed(1)}`);
  }
  return `${parts.join(" ")}Z`;
}
function contourSet(cx, cy, phase) {
  const rings = [];
  for (let i = 1; i <= RINGS; i++) rings.push(contour(cx, cy, 30 + i * RING_STEP, phase + i * 0.35));
  return rings;
}

// Behind the whole front page: three soft glows drifting slowly and two sets of contour lines turning very slowly,
// moving a little against the scroll. Fixed, under the content, never catches the pointer
export function LandingBackdrop() {
  const west = useMemo(() => contourSet(330, 300, 0.4), []);
  const east = useMemo(() => contourSet(1290, 760, 2.1), []);
  return (
    <div className="landing-backdrop" aria-hidden="true">
      <div className="landing-glow landing-glow-1" />
      <div className="landing-glow landing-glow-2" />
      <div className="landing-glow landing-glow-3" />
      <svg className="landing-contours" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">
        <g className="landing-contour-set landing-contour-west">
          {west.map((d, i) => <path key={i} d={d} />)}
        </g>
        <g className="landing-contour-set landing-contour-east">
          {east.map((d, i) => <path key={i} d={d} />)}
        </g>
      </svg>
    </div>
  );
}
