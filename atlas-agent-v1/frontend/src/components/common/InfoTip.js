import React, { useState, useRef, useEffect, useLayoutEffect, useId } from "react";
import { C } from "../../styles/theme";

// A small "i" next to a title: more about the section on hover, keyboard focus or tap (Esc or a click
// elsewhere closes it). Keeps the page itself short.
export default function InfoTip({ children, label = "More information" }) {
  const [open, setOpen] = useState(false);
  const [alignRight, setAlignRight] = useState(false);
  const [shift, setShift] = useState(0);  // px moved sideways so the tip stays 8 px inside the window
  const ref = useRef(null);
  const tipRef = useRef(null);
  const id = useId();
  useLayoutEffect(() => {
    if (!open) return setShift(0);
    const box = tipRef.current?.getBoundingClientRect();
    if (!box) return;
    const left = box.left - shift, right = box.right - shift;
    let move = 0;
    if (left < 8) move = 8 - left;
    else if (right > window.innerWidth - 8) move = window.innerWidth - 8 - right;
    setShift(move);
  }, [open, alignRight]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open) return;
    const box = ref.current?.getBoundingClientRect();
    if (box) setAlignRight(box.left > window.innerWidth - 340);  // open leftwards near the right edge
    const onKey = e => e.key === "Escape" && setOpen(false);
    const onPointer = e => ref.current && !ref.current.contains(e.target) && setOpen(false);
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  let describedBy;  // the tip describes the icon only while it is open
  if (open) describedBy = id;
  let side = { left: -6 };
  if (alignRight) side = { right: -6 };
  return (
    <span ref={ref} style={s.wrap} onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" style={s.icon} aria-label={label} aria-expanded={open}
        aria-describedby={describedBy} onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        onClick={() => setOpen(true)}>
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
          <circle cx="8" cy="8" r="7" fill="none" stroke="currentColor" strokeWidth="1.4" />
          <circle cx="8" cy="4.8" r="1" fill="currentColor" />
          <rect x="7.25" y="6.8" width="1.5" height="5" rx="0.5" fill="currentColor" />
        </svg>
      </button>
      {open && (
        // The outer span's padding bridges the gap to the icon, so moving the mouse onto the tip keeps it open
        <span ref={tipRef} role="tooltip" id={id} className="info-tip"
          style={{ ...s.tip, ...side, transform: `translateX(${shift}px)` }}>
          <span style={s.box}>{children}</span>
        </span>
      )}
    </span>
  );
}

const s = {
  wrap: { position: "relative", display: "inline-flex", alignItems: "center", verticalAlign: "middle" },
  icon: {
    display: "inline-flex", alignItems: "center", justifyContent: "center", width: 22, height: 22, padding: 0,
    background: "none", border: "none", color: C.muted, cursor: "help", borderRadius: 8
  },
  tip: { position: "absolute", top: "100%", paddingTop: 6, zIndex: 30, width: "max-content",
         maxWidth: "min(320px, calc(100vw - 16px))" },
  box: {
    display: "block", background: C.surface, border: `1px solid ${C.line}`,
    borderRadius: 8, padding: "10px 12px", fontSize: 13, lineHeight: 1.5, color: C.textSoft,
    textTransform: "none", letterSpacing: "normal", fontWeight: 400, boxShadow: C.shadowFloat,
    whiteSpace: "normal", textAlign: "left"
  }
};
