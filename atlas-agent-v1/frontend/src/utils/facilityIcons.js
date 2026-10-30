import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { FACILITY_KINDS } from "../constants/facilityKinds";
import { FACILITY_COLOUR } from "../constants/map";

// The map's facility markers, one image per kind (`fac-<kind>`): a gold rounded square with a dark edge and the kind's
// icon in dark ink, drawn at twice the pixel size for sharp edges. Built from each Lucide icon's SVG, so they load as
// images (asynchronously) before the map can use them.
const SIZE = 40;   // pixels in the image; shown at half (pixelRatio 2)
const INK = "#121821";

function markerSvg(Icon) {
  const glyph = renderToStaticMarkup(React.createElement(Icon, { size: 24, color: INK, strokeWidth: 2.4 }))
    .replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "");
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${SIZE}" height="${SIZE}" viewBox="0 0 ${SIZE} ${SIZE}">` +
    `<rect x="2" y="2" width="${SIZE - 4}" height="${SIZE - 4}" rx="9" fill="${FACILITY_COLOUR}" stroke="#0b0f14" stroke-width="2.5"/>` +
    `<g transform="translate(9 9) scale(0.9)" fill="none" stroke="${INK}" stroke-width="2.4" stroke-linecap="round" ` +
    `stroke-linejoin="round">${glyph}</g></svg>`;
}

function loadImage(svg) {
  return new Promise((resolve, reject) => {
    const img = new Image(SIZE, SIZE);
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  });
}

// Adds every kind's marker to the map (once); resolves when all are there
export function addFacilityIcons(map) {
  return Promise.all(FACILITY_KINDS.map(async kind => {
    const id = `fac-${kind.key}`;
    if (map.hasImage(id)) return;
    const img = await loadImage(markerSvg(kind.icon));
    if (!map.hasImage(id)) map.addImage(id, img, { pixelRatio: 2 });
  }));
}
