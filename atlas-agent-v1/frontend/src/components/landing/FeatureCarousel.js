import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Icon from "../common/Icon";
import { C, FONT_DISPLAY, R } from "../../styles/theme";

// The front page's feature carousel: a row of tabs (one word each), then the picked feature's text beside its screenshot
// in one fixed 16:10 frame (screenshots of different shapes sit whole inside it, top-aligned). It moves on by itself
// every ADVANCE_MS, a bar under the tab showing the time left, and pauses while the pointer is over it or a control in
// it has focus. Tabs, the ‹ › buttons, ← → (with focus inside) and a swipe on a touch screen move it by hand. Slides
// cross-fade (global.css .carousel-*). With reduced motion it never moves by itself and doesn't fade.
//   features: [{ id, tab, title, lead, points, image, alt }]; slide / onSlide: the shown index (Home's footer links set it);
//   src(image): the screenshot's address
const ADVANCE_MS = 7000;
const SWIPE_PX = 50;  // a horizontal drag at least this long changes slide

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

export default function FeatureCarousel({ features, slide, onSlide, src }) {
  const [paused, setPaused] = useState(false);
  const [hovered, setHovered] = useState(false);
  const swipe = useRef(null);
  const n = features.length;
  const go = i => onSlide(((i % n) + n) % n);
  const still = paused || hovered || reducedMotion();
  // the next slide after ADVANCE_MS (restarted by every change of slide)
  useEffect(() => {
    if (still) return undefined;
    const timer = window.setTimeout(() => onSlide((slide + 1) % n), ADVANCE_MS);
    return () => window.clearTimeout(timer);
  }, [slide, still, n, onSlide]);

  const onKey = e => {
    if (e.key === "ArrowRight") { e.preventDefault(); go(slide + 1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); go(slide - 1); }
  };
  const onPointerDown = e => { swipe.current = e.clientX; };
  const onPointerUp = e => {
    if (swipe.current == null) return;
    const dx = e.clientX - swipe.current;
    swipe.current = null;
    if (dx <= -SWIPE_PX) go(slide + 1);
    else if (dx >= SWIPE_PX) go(slide - 1);
  };
  const f = features[slide];
  let barClass = "carousel-bar";
  if (still) barClass = "carousel-bar carousel-bar-paused";

  return (
    <section id="landing-features" style={s.box} aria-roledescription="carousel" aria-label="What's inside Atlas"
      onKeyDown={onKey} onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}
      onFocus={() => setPaused(true)} onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setPaused(false); }}>
      <h2 style={s.heading}>What's inside</h2>
      <div style={s.tabs} role="tablist" aria-label="Features" className="carousel-tabs">
        {features.map((x, i) => {
          const on = i === slide;
          let tabStyle = s.tab, tabIndex = -1;  // only the shown tab is in the Tab order (← → move between them)
          if (on) {
            tabStyle = { ...s.tab, ...s.tabOn };
            tabIndex = 0;
          }
          return (
            <button key={x.id} type="button" role="tab" id={`tab-${x.id}`} aria-selected={on} aria-controls="carousel-slide"
              tabIndex={tabIndex} style={tabStyle} onClick={() => go(i)}>
              {x.tab}
              <span style={s.track} aria-hidden="true">
                {on && <span key={`${slide}-${still}`} className={barClass} style={s.bar} />}
              </span>
            </button>
          );
        })}
      </div>

      <div id="carousel-slide" role="tabpanel" aria-labelledby={`tab-${f.id}`} aria-roledescription="slide"
        aria-label={`${slide + 1} of ${n}`} style={s.slide} className="carousel-slide">
        <div style={s.text}>
          {/* the slide's words come up anew each slide; the arrows below stay put, so they keep keyboard focus */}
          <div key={f.id} style={s.words} className="carousel-text">
            <h3 style={s.title}>{f.title}</h3>
            <p style={s.lead}>{f.lead}</p>
            <ul style={s.points}>
              {f.points.map(pt => <li key={pt}>{pt}</li>)}
            </ul>
          </div>
          <div style={s.arrows}>
            <button type="button" style={s.arrow} onClick={() => go(slide - 1)} aria-label="Previous feature">
              <Icon as={ChevronLeft} size={18} />
            </button>
            <span style={s.count}>{slide + 1} / {n}</span>
            <button type="button" style={s.arrow} onClick={() => go(slide + 1)} aria-label="Next feature">
              <Icon as={ChevronRight} size={18} />
            </button>
          </div>
        </div>
        <div style={s.frame} onPointerDown={onPointerDown} onPointerUp={onPointerUp}>
          {features.map((x, i) => {
            let shotClass = "carousel-shot";
            if (i === slide) shotClass = "carousel-shot is-on";
            return (
              <img key={x.id} src={src(x.image)} alt={x.alt} className={shotClass} style={s.shot} draggable={false}
                aria-hidden={i !== slide} />
            );
          })}
        </div>
      </div>
    </section>
  );
}

const s = {
  // scrolled to (See what's inside, the footer's links) below the front page's sticky top bar
  box: { display: "flex", flexDirection: "column", gap: 20, outline: "none", scrollMarginTop: 88 },
  heading: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 34, fontWeight: 700, color: C.text, textAlign: "center" },
  tabs: { display: "flex", justifyContent: "center", gap: 6, flexWrap: "wrap", borderBottom: `1px solid ${C.line}` },
  tab: { position: "relative", background: "none", border: "none", cursor: "pointer", fontFamily: "inherit", fontSize: 15,
         fontWeight: 500, color: C.muted, padding: "10px 18px 14px" },
  tabOn: { color: C.text, fontWeight: 600 },
  // the active tab's time-left bar (global.css .carousel-bar fills it over ADVANCE_MS)
  track: { position: "absolute", left: 0, right: 0, bottom: -1, height: 2, overflow: "hidden" },
  bar: { display: "block", height: "100%", background: C.text, animationDuration: `${ADVANCE_MS}ms` },
  slide: { display: "grid", gridTemplateColumns: "minmax(0, 4fr) minmax(0, 8fr)", gap: 48, alignItems: "center",
           paddingTop: 12 },
  text: { display: "flex", flexDirection: "column", gap: 14, minWidth: 0 },
  words: { display: "flex", flexDirection: "column", gap: 14 },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 30, fontWeight: 700, color: C.text, lineHeight: 1.1 },
  lead: { margin: 0, fontSize: 16, lineHeight: 1.55 },
  points: { margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 8, fontSize: 15, lineHeight: 1.45 },
  arrows: { display: "flex", alignItems: "center", gap: 12, marginTop: 8 },
  arrow: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 36, height: 36,
           border: `1px solid ${C.lineControl}`, borderRadius: R.control, background: "transparent", color: C.text,
           cursor: "pointer" },
  count: { fontSize: 13, color: C.muted, fontVariantNumeric: "tabular-nums", minWidth: 40, textAlign: "center" },
  // one frame for every screenshot: the shown one fades in over the others
  // (the page's own background: the screenshots were taken on it, so a shorter one blends into the frame)
  frame: { position: "relative", aspectRatio: "16 / 10", borderRadius: R.float, border: `1px solid ${C.line}`,
           background: C.bg, boxShadow: C.shadowFloat, overflow: "hidden", touchAction: "pan-y" },
  shot: { position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "contain", objectPosition: "top center",
          userSelect: "none" }
};
