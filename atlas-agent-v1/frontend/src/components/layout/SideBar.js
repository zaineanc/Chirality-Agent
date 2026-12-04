import React, { useEffect, useState } from "react";
import { BookOpen, ChevronDown, ChevronRight, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { C, R } from "../../styles/theme";
import { PAGES, GROUPS } from "../../constants/pages";
import Icon from "../common/Icon";
import Logo, { Mark } from "../common/Logo";
import useRemembered from "../../hooks/useRemembered";
import usePins from "../../hooks/usePins";
import { getProduction } from "../../api/client";
import { compact } from "../data/units";

// The app's page list down the left side, the whole window's height (as BarrelTrace's, user 2026-12-04): the Atlas
// mark at its top, level with the top bar; the pages in their groups (constants/pages.js), each under a heading, the
// current one on a raised fill; the operators pinned on the Operators page (Pinned, folds; each with its latest avg
// boe/d, a click opens it); then About the data (the Sources page), the data's last month and the last update, and
// Collapse (or Ctrl B: icons only, remembered in atlas.nav.collapsed).
// The width it takes is --side-w on <html>, which the top bar, the page area (App.js) and the map (global.css
// .home-page) start after. On a phone it is a drawer over the page (`open`, from the top bar's menu button), closed by a
// pick, Esc or the scrim.
export const SIDE_WIDE = 216, SIDE_NARROW = 60;
// The Reference group (Sources) is the foot's About the data link, not a list of its own
const FOOT_GROUP = "reference";

export default function SideBar({ active, phone, open, onClose, updated, dataThrough, onOperator }) {
  const [collapsed, setCollapsed] = useRemembered("atlas.nav.collapsed", false);
  const [pinsOpen, setPinsOpen] = useRemembered("atlas.nav.pinsOpen", true);
  const [pins] = usePins();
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
  let brand = <Logo size={20} fontSize={20} byline="logo" />;
  if (narrow) brand = <Mark size={20} />;
  // About the data is the Sources page: picked like a page when it is open
  let aboutLook = s.link, aboutCurrent;
  if (active === "source-info") {
    aboutLook = { ...s.link, ...s.linkOn };
    aboutCurrent = "page";
  }
  let pinsIcon = ChevronRight;
  if (pinsOpen) pinsIcon = ChevronDown;
  const pickOperator = name => {
    onOperator(name);
    if (phone) onClose();
  };
  return (
    <>
      {phone && <div style={s.scrim} onClick={onClose} aria-hidden="true" />}
      <nav className="side-bar nav-chrome" style={barStyle} aria-label="Pages">
        {!phone && (
          <a href="#/" style={styleNarrow(s.brand, narrow, s.brandNarrow)} aria-label="Atlas, Home">{brand}</a>
        )}
        <div style={s.scroll}>
          <div style={s.groups}>
            {GROUPS.filter(group => group.key !== FOOT_GROUP).map(group => (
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
            {!narrow && pins.length > 0 && (
              <div style={s.group}>
                <button type="button" style={s.pinsHead} onClick={() => setPinsOpen(!pinsOpen)} aria-expanded={pinsOpen}>
                  <Icon as={pinsIcon} size={13} />Pinned <span>{pins.length}</span>
                </button>
                {pinsOpen && pins.map(name => <PinnedOperator key={name} name={name} onOpen={() => pickOperator(name)} />)}
              </div>
            )}
          </div>
        </div>
        <div style={s.foot}>
          <a href="#/sources" style={styleNarrow(aboutLook, narrow, s.linkNarrow)} className="side-bar-link"
            title="About the data" aria-current={aboutCurrent} onClick={() => { if (phone) onClose(); }}>
            <Icon as={BookOpen} size={16} />
            {!narrow && <span style={s.label}>About the data</span>}
          </a>
          {!narrow && (dataThrough || updated) && (
            <div style={s.updated}>
              {dataThrough && <div>Data through {dataThrough}</div>}
              {updated && <div>Updated {updated}</div>}
            </div>
          )}
          {!phone && (
            <button type="button" style={styleNarrow(s.toggle, narrow, s.linkNarrow)} onClick={() => setCollapsed(!collapsed)}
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

// Each operator's latest avg boe/d (all provinces), fetched once per session from the Operators page's own series
const latestRates = new Map();
function latestRate(name) {
  if (!latestRates.has(name)) {
    latestRates.set(name, getProduction(name).then(d => {
      const all = (d.rows || []).filter(r => r.province === "All" && r.boe_per_day != null);
      if (!all.length) return null;
      return all[all.length - 1].boe_per_day;
    }).catch(() => null));
  }
  return latestRates.get(name);
}

function PinnedOperator({ name, onOpen }) {
  const [rate, setRate] = useState(null);
  useEffect(() => {
    let current = true;
    latestRate(name).then(v => { if (current) setRate(v); });
    return () => { current = false; };
  }, [name]);
  let value = "";
  if (rate != null) value = compact(rate);
  return (
    <button type="button" style={s.pin} onClick={onOpen} className="side-bar-link" title={`${name} · avg boe/d`}>
      <span style={s.pinName}>{name}</span>
      <span style={s.pinValue}>{value}</span>
    </button>
  );
}

// a style with its narrow (icons only) version laid over it when the bar is narrow
function styleNarrow(base, narrow, extra) {
  if (narrow) return { ...base, ...extra };
  return base;
}

const s = {
  bar: { position: "fixed", top: 0, left: 0, bottom: 0, zIndex: 11, boxSizing: "border-box", display: "flex",
         flexDirection: "column", gap: 8, padding: "0 10px 12px", background: C.bg, borderRight: `1px solid ${C.line}` },
  drawer: { width: 260, zIndex: 31, paddingTop: 12, background: C.surface, boxShadow: C.shadowDialog },
  scrim: { position: "fixed", inset: 0, zIndex: 30, background: C.scrim },
  // the mark, as tall as the top bar so it sits level with it
  brand: { display: "flex", alignItems: "center", height: "var(--nav-h, 56px)", flex: "none", padding: "0 6px",
           textDecoration: "none", boxSizing: "border-box" },
  brandNarrow: { justifyContent: "center", padding: 0 },
  // the pages and pins scroll only when the window is too short for them
  scroll: { flex: 1, minHeight: 0, overflowY: "auto", paddingTop: 6 },
  groups: { display: "flex", flexDirection: "column", gap: 14 },
  group: { display: "flex", flexDirection: "column", gap: 1 },
  heading: { fontSize: 11.5, fontWeight: 500, color: C.muted, padding: "0 10px 4px" },
  rule: { height: 1, background: C.line, margin: "0 8px 6px" },
  link: { display: "flex", alignItems: "center", gap: 10, padding: "6px 10px", borderRadius: R.control, fontSize: 13.5,
          fontWeight: 500, color: C.textSoft, textDecoration: "none", whiteSpace: "nowrap" },
  linkOn: { background: C.raised, color: C.text, fontWeight: 600 },
  linkNarrow: { justifyContent: "center", padding: "8px 0" },
  label: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" },
  pinsHead: { display: "flex", alignItems: "center", gap: 6, padding: "0 10px 4px 6px", border: "none", background: "none",
              color: C.muted, fontFamily: "inherit", fontSize: 11.5, fontWeight: 500, cursor: "pointer", textAlign: "left" },
  pin: { display: "flex", alignItems: "center", gap: 8, padding: "6px 10px", borderRadius: R.control, border: "none",
         background: "none", color: C.text, fontFamily: "inherit", fontSize: 13, fontWeight: 500, cursor: "pointer",
         textAlign: "left" },
  pinName: { flex: 1, minWidth: 0, overflow: "hidden", display: "-webkit-box", WebkitLineClamp: 2,
             WebkitBoxOrient: "vertical", lineHeight: 1.25 },
  pinValue: { fontSize: 12.5, fontWeight: 600, color: C.good, fontVariantNumeric: "tabular-nums", flex: "none" },
  foot: { display: "flex", flexDirection: "column", gap: 4, borderTop: `1px solid ${C.line}`, paddingTop: 8, flex: "none" },
  updated: { fontSize: 12, color: C.muted, padding: "2px 10px 4px", lineHeight: 1.5 },
  toggle: { display: "flex", alignItems: "center", gap: 10, padding: "6px 10px", borderRadius: R.control, fontSize: 13,
            fontWeight: 500, color: C.muted, background: "none", border: "none", cursor: "pointer", textAlign: "left",
            fontFamily: "inherit" },
  kbd: { fontSize: 11, color: C.muted, border: `1px solid ${C.line}`, borderRadius: 4, padding: "0 5px",
         fontFamily: "inherit" }
};
