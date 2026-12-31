import React, { useEffect, useRef } from "react";
import { C, R, FONT } from "../../styles/theme";
import { LogOut, Menu, Search } from "lucide-react";
import Icon from "../common/Icon";
import Logo from "../common/Logo";
import ThemeToggle from "../common/ThemeToggle";

// The top bar (the panel dashboard look, 2026-12-04): room for the sidebar, which carries the Atlas mark at its top
// (a phone: the menu button and the mark here),
// the search box (opens Search, also Ctrl K), then the What's new bell, the light / dark switch and the signed-in test
// account (mock sign-in). The pages are in the sidebar (SideBar.js); on a phone the menu button opens it.
export default function TopNav({ overMap = false, bell = null, account = null, onSignOut = null, onSearch, onMenu = null }) {
  // the bar's real height as --nav-h, for what is placed under it (the sidebar, Home's side navbar and panels)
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
  // Ctrl K (⌘K) opens Search from anywhere
  useEffect(() => {
    const onKey = e => {
      if ((e.ctrlKey || e.metaKey) && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        onSearch();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onSearch]);
  // over the map the bar is translucent
  let barStyle = s.bar;
  if (overMap) barStyle = { ...s.bar, ...s.overMap };
  return (
    <header ref={bar} className="topnav nav-chrome" style={barStyle}>
      <div style={s.brandBox} className="topnav-brand">
        {onMenu && (
          <button type="button" style={s.iconBtn} onClick={onMenu} aria-label="Pages"><Icon as={Menu} size={18} /></button>
        )}
        {onMenu && <a href="#/" style={s.brand} aria-label="Atlas, Home"><Logo fontSize={20} byline="logo" /></a>}
      </div>

      <button type="button" className="topnav-search" style={s.search} onClick={onSearch} aria-label="Search (Ctrl K)">
        <Icon as={Search} size={15} />
        <span className="topnav-search-text" style={s.searchText}>Search operators and pages</span>
        <kbd style={s.kbd} className="topnav-kbd">Ctrl K</kbd>
      </button>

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
    </header>
  );
}

const s = {
  bar: {
    zIndex: 10, display: "flex", alignItems: "center", gap: 16, padding: "0 16px 0 0", minHeight: "var(--nav-min-h)",
    background: C.bg, borderBottom: `1px solid ${C.line}`
  },
  // over the map on Home: translucent, the map showing through
  overMap: { background: C.float, backdropFilter: "blur(10px)", WebkitBackdropFilter: "blur(10px)" },
  // the mark over the sidebar's width (narrower when the sidebar is collapsed)
  brandBox: { display: "flex", alignItems: "center", gap: 6, width: "var(--side-w, 216px)", minWidth: 60, flex: "none",
              boxSizing: "border-box", padding: "0 16px", overflow: "hidden" },
  brand: { display: "flex", alignItems: "center", textDecoration: "none" },
  iconBtn: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 34, height: 34, border: "none",
             borderRadius: R.control, background: "none", color: C.textSoft, cursor: "pointer" },
  search: { flex: "0 1 520px", minWidth: 0, display: "flex", alignItems: "center", gap: 10, height: 36, padding: "0 10px 0 12px",
            background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.control, color: C.muted, cursor: "pointer",
            fontFamily: FONT, fontSize: 13.5, textAlign: "left" },
  searchText: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  kbd: { fontSize: 11, color: C.muted, border: `1px solid ${C.line}`, borderRadius: 4, padding: "0 5px", fontFamily: FONT },
  right: { display: "flex", alignItems: "center", gap: 12, marginLeft: "auto" },
  account: { display: "inline-flex", alignItems: "center", gap: 8, padding: "4px 4px 4px 12px", background: C.surface,
             border: `1px solid ${C.line}`, borderRadius: R.control, maxWidth: 260 },
  org: { fontSize: 13, color: C.text, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  admin: { fontSize: 11, fontWeight: 600, color: C.textSoft, background: C.raised, borderRadius: 4, padding: "1px 7px" },
  signOut: { display: "inline-flex", alignItems: "center", justifyContent: "center", width: 26, height: 26, border: "none",
             borderRadius: R.control, background: "transparent", color: C.muted, cursor: "pointer" }
};
