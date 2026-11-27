import React from "react";
import { useTheme } from "../../hooks/useTheme";
import { C, R, tint } from "../../styles/theme";

// The front page's hero and the sign-in page backdrop: a solid background with several framed screenshots of Atlas
// laid over it, overlapping and running off the edges, the middle kept clear (a wash of the page's background) so the
// text or card over it reads. The screenshots are the front page's own (public/landing/<name>-<theme>.jpg, no company
// named; not the satellite map shot, whose imagery would need its CC BY-NC-SA credit), in the current theme.
// Decorative: hidden from screen readers. On a phone only the two corner ones show (global.css .backdrop-shot-extra).
//   layout: "hero" (the front page: shots along the sides, the foot fading into the page) or "login" (around a card)
const SHOTS = {
  hero: [
    { name: "benchmarks", style: { left: "-6%", top: "6%", width: "34%" } },
    { name: "operators", style: { left: "-3%", top: "52%", width: "30%" }, extra: true },
    { name: "transfers", style: { right: "-7%", top: "4%", width: "36%" } },
    { name: "app", style: { right: "-4%", top: "44%", width: "32%" }, extra: true }
  ],
  login: [
    { name: "app", style: { left: "-8%", top: "-6%", width: "46%" } },
    { name: "benchmarks", style: { left: "-4%", bottom: "-4%", width: "40%" }, extra: true },
    { name: "operators", style: { right: "-6%", top: "8%", width: "40%" }, extra: true },
    { name: "transfers", style: { right: "-10%", bottom: "-2%", width: "48%" } }
  ]
};
// the clear middle and (hero) the foot running into the page
const WASH = {
  hero: `radial-gradient(ellipse 46% 62% at 50% 44%, ${C.bg} 30%, ${tint(C.bg, 0)} 100%),
         linear-gradient(180deg, ${tint(C.bg, 0)} 70%, ${C.bg} 100%)`,
  login: `radial-gradient(ellipse 34% 52% at 50% 50%, ${C.bg} 35%, ${tint(C.bg, 0)} 100%)`
};

export default function AppBackdrop({ layout = "hero" }) {
  const { theme } = useTheme();
  const shots = SHOTS[layout] || SHOTS.hero;
  return (
    <div style={s.box} className="app-backdrop" aria-hidden="true">
      {shots.map((shot, i) => {
        let className = "backdrop-shot";
        if (shot.extra) className = "backdrop-shot backdrop-shot-extra";
        return (
          <img key={shot.name} className={className} draggable={false} alt=""
            src={`${process.env.PUBLIC_URL}/landing/${shot.name}-${theme}.jpg`}
            style={{ ...s.shot, ...shot.style, zIndex: i + 1 }} />
        );
      })}
      <div style={{ ...s.wash, background: WASH[layout] || WASH.hero }} />
    </div>
  );
}

const s = {
  // its own layer (z-index 0), so the shots and the wash stay under the page's text and card that follow it
  box: { position: "absolute", inset: 0, zIndex: 0, overflow: "hidden", pointerEvents: "none", background: C.bg },
  shot: { position: "absolute", height: "auto", borderRadius: R.float, border: `1px solid ${C.line}`,
          boxShadow: C.shadowFloat, opacity: 0.55 },
  wash: { position: "absolute", inset: 0, zIndex: 10 }
};
