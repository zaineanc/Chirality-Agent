import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Icon from "../common/Icon";
import { Mark } from "../common/Logo";
import { C, FONT_DISPLAY, R, styleIf } from "../../styles/theme";

// The front page's feature carousel, a looping cover flow: a row of tabs (one word each), then the features as Atlas
// windows (a slim bar: the mark, ATLAS and the four pages, that window's page underlined; over a 16:10 stage where its
// screenshot sits whole and centred). The shown one is in front, full size; the one before and the one after stand
// behind it to the left and right, smaller and dimmed (a click brings one forward); the rest wait behind the middle.
// It loops both ways without end. The shown feature's words and the ‹ n / 4 › controls sit under it, centred. It
// moves on by itself every ADVANCE_MS (a bar under the tab shows the time left) and pauses while the pointer is over it
// or a control in it has focus; tabs, ‹ ›, ← → and a swipe move it by hand (global.css .flow-*). With reduced motion
// it never moves by itself and doesn't animate.
//   features: [{ id, tab, title, lead, points, image, alt }]; slide / onSlide: the shown index (Home's footer links set it);
//   src(image): the screenshot's address
const ADVANCE_MS = 7000;
const SWIPE_PX = 50;  // a horizontal drag at least this long changes slide

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// Where feature i stands when `slide` is shown: 0 in front, -1 / 1 behind to the left / right, "back" behind the middle.
// Counted the short way round the loop, so the one after the last is the first.
function place(i, slide, n) {
  let off = (((i - slide) % n) + n) % n;
  if (off > n / 2) off -= n;
  if (off === 0 || off === 1 || off === -1) return off;
  return "back";
}

// Only the window in front describes itself (the ones behind are decoration, hidden from screen readers)
function altOf(feature, front) {
  if (front) return feature.alt;
  return "";
}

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
  // a swipe moves the flow; the click that ends it would land on the window sliding away under the pointer (bringing it
  // straight back), so that one click is ignored
  const swiped = useRef(false);
  const onPointerDown = e => { swipe.current = e.clientX; swiped.current = false; };
  const onPointerUp = e => {
    if (swipe.current == null) return;
    const dx = e.clientX - swipe.current;
    swipe.current = null;
    if (dx <= -SWIPE_PX) {
      swiped.current = true;
      go(slide + 1);
    } else if (dx >= SWIPE_PX) {
      swiped.current = true;
      go(slide - 1);
    }
  };
  const bringForward = i => {
    if (swiped.current) {
      swiped.current = false;
      return;
    }
    go(i);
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
        aria-label={`${slide + 1} of ${n}`} style={s.flow} className="flow" onPointerDown={onPointerDown}
        onPointerUp={onPointerUp}>
        {/* holds the stage's height: one window's size (the windows themselves are placed over it) */}
        <div style={s.spacer} aria-hidden="true">
          <div style={s.chromeSpace} />
          <div style={s.stage} />
        </div>
        {/* ‹ › beside the front window, so they stay on screen with it */}
        <button type="button" style={{ ...s.arrow, ...s.side, left: s.sideAt }} className="flow-arrow flow-arrow-prev"
          onClick={() => go(slide - 1)} aria-label="Previous feature">
          <Icon as={ChevronLeft} size={18} />
        </button>
        <button type="button" style={{ ...s.arrow, ...s.side, right: s.sideAt }} className="flow-arrow flow-arrow-next"
          onClick={() => go(slide + 1)} aria-label="Next feature">
          <Icon as={ChevronRight} size={18} />
        </button>
        {features.map((x, i) => {
          const pos = place(i, slide, n);
          const front = pos === 0;
          let onClick = null;
          if (!front) onClick = () => bringForward(i);
          return (
            <div key={x.id} className="flow-card" data-pos={pos} style={s.card} onClick={onClick} aria-hidden={!front}>
              <div style={s.chrome}>
                <Mark size={13} />
                <span style={s.brand}>ATLAS</span>
                <span style={s.nav}>
                  {features.map((y, j) => {
                    let navClass = "flow-nav-item";
                    if (j === i) navClass = "flow-nav-item is-on";
                    return <span key={y.id} className={navClass} style={styleIf(s.navItem, j === i, s.navOn)}>{y.tab}</span>;
                  })}
                </span>
              </div>
              <div style={s.stage}>
                <img src={src(x.image)} alt={altOf(x, front)} style={s.shot} draggable={false} />
              </div>
            </div>
          );
        })}
      </div>

      <div style={s.text}>
        {/* the slide's words come up anew each slide; the arrows below stay put, so they keep keyboard focus */}
        <div key={f.id} style={s.words} className="carousel-text">
          <h3 style={s.title}>{f.title}</h3>
          <p style={s.lead}>{f.lead}</p>
          <ul style={s.points}>
            {f.points.map(pt => <li key={pt} style={s.point}><span style={s.tick} aria-hidden="true" />{pt}</li>)}
          </ul>
        </div>
        <span style={s.count}>{slide + 1} / {n}</span>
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
  // the cover flow: a full-width stage as tall as one window; the windows are placed over it (global.css .flow-card)
  flow: { position: "relative", paddingTop: 16, touchAction: "pan-y", userSelect: "none" },
  spacer: { width: "var(--flow-card, 58%)", margin: "0 auto", visibility: "hidden" },
  chromeSpace: { height: 39 },
  card: { position: "absolute", top: 16, left: "50%", width: "var(--flow-card, 58%)", borderRadius: R.float,
          border: `1px solid ${C.line}`, background: C.surface, boxShadow: C.shadowFloat, overflow: "hidden" },
  // each window: its bar, then the stage holding its screenshot
  chrome: { display: "flex", alignItems: "center", gap: 8, height: 38, padding: "0 14px", borderBottom: `1px solid ${C.line}`,
            color: C.text, minWidth: 0 },
  brand: { fontFamily: FONT_DISPLAY, fontWeight: 700, fontSize: 13, letterSpacing: "0.06em" },
  nav: { display: "flex", alignItems: "stretch", gap: 2, marginLeft: 14, height: "100%", minWidth: 0 },
  navItem: { display: "inline-flex", alignItems: "center", padding: "0 9px", fontSize: 12, color: C.muted,
             borderBottom: "2px solid transparent", whiteSpace: "nowrap" },
  // the whole border, not just its colour (React drops a lone borderBottomColor override)
  navOn: { color: C.text, fontWeight: 600, borderBottom: `2px solid ${C.text}` },
  // the page's background behind the shot (the screenshots were taken on it), so a short one sits on it, centred
  stage: { position: "relative", aspectRatio: "16 / 10", background: C.bg },
  shot: { position: "absolute", inset: 14, width: "calc(100% - 28px)", height: "calc(100% - 28px)", objectFit: "contain",
          objectPosition: "center", pointerEvents: "none" },
  // the shown feature's words, centred under the windows
  text: { display: "flex", flexDirection: "column", alignItems: "center", gap: 14, textAlign: "center", paddingTop: 8 },
  words: { display: "flex", flexDirection: "column", alignItems: "center", gap: 12, maxWidth: 760 },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 30, fontWeight: 700, color: C.text, lineHeight: 1.15 },
  lead: { margin: 0, fontSize: 16, lineHeight: 1.55 },
  points: { margin: 0, padding: 0, listStyle: "none", display: "flex", flexWrap: "wrap", justifyContent: "center",
            gap: "8px 24px", fontSize: 14.5, lineHeight: 1.45 },
  point: { display: "inline-flex", alignItems: "baseline", gap: 8 },
  tick: { width: 6, height: 6, background: C.text, flex: "none", transform: "translateY(-2px)" },
  arrow: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 40, height: 40,
           border: `1px solid ${C.lineControl}`, borderRadius: R.control, background: C.surface, color: C.text,
           cursor: "pointer", boxShadow: C.shadowFloat },
  // the ‹ › over the flow, level with the front window's middle, just outside its edges. Placed by `top` alone (half the
  // 40 px button taken off), not a transform: the app's button hover / press rules set `transform`, which would replace a
  // centring translate and make the arrow jump half its height
  side: { position: "absolute", top: "calc(50% + 8px - 20px)", zIndex: 4 },
  sideAt: "calc((100% - var(--flow-card, 58%)) / 2 - 56px)",
  count: { fontSize: 13, color: C.muted, fontVariantNumeric: "tabular-nums", minWidth: 40, textAlign: "center" }
};
