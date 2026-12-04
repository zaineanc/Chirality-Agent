import React, { useEffect } from "react";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { C, R } from "../../styles/theme";
import { PAGES, GROUPS } from "../../constants/pages";
import Icon from "../common/Icon";
import useRemembered from "../../hooks/useRemembered";

// The app's page list down the left side, under the top bar (the panel dashboard look, user 2026-12-04): the pages in
// their groups (constants/pages.js), each group under a one-word heading; the current page on a raised fill. Collapse
// (or Ctrl B) narrows it to its icons, remembered in atlas.nav.collapsed. Its foot says when the data was last updated.
// The width it takes is --side-w on <html>, which the page area (App.js) and the map (global.css .home-page) start after.
// On a phone it is a drawer over the page (`open`, from the top bar's menu button), closed by a pick, Esc or the scrim.
export const SIDE_WIDE = 216, SIDE_NARROW = 60;

export default function SideBar({ active, phone, open, onClose, updated }) {
  const [collapsed, setCollapsed] = useRemembered("atlas.nav.collapsed", false);
  let width = SIDE_WIDE;
  if (collapsed && !phone) width = SIDE_NARROW;
  let taken = width;
  if (phone) taken = 0;
  useEffect(() => {
    document.documentElement.style.setProperty("--side-w", `${taken}px`);
  }, [taken]);
  useEffect(() => {
    const onKey = e => {
      if ((e.ctrlKey || e.metaKey) && (e.key === "b" || e.key === "B") && !phone) {
        e.preventDefault();
        setCollapsed(!collapsed);
      }
      if (e.key === "Escape" && open) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [phone, open, onClose, collapsed]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (phone && !open) return null;
  const narrow = collapsed && !phone;
  let barStyle = { ...s.bar, width };
  if (phone) barStyle = { ...s.bar, ...s.drawer };
  let toggleIcon = PanelLeftClose, toggleLabel = "Collapse";
  if (narrow) {
    toggleIcon = PanelLeftOpen;
    toggleLabel = "Expand";
  }
  return (
    <>
      {phone && <div style={s.scrim} onClick={onClose} aria-hidden="true" />}
      <nav className="side-bar nav-chrome" style={barStyle} aria-label="Pages">
        <div style={s.groups}>
          {GROUPS.map(group => (
            <div key={group.key} style={s.group}>
              {!narrow && <div style={s.heading}>{group.label}</div>}
              {narrow && <div style={s.rule} aria-hidden="true" />}
              {PAGES.filter(p => p.group === group.key).map(page => {
                const current = page.key === active;
                let look = s.link;
                if (current) look = { ...s.link, ...s.linkOn };
                if (narrow) look = { ...look, ...s.linkNarrow };
                let ariaCurrent;
                if (current) ariaCurrent = "page";
                let title;
                if (narrow) title = page.label;
                return (
                  <a key={page.key} href={`#/${page.path}`} style={look} aria-current={ariaCurrent} title={title}
                    className="side-bar-link" onClick={() => { if (phone) onClose(); }}>
                    <Icon as={page.icon} size={16} />
                    {!narrow && <span style={s.label}>{page.label}</span>}
                  </a>
                );
              })}
            </div>
          ))}
        </div>
        <div style={s.foot}>
          {!narrow && updated && <div style={s.updated}>Updated {updated}</div>}
          {!phone && (
            <button type="button" style={styleNarrow(s.toggle, narrow)} onClick={() => setCollapsed(!collapsed)}
              aria-label={toggleLabel} title={`${toggleLabel} (Ctrl B)`} className="side-bar-link">
              <Icon as={toggleIcon} size={16} />
              {!narrow && <><span style={s.label}>{toggleLabel}</span><kbd style={s.kbd}>Ctrl B</kbd></>}
            </button>
          )}
        </div>
      </nav>
    </>
  );
}

// the collapse button centred on its icon when the bar is narrow
function styleNarrow(base, narrow) {
  if (narrow) return { ...base, ...s.linkNarrow };
  return base;
}

const s = {
  bar: { position: "fixed", top: "var(--nav-h, 56px)", left: 0, bottom: 0, zIndex: 9, boxSizing: "border-box",
         display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 12, padding: "12px 10px",
         background: C.bg, borderRight: `1px solid ${C.line}`, overflowY: "auto" },
  drawer: { top: 0, width: 260, zIndex: 31, background: C.surface, boxShadow: C.shadowDialog },
  scrim: { position: "fixed", inset: 0, zIndex: 30, background: C.scrim },
  groups: { display: "flex", flexDirection: "column", gap: 14 },
  group: { display: "flex", flexDirection: "column", gap: 2 },
  heading: { fontSize: 11.5, fontWeight: 500, color: C.muted, padding: "0 10px 4px" },
  rule: { height: 1, background: C.line, margin: "0 8px 6px" },
  link: { display: "flex", alignItems: "center", gap: 10, padding: "7px 10px", borderRadius: R.control, fontSize: 13.5,
          fontWeight: 500, color: C.textSoft, textDecoration: "none", whiteSpace: "nowrap" },
  linkOn: { background: C.raised, color: C.text, fontWeight: 600 },
  linkNarrow: { justifyContent: "center", padding: "8px 0" },
  label: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" },
  foot: { display: "flex", flexDirection: "column", gap: 6, borderTop: `1px solid ${C.line}`, paddingTop: 10 },
  updated: { fontSize: 12, color: C.muted, padding: "0 10px" },
  toggle: { display: "flex", alignItems: "center", gap: 10, padding: "7px 10px", borderRadius: R.control, fontSize: 13,
            fontWeight: 500, color: C.muted, background: "none", border: "none", cursor: "pointer", textAlign: "left",
            fontFamily: "inherit" },
  kbd: { fontSize: 11, color: C.muted, border: `1px solid ${C.line}`, borderRadius: 4, padding: "0 5px",
         fontFamily: "inherit" }
};
