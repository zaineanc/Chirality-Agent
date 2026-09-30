import React, { useState, useEffect, useRef, useCallback } from "react";
import ReactMarkdown from "react-markdown";
import "./App.css";

// Control panel for the menu in main.py: the same actions, run by the backend one at a time.
const API = "http://localhost:8000";

// Same keys as OPERATOR_FIELDS in backend/rag/prompt.py
const OPERATOR_FIELDS = [
  "operator", "ba_code", "status", "production", "well_count", "producing_areas_formations", "oil_gas_weighting",
  "operated_infrastructure", "produced_water_indicators", "emissions_indicators", "acquisition_activity",
  "integrity_events", "sources"
];
const NOT_IN_SOURCES = "Not in sources";

const ACTIONS = [
  { kind: "update", menu: "Menu 3", title: "Update data", cost: "0 requests · ~6–11 min", sendsReport: false,
    description: "Download the latest Petrinex and AER data into the database." },
  { kind: "report", menu: "Menu 4", title: "Generate report", cost: "1 request · ~1–3 min", sendsReport: true,
    description: "Build the operator report from the data already downloaded." },
  { kind: "update_report", menu: "Menu 1", title: "Update + report", cost: "1 request · ~8–14 min", sendsReport: true,
    description: "Update the data first, then build the report." },
];
const ACTION_TITLES = Object.fromEntries(ACTIONS.map(a => [a.kind, a.title]));

const toHeader = key => key.split("_").map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");

const markdownComponents = {
  a: ({ node, children, ...props }) => <a {...props} target="_blank" rel="noreferrer">{children}</a>
};

// Free requests reset at 00:00 UTC; shown in the viewer's local time
const resetTime = () => {
  const now = new Date();
  const reset = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1));
  return reset.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
};

const elapsed = (job, now) => {
  const end = job.finished_at ? new Date(job.finished_at) : now;
  const seconds = Math.max(0, Math.round((end - new Date(job.started_at)) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
};

function App() {
  const [status, setStatus] = useState(null);
  const [statusError, setStatusError] = useState(null);
  const [job, setJob] = useState(null);
  const [email, setEmail] = useState(true);
  const [startError, setStartError] = useState(null);
  const [showSources, setShowSources] = useState(false);
  const [now, setNow] = useState(new Date());
  const [selected, setSelected] = useState(null);             // chosen operator names; null until loaded
  const [recipientsText, setRecipientsText] = useState(null);  // this run's recipients, comma-separated
  const [filter, setFilter] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState(null);
  const logRef = useRef(null);

  const loadStatus = useCallback(async () => {
    try {
      const res = await fetch(`${API}/status`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `backend returned ${res.status}`);
      setStatus(data);
      setStatusError(null);
      // First load: start from the default operators and the recipients in .env; keep later edits
      setSelected(prev => prev ?? data.report_operators);
      setRecipientsText(prev => prev ?? data.recipients.join(", "));
      if (data.job) setJob(data.job);
    } catch (err) {
      setStatusError(err.message);
    }
  }, []);

  useEffect(() => { loadStatus(); }, [loadStatus]);

  const running = job?.status === "running";

  // While an action runs: poll it every 2 s and tick the elapsed timer
  useEffect(() => {
    if (!running) return;
    const poll = setInterval(async () => {
      try {
        const res = await fetch(`${API}/jobs/current`);
        const data = await res.json();
        setJob(data);
        if (data && data.status !== "running") loadStatus();
      } catch (err) { /* backend busy or restarting: try again on the next tick */ }
    }, 2000);
    const tick = setInterval(() => setNow(new Date()), 1000);
    return () => { clearInterval(poll); clearInterval(tick); };
  }, [running, loadStatus]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [job?.log?.length]);

  const emailOn = email && !!status?.email_configured;
  const recipients = (recipientsText || "").split(/[\s,;]+/).filter(Boolean);
  const maxOperators = status?.max_operators ?? 5;

  const toggleOperator = (name) => setSelected(prev =>
    prev.includes(name) ? prev.filter(n => n !== name) : prev.length < maxOperators ? [...prev, name] : prev);

  const startJob = async (kind) => {
    setStartError(null);
    try {
      const res = await fetch(`${API}/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, email: emailOn, operators: selected, recipients })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `backend returned ${res.status}`);
      setJob(data);
      setShowSources(false);
    } catch (err) {
      setStartError(err.message);
    }
  };

  // Downloads the operator summary as the last update built it (menu 5); the backend never rebuilds it here
  const exportSummary = async () => {
    setExportError(null);
    setExporting(true);
    try {
      const res = await fetch(`${API}/export/operator_summary`);
      if (!res.ok) throw new Error((await res.json()).detail || `backend returned ${res.status}`);
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `operator_summary_${status.summary.built_at.slice(0, 10).replaceAll("-", "")}.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err.message);
    } finally {
      setExporting(false);
    }
  };

  const renderTable = (rows) => {
    // Hide columns with no evidence for any operator
    const keys = OPERATOR_FIELDS.filter(k => rows.some(row => row[k] && String(row[k]).trim() !== NOT_IN_SOURCES));
    return (
      <div style={s.tableWrapper}>
        <table style={s.table}>
          <thead>
            <tr>{keys.map(k => <th key={k} style={s.th}>{toHeader(k)}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i} style={{ background: i % 2 === 0 ? C.panel : C.panelAlt }}>
                {keys.map(k => <td key={k} style={s.td}>{row[k]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  const renderReport = (result) => (
    <section style={s.card}>
      <div style={s.cardHeader}>
        <h2 style={s.cardTitle}>Operator report</h2>
        <span style={s.muted}>
          {result.emailed ? `Emailed to ${(result.recipients || []).join(", ")}` : "Not emailed"} · {result.data_note}
        </span>
      </div>
      {result.summary && (
        <div className="markdown-content" style={s.summary}>
          <ReactMarkdown components={markdownComponents}>{result.summary}</ReactMarkdown>
        </div>
      )}
      {result.table?.length > 0 && renderTable(result.table)}
      <div className="markdown-content" style={{ marginTop: 16 }}>
        <ReactMarkdown components={markdownComponents}>{result.report}</ReactMarkdown>
      </div>
      {result.sources && Object.keys(result.sources).length > 0 && (
        <div style={s.sourcesBox}>
          <button style={s.linkBtn} onClick={() => setShowSources(v => !v)}>
            {showSources ? "▾" : "▸"} {Object.keys(result.sources).length} sources
          </button>
          {showSources && (
            <ul style={s.sourcesList}>
              {Object.entries(result.sources).map(([sid, info]) => (
                <li key={sid} style={s.sourceItem}>
                  <span style={s.sourceBadge}>{sid}</span>
                  <a href={info.url} target="_blank" rel="noreferrer" style={s.sourceLink}>{info.source}</a>
                  <span style={s.muted}>retrieved {info.retrieved_at}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );

  const requests = status?.requests;
  const dataParts = status ? status.data_note.replace(/^Data: /, "").split("; ") : [];

  return (
    <div style={s.shell}>

      {/* Sidebar */}
      <aside style={s.sidebar}>
        <div style={s.sidebarHeader}>
          <div style={s.sidebarLogo}>Atlas</div>
          <div style={s.sidebarTagline}>by Chirality</div>
        </div>
        <nav style={s.nav}>
          <span style={s.navLabel}>Menu</span>
          <div style={{ ...s.navItem, ...s.navItemActive }}>› Control panel</div>
        </nav>
        <div style={s.sidebarFooter}>
          <img src={`${process.env.PUBLIC_URL}/chirality-logo-white.gif`} alt="Chirality Research" style={s.footerLogo} />
        </div>
      </aside>

      {/* Main */}
      <main style={s.main}>
        <div style={s.topBar}>
          <span style={s.topBarTitle}>Control panel</span>
          <span style={s.topBarBadge}>Petrinex · AER · Alberta</span>
        </div>

        <div style={s.content}>
          {statusError && (
            <div style={s.alert}>
              Can't reach the backend at {API} ({statusError}). Start it with menu option 2, then refresh.
            </div>
          )}

          {/* Status cards */}
          <div style={s.cardRow}>
            <section style={s.card}>
              <h2 style={s.cardTitle}>Data</h2>
              {dataParts.map(part => <div key={part} style={s.statusLine}>{part}</div>)}
              {status?.warnings?.map(w => <div key={w} style={s.warning}>⚠ {w}</div>)}
              {status && status.warnings.length === 0 && <div style={s.ok}>Up to date</div>}
            </section>

            <section style={s.card}>
              <h2 style={s.cardTitle}>Free requests today</h2>
              {requests ? (
                <>
                  <div style={s.bigNumber}>{requests.remaining}<span style={s.bigNumberOf}> / {requests.limit}</span></div>
                  <div style={s.muted}>{requests.used} used · resets at {resetTime()}</div>
                </>
              ) : <div style={s.muted}>{status ? "Couldn't check the OpenRouter quota" : "…"}</div>}
            </section>

            <section style={s.card}>
              <h2 style={s.cardTitle}>Next report covers</h2>
              {selected?.length
                ? selected.map(name => <div key={name} style={s.statusLine}>{name}</div>)
                : <div style={s.muted}>{status ? "No operators selected" : "…"}</div>}
            </section>

            <section style={s.card}>
              <h2 style={s.cardTitle}>Operator summary</h2>
              {status?.summary ? (
                <>
                  <div style={s.statusLine}>{status.summary.rows.toLocaleString()} operators, one row each</div>
                  <div style={s.muted}>Built {status.summary.built_at.replace("T", " ").slice(0, 16)} by the last update</div>
                </>
              ) : <div style={s.muted}>{status ? "Not built yet: run Update data first" : "…"}</div>}
              <button
                style={{ ...s.button, ...(!status?.summary || exporting ? s.buttonDisabled : {}) }}
                disabled={!status?.summary || exporting}
                onClick={exportSummary}
              >
                {exporting ? "Exporting…" : "Export CSV"}
              </button>
              {exportError && <div style={s.alert}>{exportError}</div>}
            </section>
          </div>

          {/* Operator picker */}
          {status?.target_operators?.length > 0 && selected && (
            <section style={s.card}>
              <div style={s.cardHeader}>
                <h2 style={s.cardTitle}>Operators · {selected.length} / {maxOperators} selected</h2>
                <div style={s.pickerTools}>
                  <input style={s.input} placeholder="Search the target list…" value={filter}
                    onChange={e => setFilter(e.target.value)} />
                  <button style={s.linkBtn} onClick={() => setSelected(status.report_operators)}>Reset to default</button>
                  <button style={s.linkBtn} onClick={() => setSelected([])}>Clear</button>
                </div>
              </div>
              <div style={s.pickerList}>
                {status.target_operators
                  .filter(op => op.name.toLowerCase().includes(filter.toLowerCase()))
                  .map(op => {
                    const checked = selected.includes(op.name);
                    const full = !checked && selected.length >= maxOperators;
                    return (
                      <label key={op.name} style={{ ...s.pickerItem, ...(checked ? s.pickerItemOn : {}), opacity: full ? 0.45 : 1 }}>
                        <input type="checkbox" checked={checked} disabled={full || running} onChange={() => toggleOperator(op.name)} />
                        <span style={s.pickerName}>{op.name}</span>
                        <span style={{ ...s.priority, ...(op.priority === "high" ? s.priorityHigh : {}) }}>{op.priority}</span>
                      </label>
                    );
                  })}
              </div>
              <div style={{ ...s.muted, marginTop: 8 }}>
                Default: the first {maxOperators} high-priority rows of target_operators.csv. Up to {maxOperators} per report keeps the answer reliable.
              </div>
            </section>
          )}

          {/* Actions */}
          <section style={s.card}>
            <div style={s.cardHeader}>
              <h2 style={s.cardTitle}>Run</h2>
              <label style={{ ...s.checkbox, opacity: status?.email_configured ? 1 : 0.5 }}>
                <input type="checkbox" checked={emailOn} disabled={!status?.email_configured}
                  onChange={e => setEmail(e.target.checked)} />
                {status?.email_configured
                  ? "Email the report"
                  : "Email not configured in .env (SENDER_EMAIL, GMAIL_APP_PASSWORD): reports are shown here only"}
              </label>
            </div>
            {emailOn && (
              <div style={s.recipientsRow}>
                <span style={s.recipientsLabel}>To</span>
                <input style={{ ...s.input, flex: 1 }} value={recipientsText ?? ""} disabled={running}
                  placeholder="name@company.com, other@company.com"
                  onChange={e => setRecipientsText(e.target.value)} />
                <span style={s.muted}>
                  {recipients.length} recipient(s) · for this run only
                  {status.allowed_domains?.length > 0 && ` · allowed: ${status.allowed_domains.map(d => "@" + d).join(", ")}`}
                </span>
              </div>
            )}
            <div style={s.actionRow}>
              {ACTIONS.map(action => (
                <div key={action.kind} style={s.action}>
                  <div style={s.actionMenu}>{action.menu}</div>
                  <div style={s.actionTitle}>{action.title}</div>
                  <div style={s.actionText}>{action.description}</div>
                  <div style={s.actionCost}>{action.cost}</div>
                  <button
                    style={{ ...s.button, ...(running || !status || (action.sendsReport && !selected?.length) ? s.buttonDisabled : {}) }}
                    disabled={running || !status || (action.sendsReport && !selected?.length)}
                    onClick={() => startJob(action.kind)}
                  >
                    {running && job.kind === action.kind ? "Running…" : "Run"}
                  </button>
                </div>
              ))}
            </div>
            {startError && <div style={s.alert}>{startError}</div>}
          </section>

          {/* Current or last action */}
          {job && (
            <section style={s.card}>
              <div style={s.cardHeader}>
                <h2 style={s.cardTitle}>{ACTION_TITLES[job.kind] || job.kind}</h2>
                <span style={{ ...s.pill, ...(job.status === "failed" ? s.pillFailed : job.status === "done" ? s.pillDone : {}) }}>
                  {job.status} · {elapsed(job, now)}
                </span>
              </div>
              {job.error && <div style={s.alert}>{job.error}</div>}
              {job.result?.failed?.length > 0 && (
                <div style={s.warning}>These sources failed and kept their previous data: {job.result.failed.join(", ")}</div>
              )}
              <pre ref={logRef} style={s.log}>{job.log.join("\n") || "Starting…"}</pre>
            </section>
          )}

          {job?.status === "done" && job.result?.report !== undefined && renderReport(job.result)}
        </div>
      </main>
    </div>
  );
}

// Palette from chiralityresearch.org: grey background, gold accents, white text, square corners
const C = {
  bg: "#525252",          // page background (site hero)
  header: "#333333",      // darker grey the site header fades from
  sidebar: "#3A3A3A",
  panel: "#454545",       // cards, table rows
  panelAlt: "#4D4D4D",
  border: "#5C5C5C",
  text: "#FFFFFF",
  textSoft: "#F2F2F2",
  muted: "#B4B5B5",       // site secondary grey
  gold: "#FFD757",        // site primary accent
  red: "#FF8A80",
  green: "#9BE39B",
  black: "#000000"
};
const FONT = "'Roboto Condensed', 'Arial Narrow', sans-serif";

const s = {
  shell: { display: "flex", height: "100vh", background: C.bg, fontFamily: FONT, color: C.textSoft },

  /* ── Sidebar ── */
  sidebar: {
    width: 240, minWidth: 240, background: C.sidebar, borderRight: `1px solid ${C.header}`,
    display: "flex", flexDirection: "column", overflow: "hidden"
  },
  sidebarHeader: {
    padding: "18px 16px 14px",
    background: `linear-gradient(180deg, ${C.header} 0%, ${C.sidebar} 100%)`,
    borderBottom: `1px solid ${C.border}`
  },
  sidebarLogo: {
    fontWeight: 700, fontSize: 26, color: C.gold, textTransform: "uppercase", letterSpacing: "0.08em", lineHeight: 1
  },
  sidebarTagline: { fontWeight: 300, fontSize: 13, color: C.text, letterSpacing: "0.04em", marginTop: 4 },
  nav: { flex: 1, padding: "14px 8px" },
  navLabel: {
    display: "block", fontSize: 12, fontWeight: 700, color: C.muted, textTransform: "uppercase",
    letterSpacing: "0.08em", padding: "0 8px 8px"
  },
  navItem: { padding: "8px 10px", borderLeft: "3px solid transparent", color: C.muted, fontSize: 14 },
  navItemActive: { background: C.panel, color: C.gold, borderLeft: `3px solid ${C.gold}` },
  sidebarFooter: { borderTop: `1px solid ${C.border}`, padding: "14px 16px" },
  footerLogo: { width: "100%", maxWidth: 200, display: "block", opacity: 0.9 },

  /* ── Main ── */
  main: { flex: 1, display: "flex", flexDirection: "column", overflow: "hidden" },
  topBar: {
    padding: "14px 24px", borderBottom: `1px solid ${C.border}`, display: "flex", alignItems: "center",
    justifyContent: "space-between", background: `linear-gradient(180deg, ${C.header} 0%, ${C.bg} 100%)`
  },
  topBarTitle: { fontSize: 18, fontWeight: 700, color: C.text, textTransform: "uppercase", letterSpacing: "0.04em" },
  topBarBadge: {
    fontSize: 12, color: C.gold, border: `1px solid ${C.gold}`, borderRadius: 2, padding: "3px 10px",
    textTransform: "uppercase", letterSpacing: "0.06em"
  },
  content: { flex: 1, overflowY: "auto", padding: 24, display: "flex", flexDirection: "column", gap: 16 },

  /* ── Cards ── */
  cardRow: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16 },
  card: { background: C.panel, border: `1px solid ${C.border}`, borderRadius: 4, padding: "16px 18px" },
  cardHeader: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" },
  cardTitle: {
    margin: "0 0 10px", fontSize: 15, fontWeight: 700, color: C.gold, textTransform: "uppercase", letterSpacing: "0.06em"
  },
  statusLine: { fontSize: 14, color: C.text, padding: "2px 0" },
  muted: { fontSize: 13, color: C.muted },
  ok: { fontSize: 13, color: C.green, marginTop: 6 },
  warning: { fontSize: 13, color: C.gold, marginTop: 6 },
  alert: {
    background: C.header, border: `1px solid ${C.red}`, borderRadius: 2, color: C.red,
    padding: "10px 14px", fontSize: 14, marginTop: 8
  },
  bigNumber: { fontSize: 40, fontWeight: 700, color: C.text, lineHeight: 1.1 },
  bigNumberOf: { fontSize: 20, fontWeight: 300, color: C.muted },

  /* ── Operator picker and recipients ── */
  input: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.text, fontFamily: FONT,
    fontSize: 14, padding: "6px 10px", outline: "none", minWidth: 220
  },
  pickerTools: { display: "flex", alignItems: "center", gap: 14, marginBottom: 10 },
  pickerList: {
    display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 6,
    maxHeight: 280, overflowY: "auto", paddingRight: 4
  },
  pickerItem: {
    display: "flex", alignItems: "center", gap: 8, background: C.header, border: `1px solid ${C.border}`,
    borderRadius: 2, padding: "6px 10px", fontSize: 14, color: C.textSoft, cursor: "pointer"
  },
  pickerItemOn: { borderColor: C.gold, color: C.text },
  pickerName: { flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  priority: { fontSize: 11, color: C.muted, textTransform: "uppercase", letterSpacing: "0.06em" },
  priorityHigh: { color: C.gold, fontWeight: 700 },
  recipientsRow: { display: "flex", alignItems: "center", gap: 10, marginBottom: 12, flexWrap: "wrap" },
  recipientsLabel: { fontSize: 13, fontWeight: 700, color: C.gold, textTransform: "uppercase" },

  /* ── Actions ── */
  checkbox: { display: "flex", alignItems: "center", gap: 8, fontSize: 14, color: C.text, marginBottom: 10 },
  actionRow: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12 },
  action: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, padding: 16,
    display: "flex", flexDirection: "column", gap: 6
  },
  actionMenu: { fontSize: 11, color: C.muted, textTransform: "uppercase", letterSpacing: "0.1em" },
  actionTitle: { fontSize: 20, fontWeight: 700, color: C.text },
  actionText: { fontSize: 14, fontWeight: 300, color: C.textSoft, flex: 1 },
  actionCost: { fontSize: 13, color: C.gold },
  button: {
    marginTop: 6, alignSelf: "flex-start", background: C.gold, color: C.black, border: "none", borderRadius: 2,
    padding: "8px 22px", fontFamily: FONT, fontSize: 15, fontWeight: 700, textTransform: "uppercase",
    letterSpacing: "0.04em", cursor: "pointer", boxShadow: "0 2px 4px rgba(0,0,0,0.25)"
  },
  buttonDisabled: { opacity: 0.4, cursor: "not-allowed" },

  /* ── Job ── */
  pill: {
    fontSize: 12, color: C.black, background: C.gold, borderRadius: 2, padding: "2px 10px", fontWeight: 700,
    textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 10
  },
  pillDone: { background: C.green },
  pillFailed: { background: C.red },
  log: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.textSoft,
    fontFamily: "Consolas, Menlo, monospace", fontSize: 12, lineHeight: 1.5, padding: 12, margin: 0,
    maxHeight: 260, overflowY: "auto", whiteSpace: "pre-wrap"
  },

  /* ── Report ── */
  summary: { background: C.header, borderLeft: `3px solid ${C.gold}`, padding: "10px 14px", marginBottom: 12 },
  tableWrapper: { overflowX: "auto", marginTop: 8, borderRadius: 2, border: `1px solid ${C.border}` },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: {
    background: C.header, color: C.gold, fontWeight: 700, padding: "8px 12px", textAlign: "left",
    whiteSpace: "nowrap", textTransform: "uppercase", letterSpacing: "0.04em", borderBottom: `1px solid ${C.border}`
  },
  td: { padding: "8px 12px", color: C.textSoft, borderBottom: `1px solid ${C.border}`, verticalAlign: "top" },
  sourcesBox: { marginTop: 14, borderTop: `1px solid ${C.border}`, paddingTop: 10 },
  linkBtn: {
    background: "none", border: "none", color: C.gold, fontFamily: FONT, cursor: "pointer", fontSize: 13,
    padding: 0, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em"
  },
  sourcesList: { listStyle: "none", margin: "8px 0 0", padding: 0 },
  sourceItem: { display: "flex", alignItems: "center", gap: 8, padding: "4px 0", flexWrap: "wrap" },
  sourceBadge: {
    background: C.header, border: `1px solid ${C.border}`, borderRadius: 2, color: C.muted, fontSize: 11,
    padding: "1px 5px", flexShrink: 0
  },
  sourceLink: { color: C.gold, fontSize: 13, textDecoration: "none" }
};

export default App;
