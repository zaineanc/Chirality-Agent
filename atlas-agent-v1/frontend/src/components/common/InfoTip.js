import React, { useState, useRef, useEffect, useLayoutEffect, useId } from "react";
import { useDarkClass } from "../map/darkZone";
import { createPortal } from "react-dom";
import { C } from "../../styles/theme";

// A small "i" next to a title: more about the section on hover, keyboard focus or tap (Esc, a click elsewhere or a
// scroll closes it). Keeps the page itself short. The tip is drawn over the page (a portal at the icon's place, kept
// 8 px inside the window), so a panel that clips its overflow (the side panels, the Benchmarks rail) never cuts it off.
const GAP = 6;        // px between the icon and the tip
const EDGE = 8;       // px the tip keeps from the window's edges
const CLOSE_MS = 120; // a moment to move the mouse from the icon onto the tip

export default function InfoTip({ children, label = "More information" }) {
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState(null);  // { left, top } in the window, once measured
  const ref = useRef(null);
  const tipRef = useRef(null);
  const closing = useRef(null);
  const id = useId();
  const darkClass = useDarkClass();  // dark on the map page whatever the theme

  const show = () => {
    clearTimeout(closing.current);
    setOpen(true);
  };
  const hideSoon = () => {
    clearTimeout(closing.current);
    closing.current = setTimeout(() => setOpen(false), CLOSE_MS);
  };
  useEffect(() => () => clearTimeout(closing.current), []);

  // under the icon, starting at its left edge; moved left as far as needed to stay inside the window, and above the
  // icon when there's no room below
  useLayoutEffect(() => {
    if (!open) {
      setPlace(null);
      return;
    }
    const icon = ref.current?.getBoundingClientRect();
    const tip = tipRef.current?.getBoundingClientRect();
    if (!icon || !tip) return;
    let left = icon.left - GAP;
    left = Math.max(EDGE, Math.min(left, window.innerWidth - EDGE - tip.width));
    let top = icon.bottom + GAP;
    if (top + tip.height > window.innerHeight - EDGE && icon.top - GAP - tip.height >= EDGE) {
      top = icon.top - GAP - tip.height;
    }
    setPlace({ left, top });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const close = () => setOpen(false);
    const onKey = e => e.key === "Escape" && close();
    const onPointer = e => {
      const inside = ref.current?.contains(e.target) || tipRef.current?.contains(e.target);
      if (!inside) close();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    window.addEventListener("scroll", close, true);  // a scroll anywhere would leave the tip behind
    window.addEventListener("resize", close);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("resize", close);
    };
  }, [open]);

  let describedBy;  // the tip describes the icon only while it is open
  if (open) describedBy = id;
  // hidden (but laid out, so it can be measured) until its place is known
  let at = { left: 0, top: 0, visibility: "hidden" };
  if (place) at = { left: place.left, top: place.top, visibility: "visible" };
  return (
    <span ref={ref} style={s.wrap} onMouseEnter={show} onMouseLeave={hideSoon}>
      <button type="button" style={s.icon} aria-label={label} aria-expanded={open}
        aria-describedby={describedBy} onFocus={show} onBlur={() => setOpen(false)} onClick={show}>
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
          <circle cx="8" cy="8" r="7" fill="none" stroke="currentColor" strokeWidth="1.4" />
          <circle cx="8" cy="4.8" r="1" fill="currentColor" />
          <rect x="7.25" y="6.8" width="1.5" height="5" rx="0.5" fill="currentColor" />
        </svg>
      </button>
      {open && createPortal(
        <span ref={tipRef} role="tooltip" id={id} className={["info-tip", darkClass].filter(Boolean).join(" ")} style={{ ...s.tip, ...at }}
          onMouseEnter={show} onMouseLeave={hideSoon}>
          <span style={s.box}>{children}</span>
        </span>,
        document.body
      )}
    </span>
  );
}

const s = {
  wrap: { position: "relative", display: "inline-flex", alignItems: "center", verticalAlign: "middle" },
  icon: {
    display: "inline-flex", alignItems: "center", justifyContent: "center", width: 22, height: 22, padding: 0,
    background: "none", border: "none", color: C.muted, cursor: "help", borderRadius: 4
  },
  tip: { position: "fixed", zIndex: 80, width: "max-content", maxWidth: `min(320px, calc(100vw - ${EDGE * 2}px))` },
  box: {
    display: "block", background: C.surface, border: `1px solid ${C.line}`,
    borderRadius: 4, padding: "10px 12px", fontSize: 13, lineHeight: 1.5, color: C.textSoft,
    textTransform: "none", letterSpacing: "normal", fontWeight: 400, boxShadow: C.shadowFloat,
    whiteSpace: "normal", textAlign: "left"
  }
};
