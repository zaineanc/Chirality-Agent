import React, { useState } from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import { C, ui } from "../../styles/theme";
import { downloadSummary, downloadMonthly } from "../../api/client";
import { shortDateTime } from "../../utils/format";

// CSV downloads of the dataset, exactly as the last update built it, in three panels: every operator, the target
// list only (one row per operator = BA code, or per company group), and each target's monthly series
export default function ExportsCard({ id, status }) {
  const [exporting, setExporting] = useState(null);  // the kind being downloaded
  const [error, setError] = useState(null);
  const [monthlyTarget, setMonthlyTarget] = useState("");  // "" = every target, as a zip
  const summary = status?.summary;
  const companies = status?.company_summary;
  const targets = status?.target_operators || [];
  const hasTargets = targets.length > 0;

  const run = async (kind, download) => {
    setError(null);
    setExporting(kind);
    try {
      await download();
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting(null);
    }
  };

  // One download button; all are disabled while any download runs
  const button = (kind, text, ok, download) => (
    <Button variant="secondary" style={s.button} disabled={!ok || !!exporting} onClick={() => run(kind, download)}>
      {exporting === kind ? "Exporting…" : <><DownloadIcon />{text}</>}
    </Button>
  );
  const summaryButton = (kind, record, text, ok = true) =>
    button(kind, text, !!record && ok, () => downloadSummary(kind, record.built_at));
  const count = n => (n == null ? "…" : n.toLocaleString());

  return (
    <Card id={id} title="Exports" aside={summary && <span style={ui.muted}>Built {shortDateTime(summary.built_at)}</span>}
      info={<>
        <div><b>Operators</b>: one row per BA code, as Petrinex and AER report it (Alberta and Saskatchewan codes
          are separate rows).</div>
        <div style={{ marginTop: 4 }}><b>Companies</b>: one row per company group (a parent with its subsidiaries,
          bought companies and Saskatchewan codes, confirmed in reference/company_review.csv), numbers added up.</div>
        <div style={{ marginTop: 4 }}><b>Target list</b>: only the operators on the target list and their groups.</div>
        <div style={{ marginTop: 4 }}><b>Monthly series</b>: each target's company group month by month since
          2022-01 (production, boe/d, water, flaring, wells spudded, facilities bought and sold, releases), one row
          per month for all provinces plus one per province, and the same volumes by facility type and by area (Petrinex
          field in Alberta, pool in Saskatchewan). Each download is a zip: one target's three CSVs, or a folder per
          target plus all-target files.</div>
        <div style={{ marginTop: 4, color: C.muted }}>CSV files that open in Excel, from the last update's data.</div>
      </>}>
      {!summary && <div style={ui.muted}>{status ? "Nothing to export yet: run Update data first." : "…"}</div>}
      {summary && (
        <div style={s.panels}>
          <section style={s.panel}>
            <div style={s.title}>Full dataset</div>
            <div style={s.sub}>{count(summary.rows)} operators · {count(companies?.rows)} companies</div>
            <div style={s.actions}>
              {summaryButton("operator", summary, "Operators")}
              {summaryButton("company", companies, "Companies")}
            </div>
          </section>

          <section style={s.panel}>
            <div style={s.title}>Target list</div>
            <div style={s.sub}>{hasTargets ? `${targets.length} targets and their company groups` : "No target list yet"}</div>
            <div style={s.actions}>
              {summaryButton("target_operator", summary, "Operators", hasTargets)}
              {summaryButton("target_company", companies, "Companies", hasTargets)}
            </div>
          </section>

          <section style={s.panel}>
            <div style={s.title}>Monthly series</div>
            <div style={s.sub}>Each target month by month, for time-series analysis</div>
            <div style={s.actions}>
              <select style={s.select} value={monthlyTarget} disabled={!hasTargets || !!exporting}
                onChange={e => setMonthlyTarget(e.target.value)} aria-label="Target for the monthly export">
                <option value="">All targets (zip)</option>
                {targets.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}
              </select>
              {button("monthly", "Download", hasTargets, () => downloadMonthly(monthlyTarget || null))}
            </div>
          </section>
        </div>
      )}
      {error && <div style={ui.alert}>{error}</div>}
    </Card>
  );
}

// A small download arrow in the button's colour (a text arrow can render as a coloured emoji)
function DownloadIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" style={s.icon}>
      <path d="M6 1v7M2.5 5 6 8.5 9.5 5M1.5 11h9" fill="none" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}

const s = {
  icon: { marginRight: 6, verticalAlign: "-1px" },
  panels: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(250px, 1fr))", gap: 12 },
  panel: {
    background: C.panelAlt, border: `1px solid ${C.border}`, borderRadius: 2, padding: "12px 14px",
    display: "flex", flexDirection: "column", gap: 4, minWidth: 0
  },
  title: { ...ui.label, color: C.text },
  sub: { ...ui.muted, marginBottom: 8, overflowWrap: "anywhere" },
  // Equal-width controls at the bottom of each panel, so the three panels line up
  actions: { display: "flex", flexWrap: "wrap", gap: 8, marginTop: "auto" },
  button: { flex: "1 1 110px", padding: "7px 10px" },
  select: { ...ui.input, flex: "2 1 150px", minWidth: 0, padding: "6px 8px", textOverflow: "ellipsis" }
};
