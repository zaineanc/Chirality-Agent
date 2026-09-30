import React from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import { C, ui } from "../../styles/theme";
import { ACTIONS } from "../../constants/actions";

// The menu's actions (update, report, both), the email switch and this run's recipients
export default function RunPanel({
  status, job, running, emailOn, onEmailChange, recipientsText, onRecipientsChange, recipients, canReport, onStart, error
}) {
  const emailSwitch = (
    <label style={{ ...s.checkbox, opacity: status?.email_configured ? 1 : 0.5 }}>
      <input type="checkbox" checked={emailOn} disabled={!status?.email_configured}
        onChange={e => onEmailChange(e.target.checked)} />
      {status?.email_configured
        ? "Email the report"
        : "Email not configured in .env (SENDER_EMAIL, GMAIL_APP_PASSWORD): reports are shown here only"}
    </label>
  );

  return (
    <Card title="Run" aside={emailSwitch}>
      {emailOn && (
        <div style={s.recipients}>
          <span style={s.recipientsLabel}>To</span>
          <input style={{ ...ui.input, flex: 1 }} value={recipientsText ?? ""} disabled={running}
            placeholder="name@company.com, other@company.com"
            onChange={e => onRecipientsChange(e.target.value)} />
          <span style={ui.muted}>
            {recipients.length} recipient(s) · for this run only
            {status.allowed_domains?.length > 0 && ` · allowed: ${status.allowed_domains.map(d => "@" + d).join(", ")}`}
          </span>
        </div>
      )}
      <div style={s.actions}>
        {ACTIONS.map(action => {
          const disabled = running || !status || (action.sendsReport && !canReport);
          return (
            <div key={action.kind} style={s.action}>
              <div style={s.menu}>{action.menu}</div>
              <div style={s.title}>{action.title}</div>
              <div style={s.text}>{action.description}</div>
              <div style={s.cost}>{action.cost}</div>
              <Button disabled={disabled} onClick={() => onStart(action.kind)}>
                {running && job.kind === action.kind ? "Running…" : "Run"}
              </Button>
            </div>
          );
        })}
      </div>
      {error && <div style={ui.alert}>{error}</div>}
    </Card>
  );
}

const s = {
  checkbox: { display: "flex", alignItems: "center", gap: 8, fontSize: 14, color: C.text, marginBottom: 10 },
  recipients: { display: "flex", alignItems: "center", gap: 10, marginBottom: 12, flexWrap: "wrap" },
  recipientsLabel: { fontSize: 13, fontWeight: 700, color: C.gold, textTransform: "uppercase" },
  actions: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12 },
  action: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, padding: 16,
    display: "flex", flexDirection: "column", gap: 6
  },
  menu: { fontSize: 11, color: C.muted, textTransform: "uppercase", letterSpacing: "0.1em" },
  title: { fontSize: 20, fontWeight: 700, color: C.text },
  text: { fontSize: 14, fontWeight: 300, color: C.textSoft, flex: 1 },
  cost: { fontSize: 13, color: C.gold }
};
