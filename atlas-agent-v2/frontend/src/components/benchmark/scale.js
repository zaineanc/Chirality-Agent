// Axis scales for the Benchmarks charts: round numbers ("nice" steps of 1, 2, 2.5 or 5 × a power of ten), as many
// labelled ticks as the axis has room for, and unlabelled minor ticks between them.

const STEPS = [1, 2, 2.5, 5, 10];

// A scale from lo to hi with about `count` labelled ticks: { lo, hi, step } with lo and hi on whole steps
export function niceScale(lo, hi, count = 5) {
  const span = hi - lo || Math.abs(hi) || 1;
  const target = Math.max(2, count);
  const power = 10 ** Math.floor(Math.log10(span / target));
  const factor = STEPS.find(k => span / (k * power) <= target) || 10;
  const step = factor * power;
  return { lo: Math.floor(lo / step) * step, hi: Math.ceil(hi / step) * step, step };
}

// How many labelled ticks fit along `pixels` when each label needs `gap` px (its width plus room around it)
export function tickCount(pixels, gap) {
  return Math.max(2, Math.floor(pixels / Math.max(24, gap)));
}

// The px a horizontal axis label needs: its characters at ~6.6 px each, plus 16 px of space between neighbours
export function labelGap(labels) {
  const longest = Math.max(1, ...labels.map(label => String(label).length));
  return longest * 6.6 + 16;
}

// The labelled tick values from lo to hi (rounded so 0.1 + 0.2 shows as 0.3)
export function ticksOf({ lo, hi, step }) {
  const count = Math.round((hi - lo) / step) + 1;
  return Array.from({ length: count }, (_, k) => Number((lo + k * step).toPrecision(12)));
}

// The minor ticks between the labelled ones: 5 per step for steps of 1 or 5 (× 10ⁿ), else 2 (steps of 2 and 2.5),
// so each minor tick is itself a round number
export function minorTicksOf({ lo, hi, step }) {
  const leading = Number((step / 10 ** Math.floor(Math.log10(step))).toPrecision(3));
  let parts = 2;
  if (leading === 1 || leading === 5) parts = 5;
  const minor = step / parts;
  const out = [];
  for (let k = 1; lo + k * minor < hi; k += 1) {
    if (k % parts !== 0) out.push(Number((lo + k * minor).toPrecision(12)));
  }
  return out;
}
