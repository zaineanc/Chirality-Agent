import React, { useState, useEffect } from "react";
import { C } from "../../styles/theme";

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// Jump to a section of the page: a slim bar under the top bar that marks the section in view. Buttons, not "#"
// links, so the page address (which picks the page) never changes.
export default function SectionNav({ sections }) {
  const [current, setCurrent] = useState(sections[0]?.id);
  const ids = sections.map(sec => sec.id).join(",");

  useEffect(() => {
    if (!("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(entries => {
      const visible = entries.filter(e => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (visible.length) setCurrent(visible[0].target.id);
    }, { rootMargin: "-110px 0px -55% 0px" });
    ids.split(",").forEach(id => {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    });
    return () => observer.disconnect();
  }, [ids]);

  const go = id => {
    const el = document.getElementById(id);
    if (!el) return;
    // Below the sticky bars, whatever their height (the top bar scrolls away on narrow screens)
    const bars = document.querySelector(".section-nav")?.offsetHeight || 0;
    let header = 0;
    if (getComputedStyle(document.querySelector(".topnav") || document.body).position === "sticky") {
      header = document.querySelector(".topnav").offsetHeight;
    }
    let behavior = "smooth";
    if (reducedMotion()) behavior = "auto";
    window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - bars - header - 12, behavior });
    setCurrent(id);
  };

  return (
    <nav className="section-nav" style={s.bar} aria-label="Sections of this page">
      {sections.map(sec => {
        let look = s.link, ariaCurrent;
        if (sec.id === current) {
          look = { ...s.link, ...s.active };
          ariaCurrent = "true";
        }
        return (
          <button key={sec.id} type="button" onClick={() => go(sec.id)} style={look} aria-current={ariaCurrent}>
            {sec.label}
            {sec.badge && <span style={s.badge}>{sec.badge}</span>}
          </button>
        );
      })}
    </nav>
  );
}

const s = {
  bar: {
    zIndex: 9, display: "flex", gap: 4, flexWrap: "wrap", padding: "6px 24px",
    background: C.bg, borderBottom: `1px solid ${C.line}`
  },
  link: {
    display: "inline-flex", alignItems: "center", gap: 6, background: "none", border: "1px solid transparent",
    borderRadius: 8, color: C.muted, cursor: "pointer", fontFamily: "inherit", fontSize: 13, fontWeight: 700, padding: "5px 12px"
  },
  active: { color: C.text, border: `1px solid ${C.line}`, background: C.surface },  // the full border: React can't undo a borderColor alone
  badge: {
    background: C.text, color: C.onInk, borderRadius: 8, fontSize: 10, padding: "1px 5px"
  }
};
