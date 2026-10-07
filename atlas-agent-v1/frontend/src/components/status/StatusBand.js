import React from "react";
import InfoTip from "../common/InfoTip";
import Button from "../common/Button";
import { C, ui } from "../../styles/theme";
import { resetTime, shortDateTime } from "../../utils/format";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthName = ym => `${MONTHS[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;

// The panel's lead, in three parts side by side: how fresh the data is (with the Update data action right there),
// today's free LLM requests as a gauge, and the dataset the last update built. Every detail sits in an info tip.
export default function StatusBand({ status, running, job, onUpdate }) {
  const loading = !status;
  const parts = status ? status.data_note.replace(/^Data: /, "").split("; ") : [];
  const through = (parts.find(p => p.includes("volumetric")) || "").match(/to (\d{4}-\d{2})/)?.[1];
  const warnings = status?.warnings || [];
  const requests = status?.requests;
  const summary = status?.summary;
  const groups = status?.company_summary;
  const updating = running && job?.kind?.startsWith("update");

  return (
    <section style={s.band} aria-label="Status">
      <div style={s.part}>
        <div style={s.head}>
          <span style={{ ...s.dot, background: loading ? C.muted : warnings.length ? C.gold : C.green }} aria-hidden="true" />
          <span style={ui.label}>Data</span>
          {status && (
            <InfoTip label="About the data">
              {parts.map(p => <div key={p}>{p}</div>)}
              {warnings.map(w => <div key={w} style={{ color: C.gold, marginTop: 4 }}>⚠ {w}</div>)}
              <div style={{ marginTop: 6, color: C.muted }}>Updates are manual: Update data downloads every source again
                (no LLM requests, about 6 minutes) and rebuilds the summaries.</div>
            </InfoTip>
          )}
        </div>
        <div style={s.value}>{loading ? "…" : through ? <>Through {monthName(through)}</> : "No data yet"}</div>
        <div style={s.sub}>
          {loading ? "" : warnings.length ? `${warnings.length} warning${warnings.length > 1 ? "s" : ""}: see ⓘ` : "Up to date"}
          {summary && ` · built ${shortDateTime(summary.built_at)}`}
        </div>
        <Button variant="secondary" style={s.action} disabled={running || !status} onClick={onUpdate}>
          {updating ? "Updating…" : "Update data"}
        </Button>
      </div>

      <div style={s.part}>
        <div style={s.head}>
          <span style={ui.label}>Free requests today</span>
          <InfoTip label="About free requests">Each report uses 1 LLM request. Free OpenRouter models allow 50 a day for the
            whole account, reset at 00:00 UTC. Checking this number uses none.</InfoTip>
        </div>
        {requests ? (
          <>
            <div style={s.value}>{requests.remaining}<span style={s.of}> of {requests.limit} left</span></div>
            <Meter value={requests.remaining} max={requests.limit} />
            <div style={s.sub}>Resets {resetTime()} · a report uses 1</div>
          </>
        ) : <div style={s.value}>{loading ? "…" : "Unknown"}</div>}
      </div>

      <div style={s.part}>
        <div style={s.head}>
          <span style={ui.label}>Dataset</span>
          <InfoTip label="About the dataset">One row per operator (BA code), plus one row per company group (a parent with
            its subsidiaries and bought companies), rebuilt by every update. Download it under Exports.</InfoTip>
        </div>
        <div style={s.value}>{summary ? summary.rows.toLocaleString() : loading ? "…" : "—"}<span style={s.of}> operators</span></div>
        <div style={s.sub}>{groups ? `${groups.rows.toLocaleString()} company groups · ${status.target_operators.length} on the target list`
          : !loading && "Run Update data to build it"}</div>
      </div>
    </section>
  );
}

// A meter: the fill carries the level (gold, red when nearly used up), on a darker track of the same panel
function Meter({ value, max }) {
  const share = max ? Math.max(0, Math.min(1, value / max)) : 0;
  const low = value <= Math.max(3, max * 0.1);
  return (
    <div style={s.meter} role="meter" aria-valuemin={0} aria-valuemax={max} aria-valuenow={value} aria-label="Free requests left">
      <div style={{ ...s.fill, width: `${share * 100}%`, background: low ? C.red : C.gold }} />
    </div>
  );
}

const s = {
  // Hairline dividers between the parts, wherever they wrap: a 1px gap over the border colour
  band: {
    ...ui.card, display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(240px, 100%), 1fr))", gap: 1,
    padding: 0, overflow: "hidden", background: C.border
  },
  part: { display: "flex", flexDirection: "column", gap: 6, padding: "16px 20px", background: C.panel, minWidth: 0 },
  head: { display: "flex", alignItems: "center", gap: 6 },
  dot: { width: 8, height: 8, borderRadius: "50%", flex: "none" },
  value: { fontSize: 26, fontWeight: 700, color: C.text, lineHeight: 1.15 },
  of: { fontSize: 14, fontWeight: 400, color: C.muted },
  sub: { fontSize: 13, color: C.muted },
  action: { alignSelf: "flex-start", marginTop: 4, padding: "6px 14px" },
  meter: { height: 8, background: C.header, borderRadius: 4, overflow: "hidden" },
  fill: { height: "100%", borderRadius: 4, transition: "width 300ms" }
};
