import React, { useState } from "react";
import Card from "../components/common/Card";
import SourceRow from "../components/sources/SourceRow";
import CoverageMatrix, { STATUS } from "../components/sources/CoverageMatrix";
import CoverageNote from "../components/data/CoverageNote";
import { SOURCES, NOT_COVERED, BRIEF } from "../constants/sources";
import { C, ui } from "../styles/theme";
import UpdatesPanel from "../components/updates/UpdatesPanel";
import { ago } from "../utils/updates";

const PROVIDERS = [...new Set(SOURCES.map(source => source.provider))];
const REGIONS = ["All", ...new Set(SOURCES.flatMap(source => source.regions))];
// Sources grouped by provider (in first-seen order), so the matrix's columns and the lists keep providers together
const ORDERED = [...SOURCES].sort((a, b) => PROVIDERS.indexOf(a.provider) - PROVIDERS.indexOf(b.provider));

// The public data sources Atlas is built on. Top to bottom: what they add up to (sources, providers, how much of the
// brief they cover), the coverage matrix (brief variables × sources), the sources by provider (filterable, each with
// how fresh it is from /status), what the production numbers cover (folded) and what isn't in the data yet. Longer
// explanations sit in tooltips and behind Details, not on the page.
export default function SourceInfo({ status, updates = { runs: [], sources: [], loaded: false } }) {
  const [provider, setProvider] = useState("All");
  const [region, setRegion] = useState("All");
  const shown = ORDERED.filter(src => provider === "All" || src.provider === provider)
    .filter(src => region === "All" || src.regions.includes(region));
  const parts = status ? status.data_note.replace(/^Data: /, "").split("; ") : [];
  const freshness = src => {
    const part = src.fresh && parts.find(p => p.startsWith(src.fresh));
    return part ? (part.match(/(retrieved|checked) \d{4}-\d{2}-\d{2}|\d{4}-\d{2} to \d{4}-\d{2}/) || [part])[0] : null;
  };
  const counts = Object.fromEntries(Object.keys(STATUS).map(k => [k, BRIEF.filter(v => v.status === k).length]));

  return (
    <div style={ui.page}>
      <section style={s.band} aria-label="Data sources">
        <div>
          <h1 style={s.h1}>Data sources</h1>
          {updates.runs[0] && (
            <div style={s.lastUpdate}>
              Last update {ago(updates.runs[0].finished_at)} · {updates.runs[0].changed} source{updates.runs[0].changed === 1 ? "" : "s"} updated
              {updates.runs[0].failed ? ` · ${updates.runs[0].failed} failed` : ""}
            </div>
          )}
        </div>
        <div style={s.stats}>
          <div style={s.stat}><span style={s.statValue}>{SOURCES.length}</span><span style={s.statLabel}>sources</span></div>
          <div style={s.stat}><span style={s.statValue}>{PROVIDERS.length}</span><span style={s.statLabel}>providers</span></div>
          <div style={s.coverage}>
            <span style={s.statLabel}>The brief's {BRIEF.length} variables</span>
            <span style={s.bar} role="img" aria-label={Object.keys(STATUS).map(k => `${counts[k]} ${STATUS[k].label.toLowerCase()}`).join(", ")}>
              {Object.keys(STATUS).filter(k => counts[k]).map(k => (
                <span key={k} style={{ ...s.segment, flexGrow: counts[k], background: STATUS[k].color }} />
              ))}
            </span>
            <span style={s.barLegend}>
              {Object.keys(STATUS).map(k => (
                <span key={k} style={s.legendItem}>
                  <span style={{ ...s.swatch, background: STATUS[k].color }} />{counts[k]} {STATUS[k].label.toLowerCase()}
                </span>
              ))}
            </span>
          </div>
        </div>
      </section>

      <UpdatesPanel runs={updates.runs} sources={updates.sources} loaded={updates.loaded} />

      <Card title="Coverage of the brief">
        <CoverageMatrix brief={BRIEF} sources={ORDERED} />
      </Card>

      <Card title="Sources">
        <div style={s.filters}>
          <div style={s.chips} role="group" aria-label="Filter by provider">
            {["All", ...PROVIDERS].map(p => (
              <button key={p} type="button" onClick={() => setProvider(p)} aria-pressed={provider === p}
                style={{ ...s.chip, ...(provider === p ? s.chipOn : {}) }}>
                {p}{p !== "All" && <span style={s.count}>{SOURCES.filter(x => x.provider === p).length}</span>}
              </button>
            ))}
          </div>
          <div style={s.chips} role="group" aria-label="Filter by province">
            {REGIONS.map(r => (
              <button key={r} type="button" onClick={() => setRegion(r)} aria-pressed={region === r}
                style={{ ...s.chip, ...(region === r ? s.chipOn : {}) }}>
                {r === "All" ? "All provinces" : r}{r !== "All" && <span style={s.count}>{SOURCES.filter(x => x.regions.includes(r)).length}</span>}
              </button>
            ))}
          </div>
        </div>
        {PROVIDERS.filter(p => shown.some(src => src.provider === p)).map(p => (
          <section key={p} style={s.group} aria-label={p}>
            <h2 style={s.groupTitle}>{p}<span style={s.groupCount}>{shown.filter(src => src.provider === p).length}</span></h2>
            {shown.filter(src => src.provider === p).map(src => (
              <SourceRow key={src.name} source={src} freshness={freshness(src)} />
            ))}
          </section>
        ))}
        {shown.length === 0 && <div style={ui.muted}>No source matches these filters.</div>}
      </Card>

      <CoverageNote />

      <Card title="Not in the data yet">
        <ul style={s.gaps}>
          {NOT_COVERED.map(gap => <li key={gap.variable} style={s.gap} title={`Could come from: ${gap.from}`}>{gap.variable}</li>)}
        </ul>
      </Card>
    </div>
  );
}

const s = {
  lastUpdate: { fontSize: 13, color: C.cyanText, marginTop: 6 },
  band: {
    ...ui.card, display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "18px 32px",
    padding: "20px 24px", borderLeft: `4px solid ${C.gold}`
  },
  h1: { margin: 0, fontSize: 28, fontWeight: 700, color: C.text, lineHeight: 1.15 },
  stats: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "14px 28px" },
  stat: { display: "flex", flexDirection: "column" },
  statValue: { fontSize: 40, fontWeight: 700, color: C.text, lineHeight: 1 },
  statLabel: { fontSize: 12, color: C.muted, fontWeight: 700 },
  coverage: { display: "flex", flexDirection: "column", gap: 6, minWidth: 240 },
  // Segments separated by a 2px gap in the card colour, never a stroke
  bar: { display: "flex", gap: 2, height: 12, borderRadius: 8, overflow: "hidden" },
  segment: { flexBasis: 0 },
  barLegend: { display: "flex", flexWrap: "wrap", gap: "2px 12px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: C.textSoft },
  swatch: { width: 9, height: 9, borderRadius: 8 },
  filters: { display: "flex", flexWrap: "wrap", gap: "8px 24px", marginBottom: 6 },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  chip: {
    display: "inline-flex", alignItems: "center", gap: 6, background: C.raised, border: "1px solid transparent",
    borderRadius: 999, color: C.textSoft, cursor: "pointer", fontFamily: "inherit", fontSize: 13, padding: "5px 12px"
  },
  chipOn: { color: C.cyanText, background: C.cyanTint, border: "1px solid rgba(72, 184, 200, 0.35)", fontWeight: 600 },
  count: { fontSize: 11, opacity: 0.75 },
  group: { marginTop: 14 },
  groupTitle: { display: "flex", alignItems: "center", gap: 8, margin: "0 0 2px", fontSize: 12, fontWeight: 700, color: C.gold },
  groupCount: { fontSize: 11, color: C.black, background: C.gold, borderRadius: 10, padding: "0 7px", letterSpacing: 0 },
  gaps: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexWrap: "wrap", gap: 8 },
  gap: { background: C.header, border: `1px dashed ${C.border}`, borderRadius: 8, padding: "6px 10px", fontSize: 13,
         color: C.text, cursor: "default" }
};
