import React, { useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { C, R } from "../../styles/theme";
import { PAGES, GROUPS } from "../../constants/pages";
import Icon from "../common/Icon";
import OperatorLogo from "../common/OperatorLogo";
import Logo, { CompanyMark } from "../common/Logo";
import useRemembered from "../../hooks/useRemembered";
import usePins from "../../hooks/usePins";
import { getProduction } from "../../api/client";
import { compact } from "../../utils/units";

// The app's page list down the left side, the whole window's height (as BarrelTrace's, user 2026-12-04): the Atlas
// mark at its top, level with the top bar; the pages in their groups (constants/pages.js), each under a heading that
// folds it (remembered in atlas.nav.folded; the current page's group never hides it), the current one on a raised fill;
// the operators pinned on the Operators page (Pinned, folds; each with its latest avg boe/d, a click opens it); then
// the foot group (Exports, About the data), the data's last month and the last update. Folding keeps the list short
// enough not to scroll on a short window.
// On a desktop it rests as icons only, and the page always starts after that rail (--side-w on <html>, which the top
// bar, the page area (App.js) and the map (global.css .home-page) read). The pointer over it (or keyboard focus in it)
// unfolds it over the page with a shadow, and leaving folds it back (user, 2026-12-04: "when you hover over the side
// navbar it unfolds out automatically"), so the page never reflows; Esc or a click outside folds it too. On a phone it is a drawer over the page (`open`, from the top bar's menu button), closed by a
// pick, Esc or the scrim.
const SIDE_WIDE = 216, SIDE_NARROW = 60;
const OPEN_MS = 120, CLOSE_MS = 250;  // hover: wait before unfolding, and before folding back after leaving
// The foot group (Exports, About the data) sits at the sidebar's foot, not in the list
const FOOT_GROUP = "foot";

export default function SideBar({ active, phone, open, onClose, updated, dataThrough, onOperator }) {
  const [expanded, setExpanded] = useState(false);
  const bar = useRef(null);
  // hover unfolds after a moment and folds a moment after leaving, so passing the pointer across doesn't flash it
  const timer = useRef(null);
  const later = (value, ms) => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setExpanded(value), ms);
  };
  useEffect(() => () => clearTimeout(timer.current), []);
  const [pinsOpen, setPinsOpen] = useRemembered("atlas.nav.pinsOpen", true);
  const [folded, setFolded] = useRemembered("atlas.nav.folded", []);
  const foldGroup = key => {
    if (folded.includes(key)) setFolded(folded.filter(k => k !== key));
    else setFolded([...folded, key]);
  };
  const [pins] = usePins();
  const narrow = !expanded && !phone;
  let width = SIDE_WIDE;
  if (narrow) width = SIDE_NARROW;
  // the page leaves room for the icon rail only: the expanded list lies over it
  let taken = SIDE_NARROW;
  if (phone) taken = 0;
  useEffect(() => {
    document.documentElement.style.setProperty("--side-w", `${taken}px`);
  }, [taken]);
  useEffect(() => {
    const onKey = e => {
      if (e.key === "Escape" && open) onClose();
      if (e.key === "Escape" && expanded) setExpanded(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [phone, open, onClose, expanded]);
  // a click anywhere outside the expanded list folds it back
  useEffect(() => {
    if (!expanded || phone) return undefined;
    const onDown = e => {
      if (bar.current && !bar.current.contains(e.target)) setExpanded(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [expanded, phone]);

  if (phone && !open) return null;
  let barStyle = { ...s.bar, width };
  if (expanded && !phone) barStyle = { ...barStyle, ...s.overlay };
  if (phone) barStyle = { ...s.bar, ...s.drawer };
  let brand = <Logo fontSize={20} byline="logo" />;
  if (narrow) brand = <CompanyMark size={28} />;
  let pinsIcon = ChevronRight;
  if (pinsOpen) pinsIcon = ChevronDown;
  // a pick closes the phone's drawer (on a desktop the list folds when the pointer leaves)
  const afterPick = () => {
    if (phone) onClose();
  };
  // desktop only: the pointer or keyboard focus unfolds it
  let hover = {};
  if (!phone) {
    hover = {
      onMouseEnter: () => later(true, OPEN_MS),
      onMouseLeave: () => later(false, CLOSE_MS),
      onFocus: () => later(true, 0),
      onBlur: e => { if (!e.currentTarget.contains(e.relatedTarget)) later(false, 0); }
    };
  }
  const pickOperator = name => {
    onOperator(name);
    afterPick();
  };
  return (
    <>
      {phone && <div style={s.scrim} onClick={onClose} aria-hidden="true" />}
      <nav ref={bar} className="side-bar nav-chrome" style={barStyle} aria-label="Pages" {...hover}>
        {!phone && (
          <a href="#/" style={styleNarrow(s.brand, narrow, s.brandNarrow)} aria-label="Atlas, Home">{brand}</a>
        )}
        <div style={s.scroll}>
          <div style={s.groups}>
            {GROUPS.filter(group => group.key !== FOOT_GROUP).map(group => {
              const pages = PAGES.filter(p => p.group === group.key);
              const open = narrow || !folded.includes(group.key);
              // a folded group still shows the page that is open
              let shown = pages;
              if (!open) shown = pages.filter(p => p.key === active);
              let foldIcon = ChevronDown;
              if (!open) foldIcon = ChevronRight;
              return (
                <div key={group.key} style={s.group}>
                  {!narrow && (
                    <button type="button" style={s.heading} onClick={() => foldGroup(group.key)} aria-expanded={open}>
                      {group.label}<Icon as={foldIcon} size={12} />
                    </button>
                  )}
                  {narrow && <div style={s.rule} aria-hidden="true" />}
                  {shown.map(page => (
                    <PageLink key={page.key} page={page} current={page.key === active} narrow={narrow}
                      onPick={afterPick} />
                  ))}
                </div>
              );
            })}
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
          {PAGES.filter(p => p.group === FOOT_GROUP).map(page => (
            <PageLink key={page.key} page={page} current={page.key === active} narrow={narrow}
              onPick={afterPick} />
          ))}
          {!narrow && (dataThrough || updated) && (
            <div style={s.updated}>
              {dataThrough && <div>Data through {dataThrough}</div>}
              {updated && <div>Updated {updated}</div>}
            </div>
          )}
        </div>
      </nav>
    </>
  );
}

// One page in the list: its icon and label (icons only when narrow, the label then in the popup), the current one raised
function PageLink({ page, current, narrow, onPick }) {
  let look = s.link;
  if (current) look = { ...s.link, ...s.linkOn };
  if (narrow) look = { ...look, ...s.linkNarrow };
  let ariaCurrent;
  if (current) ariaCurrent = "page";
  return (
    <a href={`#/${page.path}`} style={look} aria-current={ariaCurrent} className="side-bar-link" aria-label={page.label}
      onClick={onPick}>
      <Icon as={page.icon} size={16} />
      {!narrow && <span style={s.label}>{page.label}</span>}
    </a>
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
      <OperatorLogo name={name} size={18} />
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
         flexDirection: "column", gap: 8, padding: "0 10px 12px", background: C.bg, borderRight: `1px solid ${C.line}`,
         // it slides open and shut (its labels are cut off while it is narrower than them); no motion when asked
         overflow: "hidden", transition: "width var(--motion-slide), box-shadow var(--motion-slide)" },
  // expanded on a desktop: over the page (and the top bar's corner), with a float shadow
  overlay: { zIndex: 32, boxShadow: C.shadowFloat },
  drawer: { width: 260, zIndex: 31, paddingTop: 12, background: C.surface, boxShadow: C.shadowDialog },
  scrim: { position: "fixed", inset: 0, zIndex: 30, background: C.scrim },
  // the mark, as tall as the top bar so it sits level with it
  brand: { display: "flex", alignItems: "center", height: "var(--nav-h, 56px)", flex: "none", padding: "0 6px",
           textDecoration: "none", boxSizing: "border-box" },
  brandNarrow: { justifyContent: "center", padding: 0 },
  // the pages and pins scroll only when the window is too short for them
  scroll: { flex: 1, minHeight: 0, overflowY: "auto", overflowX: "hidden", paddingTop: 6 },
  groups: { display: "flex", flexDirection: "column", gap: 12 },
  group: { display: "flex", flexDirection: "column", gap: 1 },
  heading: { display: "flex", alignItems: "center", gap: 4, padding: "0 10px 4px", border: "none", background: "none",
             color: C.muted, fontFamily: "inherit", fontSize: 11.5, fontWeight: 500, cursor: "pointer", textAlign: "left" },
  rule: { height: 1, background: C.line, margin: "0 8px 6px" },
  link: { display: "flex", alignItems: "center", gap: 10, padding: "5px 10px", borderRadius: R.control, fontSize: 13.5,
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
  updated: { fontSize: 12, color: C.muted, padding: "2px 10px 4px", lineHeight: 1.5 }
};
