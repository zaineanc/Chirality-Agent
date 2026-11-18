import React, { useEffect } from "react";
import { X } from "lucide-react";
import Icon from "../common/Icon";
import { C, R } from "../../styles/theme";

// Home's side navbar: a slim rail of icons on the left (each a panel: Filters, Layers, Report and status...) and the one
// panel open beside it; clicking the open panel's icon again, its ×, or Esc closes it, leaving only the rail and the
// map. On a phone (`compact`) the rail is a tab bar along the bottom and the panel slides up above it as a sheet.
// items: [{ key, label, icon, badge, lit }] (badge: a number or true for a dot; lit: the icon in ink with a subject-blue count, e.g. while a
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
  return (
    <>
      <nav className={compact ? "side-tabs" : "side-rail"} aria-label="Map panels">
        {items.map(({ key, label, icon, badge, lit }) => (
          <button key={key} type="button" className={`side-rail-button${lit ? " lit" : ""}`} aria-pressed={active === key} title={label}
            aria-label={label} onClick={() => onActive(active === key ? null : key)}>
            <Icon as={icon} size={compact ? 19 : 20} />
            {compact && <span className="side-tab-label">{label.split(" ")[0]}</span>}
            {badge ? <span className="side-badge" style={typeof badge === "number" ? (lit ? s.litCount : s.count) : s.dot}>
              {typeof badge === "number" ? badge : ""}</span> : null}
          </button>
        ))}
        {footer && (
          <button type="button" className={`side-rail-button side-rail-footer${footer.lit ? " lit" : ""}`} title={footer.label}
            aria-label={footer.label} onClick={footer.onClick}>
            <Icon as={footer.icon} size={compact ? 19 : 20} />
            {compact && <span className="side-tab-label">{footer.label}</span>}
          </button>
        )}
      </nav>
      {current && (
        <section className={compact ? "side-sheet float-panel" : "side-panel float-panel"} aria-label={current.label}>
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
