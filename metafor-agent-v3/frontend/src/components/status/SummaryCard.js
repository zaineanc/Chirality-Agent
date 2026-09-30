import React, { useState } from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import { ui } from "../../styles/theme";
import { downloadOperatorSummary } from "../../api/client";
import { shortDateTime } from "../../utils/format";

// The operator summary table (one row per operator) and its CSV export, as the last update built it
export default function SummaryCard({ status }) {
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState(null);
  const summary = status?.summary;

  const exportCsv = async () => {
    setError(null);
    setExporting(true);
    try {
      await downloadOperatorSummary(summary.built_at);
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting(false);
    }
  };

  return (
    <Card title="Operator summary">
      {summary ? (
        <>
          <div style={ui.statusLine}>{summary.rows.toLocaleString()} operators, one row each</div>
          <div style={ui.muted}>Built {shortDateTime(summary.built_at)} by the last update</div>
        </>
      ) : <div style={ui.muted}>{status ? "Not built yet: run Update data first" : "…"}</div>}
      <Button disabled={!summary || exporting} onClick={exportCsv}>
        {exporting ? "Exporting…" : "Export CSV"}
      </Button>
      {error && <div style={ui.alert}>{error}</div>}
    </Card>
  );
}
