import React from "react";
import Sparkline from "./Sparkline";
import { C, ui } from "../../styles/theme";
import { whole, signedPct, changeColor, changeGlyph } from "./units";

// The page's lead: the operator (with its company group when the name differs, and its BA codes) and its one hero
// figure, total production in the last month shown, with how it moved and its last 12 months as a trend line.
// `action`: an optional control under the name (the Export CSV button).
//   hero: { value, unit, caption, changes: [{ label, value }], trend: [numbers], upIsGood }
export default function OverviewHeader({ name, groupName, codes, hero, action }) {
  const group = groupName && groupName.toUpperCase() !== name.toUpperCase() ? `${groupName} · ` : "";
  return (
    <section style={s.band} aria-label={`${name}: overview`}>
      <div style={s.who}>
        <h1 style={s.name}>{name}</h1>
        <div style={s.meta}>{group}{codes.length} BA code{codes.length === 1 ? "" : "s"}</div>
        {action && <div style={s.action}>{action}</div>}
      </div>
      {hero && (
        <div style={s.hero}>
          <span style={s.heroLabel}>{hero.caption}</span>
          <div style={s.heroRow}>
            <span style={s.heroValue}>{hero.value == null ? "—" : whole(hero.value)}</span>
            <span style={s.heroUnit}>{hero.unit}</span>
          </div>
          <div style={s.heroFoot}>
            <div style={s.changes}>
              {hero.changes.map(c => {
                const color = changeColor(c.value, hero.upIsGood !== false);
                const ink = color ? { color } : {};
                return (
                  <span key={c.label} style={s.change}>
                    <b style={{ ...s.changeValue, ...ink }}>
                      <span aria-hidden="true" style={s.arrow}>{changeGlyph(c.value)}</span>{c.value == null ? "—" : signedPct(c.value)}
                    </b> {c.label}
                  </span>
                );
              })}
            </div>
            <Sparkline values={hero.trend} width={150} height={36} />
          </div>
        </div>
      )}
    </section>
  );
}

const s = {
  band: {
    ...ui.card, display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "18px 32px",
    padding: "20px 24px", borderLeft: `4px solid ${C.gold}`
  },
  who: { display: "flex", flexDirection: "column", gap: 6, minWidth: 0, flex: "1 1 320px" },
  name: { margin: 0, fontSize: 30, fontWeight: 700, color: C.text, lineHeight: 1.15 },
  meta: { fontSize: 13, color: C.muted },
  action: { marginTop: 6 },
  hero: { display: "flex", flexDirection: "column", gap: 4, flex: "0 1 auto", minWidth: 0 },
  heroLabel: { ...ui.label, color: C.gold },
  heroRow: { display: "flex", alignItems: "baseline", gap: 10, flexWrap: "wrap" },
  // The one hero figure on the page: >= 48px, same sans as everything else, proportional figures
  heroValue: { fontSize: 52, fontWeight: 700, color: C.text, lineHeight: 1.05 },
  heroUnit: { fontSize: 16, color: C.textSoft },
  heroFoot: { display: "flex", alignItems: "flex-end", gap: 20, flexWrap: "wrap" },
  changes: { display: "flex", flexDirection: "column", gap: 2 },
  change: { fontSize: 13, color: C.textSoft, whiteSpace: "nowrap" },
  arrow: { fontSize: 10, marginRight: 4 },
  changeValue: { color: C.text, fontVariantNumeric: "tabular-nums" }
};
