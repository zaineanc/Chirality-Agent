import React, { useState } from "react";
import Card from "../components/common/Card";
import InfoTip from "../components/common/InfoTip";
import SourceCard from "../components/sources/SourceCard";
import CoverageNote from "../components/data/CoverageNote";
import { SOURCES, NOT_COVERED } from "../constants/sources";
import { C, ui } from "../styles/theme";

const PROVIDERS = ["All", ...new Set(SOURCES.map(source => source.provider))];
const REGIONS = ["All", ...new Set(SOURCES.flatMap(source => source.regions))];

// The public data sources Atlas is built on, filterable by provider, and what isn't covered yet
export default function SourceInfo() {
  const [provider, setProvider] = useState("All");
  const [region, setRegion] = useState("All");
  // Grouped by provider, in the order of the filter chips
  const shown = SOURCES.filter(source => provider === "All" || source.provider === provider)
    .filter(source => region === "All" || source.regions.includes(region))
    .sort((a, b) => PROVIDERS.indexOf(a.provider) - PROVIDERS.indexOf(b.provider));

  return (
    <div style={ui.page}>
      <header style={s.header}>
        <h1 style={s.h1}>
          Data sources
          <InfoTip label="About Atlas">
            Atlas is Chirality Research's internal tool for researching Alberta oil and gas operators. It downloads
            these public sources into a database and turns them into cited operator reports and a dataset (the
            operator summary). Every number is calculated by Atlas, not by the AI; the AI writes the report around
            those numbers in one request and cites every fact. Our own notes guide it but are never cited. Alberta,
            plus Saskatchewan where a source says so; the data updates when someone runs Update data.
          </InfoTip>
        </h1>
        <p style={s.lead}>{SOURCES.length} public sources behind every report. Hover <b>ⓘ</b> for details.</p>
      </header>

      <div style={s.filters} role="group" aria-label="Filter by province">
        <span style={s.filterLabel}>Province</span>
        {REGIONS.map(r => (
          <button key={r} type="button" onClick={() => setRegion(r)} aria-pressed={region === r}
            style={{ ...s.chip, ...(region === r ? s.chipOn : {}) }}>
            {r}{r !== "All" && <span style={s.count}>{SOURCES.filter(x => x.regions.includes(r)).length}</span>}
          </button>
        ))}
      </div>

      <div style={s.filters} role="group" aria-label="Filter by provider">
        <span style={s.filterLabel}>Provider</span>
        {PROVIDERS.map(p => (
          <button key={p} type="button" onClick={() => setProvider(p)} aria-pressed={provider === p}
            style={{ ...s.chip, ...(provider === p ? s.chipOn : {}) }}>
            {p}{p !== "All" && <span style={s.count}>{SOURCES.filter(x => x.provider === p).length}</span>}
          </button>
        ))}
      </div>

      <div style={s.grid}>
        {shown.map(source => <SourceCard key={source.name} source={source} />)}
      </div>

      <CoverageNote open />

      <Card title="Not in the data yet" info="Reports list these under Data gaps. Next to each: the kind of source that could fill it.">
        <ul style={s.gaps}>
          {NOT_COVERED.map(gap => (
            <li key={gap.variable} style={s.gap}>
              <span style={s.gapTerm}>{gap.variable}</span>
              <InfoTip label={`Where ${gap.variable} could come from`}>{gap.from}</InfoTip>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

const s = {
  header: { display: "flex", flexDirection: "column", gap: 4 },
  h1: { display: "inline-flex", alignItems: "center", gap: 6, margin: 0, fontSize: 24, fontWeight: 700, color: C.text },
  lead: { margin: 0, fontSize: 14, color: C.muted },
  filters: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 },
  filterLabel: { ...ui.label, width: 70 },
  chip: {
    display: "inline-flex", alignItems: "center", gap: 6, background: C.panel, border: `1px solid ${C.border}`,
    borderRadius: 2, color: C.textSoft, cursor: "pointer", fontFamily: "inherit", fontSize: 13, padding: "5px 12px"
  },
  chipOn: { border: `1px solid ${C.gold}`, color: C.text, background: C.header },
  count: { fontSize: 11, color: C.muted },
  grid: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(340px, 100%), 1fr))", gap: 16 },
  gaps: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexWrap: "wrap", gap: 8 },
  gap: {
    display: "inline-flex", alignItems: "center", gap: 2, background: C.header, border: `1px solid ${C.border}`,
    borderRadius: 2, padding: "4px 6px 4px 10px"
  },
  gapTerm: { fontSize: 13, color: C.textSoft }
};
