import React, { useEffect } from "react";
import { X } from "lucide-react";
import Icon from "../common/Icon";
import { C, R } from "../../styles/theme";

// Home's side navbar: a slim rail of icons on the left (each a panel: Filters, Layers, Data...) and the one
// panel open beside it; clicking the open panel's icon again, its ×, or Esc closes it, leaving only the rail and the
// map. On a phone (`compact`) the rail is a tab bar along the bottom and the panel slides up above it as a sheet.
// items: [{ key, label, icon, badge, lit, bottom }] (bottom: drawn after the footer, at the rail's very end: About) (badge: a number or true for a dot; lit: the icon in ink with a subject-blue count, e.g. while a
// selection exists); `panels` = { key: content }. `footer` = one more button at the bottom of the rail (the end of the tab
// bar on a phone) that runs its own `onClick` instead of opening a panel (the guided demo).
export default function SideNav({ items, active, onActive, panels, footer, compact = false }) {
  useEffect(() => {
    if (!active) return;
    const key = e => { if (e.key === "Escape" && !e.defaultPrevented && !document.querySelector("[role=dialog]")) onActive(null); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [active, onActive]);
  const current = items.find(i => i.key === active);
  // desktop: a rail on the left and a side panel; phone: a tab bar along the bottom and a sheet above it
  let navClass = "side-rail";
  let panelClass = "side-panel float-panel";
  let iconSize = 20;
  if (compact) {
    navClass = "side-tabs";
    panelClass = "side-sheet float-panel";
    iconSize = 19;
  }
  // clicking the open panel's icon again closes it
  const toggle = key => {
    if (active === key) onActive(null);
    else onActive(key);
  };
  return (
    <>
      <nav className={`${navClass} dark-chrome`} aria-label="Map panels">
        {items.filter(i => !i.bottom).map(item => (
          <PanelButton key={item.key} item={item} active={active} compact={compact} iconSize={iconSize} onClick={toggle} />
        ))}
        {footer && (
          <button type="button" className={buttonClass("side-rail-button side-rail-footer", footer.lit)}
            title={footer.label} aria-label={footer.label} onClick={footer.onClick}>
            <Icon as={footer.icon} size={iconSize} />
            {compact && <span className="side-tab-label">{footer.label}</span>}
          </button>
        )}
        {items.filter(i => i.bottom).map(item => (
          <PanelButton key={item.key} item={item} active={active} compact={compact} iconSize={iconSize} onClick={toggle} />
        ))}
      </nav>
      {current && (
        <section className={panelClass} aria-label={current.label}>
          <div style={s.head}>
            <span style={s.title}><Icon as={current.icon} />{current.label}</span>
            <button type="button" style={s.close} onClick={() => onActive(null)} aria-label={`Close ${current.label}`}>
              <Icon as={X} size={16} />
            </button>
          </div>
          <div style={s.body}>{panels[current.key]}</div>
        </section>
      )}
    </>
  );
}

// One panel's rail button (a tab on a phone): pressed while its panel is open
function PanelButton({ item, active, compact, iconSize, onClick }) {
  const { key, label, icon, badge, lit } = item;
  return (
    <button type="button" className={buttonClass("side-rail-button", lit)} aria-pressed={active === key}
      title={label} aria-label={label} onClick={() => onClick(key)}>
      <Icon as={icon} size={iconSize} />
      {compact && <span className="side-tab-label">{label.split(" ")[0]}</span>}
      <Badge badge={badge} lit={lit} />
    </button>
  );
}

// a rail button's classes; "lit" draws its icon in ink
function buttonClass(base, lit) {
  if (lit) return `${base} lit`;
  return base;
}

// a number badge is a count (subject blue while lit), `true` a dot; no badge (or 0) shows nothing
function Badge({ badge, lit }) {
  if (!badge) return null;
  if (typeof badge !== "number") return <span className="side-badge" style={s.dot} />;
  let style = s.count;
  if (lit) style = s.litCount;
  return <span className="side-badge" style={style}>{badge}</span>;
}

const s = {
  head: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "10px 12px 8px 14px",
          borderBottom: `1px solid ${C.line}`, flex: "none" },
  title: { display: "inline-flex", alignItems: "center", gap: 8, fontSize: 14, fontWeight: 600, color: C.text },
  close: { display: "flex", alignItems: "center", justifyContent: "center", width: 28, height: 28, border: "none",
           borderRadius: R.chip, background: C.raised, color: C.textSoft, cursor: "pointer" },
  body: { flex: 1, minHeight: 0, overflowY: "auto", overflowX: "hidden" },
  count: { minWidth: 16, height: 16, padding: "0 4px", fontSize: 10, fontWeight: 700, lineHeight: "16px",
           background: C.textSoft, color: C.onInk },
  litCount: { minWidth: 16, height: 16, padding: "0 4px", fontSize: 10, fontWeight: 700, lineHeight: "16px",
              background: C.subject, color: C.onInk },
  dot: { width: 8, height: 8, borderRadius: "50%", background: C.subject }
};
