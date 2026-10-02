import React, { useState } from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import { C, ui } from "../../styles/theme";
import { downloadSummary } from "../../api/client";
import { shortDateTime } from "../../utils/format";

// CSV downloads of the dataset, exactly as the last update built it: all rows or the target list only,
// one row per operator (BA code) or per company group
export default function ExportsCard({ id, status }) {
  const [exporting, setExporting] = useState(null);  // the kind being downloaded
  const [error, setError] = useState(null);
  const summary = status?.summary;
  const companies = status?.company_summary;
  const hasTargets = (status?.target_operators || []).length > 0;

  const exportCsv = async (kind, record) => {
    setError(null);
    setExporting(kind);
    try {
      await downloadSummary(kind, record.built_at);
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting(null);
    }
  };

  const rows = [
    { label: "All", operator: ["operator", summary], company: ["company", companies], ok: true },
    { label: "Target list", operator: ["target_operator", summary], company: ["target_company", companies], ok: hasTargets }
  ];
  const button = ([kind, record], text, ok) => (
    <Button variant="secondary" disabled={!record || !ok || !!exporting} onClick={() => exportCsv(kind, record)}>
      {exporting === kind ? "Exporting…" : text}
    </Button>
  );

  return (
    <Card id={id} title="Exports" aside={summary && <span style={ui.muted}>Built {shortDateTime(summary.built_at)}</span>}
      info={<>
        <div><b>Operators</b>: one row per BA code, as Petrinex and AER report it.</div>
        <div style={{ marginTop: 4 }}><b>Companies</b>: one row per company group (a parent with its subsidiaries
          and bought companies, confirmed in reference/company_review.csv), numbers added up.</div>
        <div style={{ marginTop: 4 }}><b>Target list</b>: only the operators on the target list and their groups.</div>
        <div style={{ marginTop: 4, color: C.muted }}>CSV files that open in Excel, as the last update built them.</div>
      </>}>
      {!summary && <div style={ui.muted}>{status ? "Nothing to export yet: run Update data first." : "…"}</div>}
      {summary && (
        <div style={s.grid}>
          {rows.map(row => (
            <React.Fragment key={row.label}>
              <span style={s.rowLabel}>{row.label}</span>
              {button(row.operator, "Operators", row.ok)}
              {button(row.company, "Companies", row.ok)}
            </React.Fragment>
          ))}
        </div>
      )}
      {error && <div style={ui.alert}>{error}</div>}
    </Card>
  );
}

const s = {
  grid: { display: "grid", gridTemplateColumns: "auto auto auto", justifyContent: "start", alignItems: "center", gap: "8px 10px" },
  rowLabel: { ...ui.label, paddingRight: 8 }
};
