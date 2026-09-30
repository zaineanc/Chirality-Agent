import React from "react";
import Card from "../common/Card";
import { ui } from "../../styles/theme";

// The operators picked for the next report
export default function NextReportCard({ status, selected }) {
  return (
    <Card title="Next report covers">
      {selected?.length
        ? selected.map(name => <div key={name} style={ui.statusLine}>{name}</div>)
        : <div style={ui.muted}>{status ? "No operators selected" : "…"}</div>}
    </Card>
  );
}
