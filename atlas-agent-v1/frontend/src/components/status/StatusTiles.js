import React from "react";
import Tile from "./Tile";
import { C } from "../../styles/theme";
import { resetTime, shortDateTime } from "../../utils/format";

// The overview row: data freshness, free LLM requests, the next report's operators, the operator summary
export default function StatusTiles({ status, selected }) {
  const loading = !status;
  const parts = status ? status.data_note.replace(/^Data: /, "").split("; ") : [];
  const volumes = parts.find(p => p.includes("volumetric"));
  const warnings = status?.warnings || [];
  const requests = status?.requests;
  const summary = status?.summary;
  const groups = status?.company_summary;

  return (
    <div style={s.row}>
      <Tile label="Data" tone={warnings.length ? C.gold : C.green}
        value={loading ? "…" : warnings.length ? `${warnings.length} warning${warnings.length > 1 ? "s" : ""}` : "Up to date"}
        sub={volumes ? `Volumes ${volumes.replace(/^Petrinex volumetric data /, "")}` : null}
        info={status && (
          <>
            {parts.map(p => <div key={p}>{p}</div>)}
            {warnings.map(w => <div key={w} style={{ color: C.gold, marginTop: 4 }}>⚠ {w}</div>)}
            <div style={{ marginTop: 6, color: C.muted }}>Run Update data to refresh. Updates are manual.</div>
          </>
        )} />

      <Tile label="Free requests today"
        value={requests ? <>{requests.remaining}<span style={s.of}> / {requests.limit}</span></> : loading ? "…" : "Unknown"}
        sub={requests ? `Resets ${resetTime()}` : !loading && "Couldn't check the OpenRouter quota"}
        info="Each report uses 1 LLM request. Free OpenRouter models allow 50 a day for the whole account, reset at 00:00 UTC. Checking this number uses none." />

      <Tile label="Next report"
        value={selected?.length ? selected.map(name => <div key={name} style={s.name}>{name}</div>) : loading ? "…" : "None selected"}
        info="The operators the next report covers: by default the first two high-priority rows of the target list. Change them under Run." />

      <Tile label="Operator summary"
        value={summary ? `${summary.rows.toLocaleString()} operators` : loading ? "…" : "Not built yet"}
        sub={summary ? `${groups ? `${groups.rows.toLocaleString()} company groups · ` : ""}built ${shortDateTime(summary.built_at)}` : !loading && "Run Update data first"}
        info="The dataset: one row per operator (BA code), plus one row per company group, rebuilt by every update. Download it under Exports." />
    </div>
  );
}

const s = {
  row: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12 },
  of: { fontSize: 15, fontWeight: 400, color: C.muted },
  name: { fontSize: 16, lineHeight: 1.35 }
};
