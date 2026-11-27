import React, { useMemo, useState } from "react";
import FillTable from "../data/FillTable";
import Figures from "../common/Figures";
import { fileName } from "../data/DataTable";
import { ui, styleIf } from "../../styles/theme";

// A well's frac chemicals (More details' Chemicals page): every ingredient its frac disclosures list (the AER's and
// BCER's files, `chemicals` from /map/detail), one job at a time (chips when it has several, newest first), a purpose
// chip to narrow the table, and the job's additives in figures. Mass is an estimate (the job's water volume scaled by
// each ingredient's share of the fluid), so its column says so.
//   rows: [{ date, purpose, filed, trade, supplier, ingredient, cas, pct, pct_additive, kg }]

// the purposes in the order a completions engineer reads a fluid: the base, then the additives
const PURPOSE_ORDER = ["Carrier", "Proppant", "Energizer", "Acid", "Biocide", "Friction reducer", "Surfactant",
  "Gelling agent", "Crosslinker", "Breaker", "Buffer", "Clay control", "Corrosion inhibitor", "Scale inhibitor",
  "Iron control", "Demulsifier", "Defoamer", "Foamer", "Solvent", "Diverter", "Activator", "Conductivity enhancer",
  "Oxygen scavenger", "Tracer", "Multiple", "Other"];
// what isn't an additive: the base fluid, the proppant and an energizing gas
const NOT_ADDITIVE = new Set(["Carrier", "Proppant", "Energizer"]);

const rank = purpose => {
  const at = PURPOSE_ORDER.indexOf(purpose);
  if (at < 0) return PURPOSE_ORDER.length;
  return at;
};
const purposeOf = r => r.purpose || "Other";

// a share of the fluid: three significant figures, so 0.000072 % stays readable and 85.2 % isn't 85.2000
const share = v => {
  if (v == null) return "";
  if (v === 0) return "0";
  return String(Number(Number(v).toPrecision(3)));
};
const kg = v => {
  if (v == null) return "";
  return Math.round(v).toLocaleString();
};
// a mass in kg, or tonnes from 10 t up
const mass = v => {
  if (!v) return null;
  if (v >= 10000) return `${Math.round(v / 1000).toLocaleString()} t`;
  return `${Math.round(v).toLocaleString()} kg`;
};

const COLUMNS = [
  { key: "purpose", label: "Purpose", value: r => purposeOf(r) },
  { key: "filed", label: "Purpose (filed)", value: r => r.filed, csvOnly: true },
  { key: "trade", label: "Product", value: r => r.trade },
  { key: "supplier", label: "Supplier", value: r => r.supplier },
  { key: "ingredient", label: "Ingredient", value: r => r.ingredient },
  { key: "cas", label: "CAS", value: r => r.cas },
  { key: "pct", label: "% fluid", value: r => r.pct, format: share, digits: 6 },
  { key: "pct_additive", label: "% product", value: r => r.pct_additive, format: share, digits: 4 },
  { key: "kg", label: "Est. kg", value: r => r.kg, format: kg, digits: 1 }
];

// a phone's window scrolls, so the table keeps its own height there instead of filling the page
const PHONE_PX = 860;
const onPhone = () => typeof window !== "undefined" && window.innerWidth <= PHONE_PX;

export default function WellChemicals({ rows, licence, narrow = onPhone() }) {
  const jobs = useMemo(() => [...new Set(rows.map(r => r.date))], [rows]);  // newest first, as the backend sends them
  const [job, setJob] = useState(jobs[0]);
  const [purpose, setPurpose] = useState(null);  // null = every purpose
  const ofJob = useMemo(() => rows.filter(r => r.date === job), [rows, job]);
  const purposes = useMemo(() => [...new Set(ofJob.map(purposeOf))].sort((a, b) => rank(a) - rank(b)), [ofJob]);
  let shown = ofJob;
  if (purpose && purposes.includes(purpose)) shown = ofJob.filter(r => purposeOf(r) === purpose);

  const additives = ofJob.filter(r => !NOT_ADDITIVE.has(purposeOf(r)));
  const additivePct = additives.reduce((t, r) => t + (r.pct || 0), 0);
  const additiveKg = additives.reduce((t, r) => t + (r.kg || 0), 0);
  const products = new Set(ofJob.map(r => r.trade).filter(Boolean)).size;
  let pctText = null;
  if (additivePct) pctText = `${share(additivePct)}%`;
  const figures = [
    { label: "Products", value: products || null },
    { label: "Additives", value: pctText, note: "of fluid" },
    { label: "Additives (est.)", value: mass(additiveKg) }
  ];

  const pickJob = date => {
    setJob(date);
    setPurpose(null);
  };
  return (
    <div style={s.page}>
      <Figures items={figures} compact />
      {jobs.length > 1 && (
        <div style={s.chips} role="group" aria-label="Job">
          {jobs.map(date => (
            <button key={date} type="button" aria-pressed={date === job} onClick={() => pickJob(date)}
              style={styleIf(ui.chip, date === job, ui.chipOn)}>{date}</button>
          ))}
        </div>
      )}
      <div style={s.chips} role="group" aria-label="Purpose">
        <button type="button" aria-pressed={!purpose} onClick={() => setPurpose(null)}
          style={styleIf(ui.chip, !purpose, ui.chipOn)}>All</button>
        {purposes.map(p => (
          <button key={p} type="button" aria-pressed={purpose === p} onClick={() => setPurpose(p)}
            style={styleIf(ui.chip, purpose === p, ui.chipOn)}>{p}</button>
        ))}
      </div>
      <FillTable fill={!narrow} key={`${job}|${purpose}`} columns={COLUMNS} rows={shown} collapsible={false}
        file={fileName("frac_chemicals", licence, job, purpose)} />
    </div>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 10 },
  chips: { display: "flex", flexWrap: "wrap", gap: 6, flex: "none" }
};
