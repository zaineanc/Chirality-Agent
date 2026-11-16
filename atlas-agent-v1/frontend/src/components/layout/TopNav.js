import React, { useEffect, useRef } from "react";
import { C, FONT_DISPLAY, R } from "../../styles/theme";
import { PAGES } from "../../constants/pages";
import { LogOut, Gauge, ArrowLeftRight, ChartLine, Database, FileDown, FileText, Map as MapIcon, TriangleAlert } from "lucide-react";
import Icon from "../common/Icon";

// Each page's icon in the top bar (lucide-react)
const NAV_ICONS = { home: MapIcon, benchmarks: Gauge, report: FileText, data: ChartLine, incidents: TriangleAlert, acquisitions: ArrowLeftRight, exports: FileDown,
                    "source-info": Database };

// The top bar: brand, one link per page (constants/pages.js) with an optional badge (e.g. "New" on Report), logo
// account: the signed-in test account (mock sign-in): its organization and a sign-out button
export default function TopNav({ active, badges = {}, overMap = false, bell = null, account = null, onSignOut = null }) {
  useEffect(() => {  // when the tabs scroll sideways: keep the current one in view
    document.querySelector(".topnav-links [aria-current=page]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [active]);
  // the bar's real height as --nav-h, for what is placed under it (Home's side navbar and panels)
  const bar = useRef(null);
  useEffect(() => {
    const el = bar.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const set = () => document.documentElement.style.setProperty("--nav-h", `${el.offsetHeight}px`);
    set();
    const watch = new ResizeObserver(set);
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  return (
    <header ref={bar} className="topnav" style={{ ...s.bar, ...(overMap ? s.overMap : {}) }}>
      <div style={s.brand}>
        <span style={s.logo}>ATLAS</span>
        <span style={s.tagline}>by Chirality</span>
      </div>

      <nav className="topnav-links" style={s.nav}>
        {PAGES.map(page => (
          <a key={page.key} href={`#/${page.path}`} style={{ ...s.link, ...(page.key === active ? s.linkActive : {}) }}
            aria-current={page.key === active ? "page" : undefined}>
            {NAV_ICONS[page.key] && <Icon as={NAV_ICONS[page.key]} />}{page.label}
            {badges[page.key] && <span style={s.navBadge}>{badges[page.key]}</span>}
          </a>
        ))}
      </nav>

      <div style={s.right}>
        {bell}
        {account && (
          <span style={s.account} title={`${account.name} · ${account.email || ""}`}>
            <span className="topnav-org" style={s.org}>{account.organization}</span>
            {account.role === "admin" && <span className="topnav-org" style={s.admin}>Admin</span>}
            <button type="button" onClick={onSignOut} style={s.signOut} aria-label="Sign out" title="Sign out"><Icon as={LogOut} size={15} /></button>
          </span>
        )}
      </div>
      <div className="topnav-logo" style={s.right}>
        <img src={`${process.env.PUBLIC_URL}/chirality-logo-white.gif`} alt="Chirality Research" style={s.companyLogo} />
      </div>
    </header>
  );
}

const s = {
  bar: {
    zIndex: 10, display: "flex", alignItems: "stretch", gap: 28, flexWrap: "wrap",
    padding: "0 24px", minHeight: 60, background: C.bg, borderBottom: `1px solid ${C.line}`
  },
  // over the map on Home: translucent, the map showing through
  overMap: { background: "rgba(18, 24, 33, 0.78)", backdropFilter: "blur(10px)", WebkitBackdropFilter: "blur(10px)" },
  brand: { display: "flex", alignItems: "baseline", gap: 8, alignSelf: "center" },
  logo: { fontFamily: FONT_DISPLAY, fontWeight: 700, fontSize: 24, color: C.gold, letterSpacing: "0.06em", lineHeight: 1 },
  tagline: { fontSize: 13, color: C.muted },
  nav: { display: "flex", alignItems: "center", gap: 2, flex: 1 },
  link: {
    display: "flex", alignItems: "center", gap: 8, padding: "7px 12px", fontSize: 14, fontWeight: 500, color: C.muted,
    borderRadius: R.control, textDecoration: "none", whiteSpace: "nowrap"
  },
  linkActive: { color: C.text, background: C.raised },
  navBadge: { fontSize: 11, fontWeight: 600, color: C.ink, background: C.gold, borderRadius: R.chip, padding: "1px 8px" },
  right: { display: "flex", alignItems: "center", gap: 16 },
  companyLogo: { height: 26, display: "block", opacity: 0.85 },
  account: { display: "inline-flex", alignItems: "center", gap: 8, padding: "4px 4px 4px 12px", background: C.raised,
             borderRadius: R.chip, maxWidth: 260 },
  org: { fontSize: 13, color: C.text, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  admin: { fontSize: 11, fontWeight: 600, color: C.ink, background: C.gold, borderRadius: R.chip, padding: "1px 7px" },
  signOut: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 26, height: 26, border: "none",
             borderRadius: "50%", background: "transparent", color: C.muted, cursor: "pointer" }
};
