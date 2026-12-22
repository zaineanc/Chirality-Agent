import React, { useState } from "react";
import { C } from "../../styles/theme";
import { logoFor, useLogos } from "../../utils/logos";
import { demoOn } from "../../demo/anonymize";

// An operator's logo on a light tile (most logos are drawn for white), else its initials. The guided demo makes names
// up, so it shows initials only: a real logo beside a made-up name would give the company away.
export default function OperatorLogo({ name, size = 18 }) {
  const logos = useLogos();
  const [broken, setBroken] = useState(false);
  let src = null;
  if (!demoOn() && !broken) src = logoFor(name, logos);
  const box = { ...s.box, width: size, height: size, borderRadius: Math.max(3, Math.round(size / 5)) };
  if (src) {
    return (
      <span style={{ ...box, ...s.tile }} aria-hidden="true">
        <img src={src} alt="" style={s.img} onError={() => setBroken(true)} />
      </span>
    );
  }
  return (
    <span style={{ ...box, ...s.initials, fontSize: Math.max(8, Math.round(size * 0.42)) }} aria-hidden="true">
      {initials(name)}
    </span>
  );
}

// "Canadian Natural Resources Limited" → "CN": the first letters of the first two words that aren't suffixes
function initials(name) {
  const words = String(name || "").replace(/[^A-Za-z0-9 ]/g, " ").split(/\s+/).filter(Boolean);
  const letters = words.slice(0, 2).map(w => w[0].toUpperCase());
  return letters.join("") || "?";
}

const s = {
  box: { display: "inline-flex", alignItems: "center", justifyContent: "center", flex: "none", overflow: "hidden",
         boxSizing: "border-box", verticalAlign: "middle", alignSelf: "center" },
  tile: { background: C.logoTile, border: `1px solid ${C.line}`, padding: 1 },
  img: { width: "100%", height: "100%", objectFit: "contain", display: "block" },
  initials: { background: C.raised, color: C.textSoft, fontWeight: 700, letterSpacing: 0, lineHeight: 1,
              border: `1px solid ${C.line}` },
};
