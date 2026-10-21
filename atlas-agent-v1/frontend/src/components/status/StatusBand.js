import React from "react";
import Button from "../common/Button";
import { C, ui } from "../../styles/theme";
import { resetTime, shortDateTime } from "../../utils/format";
import { RefreshCw } from "lucide-react";
import Icon from "../common/Icon";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthName = ym => `${MONTHS[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;

// The panel's lead: three equal parts with the same layout (label, figure, one line, and a bottom row): the data's
// latest month with Update data, today's free LLM requests, and the dataset the last update built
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
      <Part label="Data" dot={loading ? C.muted : warnings.length ? C.gold : C.green}
        value={loading ? "…" : through ? `Through ${monthName(through)}` : "No data yet"}
        sub={warnings.length
          ? <span style={{ color: C.gold }} title={warnings.join("\n")}>Needs an update</span>
          : summary ? `Built ${shortDateTime(summary.built_at)}` : ""}>
        <Button variant="secondary" style={s.action} disabled={running || !status} onClick={onUpdate}>
          <Icon as={RefreshCw} />{updating ? "Updating…" : "Update data"}
        </Button>
      </Part>

      <Part label="Free requests" value={requests ? <>{requests.remaining}<span style={s.of}> / {requests.limit}</span></> : loading ? "…" : "Unknown"}
        sub={requests ? `Resets ${resetTime()}` : ""}>
        {requests && <Meter value={requests.remaining} max={requests.limit} />}
      </Part>

      <Part label="Dataset" value={summary ? <>{summary.rows.toLocaleString()}<span style={s.of}> operators</span></> : loading ? "…" : "—"}
        sub={groups ? `${groups.rows.toLocaleString()} company groups` : ""}>
        {status && <span style={s.foot}>{status.target_operators.length} targets</span>}
      </Part>
    </section>
  );
}

function Part({ label, dot, value, sub, children }) {
  return (
    <div style={s.part}>
      <div style={s.head}>
        {dot && <span style={{ ...s.dot, background: dot }} aria-hidden="true" />}
        <span style={ui.label}>{label}</span>
      </div>
      <div style={s.value}>{value}</div>
      <div style={s.sub}>{sub || " "}</div>
      <div style={s.bottom}>{children}</div>
    </div>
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
  // The bottom row lines up across the three parts: same height, pinned to the bottom
  bottom: { marginTop: "auto", minHeight: 32, display: "flex", alignItems: "center" },
  action: { padding: "6px 14px" },
  foot: { fontSize: 13, color: C.textSoft },
  meter: { flex: 1, height: 8, background: C.header, borderRadius: 8, overflow: "hidden" },
  fill: { height: "100%", borderRadius: 8, transition: "width 300ms" }
};
