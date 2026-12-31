import React from "react";
import { C, FONT_DISPLAY, R } from "../../styles/theme";

// One of the front page's spotlights (Incidents, Land sales): the name filling with ink as it scrolls by, one line,
// what it covers as labelled rows of tags, and the page itself in an app window that tilts flat as it comes up
// (global.css .landing-spot-shot). `flip` puts the window on the left. Stills: public/landing/desk-<image>-<theme>.jpg
// (the anonymised recording server). On a phone the window goes under the words.
export default function Spotlight({ spot, theme, flip = false }) {
  const { id, name, line, covers, image, window: title, alt } = spot;
  let order = {};
  let spotStyle = s.spot;
  if (flip) {
    order = { order: -1 };
    spotStyle = { ...s.spot, gridTemplateColumns: "minmax(0, 7fr) minmax(0, 5fr)" };
  }
  return (
    <article id={id} style={spotStyle} className="landing-spot" aria-labelledby={`${id}-name`}>
      <div style={s.words}>
        <h2 id={`${id}-name`} style={s.name} className="landing-fill">{name}</h2>
        <p style={s.line}>{line}</p>
        <dl style={s.covers}>
          {covers.map(([label, tags]) => (
            <div key={label} style={s.cover}>
              <dt style={s.label}>{label}</dt>
              <dd style={s.tags}>{tags.map(tag => <span key={tag} style={s.tag}>{tag}</span>)}</dd>
            </div>
          ))}
        </dl>
      </div>
      <figure style={{ ...s.window, ...order }} className="landing-spot-shot">
        <div style={s.bar} aria-hidden="true">
          <span style={s.dots}><span style={s.dot} /><span style={s.dot} /><span style={s.dot} /></span>
          <span style={s.title}>{title}</span>
        </div>
        <img src={`${process.env.PUBLIC_URL}/landing/desk-${image}-${theme}.jpg`} alt={alt} style={s.img} loading="lazy" />
      </figure>
    </article>
  );
}

const s = {
  spot: { display: "grid", gridTemplateColumns: "minmax(0, 5fr) minmax(0, 7fr)", gap: "28px 56px", alignItems: "center",
          padding: "48px 0", borderTop: `1px solid ${C.line}` },
  words: { display: "flex", flexDirection: "column", gap: 16, minWidth: 0 },
  name: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: "clamp(34px, 5.4vw, 68px)", fontWeight: 700, color: C.text,
          lineHeight: 1, letterSpacing: "-0.04em" },
  line: { margin: 0, fontSize: 17, lineHeight: 1.55, maxWidth: 460 },
  covers: { margin: "6px 0 0", display: "flex", flexDirection: "column", gap: 12 },
  cover: { display: "grid", gridTemplateColumns: "92px minmax(0, 1fr)", gap: 12, alignItems: "baseline" },
  label: { fontSize: 12, fontWeight: 600, color: C.muted, textTransform: "uppercase", letterSpacing: "0.06em" },
  tags: { margin: 0, display: "flex", flexWrap: "wrap", gap: 6 },
  tag: { fontSize: 13, color: C.text, background: C.raised, border: `1px solid ${C.line}`, borderRadius: R.control,
         padding: "3px 9px", whiteSpace: "nowrap" },
  window: { margin: 0, background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.float, overflow: "hidden",
            boxShadow: C.shadowFloat, minWidth: 0 },
  bar: { display: "flex", alignItems: "center", gap: 12, padding: "9px 14px", borderBottom: `1px solid ${C.line}` },
  dots: { display: "inline-flex", gap: 6 },
  dot: { width: 9, height: 9, borderRadius: "50%", background: C.lineControl },
  title: { fontSize: 12, color: C.muted },
  img: { display: "block", width: "100%", height: "auto" }
};
