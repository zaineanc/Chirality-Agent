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
export default function ReportCard({ id, result }) {
  return (
    <Card id={id} title="Report"
      aside={<span style={ui.muted}>{result.emailed ? `Emailed to ${(result.recipients || []).join(", ")}` : "Not emailed"}</span>}
      info={<>Written by the LLM in one request from evidence Atlas computed; every fact is cited to its source (listed at
        the end). Numbers come from the data, not the model. <div style={{ marginTop: 6, color: C.muted }}>{result.data_note}</div></>}>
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
