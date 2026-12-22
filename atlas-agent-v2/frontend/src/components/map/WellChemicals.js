import React, { useMemo, useState } from "react";
import FillTable from "../tables/FillTable";
import StatTiles, { FigureList } from "../charts/StatTiles";
import PieChart from "../charts/PieChart";
import { PanelHead, panelStyle } from "../areas/AreaDetail";
import { fileName } from "../tables/DataTable";
import { PIE_COLOURS, PIE_OTHER } from "../operators/areasView";
import { C, ui, styleIf } from "../../styles/theme";

// A well's frac chemicals (More details' Chemicals page), laid out like the Operators page (user, 2026-12-04):
//   1. Jobs: "All jobs" and one chip per job (its dates) when the well has several, newest first
//   2. A segmented figures strip for the job picked (or every job): start, days, stages, water, proppant, additives
//   3. Two panels (stacked on a phone): "Ingredients" (purpose chips over the table: every ingredient with its job's
//      date and length) and a 320 px side panel "Additives" (a pie by purpose: a slice narrows the table; then the
//      products, suppliers, ingredients and trade secrets of the job as figure rows)
// A well with no frac disclosures still has the page (the user's choice, 2026-11-30): it says there is no frac data.
//   rows: [{ date, purpose, filed, trade, supplier, ingredient, cas, pct, pct_additive, kg }] (/map/detail chemicals)
//   jobs: [{ date, end, days, stages, water_m3, proppant_t, estimated }] (/map/detail frac_jobs)
// Mass is an estimate (the job's water volume scaled by each ingredient's share of the fluid).

// the purposes in the order a completions engineer reads a fluid: the base, then the additives
const PURPOSE_ORDER = ["Carrier", "Proppant", "Energizer", "Acid", "Biocide", "Friction reducer", "Surfactant",
  "Gelling agent", "Crosslinker", "Breaker", "Buffer", "Clay control", "Corrosion inhibitor", "Scale inhibitor",
  "Iron control", "Demulsifier", "Defoamer", "Foamer", "Solvent", "Diverter", "Activator", "Conductivity enhancer",
  "Oxygen scavenger", "Tracer", "Multiple", "Other"];
// An additive: not the base fluid, proppant or an energizing gas, and not water or sand wherever it's filed (BC's
// system listings carry them). Keep in step with the backend's completions.additives().
const NOT_ADDITIVE = new Set(["Carrier", "Proppant", "Energizer"]);
const BASE_CAS = new Set(["7732-18-5", "14808-60-7"]);
const BASE_NAME = /\bwater\b|\bsilica\b|\bsand\b|quartz/i;
const purposeOf = r => r.purpose || "Other";
const isAdditive = r => !NOT_ADDITIVE.has(purposeOf(r)) && !BASE_CAS.has(r.cas) && !BASE_NAME.test(r.ingredient || "");
const ALL = "all";  // the job chip for every job

const rank = purpose => {
  const at = PURPOSE_ORDER.indexOf(purpose);
  if (at < 0) return PURPOSE_ORDER.length;
  return at;
};
// a share of the fluid: three significant figures, so 0.000072 % stays readable and 85.2 % isn't 85.2000
const share = v => {
  if (v == null) return "";
  if (v === 0) return "0";
  return String(Number(Number(v).toPrecision(3)));
};
const whole = v => {
  if (v == null) return "";
  return Math.round(v).toLocaleString();
};
// a mass in kg, or tonnes from 10 t up
const mass = v => {
  if (!v) return null;
  if (v >= 10000) return `${Math.round(v / 1000).toLocaleString()} t`;
  return `${Math.round(v).toLocaleString()} kg`;
};
// "2026-10-10 – 2026-10-19", or the one date of a one-day job
const dateSpan = (first, last) => {
  if (!first) return null;
  if (!last || last === first) return first;
  return `${first} – ${last}`;
};
// each purpose's additives added up, as a share of the fluid (%), largest first
const byPurpose = list => {
  const total = new Map();
  list.forEach(r => total.set(purposeOf(r), (total.get(purposeOf(r)) || 0) + (r.pct || 0)));
  return [...total.entries()].filter(([, pct]) => pct > 0).sort((a, b) => b[1] - a[1]);
};
const sum = (list, key) => list.reduce((t, x) => t + (x[key] || 0), 0);

const COLUMNS = [
  { key: "date", label: "Job date", value: r => r.date },
  { key: "days", label: "Days", value: r => r.days, format: whole, digits: 0 },
  { key: "purpose", label: "Purpose", value: r => purposeOf(r) },
  { key: "filed", label: "Purpose (filed)", value: r => r.filed, csvOnly: true },
  { key: "trade", label: "Product", value: r => r.trade },
  { key: "supplier", label: "Supplier", value: r => r.supplier },
  { key: "ingredient", label: "Ingredient", value: r => r.ingredient },
  { key: "cas", label: "CAS", value: r => r.cas },
  { key: "pct", label: "% fluid", value: r => r.pct, format: share, digits: 6 },
  { key: "pct_additive", label: "% product", value: r => r.pct_additive, format: share, digits: 4 },
  { key: "kg", label: "Est. kg", value: r => r.kg, format: whole, digits: 1 }
];

// a phone's window scrolls, so the table keeps its own height there instead of filling the page
const PHONE_PX = 860;
const onPhone = () => typeof window !== "undefined" && window.innerWidth <= PHONE_PX;
const PIE_PX = 170;
const SIDE_PX = 320;

// the strip's figures for the jobs shown: one job's dates and size, or every job's totals
function jobTiles(shownJobs, additives) {
  const first = shownJobs[shownJobs.length - 1];  // newest first: the last is the earliest
  const last = shownJobs[0];
  const end = last.end || last.date;
  let startSub = null;
  if (end && end !== first.date) startSub = `to ${end}`;
  let days = null;
  let daysSub = null;
  let stages = null;
  if (shownJobs.length === 1) {
    if (first.days) days = String(first.days);
    if (first.stages) stages = first.stages.toLocaleString();
  } else {
    days = String(sum(shownJobs, "days"));
    daysSub = `${shownJobs.length} jobs`;
  }
  let proppant = null;
  let proppantSub = "t";
  if (shownJobs.some(j => j.proppant_t != null)) {
    proppant = whole(sum(shownJobs, "proppant_t"));
    if (shownJobs.some(j => j.estimated)) proppantSub = "t (est.)";  // BC's proppant is estimated
  }
  // a share of the fluid belongs to one job: several jobs' shares don't add up (their masses do)
  const additivePct = sum(additives, "pct");
  let pctText = null;
  if (additivePct && shownJobs.length === 1) pctText = `${share(additivePct)}%`;
  // a figure the job didn't report is left out (no data, no option), which also gives the date room on a laptop
  const tiles = [
    { key: "start", label: "Job date", value: first.date, sub: startSub, wide: true },
    { key: "days", label: "Days", value: days, sub: daysSub },
    { key: "stages", label: "Stages", value: stages },
    { key: "water", label: "Water", value: whole(sum(shownJobs, "water_m3")) || null, sub: "m³" },
    { key: "proppant", label: "Proppant", value: proppant, sub: proppantSub },
    { key: "pct", label: "Additives", value: pctText, sub: "of fluid" },
    { key: "kg", label: "Additives (est.)", value: mass(sum(additives, "kg")), sub: "mass" }
  ];
  return tiles.filter(t => t.value);
}

// the side panel's rows: how many products, suppliers and ingredients the job lists, and how many are trade secrets
function listTiles(list) {
  const count = key => new Set(list.map(r => r[key]).filter(Boolean)).size;
  const secret = list.filter(r => r.cas === "Trade secret").length;
  return [
    { key: "products", label: "Products", value: count("trade").toLocaleString() },
    { key: "suppliers", label: "Suppliers", value: count("supplier").toLocaleString() },
    { key: "ingredients", label: "Ingredients", value: list.length.toLocaleString() },
    { key: "secret", label: "Trade secret", sub: "CAS withheld", value: secret.toLocaleString() }
  ];
}

export default function WellChemicals({ rows, licence, jobs, narrow = onPhone() }) {
  const allRows = useMemo(() => rows || [], [rows]);
  const allJobs = useMemo(() => {
    // the disclosures' jobs, plus any date only the chemicals carry (so every row has its job)
    const known = new Map((jobs || []).map(j => [j.date, j]));
    allRows.forEach(r => { if (!known.has(r.date)) known.set(r.date, { date: r.date, end: r.date, days: 1 }); });
    return [...known.values()].sort((a, b) => b.date.localeCompare(a.date));
  }, [jobs, allRows]);
  const [job, setJob] = useState(allJobs[0]?.date || ALL);
  const [purpose, setPurpose] = useState(null);  // null = every purpose
  const jobOf = useMemo(() => new Map(allJobs.map(j => [j.date, j])), [allJobs]);
  // each row with its job's length, for the table
  const dated = useMemo(() => allRows.map(r => ({ ...r, days: jobOf.get(r.date)?.days })), [allRows, jobOf]);
  // a purpose's colour comes from its place over every job of the well, so picking another job doesn't repaint it
  const colourOf = useMemo(() => {
    const ranked = byPurpose(allRows.filter(isAdditive)).map(([p]) => p);
    return new Map(ranked.slice(0, PIE_COLOURS.length).map((p, k) => [p, PIE_COLOURS[k]]));
  }, [allRows]);

  if (!allJobs.length) {
    return <div style={s.none}>No frac data is available for this well: no frac job has been disclosed to the regulator.</div>;
  }

  let shownJobs = allJobs;
  let ofJob = dated;
  if (job !== ALL) {
    shownJobs = allJobs.filter(j => j.date === job);
    ofJob = dated.filter(r => r.date === job);
  }
  const purposes = [...new Set(ofJob.map(purposeOf))].sort((a, b) => rank(a) - rank(b));
  let shown = ofJob;
  if (purpose && purposes.includes(purpose)) shown = ofJob.filter(r => purposeOf(r) === purpose);
  const additives = ofJob.filter(isAdditive);

  // the pie: the purposes with a colour of their own, in the well's colour order, then the rest as Other
  const parts = byPurpose(additives);
  const total = parts.reduce((t, [, pct]) => t + pct, 0) || 1;
  const coloured = parts.filter(([p]) => colourOf.has(p))
    .sort((a, b) => PIE_COLOURS.indexOf(colourOf.get(a[0])) - PIE_COLOURS.indexOf(colourOf.get(b[0])));
  const slices = coloured.map(([p, pct]) => ({ key: p, label: p, value: pct, share: pct / total * 100,
                                              color: colourOf.get(p), onClick: () => setPurpose(p) }));
  const rest = parts.filter(([p]) => !colourOf.has(p));
  if (rest.length) {
    const pct = rest.reduce((t, [, v]) => t + v, 0);
    let label = `Other (${rest.length} purposes)`;
    if (rest.length === 1) label = rest[0][0];
    slices.push({ key: "other", label, value: pct, share: pct / total * 100, color: PIE_OTHER, muted: true });
  }

  const pickJob = date => {
    setJob(date);
    setPurpose(null);
  };
  let page = s.page;
  let body = s.body;
  if (narrow) {
    page = s.pageStacked;
    body = s.bodyStacked;
  }
  let tableFile = fileName("frac_chemicals", licence, job, purpose);
  if (job === ALL) tableFile = fileName("frac_chemicals", licence, "all_jobs", purpose);
  let rowCount = `${shown.length.toLocaleString()} rows`;
  if (shown.length === 1) rowCount = "1 row";
  return (
    <div style={page}>
      {allJobs.length > 1 && (
        <div style={s.chips} role="group" aria-label="Job">
          <button type="button" aria-pressed={job === ALL} onClick={() => pickJob(ALL)}
            style={styleIf(ui.chip, job === ALL, ui.chipOn)}>All jobs</button>
          {allJobs.map(j => (
            <button key={j.date} type="button" aria-pressed={j.date === job} onClick={() => pickJob(j.date)}
              style={styleIf(ui.chip, j.date === job, ui.chipOn)}>{dateSpan(j.date, j.end)}</button>
          ))}
        </div>
      )}
      <StatTiles tiles={jobTiles(shownJobs, additives)} segmented />
      {!ofJob.length && <div style={s.none}>No chemicals were disclosed for this frac job.</div>}
      {ofJob.length > 0 && (
        <div style={body}>
          <section style={s.main} aria-label="Ingredients">
            <PanelHead title="Ingredients" count={rowCount} />
            <div style={s.chips} role="group" aria-label="Purpose">
              <button type="button" aria-pressed={!purpose} onClick={() => setPurpose(null)}
                style={styleIf(ui.chip, !purpose, ui.chipOn)}>All</button>
              {purposes.map(p => (
                <button key={p} type="button" aria-pressed={purpose === p} onClick={() => setPurpose(p)}
                  style={styleIf(ui.chip, purpose === p, ui.chipOn)}>{p}</button>
              ))}
            </div>
            <FillTable fill={!narrow} key={`${job}|${purpose}`} columns={COLUMNS} rows={shown} collapsible={false}
              file={tableFile} />
          </section>
          <aside style={s.side} aria-label="Additives">
            <PanelHead title="Additives" count="% of fluid by purpose" />
            {slices.length > 0 && (
              <div style={s.pie}>
                <PieChart slices={slices} format={share} unit="% of fluid" size={PIE_PX} label="Additives by purpose" />
              </div>
            )}
            {!slices.length && <div style={s.none}>No additives listed.</div>}
            <FigureList tiles={listTiles(ofJob)} />
          </aside>
        </div>
      )}
    </div>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 },
  pageStacked: { display: "flex", flexDirection: "column", gap: 12 },
  chips: { display: "flex", flexWrap: "wrap", gap: 6, flex: "none" },
  body: { flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: `minmax(0, 1fr) ${SIDE_PX}px`, gap: 12 },
  bodyStacked: { display: "flex", flexDirection: "column", gap: 12 },
  main: { ...panelStyle, minHeight: 0 },
  // on a short window the figure rows scroll under the pie rather than being cut off
  side: { ...panelStyle, minHeight: 0, overflowY: "auto" },
  pie: { display: "flex", justifyContent: "center", flex: "none", paddingBottom: 4 },
  none: { color: C.muted, fontSize: 14, padding: "8px 0" }
};
