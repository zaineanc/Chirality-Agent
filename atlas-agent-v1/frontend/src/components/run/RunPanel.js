import React from "react";
import Card from "../common/Card";
import Button from "../common/Button";
import InfoTip from "../common/InfoTip";
import { C, ui } from "../../styles/theme";
import { ACTIONS } from "../../constants/actions";

// The menu's actions (update, report, both), whether to email the report, and this run's recipients
export default function RunPanel({
  status, job, running, emailOn, onEmailChange, recipientsText, onRecipientsChange, recipients, canReport, onStart, error
}) {
  const configured = !!status?.email_configured;
  const domains = status?.allowed_domains || [];

  return (
    <Card title="Run" style={s.card}
      info="One action runs at a time; the panel shows its live log under Activity. Requests are the free LLM requests (50 a day).">
      <div style={s.actions}>
        {ACTIONS.map(action => {
          const disabled = running || !status || (action.sendsReport && !canReport);
          return (
            <div key={action.kind} style={s.action}>
              <div style={s.text}>
                <div style={s.title}>
                  {action.title}
                  <InfoTip label={`About ${action.title}`}>{action.description} ({action.menu} in the terminal.)</InfoTip>
                </div>
                <div style={s.cost}>{action.cost}</div>
              </div>
              <Button disabled={disabled} onClick={() => onStart(action.kind)}>
                {running && job?.kind === action.kind ? "Running…" : "Run"}
              </Button>
            </div>
          );
        })}
      </div>

      <div style={s.email}>
        <label style={{ ...s.switchLabel, opacity: configured ? 1 : 0.5 }}>
          <input type="checkbox" checked={emailOn} disabled={!configured} onChange={e => onEmailChange(e.target.checked)} />
          Email the report
          <InfoTip label="About emailing the report">
            {configured
              ? <>Recipients apply to this run only (.env keeps the defaults).
                  {domains.length > 0 && ` Only ${domains.map(d => "@" + d).join(", ")} addresses are allowed.`}</>
              : "Email isn't set up: add SENDER_EMAIL and GMAIL_APP_PASSWORD to .env. Reports still show here."}
          </InfoTip>
        </label>
        {emailOn && (
          <input style={{ ...ui.input, width: "100%" }} value={recipientsText ?? ""} disabled={running}
            aria-label="Recipients" placeholder="name@company.com, other@company.com"
            onChange={e => onRecipientsChange(e.target.value)} />
        )}
        {emailOn && <div style={ui.muted}>{recipients.length} recipient{recipients.length === 1 ? "" : "s"}</div>}
      </div>
      {error && <div style={ui.alert}>{error}</div>}
    </Card>
  );
}

const s = {
  card: { display: "flex", flexDirection: "column" },
  actions: { display: "flex", flexDirection: "column", gap: 8 },
  action: {
    display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, background: C.header,
    border: `1px solid ${C.border}`, borderRadius: 2, padding: "10px 12px"
  },
  text: { minWidth: 0 },
  title: { display: "flex", alignItems: "center", gap: 4, fontSize: 17, fontWeight: 700, color: C.text },
  cost: { fontSize: 13, color: C.muted },
  email: { display: "flex", flexDirection: "column", gap: 6, marginTop: 14, paddingTop: 12, borderTop: `1px solid ${C.border}` },
  switchLabel: { display: "flex", alignItems: "center", gap: 8, fontSize: 14, color: C.text }
};
