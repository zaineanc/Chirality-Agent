import React from "react";
import ReactMarkdown from "react-markdown";
import Card from "../common/Card";
import OperatorTable from "./OperatorTable";
import SourcesList from "./SourcesList";
import { C, ui } from "../../styles/theme";

// Links in the report open in a new tab
const markdownComponents = {
  a: ({ node, children, ...props }) => <a {...props} target="_blank" rel="noreferrer">{children}</a>
};

// A finished report: summary, operator table, the rest of the report and its sources
export default function ReportCard({ result }) {
  const note = (
    <span style={ui.muted}>
      {result.emailed ? `Emailed to ${(result.recipients || []).join(", ")}` : "Not emailed"} · {result.data_note}
    </span>
  );
  return (
    <Card title="Operator report" aside={note}>
      {result.summary && (
        <div className="markdown-content" style={s.summary}>
          <ReactMarkdown components={markdownComponents}>{result.summary}</ReactMarkdown>
        </div>
      )}
      {result.table?.length > 0 && <OperatorTable rows={result.table} />}
      <div className="markdown-content" style={{ marginTop: 16 }}>
        <ReactMarkdown components={markdownComponents}>{result.report}</ReactMarkdown>
      </div>
      {result.sources && Object.keys(result.sources).length > 0 && <SourcesList sources={result.sources} />}
    </Card>
  );
}

const s = {
  summary: { background: C.header, borderLeft: `3px solid ${C.gold}`, padding: "10px 14px", marginBottom: 12 }
};
