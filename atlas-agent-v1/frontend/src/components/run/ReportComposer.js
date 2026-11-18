import React, { useState } from "react";
import { sortedTargets } from "../../utils/targets";
import Card from "../common/Card";
import Button from "../common/Button";
import { C, ui, styleIf } from "../../styles/theme";
import { ACTIONS } from "../../constants/actions";
import useAccount, { isAdmin } from "../../hooks/useAccount";
import { FileText, RefreshCw, RotateCcw, X } from "lucide-react";
import Icon from "../common/Icon";

const REPORT = ACTIONS.find(a => a.kind === "report");
const UPDATE_REPORT = ACTIONS.find(a => a.kind === "update_report");

// Composing the next report, top to bottom: the operators it covers (one slot each, filled from the target list),
// the province it covers (all, or one where a chosen operator has data; a target with no data in the province is left
// out of the list), where it goes (email and this run's
// recipients), and the two ways to write it (from the current data, or after an update). The picks and recipients last
// until the page is reloaded; .env keeps the default recipients. operators: [{ name, provinces }]
const PROVINCE_CHOICES = [[null, "All"], ["AB", "Alberta"], ["SK", "Saskatchewan"], ["BC", "British Columbia"]];

export default function ReportComposer({
  id, operators, defaults, selected, onChange, max, running, job, status, emailOn, onEmailChange, recipientsText,
  onRecipientsChange, onStart, error, style, compact = false, province = null, onProvinceChange
}) {
  const admin = isAdmin(useAccount());   // updates are the admin's (mock sign-in)
  const [filter, setFilter] = useState("");
  const configured = !!status?.email_configured;
  // With room for one operator, picking another replaces it; with more, picks fill up to `max`
  const toggle = name => {
    if (selected.includes(name)) onChange(selected.filter(n => n !== name));
    else if (max === 1) onChange([name]);
    else if (selected.length < max) onChange([...selected, name]);
    else onChange(selected);  // full: the picks stay as they are
  };
  // the provinces each target has data in (unknown on a fresh database: then nothing is left out)
  const known = operators.some(op => op.provinces?.length);
  const hasIn = (op, p) => !known || !p || (op.provinces || []).includes(p);
  const has = op => hasIn(op, province);
  const shown = sortedTargets(operators).filter(op => has(op) && op.name.toLowerCase().includes(filter.toLowerCase()));  // A–Z
  const slots = Array.from({ length: max }, (_, i) => selected[i] || null);
  const canReport = selected.length > 0 && !running && !!status;
  // a province is offered when one of the chosen operators has data there (all of them while none is chosen)
  const chosenOps = operators.filter(op => selected.includes(op.name));
  const provinces = PROVINCE_CHOICES.filter(([key]) => key === province || !chosenOps.length
    || chosenOps.some(op => hasIn(op, key)));

  let compactStyle = {}, listStyle = s.list;
  if (compact) {
    compactStyle = s.compact;
    listStyle = { ...s.list, height: 124 };
  }
  let countStyle = s.count;  // the count turns amber when every slot is taken
  if (selected.length === max) countStyle = { ...s.count, color: C.caution };
  let emailOpacity = 1;  // dimmed when the sender isn't set up in .env
  if (!configured) emailOpacity = 0.5;
  let reportLabel = "Write report";
  if (running && job?.kind === "report") reportLabel = "Writing…";
  let updateLabel = "Update + Report";
  if (running && job?.kind === "update_report") updateLabel = "Running…";

  return (
    <Card id={id} title="New report" style={{ ...s.card, ...compactStyle, ...style }}
      aside={<span style={countStyle}>{selected.length} / {max}</span>}>
      <div style={s.slots}>
        {slots.map((name, i) => {
          if (!name) {
            return <div key={`empty-${i}`} style={s.slotEmpty}><span style={s.slotNo}>{i + 1}</span>Empty</div>;
          }
          return (
            <div key={name} style={s.slot}>
              <span style={s.slotNo}>{i + 1}</span>
              <span style={s.slotName} title={name}>{name}</span>
              <button type="button" style={s.remove} onClick={() => toggle(name)} disabled={running}
                aria-label={`Remove ${name}`}><Icon as={X} /></button>
            </div>
          );
        })}
      </div>

      {onProvinceChange && (
        <div style={s.provinces} role="group" aria-label="Province">
          {provinces.map(([key, label]) => {
            const chipStyle = styleIf({ ...ui.chip, padding: "4px 11px" }, province === key, ui.chipOn);
            return (
              <button key={label} type="button" aria-pressed={province === key} disabled={running}
                onClick={() => onProvinceChange(key)} style={chipStyle}>{label}</button>
            );
          })}
        </div>
      )}

      <div style={s.tools}>
        <input style={{ ...ui.input, flex: 1, minWidth: 0 }} placeholder="Search operators"
          value={filter} aria-label="Search the target list" onChange={e => setFilter(e.target.value)} />
        <button type="button" style={ui.linkBtn} disabled={running}
          onClick={() => onChange(defaults.filter(n => has(operators.find(op => op.name === n) || {})))}><Icon as={RotateCcw} />Defaults</button>
        <button type="button" style={ui.linkBtn} onClick={() => onChange([])} disabled={running}><Icon as={X} />Clear</button>
      </div>
      <div style={listStyle} role="group" aria-label="Target operators">
        {shown.map(op => {
          const checked = selected.includes(op.name);
          const full = max > 1 && !checked && selected.length >= max;
          let itemStyle = s.item;
          if (checked) itemStyle = { ...itemStyle, ...s.itemOn };
          if (full) itemStyle = { ...itemStyle, ...s.itemFull };
          return (
            <button key={op.name} type="button" onClick={() => toggle(op.name)} disabled={full || running}
              aria-pressed={checked} style={itemStyle}>
              <span style={s.itemName}>{op.name}</span>
            </button>
          );
        })}
        {shown.length === 0 && <div style={ui.muted}>No match</div>}
      </div>

      <div style={s.delivery}>
        <label style={{ ...s.switchLabel, opacity: emailOpacity }}>
          <input type="checkbox" checked={emailOn} disabled={!configured} onChange={e => onEmailChange(e.target.checked)} />
          Email
        </label>
        {emailOn && (
          <input style={{ ...ui.input, flex: "1 1 260px", minWidth: 0 }} value={recipientsText ?? ""} disabled={running}
            aria-label="Recipients" placeholder="name@company.com, other@company.com"
            onChange={e => onRecipientsChange(e.target.value)} />
        )}
      </div>

      {/* Pinned to the bottom of the card, so it lines up with the card beside it */}
      <div style={s.actions}>
        <span style={s.action}>
          <Button disabled={!canReport} onClick={() => onStart("report")} style={s.primary}>
            <Icon as={FileText} />{reportLabel}
          </Button>
          <span style={s.cost}>{REPORT.cost}</span>
        </span>
        {admin && (
          <span style={s.action}>
            <Button variant="secondary" disabled={!canReport} onClick={() => onStart("update_report")} style={s.secondary}>
              <Icon as={RefreshCw} />{updateLabel}
            </Button>
            <span style={s.cost}>{UPDATE_REPORT.cost}</span>
          </span>
        )}
      </div>
      {error && <div style={{ ...ui.alert, marginTop: 10 }}>{error}</div>}
    </Card>
  );
}

const s = {
  provinces: { display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 12 },
  card: { display: "flex", flexDirection: "column" },
  compact: { background: "transparent", padding: 0, borderRadius: 0 },
  count: { fontSize: 13, fontWeight: 600, color: C.muted },
  slots: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(220px, 100%), 1fr))", gap: 10, marginBottom: 14 },
  slot: {
    display: "flex", alignItems: "center", gap: 10, background: C.raised, borderRadius: 6, padding: "10px 12px", minWidth: 0
  },
  slotEmpty: {
    display: "flex", alignItems: "center", gap: 10, border: `1px dashed ${C.line}`, borderRadius: 6, padding: "10px 12px",
    color: C.muted, fontSize: 14
  },
  slotNo: {
    width: 22, height: 22, borderRadius: "50%", background: C.text, color: C.onInk, fontSize: 12, fontWeight: 600,
    display: "inline-flex", alignItems: "center", justifyContent: "center", flex: "none"
  },
  slotName: { flex: 1, minWidth: 0, fontSize: 15, fontWeight: 600, color: C.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  remove: { background: "none", border: "none", color: C.muted, fontSize: 20, lineHeight: 1, cursor: "pointer", padding: "0 4px" },
  tools: { display: "flex", alignItems: "center", gap: 12, marginBottom: 8 },
  // The target list as compact toggles, several per row
  list: {
    display: "flex", flexWrap: "wrap", alignContent: "flex-start", gap: 6, height: 168, overflowY: "auto", padding: 2,
  },
  item: { ...ui.chip, display: "inline-flex", alignItems: "center", gap: 6, maxWidth: "100%" },
  itemOn: ui.chipOn,
  itemFull: { opacity: 0.4, cursor: "not-allowed" },
  itemName: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  delivery: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 14px", marginTop: 14, minHeight: 36 },
  switchLabel: { display: "flex", alignItems: "center", gap: 8, fontSize: 14, color: C.text },
  actions: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px 24px", marginTop: "auto", paddingTop: 14 },
  action: { display: "inline-flex", alignItems: "center", gap: 10, flexWrap: "nowrap" },
  primary: { padding: "10px 22px", fontSize: 15 },
  secondary: { padding: "9px 16px" },
  cost: { fontSize: 13, color: C.muted, whiteSpace: "nowrap" }
};
