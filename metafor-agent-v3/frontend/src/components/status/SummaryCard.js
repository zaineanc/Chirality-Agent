import React, { useState } from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import { ui } from "../../styles/theme";
import { downloadSummary } from "../../api/client";
import { shortDateTime } from "../../utils/format";

// The operator summary (one row per BA code) and company summary (one row per company group), and their CSV
// exports, as the last update built them
export default function SummaryCard({ status }) {
  const [exporting, setExporting] = useState(null);  // the kind being downloaded
  const [error, setError] = useState(null);
  const summary = status?.summary;
  const companies = status?.company_summary;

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

  return (
    <Card title="Operator summary">
      {summary ? (
        <>
          <div style={ui.statusLine}>
            {summary.rows.toLocaleString()} operators
            {companies && ` in ${companies.rows.toLocaleString()} company groups`}
          </div>
          <div style={ui.muted}>Built {shortDateTime(summary.built_at)} by the last update</div>
        </>
      ) : <div style={ui.muted}>{status ? "Not built yet: run Update data first" : "…"}</div>}
      <div style={s.buttons}>
        <Button disabled={!summary || !!exporting} onClick={() => exportCsv("operator", summary)}>
          {exporting === "operator" ? "Exporting…" : "Export operators"}
        </Button>
        <Button disabled={!companies || !!exporting} onClick={() => exportCsv("company", companies)}>
          {exporting === "company" ? "Exporting…" : "Export companies"}
        </Button>
      </div>
      {error && <div style={ui.alert}>{error}</div>}
    </Card>
  );
}

const s = {
  buttons: { display: "flex", gap: 8, flexWrap: "wrap" }
};
