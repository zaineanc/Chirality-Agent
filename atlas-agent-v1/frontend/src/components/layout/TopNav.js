import React, { useEffect, useRef } from "react";
import { C, R } from "../../styles/theme";
import { PAGES } from "../../constants/pages";
import { LogOut } from "lucide-react";
import Icon from "../common/Icon";
import Logo from "../common/Logo";
import ThemeToggle from "../common/ThemeToggle";

// The top bar: the Atlas mark, one link per page (constants/pages.js, in its groups, a divider between) with an optional badge (e.g. "New" on Report),
// then the What's new bell, the light / dark switch, the signed-in test account (mock sign-in) and Chirality's logo.
// The current page is ink with an ink rule along the bottom.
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
  // over the map the bar is translucent
  let barStyle = s.bar;
  if (overMap) barStyle = { ...s.bar, ...s.overMap };
  return (
    <header ref={bar} className="topnav" style={barStyle}>
      <a href="#/" style={s.brand} aria-label="Atlas, Home"><Logo size={20} fontSize={20} /></a>

      <nav className="topnav-links" style={s.nav}>
        {PAGES.map((page, i) => {
          let look = s.link, ariaCurrent;
          if (page.key === active) {
            look = { ...s.link, ...s.linkActive };
            ariaCurrent = "page";
          }
          // a thin divider where a new group of pages starts (constants/pages.js)
          const newGroup = i > 0 && PAGES[i - 1].group !== page.group;
          return (
            <React.Fragment key={page.key}>
              {newGroup && <span style={s.divider} aria-hidden="true" />}
              <a href={`#/${page.path}`} style={look} aria-current={ariaCurrent}>
                {page.icon && <span className="topnav-icon" style={s.icon}><Icon as={page.icon} size={14} /></span>}
                {page.label}
                {badges[page.key] && <span style={s.navBadge}>{badges[page.key]}</span>}
              </a>
            </React.Fragment>
          );
        })}
      </nav>

      <div style={s.right}>
        {bell}
        <ThemeToggle />
        {account && (
          <span className="topnav-account" style={s.account} title={`${account.name} · ${account.email || ""}`}>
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
  overMap: { background: C.float, backdropFilter: "blur(10px)", WebkitBackdropFilter: "blur(10px)" },
  brand: { display: "flex", alignItems: "center", alignSelf: "center", textDecoration: "none" },
  nav: { display: "flex", alignItems: "stretch", gap: 4, flex: 1 },
  icon: { display: "inline-flex", opacity: 0.85 },
  link: {
    display: "flex", alignItems: "center", gap: 6, padding: "0 12px", fontSize: 14, fontWeight: 500, color: C.muted,
    textDecoration: "none", whiteSpace: "nowrap"
  },
  divider: { alignSelf: "center", width: 1, height: 18, background: C.line, margin: "0 4px", flex: "none" },
  linkActive: { color: C.text, fontWeight: 600, boxShadow: `inset 0 -2px 0 ${C.text}` },
  navBadge: { fontSize: 11, fontWeight: 600, color: C.onInk, background: C.text, borderRadius: R.chip, padding: "1px 8px" },
  right: { display: "flex", alignItems: "center", gap: 12 },
  companyLogo: { height: 26, display: "block", opacity: 0.85, filter: "var(--company-logo)" },
  account: { display: "inline-flex", alignItems: "center", gap: 8, padding: "4px 4px 4px 12px", background: C.raised,
             borderRadius: R.chip, maxWidth: 260 },
  org: { fontSize: 13, color: C.text, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  admin: { fontSize: 11, fontWeight: 600, color: C.onInk, background: C.text, borderRadius: R.chip, padding: "1px 7px" },
  signOut: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 26, height: 26, border: "none",
             borderRadius: R.control, background: "transparent", color: C.muted, cursor: "pointer" }
};
