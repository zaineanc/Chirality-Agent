import React, { useState } from "react";
import SourceRow from "../components/sources/SourceRow";
import CoverageMatrix, { STATUS } from "../components/sources/CoverageMatrix";
import CoverageNote from "../components/data/CoverageNote";
import ViewList from "../components/data/ViewList";
import { UpdateHistory, UpdateSources } from "../components/updates/UpdatesPanel";
import { SOURCES, NOT_COVERED, BRIEF } from "../constants/sources";
import { C, FONT_DISPLAY, R, ui } from "../styles/theme";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import { ago, sourceState } from "../utils/updates";

const PROVIDERS = [...new Set(SOURCES.map(source => source.provider))];
const REGIONS = [...new Set(SOURCES.flatMap(source => source.regions))];
// Sources grouped by provider (in first-seen order), so the matrix's columns and the lists keep providers together
const ORDERED = [...SOURCES].sort((a, b) => PROVIDERS.indexOf(a.provider) - PROVIDERS.indexOf(b.provider));
const SECTIONS = ["update", "history", "sources", "brief", "production", "gaps"];

// The public data sources Atlas is built on, as one screen (on a wide screen the page never scrolls): a list of
// sections on the left (each with its headline figure), the section picked on the right, scrolling inside its panel.
// Sections: update sources (freshness, update buttons, the log), update history, the sources (provider and province
// dropdowns, each source's details folded), coverage of the brief (the matrix), what the production numbers cover and
// what isn't in the data yet. On a phone the sections are a row of tabs and the page scrolls. Every section stays
// mounted, so ticked sources, an open log or a scroll position survive switching sections.
export default function SourceInfo({ status, updates = { runs: [], sources: [], retry: [], loaded: false }, jobState }) {
  const phone = useMediaQuery("(max-width: 860px)");
  const [saved, setSection] = useRemembered("atlas.sources.section", "update");
  const section = SECTIONS.includes(saved) ? saved : "update";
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
  const states = updates.sources.map(sourceState);
  const failed = states.filter(st => st.label === "Failed").length;
  const unchecked = states.filter(st => st.label === "Not checked yet").length;
  const latest = updates.runs[0];

  const sections = [
    { key: "update", label: "Update sources", value: `${updates.sources.length || "—"} sources`,
      sub: [failed && `${failed} failed`, unchecked && `${unchecked} not checked`].filter(Boolean).join(" · ") || "All checked",
      render: () => <UpdateSources sources={updates.sources} retry={updates.retry} jobState={jobState} /> },
    { key: "history", label: "Update history", value: latest ? ago(latest.finished_at) : "—",
      sub: latest ? `${latest.changed} updated${latest.failed ? ` · ${latest.failed} failed` : ""}` : "No update yet",
      render: () => <UpdateHistory runs={updates.runs} loaded={updates.loaded} /> },
    { key: "sources", label: "Sources", value: `${SOURCES.length} sources`, sub: `${PROVIDERS.length} providers`,
      controls: (
        <>
          <Select label="Provider" value={provider} onChange={setProvider}
            options={[["All", "All providers"], ...PROVIDERS.map(p => [p, `${p} (${SOURCES.filter(x => x.provider === p).length})`])]} />
          <Select label="Province" value={region} onChange={setRegion}
            options={[["All", "All provinces"], ...REGIONS.map(r => [r, `${r} (${SOURCES.filter(x => x.regions.includes(r)).length})`])]} />
        </>
      ),
      render: () => (
        <>
          {PROVIDERS.filter(p => shown.some(src => src.provider === p)).map(p => (
            <section key={p} style={st.group} aria-label={p}>
              <h3 style={st.groupTitle}>{p}<span style={st.groupCount}>{shown.filter(src => src.provider === p).length}</span></h3>
              {shown.filter(src => src.provider === p).map(src => (
                <SourceRow key={src.name} source={src} freshness={freshness(src)} />
              ))}
            </section>
          ))}
          {shown.length === 0 && <div style={ui.muted}>No source matches these filters.</div>}
        </>
      ) },
    { key: "brief", label: "Coverage of the brief", value: `${counts.covered} of ${BRIEF.length} covered`,
      sub: Object.keys(STATUS).filter(k => k !== "covered" && counts[k]).map(k => `${counts[k]} ${STATUS[k].label.toLowerCase()}`).join(" · "),
      bar: counts,
      render: () => <CoverageMatrix brief={BRIEF} sources={ORDERED} /> },
    { key: "production", label: "Production numbers", value: "What they cover",
      render: () => <CoverageNote open /> },
    { key: "gaps", label: "Not in the data yet", value: `${NOT_COVERED.length} variables`,
      render: () => (
        <ul style={st.gaps}>
          {NOT_COVERED.map(gap => (
            <li key={gap.variable} style={st.gap} title={`Could come from: ${gap.from}`}>{gap.variable}</li>
          ))}
        </ul>
      ) }
  ];

  return (
    <div style={phone ? st.pagePhone : st.page}>
      {phone ? (
        <div style={st.phoneHead}>
          <h1 style={st.h1}>Sources</h1>
          <ViewList views={sections.map(x => ({ key: x.key, label: x.label }))} value={section} onChange={setSection}
            horizontal controls="sources-stage" label="Sections" />
        </div>
      ) : (
        <aside style={st.rail}>
          <div style={st.railHead}>
            <h1 style={st.h1}>Sources</h1>
            {latest && <div style={st.lastUpdate}>Last update {ago(latest.finished_at)}</div>}
          </div>
          <ViewList views={sections.map(x => ({ key: x.key, label: x.label, value: x.value, sub: x.sub }))}
            value={section} onChange={setSection} controls="sources-stage" label="Sections" />
        </aside>
      )}

      {sections.map(x => (
        <section key={x.key} id={x.key === section ? "sources-stage" : undefined} role="tabpanel" aria-label={x.label}
          hidden={x.key !== section} style={x.key === section ? (phone ? st.stagePhone : st.stage) : undefined}>
          <div style={st.stageHead}>
            <h2 style={st.title}>{x.label}</h2>
            {x.bar && <BriefBar counts={x.bar} />}
            {x.controls && <div style={st.controls}>{x.controls}</div>}
          </div>
          <div style={phone ? undefined : st.scroll}>{x.render()}</div>
        </section>
      ))}
    </div>
  );
}

// The brief's variables as one bar of covered / partial / limited, with its legend
function BriefBar({ counts }) {
  return (
    <div style={st.coverage}>
      <span style={st.bar} role="img" aria-label={Object.keys(STATUS).map(k => `${counts[k]} ${STATUS[k].label.toLowerCase()}`).join(", ")}>
        {Object.keys(STATUS).filter(k => counts[k]).map(k => (
          <span key={k} style={{ ...st.segment, flexGrow: counts[k], background: STATUS[k].color }} />
        ))}
      </span>
      <span style={st.barLegend}>
        {Object.keys(STATUS).map(k => (
          <span key={k} style={st.legendItem}>
            <span style={{ ...st.swatch, background: STATUS[k].color }} />{counts[k]} {STATUS[k].label.toLowerCase()}
          </span>
        ))}
      </span>
    </div>
  );
}

// A labelled dropdown. options: [[value, text]]
function Select({ label, value, onChange, options }) {
  return (
    <label style={st.select}>
      <span style={st.selectLabel}>{label}</span>
      <select value={value} onChange={e => onChange(e.target.value)} style={st.selectBox}>
        {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select>
    </label>
  );
}

const st = {
  // Wide screens: the page fills the window under the top bar (App fixes the shell's height) and never scrolls
  page: { flex: 1, minHeight: 0, width: "100%", maxWidth: 1480, margin: "0 auto", padding: "16px 24px 18px",
          display: "grid", gridTemplateColumns: "268px minmax(0, 1fr)", gap: 16 },
  pagePhone: { padding: "12px 12px 20px", display: "flex", flexDirection: "column", gap: 12 },
  phoneHead: { display: "flex", flexDirection: "column", gap: 10 },
  rail: { display: "flex", flexDirection: "column", gap: 12, minHeight: 0, overflowY: "auto" },
  railHead: { padding: "2px 12px 0" },
  h1: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 24, fontWeight: 700, color: C.text, lineHeight: 1.15 },
  lastUpdate: { fontSize: 12, color: C.cyanText, marginTop: 4 },
  stage: { background: C.surface, borderRadius: R.panel, padding: "16px 20px 14px", minHeight: 0, minWidth: 0,
           display: "flex", flexDirection: "column", gap: 12 },
  stagePhone: { background: C.surface, borderRadius: R.panel, padding: "14px 14px 16px", minWidth: 0,
                display: "flex", flexDirection: "column", gap: 12 },
  stageHead: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 20px" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text },
  controls: { marginLeft: "auto", display: "flex", flexWrap: "wrap", gap: "8px 12px" },
  // The section's content scrolls inside the panel; the title and its controls stay in place
  scroll: { flex: "1 1 0", minHeight: 0, overflow: "auto", marginRight: -8, paddingRight: 8 },
  select: { display: "inline-flex", alignItems: "center", gap: 8 },
  selectLabel: { fontSize: 12, color: C.muted },
  selectBox: { ...ui.input, minWidth: 0, maxWidth: 220, fontSize: 13, padding: "5px 10px", cursor: "pointer" },
  coverage: { display: "flex", flexDirection: "column", gap: 5, minWidth: 220, flex: "0 1 320px" },
  // Segments separated by a 2px gap in the panel colour, never a stroke
  bar: { display: "flex", gap: 2, height: 10, borderRadius: 8, overflow: "hidden" },
  segment: { flexBasis: 0 },
  barLegend: { display: "flex", flexWrap: "wrap", gap: "2px 12px" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: C.textSoft },
  swatch: { width: 9, height: 9, borderRadius: 8 },
  group: { marginBottom: 12 },
  groupTitle: { display: "flex", alignItems: "center", gap: 8, margin: "0 0 2px", fontSize: 13, fontWeight: 600, color: C.muted,
                position: "sticky", top: 0, background: C.surface, padding: "4px 0", zIndex: 1 },
  groupCount: { fontSize: 12, color: C.muted, fontWeight: 400 },
  gaps: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexWrap: "wrap", gap: 8 },
  gap: { background: C.raised, borderRadius: R.control, padding: "6px 10px", fontSize: 13, color: C.text, cursor: "default" }
};
