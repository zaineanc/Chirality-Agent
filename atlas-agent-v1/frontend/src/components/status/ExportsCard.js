import React, { useState } from "react";
import { sortedTargets } from "../../utils/targets";
import Card from "../common/Card";
import Button from "../common/Button";
import DownloadIcon from "../common/DownloadIcon";
import { C, ui } from "../../styles/theme";
import { downloadSummary, downloadMonthly, downloadOperatorMonthly } from "../../api/client";

// CSV downloads of the dataset, exactly as the last update built it, in three equal panels: every operator, the
// target list only (one row per operator = BA code, or per company group), and each target's monthly series
export default function ExportsCard({ id, status, compact = false }) {
  const [exporting, setExporting] = useState(null);  // the kind being downloaded
  const [error, setError] = useState(null);
  const [monthlyTarget, setMonthlyTarget] = useState("");  // "" = every target, as a zip
  const summary = status?.summary;
  const companies = status?.company_summary;
  const targets = sortedTargets(status?.target_operators);  // A–Z
  const hasTargets = targets.length > 0;

  const run = async (kind, download) => {
    setError(null);
    setExporting(kind);
    try {
      await download();
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting(null);
    }
  };

  // One download button; all are disabled while any download runs
  const button = (kind, text, ok, download) => {
    let content = <><DownloadIcon />{text}</>;
    if (exporting === kind) content = "Exporting…";
    return (
      <Button variant="secondary" style={s.button} disabled={!ok || !!exporting} onClick={() => run(kind, download)}>
        {content}
      </Button>
    );
  };
  const summaryButton = (kind, record, text, ok = true) =>
    button(kind, text, !!record && ok, () => downloadSummary(kind, record.built_at));
  const count = n => {
    if (n == null) return "…";  // not known yet
    return n.toLocaleString();
  };
  // compact (inside another panel): no title or card background
  let cardTitle = "Exports", cardStyle;
  if (compact) {
    cardTitle = undefined;
    cardStyle = { background: "transparent", padding: 0 };
  }
  let emptyText = "…";  // the status is still loading
  if (status) emptyText = "Nothing yet";
  let targetsNote = "No target list", monthlyNote = "No target list";
  if (hasTargets) {
    targetsNote = `${targets.length} targets`;
    monthlyNote = "Since Jan 2022";
  }

  return (
    <Card id={id} title={cardTitle} style={cardStyle}>
      {!summary && <div style={ui.muted}>{emptyText}</div>}
      {summary && (
        <div style={s.panels}>
          <section style={s.panel}>
            <div style={s.title}>Dataset</div>
            <div style={s.sub}>{count(summary.rows)} operators · {count(companies?.rows)} companies</div>
            <div style={s.actions}>
              {summaryButton("operator", summary, "Operators")}
              {summaryButton("company", companies, "Companies")}
            </div>
          </section>

          <section style={s.panel}>
            <div style={s.title}>Target list</div>
            <div style={s.sub}>{targetsNote}</div>
            <div style={s.actions}>
              {summaryButton("target_operator", summary, "Operators", hasTargets)}
              {summaryButton("target_company", companies, "Companies", hasTargets)}
            </div>
          </section>

          <section style={s.panel}>
            <div style={s.title}>Monthly</div>
            <div style={s.sub}>{monthlyNote}</div>
            <div style={s.actions}>
              <select style={s.select} value={monthlyTarget} disabled={!hasTargets || !!exporting}
                onChange={e => setMonthlyTarget(e.target.value)} aria-label="Target for the monthly export">
                <option value="">All targets (zip)</option>
                {targets.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}
              </select>
              {button("monthly", "Download", hasTargets, () => downloadMonthly(monthlyTarget || null))}
            </div>
          </section>

          <section style={s.panel}>
            <div style={s.title}>All ops, monthly</div>
            <div style={s.sub}>CSV · since Jan 2022</div>
            <div style={s.actions}>
              {button("operator_monthly", "Download", true, downloadOperatorMonthly)}
            </div>
          </section>
        </div>
      )}
      <a href="#/exports" style={{ ...ui.linkBtn, alignSelf: "flex-start", marginTop: 10 }}>All exports</a>
      {error && <div style={ui.alert}>{error}</div>}
    </Card>
  );
}

const s = {
  panels: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(250px, 1fr))", gap: 12 },
  panel: {
    background: C.raised, borderRadius: 6, padding: "12px 14px",
    display: "flex", flexDirection: "column", gap: 4, minWidth: 0
  },
  title: { ...ui.label, color: C.text },
  sub: { ...ui.muted, marginBottom: 8, overflowWrap: "anywhere" },
  // Equal-width controls at the bottom of each panel, so the three panels line up
  actions: { display: "flex", flexWrap: "wrap", gap: 8, marginTop: "auto" },
  button: { flex: "1 1 110px", padding: "7px 10px" },
  select: { ...ui.input, flex: "2 1 150px", minWidth: 0, padding: "6px 8px", textOverflow: "ellipsis" }
};
