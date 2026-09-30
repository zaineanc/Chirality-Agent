import React from "react";
import Card from "../common/Card";
import { ui } from "../../styles/theme";

// How old each source's data is, and the backend's staleness warnings
export default function DataCard({ status }) {
  const parts = status ? status.data_note.replace(/^Data: /, "").split("; ") : [];
  return (
    <Card title="Data">
      {parts.map(part => <div key={part} style={ui.statusLine}>{part}</div>)}
      {status?.warnings?.map(w => <div key={w} style={ui.warning}>⚠ {w}</div>)}
      {status && status.warnings.length === 0 && <div style={ui.ok}>Up to date</div>}
    </Card>
  );
}
