import React, { useState } from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import InfoTip from "../common/InfoTip";
import { C, ui } from "../../styles/theme";
import { ACTIONS } from "../../constants/actions";

const REPORT = ACTIONS.find(a => a.kind === "report");
const UPDATE_REPORT = ACTIONS.find(a => a.kind === "update_report");

// Composing the next report, top to bottom: the operators it covers (one slot each, filled from the target list),
// where it goes (email and this run's recipients), and the two ways to write it (from the current data, or after an
// update). The picks and recipients last until the page is reloaded; .env keeps the default recipients.
export default function ReportComposer({
  id, operators, defaults, selected, onChange, max, running, job, status, emailOn, onEmailChange, recipientsText,
  onRecipientsChange, recipients, onStart, error
}) {
  const [filter, setFilter] = useState("");
  const configured = !!status?.email_configured;
  const domains = status?.allowed_domains || [];
  const priority = Object.fromEntries(operators.map(o => [o.name, o.priority]));
  const toggle = name => onChange(
    selected.includes(name) ? selected.filter(n => n !== name) : selected.length < max ? [...selected, name] : selected);
  const shown = operators.filter(op => op.name.toLowerCase().includes(filter.toLowerCase()));
  const slots = Array.from({ length: max }, (_, i) => selected[i] || null);
  const canReport = selected.length > 0 && !running && !!status;

  return (
    <Card id={id} title="New report" style={s.card}
      aside={<span style={{ ...s.count, ...(selected.length === max ? { color: C.gold } : {}) }}>{selected.length} of {max} operators</span>}
      info={`A report covers up to ${max} target-list operators (default: the first ${max} high-priority rows of business_context/target_operators.csv) and uses 1 free LLM request. Every number in it comes from the data, computed by Atlas.`}>
      <div style={s.slots}>
        {slots.map((name, i) => name ? (
          <div key={name} style={s.slot}>
            <span style={s.slotNo}>{i + 1}</span>
            <span style={s.slotName} title={name}>{name}</span>
            {priority[name] === "high" && <span style={s.high}>High</span>}
            <button type="button" style={s.remove} onClick={() => toggle(name)} disabled={running} aria-label={`Remove ${name}`}>×</button>
          </div>
        ) : (
          <div key={`empty-${i}`} style={s.slotEmpty}><span style={s.slotNo}>{i + 1}</span>Pick an operator below</div>
        ))}
      </div>

      <div style={s.tools}>
        <input style={{ ...ui.input, flex: 1, minWidth: 0 }} placeholder={`Search ${operators.length} target operators…`}
          value={filter} aria-label="Search the target list" onChange={e => setFilter(e.target.value)} />
        <button type="button" style={ui.linkBtn} onClick={() => onChange(defaults)} disabled={running}>Default</button>
        <button type="button" style={ui.linkBtn} onClick={() => onChange([])} disabled={running}>Clear</button>
      </div>
      <div style={s.list} role="group" aria-label="Target operators">
        {shown.map(op => {
          const checked = selected.includes(op.name);
          const full = !checked && selected.length >= max;
          return (
            <button key={op.name} type="button" onClick={() => toggle(op.name)} disabled={full || running} aria-pressed={checked}
              style={{ ...s.item, ...(checked ? s.itemOn : {}), ...(full ? s.itemFull : {}) }}>
              <span style={s.itemName}>{op.name}</span>
              {op.priority === "high" && <span style={s.high}>High</span>}
            </button>
          );
        })}
        {shown.length === 0 && <div style={ui.muted}>No match</div>}
      </div>

      <div style={s.delivery}>
        <label style={{ ...s.switchLabel, opacity: configured ? 1 : 0.5 }}>
          <input type="checkbox" checked={emailOn} disabled={!configured} onChange={e => onEmailChange(e.target.checked)} />
          Email it
          <InfoTip label="About emailing the report">
            {configured
              ? <>Recipients apply to this run only (.env keeps the defaults).
                  {domains.length > 0 && ` Only ${domains.map(d => "@" + d).join(", ")} addresses are allowed.`} The report
                  also opens on the Report page.</>
              : "Email isn't set up: add SENDER_EMAIL and GMAIL_APP_PASSWORD to .env. Reports still open on the Report page."}
          </InfoTip>
        </label>
        {emailOn && (
          <input style={{ ...ui.input, flex: "1 1 260px", minWidth: 0 }} value={recipientsText ?? ""} disabled={running}
            aria-label="Recipients" placeholder="name@company.com, other@company.com"
            onChange={e => onRecipientsChange(e.target.value)} />
        )}
        {emailOn && <span style={ui.muted}>{recipients.length} recipient{recipients.length === 1 ? "" : "s"}</span>}
      </div>

      {/* Each action stays together with its cost when the row wraps */}
      <div style={s.actions}>
        <span style={s.action}>
          <Button disabled={!canReport} onClick={() => onStart("report")} style={s.primary}>
            {running && job?.kind === "report" ? "Writing…" : "Write report"}
          </Button>
          <span style={s.cost}>{REPORT.cost}<InfoTip label="About Write report">{REPORT.description} ({REPORT.menu} in the terminal.)</InfoTip></span>
        </span>
        <span style={s.action}>
          <Button variant="secondary" disabled={!canReport} onClick={() => onStart("update_report")} style={s.secondary}>
            {running && job?.kind === "update_report" ? "Running…" : "Update first, then write"}
          </Button>
          <span style={s.cost}>{UPDATE_REPORT.cost}<InfoTip label="About Update first, then write">{UPDATE_REPORT.description} ({UPDATE_REPORT.menu} in the terminal.)</InfoTip></span>
        </span>
      </div>
      {error && <div style={{ ...ui.alert, marginTop: 10 }}>{error}</div>}
    </Card>
  );
}

const s = {
  card: { display: "flex", flexDirection: "column" },
  count: { fontSize: 13, fontWeight: 700, color: C.text },
  slots: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(220px, 100%), 1fr))", gap: 10, marginBottom: 14 },
  slot: {
    display: "flex", alignItems: "center", gap: 10, background: C.header, border: `1px solid ${C.gold}`, borderRadius: 2,
    padding: "12px 12px", minWidth: 0
  },
  slotEmpty: {
    display: "flex", alignItems: "center", gap: 10, border: `1px dashed ${C.border}`, borderRadius: 2, padding: "12px 12px",
    color: C.muted, fontSize: 14
  },
  slotNo: {
    width: 24, height: 24, borderRadius: "50%", background: C.panelAlt, color: C.text, fontSize: 12, fontWeight: 700,
    display: "inline-flex", alignItems: "center", justifyContent: "center", flex: "none"
  },
  slotName: { flex: 1, minWidth: 0, fontSize: 16, fontWeight: 700, color: C.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  remove: { background: "none", border: "none", color: C.muted, fontSize: 20, lineHeight: 1, cursor: "pointer", padding: "0 4px" },
  tools: { display: "flex", alignItems: "center", gap: 12, marginBottom: 8 },
  // The target list as compact toggles, several per row
  list: {
    display: "flex", flexWrap: "wrap", gap: 6, maxHeight: 168, overflowY: "auto", padding: 2,
  },
  item: {
    display: "inline-flex", alignItems: "center", gap: 6, background: "transparent", border: `1px solid ${C.border}`,
    borderRadius: 2, padding: "5px 10px", fontFamily: "inherit", fontSize: 13, color: C.textSoft, cursor: "pointer", maxWidth: "100%"
  },
  itemOn: { border: `1px solid ${C.gold}`, background: C.header, color: C.text, fontWeight: 700 },
  itemFull: { opacity: 0.4, cursor: "not-allowed" },
  itemName: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  high: { fontSize: 10, color: C.gold, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.08em", flex: "none" },
  delivery: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 14px", marginTop: 14, paddingTop: 14,
              borderTop: `1px solid ${C.border}` },
  switchLabel: { display: "flex", alignItems: "center", gap: 8, fontSize: 14, color: C.text },
  actions: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px 24px", marginTop: 14 },
  action: { display: "inline-flex", alignItems: "center", gap: 10, flexWrap: "nowrap" },
  primary: { padding: "10px 22px", fontSize: 15 },
  secondary: { padding: "9px 16px" },
  cost: { display: "inline-flex", alignItems: "center", gap: 4, fontSize: 13, color: C.muted, whiteSpace: "nowrap" }
};
