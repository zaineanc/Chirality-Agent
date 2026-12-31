import React from "react";
import { C, FONT_DISPLAY } from "../../styles/theme";

// The front page's "any screen" section: Atlas on a laptop, a tablet and a phone at once, overlapping, each rising into
// place as the section scrolls up (global.css .landing-device, staggered by --d). Stills: public/landing/
// desk-snapshot-<theme>.jpg, tablet-operators-<theme>.jpg, phone-map-dark.jpg (the map is dark in both themes); taken on
// the anonymised recording server (made-up company names). On a phone the laptop sits on top and the other two side by side under it.
const still = (name, theme) => `${process.env.PUBLIC_URL}/landing/${name}-${theme}.jpg`;

export default function Devices({ theme }) {
  return (
    <section style={s.section} aria-labelledby="landing-devices">
      <div style={s.head}>
        <h2 id="landing-devices" style={s.title}>At the desk or on site.</h2>
        <p style={s.line}>The same Atlas on a monitor, a tablet or a phone.</p>
      </div>
      <div style={s.stage} className="landing-devices">
        <figure style={s.laptop} className="landing-device landing-laptop" aria-label="Atlas on a laptop">
          <div style={s.laptopScreen}>
            <img src={still("desk-snapshot", theme)} alt="The Snapshot page on a laptop" style={s.fill} loading="lazy" />
          </div>
          <div style={s.laptopBase} aria-hidden="true" />
        </figure>
        <figure style={s.tablet} className="landing-device landing-tablet" aria-label="Atlas on a tablet">
          <img src={still("tablet-operators", theme)} alt="The Operators page on a tablet" style={s.fill} loading="lazy" />
        </figure>
        <figure style={s.phone} className="landing-device landing-phone" aria-label="Atlas on a phone">
          <img src={still("phone-map", "dark")} alt="The map on a phone" style={s.fill} loading="lazy" />
        </figure>
      </div>
    </section>
  );
}

const bezel = { margin: 0, background: C.surface, border: `1px solid ${C.lineControl}`, boxShadow: C.shadowFloat,
                boxSizing: "border-box", overflow: "hidden" };
const s = {
  section: { width: "100%", maxWidth: 1264, margin: "0 auto", padding: "72px 32px 32px", boxSizing: "border-box",
             display: "flex", flexDirection: "column", gap: 36 },
  head: { display: "flex", flexDirection: "column", gap: 12, maxWidth: 640 },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: "clamp(32px, 5vw, 60px)", fontWeight: 700, color: C.text,
           lineHeight: 1.04, letterSpacing: "-0.035em" },
  line: { margin: 0, fontSize: 17, lineHeight: 1.55 },
  // the three devices on one stage: the laptop on the left, the tablet and the phone over its right edge
  stage: { position: "relative", aspectRatio: "16 / 8.4", width: "100%" },
  laptop: { margin: 0, position: "absolute", left: 0, top: 0, width: "74%" },
  laptopScreen: { ...bezel, borderRadius: "14px 14px 4px 4px", padding: 10, aspectRatio: "16 / 10", background: C.bezel },
  laptopBase: { height: 14, margin: "0 -5%", borderRadius: "0 0 14px 14px", background: C.raised,
                border: `1px solid ${C.lineControl}`, borderTop: "none" },
  tablet: { ...bezel, position: "absolute", right: "13%", bottom: 0, width: "25%", aspectRatio: "820 / 1180",
            borderRadius: 18, padding: 8, background: C.bezel },
  phone: { ...bezel, position: "absolute", right: 0, bottom: "-2%", width: "13.5%", aspectRatio: "390 / 844",
           borderRadius: 22, padding: 6, background: C.bezel },
  fill: { display: "block", width: "100%", height: "100%", objectFit: "cover", objectPosition: "top", borderRadius: 6 }
};
