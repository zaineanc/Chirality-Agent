import React, { useMemo } from "react";

// The sign-in screen's backdrop: a horizon across Atlas's three provinces, west to east. British Columbia's ranges on the
// left, Alberta's foothills easing into the plains in the middle (a drilling rig), Saskatchewan's flat prairie on the
// right (pumpjacks, a grain elevator). Silhouettes in the theme's neutrals (styles/tokens.css --horizon-*), paler with
// distance; an SVG coloured by CSS variables, so a theme switch re-colours it at once. Drawn on a 1600 × 900 canvas,
// anchored to the bottom and cropped to the screen (xMidYMax slice). The ridges come from a fixed seed: the same every visit.
const W = 1600, H = 900;
const HORIZON = 640;   // the plains' level

// A small seeded random generator (mulberry32)
function seeded(seed) {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Smooth 1-D noise in 0…1: random values every `period` px, blended with a smoothstep
function noise1d(seed, period) {
  const random = seeded(seed);
  const knots = Array.from({ length: Math.ceil(W / period) + 2 }, random);
  return x => {
    const i = Math.floor(x / period), f = x / period - i;
    const t = f * f * (3 - 2 * f);
    return knots[i] + (knots[i + 1] - knots[i]) * t;
  };
}

// A ridge as a filled SVG path: its height at x is `height(x)` above `base`, roughened by three octaves of noise
function ridge(seed, base, height, roughness = 1) {
  const coarse = noise1d(seed, 220), mid = noise1d(seed + 1, 70), fine = noise1d(seed + 2, 18);
  const points = [];
  for (let x = 0; x <= W; x += 6) {
    const shape = 0.6 * coarse(x) + 0.3 * mid(x) + 0.1 * roughness * fine(x);
    points.push(`${x},${(base - height(x) * shape).toFixed(1)}`);
  }
  return `M0,${H} L${points.join(" L")} L${W},${H} Z`;
}

// How tall the land rises along the screen: high in the west (BC), falling through the foothills (AB) to flat (SK)
const fall = (x, start, end) => {
  if (x <= start) return 1;
  if (x >= end) return 0;
  const t = (x - start) / (end - start);
  return 1 - t * t * (3 - 2 * t);
};

// y of each ground line: the gap grows by half each time, from just under the plain's edge toward the viewer
const GROUND_LINES = [0, 1, 2, 3, 4, 5].map(k => HORIZON + 62 + 14 * (1.5 ** k - 1) / 0.5);

export default function HorizonBackdrop() {
  const layers = useMemo(() => ({
    far: ridge(41, HORIZON - 20, x => 330 * fall(x, 260, 820) + 18, 1.4),
    mid: ridge(57, HORIZON + 4, x => 210 * fall(x, 180, 760) + 10, 1.2),
    hills: ridge(73, HORIZON + 26, x => 90 * fall(x, 380, 1150) + 8, 0.8),
    plain: ridge(91, HORIZON + 52, () => 10, 0.4)
  }), []);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMax slice" aria-hidden="true" style={s.svg}>
      <defs>
        <linearGradient id="horizon-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--surface-ground)" />
          <stop offset="0.72" stopColor="var(--horizon-sky)" />
        </linearGradient>
      </defs>
      <rect width={W} height={H} fill="url(#horizon-sky)" />
      <path d={layers.far} fill="var(--horizon-far)" />
      <path d={layers.mid} fill="var(--horizon-mid)" />
      <path d={layers.hills} fill="var(--horizon-hills)" />
      <path d={layers.plain} fill="var(--horizon-near)" />
      {/* the plain's depth: faint lines like section roads, closer together toward the horizon */}
      <g stroke="var(--horizon-detail)" strokeWidth="1" opacity="0.45">
        {GROUND_LINES.map(y => <line key={y} x1={0} x2={W} y1={y} y2={y} />)}
      </g>
      <g fill="var(--horizon-detail)" stroke="var(--horizon-detail)">
        {/* the rig sits just east of the sign-in card (which covers about x 610–990 on a desktop) */}
        <Rig x={1035} y={HORIZON + 44} />
        <Pumpjack x={1160} y={HORIZON + 46} />
        <Pumpjack x={1262} y={HORIZON + 45} scale={0.8} flip />
        <Elevator x={1430} y={HORIZON + 44} />
        <Pumpjack x={1540} y={HORIZON + 44} scale={0.7} />
      </g>
    </svg>
  );
}

// A drilling rig: the mast (an A-frame with a crown), its bracing and the substructure
function Rig({ x, y }) {
  return (
    <g strokeWidth="2.2" fill="none" strokeLinejoin="round">
      <path d={`M${x - 17},${y} L${x - 4},${y - 92} H${x + 4} L${x + 17},${y}`} />
      <path d={`M${x - 7},${y - 92} H${x + 7}`} strokeWidth="3" />
      <path d={`M${x - 14},${y - 22} L${x + 11},${y - 46} M${x + 14},${y - 22} L${x - 11},${y - 46}
               M${x - 10},${y - 50} L${x + 8},${y - 70} M${x + 10},${y - 50} L${x - 8},${y - 70}`} strokeWidth="1.4" />
      <rect x={x - 26} y={y - 10} width={52} height={10} strokeWidth="2" />
    </g>
  );
}

// A pumpjack: the walking beam on its samson post, the horse head, the counterweight
function Pumpjack({ x, y, scale = 1, flip = false }) {
  let mirror = "";
  if (flip) mirror = ` translate(${2 * x} 0) scale(-1 1)`;
  return (
    <g transform={`translate(${x} ${y}) scale(${scale}) translate(${-x} ${-y})${mirror}`} strokeLinejoin="round">
      <path d={`M${x - 10},${y} L${x},${y - 30} L${x + 10},${y}`} fill="none" strokeWidth="2.4" />
      <path d={`M${x - 26},${y - 24} L${x + 24},${y - 36}`} fill="none" strokeWidth="3.2" />
      <path d={`M${x + 22},${y - 44} q10,6 6,18 l-6,-4 z`} strokeWidth="1" />
      <line x1={x + 27} x2={x + 27} y1={y - 26} y2={y} strokeWidth="1.2" />
      <circle cx={x - 22} cy={y - 12} r="6" strokeWidth="1" />
      <line x1={x - 22} x2={x - 24} y1={y - 12} y2={y - 23} strokeWidth="1.6" />
      <line x1={x - 32} x2={x + 32} y1={y} y2={y} strokeWidth="2" />
    </g>
  );
}

// A prairie grain elevator: the tall house with its peaked cupola, and the annex beside it
function Elevator({ x, y }) {
  return (
    <g strokeWidth="1">
      <path d={`M${x - 16},${y} V${y - 62} L${x - 10},${y - 70} V${y - 84} L${x},${y - 92} L${x + 10},${y - 84}
               V${y - 70} L${x + 16},${y - 62} V${y} Z`} />
      <rect x={x + 16} y={y - 34} width={22} height={34} />
      <path d={`M${x + 16},${y - 34} L${x + 27},${y - 42} L${x + 38},${y - 34} Z`} />
    </g>
  );
}

const s = {
  svg: { position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none", display: "block" }
};
