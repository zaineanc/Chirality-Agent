import React, { useEffect, useRef } from "react";
import { useTheme, cssColor } from "../../hooks/useTheme";
import { FONT } from "../../styles/theme";

// The sign-in screen's backdrop: Home's map, abstracted. Made-up wells as grey dots in a band running north-west to
// south-east (the way the Montney trend crosses the map), grouped on pads, one operator's wells in the subject blue,
// on a faint survey grid with a scale bar. Nothing is loaded before sign-in, so the wells come from a fixed seed: the
// same picture on every visit. Drawn on a canvas in the theme's colours and again on resize or a theme switch.
const GRID = 56;          // px between survey grid lines
const PADS_PER_MPX = 900; // pads per million px² of screen (a 1400 × 900 screen gets ~1,130)
const SUBJECT_SHARE = 0.16;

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

// A normally distributed number (Box–Muller), for how far a pad sits from the trend's centre line
function gaussian(random) {
  const u = Math.max(random(), 1e-9), v = random();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

// The trend's centre line across the screen: from the top left to the bottom right with a gentle bend
function trendAt(t, width, height) {
  return [width * (-0.05 + 1.1 * t), height * (0.08 + 0.84 * t) + Math.sin(t * Math.PI * 1.6) * height * 0.08];
}

function draw(canvas) {
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth, height = canvas.clientHeight;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const colours = {
    grid: cssColor("var(--backdrop-grid)"), well: cssColor("var(--backdrop-well)"),
    subject: cssColor("var(--subject)"), label: cssColor("var(--muted)")
  };

  // the survey grid (townships and sections, loosely)
  ctx.strokeStyle = colours.grid;
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = GRID / 2; x < width; x += GRID) { ctx.moveTo(x, 0); ctx.lineTo(x, height); }
  for (let y = GRID / 2; y < height; y += GRID) { ctx.moveTo(0, y); ctx.lineTo(width, y); }
  ctx.stroke();

  // pads along the trend, thicker near its centre line; a few wells per pad
  const random = seeded(11);
  const pads = Math.round((width * height) / 1e6 * PADS_PER_MPX);
  const spread = Math.min(width, height) * 0.1;
  const greys = [], blues = [];
  for (let p = 0; p < pads; p += 1) {
    const [cx, cy] = trendAt(random(), width, height);
    const off = gaussian(random) * spread;
    const px = cx + off * 0.55, py = cy - off * 0.85;  // off the line, roughly at right angles to it
    const wells = 2 + Math.floor(random() * 6);
    let target = greys;
    if (random() < SUBJECT_SHARE) target = blues;
    for (let w = 0; w < wells; w += 1) target.push([px + (random() - 0.5) * 10, py + (random() - 0.5) * 10]);
  }
  // a dot like the map's: filled, with a thin ring of the page around it so neighbours stay apart
  const dots = (list, colour) => {
    ctx.fillStyle = colour;
    ctx.beginPath();
    list.forEach(([x, y]) => { ctx.moveTo(x + 2.6, y); ctx.arc(x, y, 2.6, 0, Math.PI * 2); });
    ctx.fill();
  };
  dots(greys, colours.well);
  dots(blues, colours.subject);

  // the scale bar, bottom right, as on the map
  const BAR = 72;
  const x0 = width - BAR - 28, y0 = height - 28;
  ctx.strokeStyle = colours.label;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(x0, y0 - 5); ctx.lineTo(x0, y0); ctx.lineTo(x0 + BAR, y0); ctx.lineTo(x0 + BAR, y0 - 5);
  ctx.stroke();
  ctx.fillStyle = colours.label;
  ctx.font = `500 11px ${FONT}`;
  ctx.textBaseline = "bottom";
  ctx.fillText("50 km", x0 + 4, y0 - 4);
}

export default function MapBackdrop({ style }) {
  const canvas = useRef(null);
  const { theme } = useTheme();
  useEffect(() => {
    const el = canvas.current;
    if (!el) return undefined;
    let frame = 0;
    const redraw = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => draw(el));
    };
    redraw();
    window.addEventListener("resize", redraw);
    return () => { cancelAnimationFrame(frame); window.removeEventListener("resize", redraw); };
  }, [theme]);  // the colours are read when drawing, so a theme switch redraws
  return <canvas ref={canvas} aria-hidden="true" style={{ position: "absolute", inset: 0, width: "100%", height: "100%",
    pointerEvents: "none", ...style }} />;
}
