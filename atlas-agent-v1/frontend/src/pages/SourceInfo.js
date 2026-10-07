import React, { useState } from "react";
import Card from "../components/common/Card";
import InfoTip from "../components/common/InfoTip";
import SourceRow from "../components/sources/SourceRow";
import CoverageMatrix, { STATUS } from "../components/sources/CoverageMatrix";
import CoverageNote from "../components/data/CoverageNote";
import { SOURCES, NOT_COVERED, BRIEF } from "../constants/sources";
import { C, ui } from "../styles/theme";

const PROVIDERS = [...new Set(SOURCES.map(source => source.provider))];
const REGIONS = ["All", ...new Set(SOURCES.flatMap(source => source.regions))];
// Sources grouped by provider (in first-seen order), so the matrix's columns and the lists keep providers together
const ORDERED = [...SOURCES].sort((a, b) => PROVIDERS.indexOf(a.provider) - PROVIDERS.indexOf(b.provider));
const BRIEF_LABELS = Object.fromEntries(BRIEF.map(v => [v.key, v.label]));

// The public data sources Atlas is built on. Top to bottom: what they add up to (sources, providers, how much of the
// brief they cover), the coverage matrix (brief variables × sources), the sources by provider (filterable, each with
// how fresh it is from /status), what the production numbers cover, and what isn't in the data yet.
export default function SourceInfo({ status }) {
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
        <div style={s.intro}>
          <span style={ui.label}>Data sources</span>
          <h1 style={s.h1}>
            Where every number comes from
            <InfoTip label="About Atlas">
              Atlas is Chirality Research's internal tool for researching Alberta oil and gas operators. It downloads
              these public sources into a database and turns them into cited operator reports and a dataset (the
              operator summary). Every number is calculated by Atlas, not by the AI; the AI writes the report around
              those numbers in one request and cites every fact. Our own notes guide it but are never cited. Alberta,
              plus Saskatchewan where a source says so; the data updates when someone runs Update data.
            </InfoTip>
          </h1>
          <p style={s.lead}>Public regulatory and government data, downloaded into Atlas's database and cited in every report.</p>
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

      <Card title="Coverage of the brief" aside={<span style={ui.muted}>a dot = the source feeds that variable</span>}
        info="The brief's variables (rows) against Atlas's sources (columns). Covered: answered from the data for every target. Partial: answered in part (the note says what's missing). Limited: only for some operators. What could fill the gaps is listed at the bottom of the page.">
        <CoverageMatrix brief={BRIEF} sources={ORDERED} />
      </Card>

      <Card title="The sources" aside={<span style={ui.muted}>{shown.length} of {SOURCES.length}</span>}
        info="Each source: what it is, how reports cite it, its links and when it was last downloaded (green dot). Details opens what it contains, what Atlas uses it for, how it updates and its caveats.">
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
              <SourceRow key={src.name} source={src} freshness={freshness(src)}
                briefLabels={src.feeds.map(k => BRIEF_LABELS[k]).filter(Boolean)} />
            ))}
          </section>
        ))}
        {shown.length === 0 && <div style={ui.muted}>No source matches these filters.</div>}
      </Card>

      <CoverageNote open />

      <Card title="Not in the data yet" info="Reports list these under Data gaps. Next to each: the kind of source that could fill it.">
        <ul style={s.gaps}>
          {NOT_COVERED.map(gap => (
            <li key={gap.variable} style={s.gap}>
              <span style={s.gapTerm}>{gap.variable}</span>
              <span style={s.gapFrom}>{gap.from}</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

const s = {
  band: {
    ...ui.card, display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "18px 32px",
    padding: "20px 24px", borderLeft: `4px solid ${C.gold}`
  },
  intro: { display: "flex", flexDirection: "column", gap: 6, flex: "1 1 360px", minWidth: 0 },
  h1: { display: "inline-flex", alignItems: "center", gap: 6, margin: 0, fontSize: 28, fontWeight: 700, color: C.text, lineHeight: 1.15 },
  lead: { margin: 0, fontSize: 14, color: C.textSoft },
  stats: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "14px 28px" },
  stat: { display: "flex", flexDirection: "column" },
  statValue: { fontSize: 40, fontWeight: 700, color: C.text, lineHeight: 1 },
  statLabel: { fontSize: 12, color: C.muted, textTransform: "uppercase", letterSpacing: "0.06em", fontWeight: 700 },
  coverage: { display: "flex", flexDirection: "column", gap: 6, minWidth: 240 },
  // Segments separated by a 2px gap in the card colour, never a stroke
  bar: { display: "flex", gap: 2, height: 12, borderRadius: 2, overflow: "hidden" },
  segment: { flexBasis: 0 },
  barLegend: { display: "flex", flexWrap: "wrap", gap: "2px 12px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: C.textSoft },
  swatch: { width: 9, height: 9, borderRadius: 2 },
  filters: { display: "flex", flexWrap: "wrap", gap: "8px 24px", marginBottom: 6 },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  chip: {
    display: "inline-flex", alignItems: "center", gap: 6, background: "transparent", border: `1px solid ${C.border}`,
    borderRadius: 2, color: C.textSoft, cursor: "pointer", fontFamily: "inherit", fontSize: 13, padding: "5px 12px"
  },
  chipOn: { border: `1px solid ${C.gold}`, color: C.black, background: C.gold, fontWeight: 700 },
  count: { fontSize: 11, opacity: 0.75 },
  group: { marginTop: 14 },
  groupTitle: { display: "flex", alignItems: "center", gap: 8, margin: "0 0 2px", fontSize: 12, fontWeight: 700, color: C.gold,
                textTransform: "uppercase", letterSpacing: "0.08em" },
  groupCount: { fontSize: 11, color: C.black, background: C.gold, borderRadius: 10, padding: "0 7px", letterSpacing: 0 },
  gaps: { listStyle: "none", margin: 0, padding: 0, display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(300px, 100%), 1fr))", gap: 10 },
  gap: { display: "flex", flexDirection: "column", gap: 4, background: C.header, border: `1px dashed ${C.border}`, borderRadius: 2,
         padding: "10px 12px" },
  gapTerm: { fontSize: 14, fontWeight: 700, color: C.text },
  gapFrom: { fontSize: 12, color: C.muted, lineHeight: 1.4 }
};
