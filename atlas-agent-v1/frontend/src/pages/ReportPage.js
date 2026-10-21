import React from "react";
import ReactMarkdown from "react-markdown";
import SectionNav from "../components/layout/SectionNav";
import Card from "../components/common/Card";
import Button from "../components/common/Button";
import OperatorTable from "../components/report/OperatorTable";
import SourcesList from "../components/report/SourcesList";
import { C, ui } from "../styles/theme";
import { shortDateTime } from "../utils/format";
import { Printer } from "lucide-react";
import Icon from "../components/common/Icon";

// Links in the report open in a new tab
const markdownComponents = {
  a: ({ node, children, ...props }) => <a {...props} target="_blank" rel="noreferrer">{children}</a>
};

// The report's sections (OPERATOR PROFILES, RELEVANCE TO OUR BUSINESS, DATA GAPS) are its upper-case headings, at
// "##" or "###" (models use either); an operator's own heading inside the profiles is in normal case and stays
const SECTION_HEADING = /^#{2,3}\s+([A-Z][A-Z &/-]+)\s*$/;

function splitSections(markdown) {
  const sections = [];
  let current = { title: "Report", lines: [] };
  for (const line of (markdown || "").split("\n")) {
    const m = line.match(SECTION_HEADING);
    if (m) {
      if (current.lines.join("").trim()) sections.push(current);
      current = { title: m[1].charAt(0) + m[1].slice(1).toLowerCase(), lines: [] };
    } else {
      current.lines.push(line);
    }
  }
  if (current.lines.join("").trim()) sections.push(current);
  return sections.map((sec, i) => ({ ...sec, id: `report-${i}`, body: sec.lines.join("\n").trim() }));
}

const Markdown = ({ children }) => (
  <div className="markdown-content"><ReactMarkdown components={markdownComponents}>{children}</ReactMarkdown></div>
);

const PROVINCE_NAMES = { AB: "Alberta", SK: "Saskatchewan", BC: "British Columbia" };

// The last generated report on its own page: a header with what it covers, then the summary, the operator table,
// each section of the report and its sources, with a bar to jump between them. Before any report, it says how to
// get one; while one is being written, it says so.
export default function ReportPage({ report, job, reportRunning }) {
  if (!report) {
    return (
      <div style={ui.page}>
        <Card title="Report">
          {reportRunning ? (
            <div style={ui.statusLine}>The report is being written (started {shortDateTime(job.started_at)}). It opens here when
              it's done; Home shows its progress.</div>
          ) : job?.status === "failed" && ["report", "update_report"].includes(job.kind) ? (
            <div style={ui.alert}>The last report stopped: {job.error_code ? `[${job.error_code}] ` : ""}{job.error}</div>
          ) : (
            <div style={ui.statusLine}>No report yet. Choose operators and write one on Home.</div>
          )}
          <a href="#/" style={s.linkButton}>Go to Home</a>
        </Card>
      </div>
    );
  }

  const { result } = report;
  const operators = (result.table || []).map(row => row.operator).filter(Boolean);
  const sections = splitSections(result.report);
  const hasSources = result.sources && Object.keys(result.sources).length > 0;
  const nav = [
    result.summary && { id: "report-summary", label: "Summary" },
    result.table?.length > 0 && { id: "report-operators", label: "Operators" },
    ...sections.map(sec => ({ id: sec.id, label: sec.title })),
    hasSources && { id: "report-sources", label: "Sources" }
  ].filter(Boolean);

  return (
    <>
      <div className="no-print"><SectionNav sections={nav} /></div>
      <div style={ui.page}>
        <header style={s.header}>
          <div style={ui.label}>Operator report</div>
          <h1 style={s.title}>{operators.length ? operators.join(" · ") : "Operator report"}
            {PROVINCE_NAMES[result.province] ? ` · ${PROVINCE_NAMES[result.province]} only` : ""}</h1>
          <div style={s.meta}>
            <span>Finished {shortDateTime(report.finished_at || report.started_at)}</span>
            <span>{result.emailed ? `Emailed to ${(result.recipients || []).join(", ")}` : "Not emailed"}</span>
          </div>
          {result.data_note && <div style={s.dataNote}>{result.data_note}</div>}
          {reportRunning && <div style={ui.warning}>A new report is being written; it replaces this one when it's done.</div>}
          <div className="no-print" style={s.actions}>
            <Button variant="secondary" onClick={() => window.print()}><Icon as={Printer} />Print or save as PDF</Button>
          </div>
        </header>

        {result.summary && (
          <Card id="report-summary" title="Summary"
            info="Written by the LLM in one request from evidence Atlas computed: numbers come from the data, not the model, and every fact is cited to its source (listed at the end).">
            <div style={s.summary}><Markdown>{result.summary}</Markdown></div>
          </Card>
        )}
        {result.table?.length > 0 && (
          <Card id="report-operators" title="Operators" info="The key numbers per operator; columns with no evidence for any operator are hidden.">
            <OperatorTable rows={result.table} />
          </Card>
        )}
        {sections.map(sec => (
          <Card key={sec.id} id={sec.id} title={sec.title}><Markdown>{sec.body}</Markdown></Card>
        ))}
        {hasSources && (
          <Card id="report-sources" title="Sources" info="Every source the report cites, with the date it was retrieved.">
            <SourcesList sources={result.sources} />
          </Card>
        )}
      </div>
    </>
  );
}

const s = {
  header: { display: "flex", flexDirection: "column", gap: 6, padding: "4px 2px 4px" },
  title: { margin: 0, fontSize: 28, fontWeight: 700, color: C.text, lineHeight: 1.2, overflowWrap: "anywhere" },
  meta: { display: "flex", flexWrap: "wrap", gap: "4px 18px", fontSize: 14, color: C.textSoft },
  dataNote: { ...ui.muted, maxWidth: 1000 },
  actions: { display: "flex", gap: 10, marginTop: 6 },
  summary: { background: C.header, borderLeft: `3px solid ${C.gold}`, padding: "10px 14px" },
  linkButton: { ...ui.button, display: "inline-block", marginTop: 12, textDecoration: "none" }
};
