import React, { useEffect } from "react";
import { C } from "../../styles/theme";
import { PAGES } from "../../constants/pages";

// The top bar: brand, one link per page (constants/pages.js) with an optional badge (e.g. "New" on Report), logo
export default function TopNav({ active, badges = {} }) {
  useEffect(() => {  // on a phone the tabs scroll sideways: keep the current one in view
    document.querySelector(".topnav-links [aria-current=page]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [active]);
  return (
    <header className="topnav" style={s.bar}>
      <div style={s.brand}>
        <span style={s.logo}>Atlas</span>
        <span style={s.tagline}>by Chirality</span>
      </div>

      <nav className="topnav-links" style={s.nav}>
        {PAGES.map(page => (
          <a key={page.key} href={`#/${page.path}`} style={{ ...s.link, ...(page.key === active ? s.linkActive : {}) }}
            aria-current={page.key === active ? "page" : undefined}>
            {page.label}
            {badges[page.key] && <span style={s.navBadge}>{badges[page.key]}</span>}
          </a>
        ))}
      </nav>

      <div className="topnav-logo" style={s.right}>
        <img src={`${process.env.PUBLIC_URL}/chirality-logo-white.gif`} alt="Chirality Research" style={s.companyLogo} />
      </div>
    </header>
  );
}

const s = {
  bar: {
    zIndex: 10, display: "flex", alignItems: "stretch", gap: 32, flexWrap: "wrap",
    padding: "0 24px", minHeight: 60, background: `linear-gradient(180deg, ${C.header} 0%, ${C.nav} 100%)`,
    borderBottom: `1px solid ${C.border}`, boxShadow: "0 2px 6px rgba(0,0,0,0.25)"
  },
  brand: { display: "flex", alignItems: "baseline", gap: 8, alignSelf: "center" },
  logo: { fontWeight: 700, fontSize: 24, color: C.gold, textTransform: "uppercase", letterSpacing: "0.08em", lineHeight: 1 },
  tagline: { fontWeight: 300, fontSize: 13, color: C.text, letterSpacing: "0.04em" },
  nav: { display: "flex", alignItems: "stretch", gap: 4, flex: 1 },
  link: {
    display: "flex", alignItems: "center", padding: "0 14px", fontSize: 14, fontWeight: 700, color: C.muted,
    textTransform: "uppercase", letterSpacing: "0.06em", borderBottom: "3px solid transparent", textDecoration: "none",
    whiteSpace: "nowrap"
  },
  linkActive: { color: C.gold, borderBottom: `3px solid ${C.gold}` },
  navBadge: {
    marginLeft: 8, fontSize: 10, color: C.black, background: C.gold, borderRadius: 2, padding: "1px 6px",
    letterSpacing: "0.04em"
  },
  right: { display: "flex", alignItems: "center", gap: 16 },
  badge: {
    fontSize: 12, color: C.gold, border: `1px solid ${C.gold}`, borderRadius: 2, padding: "3px 10px",
    textTransform: "uppercase", letterSpacing: "0.06em", whiteSpace: "nowrap"
  },
  companyLogo: { height: 28, display: "block", opacity: 0.9 }
};
