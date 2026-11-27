import React, { useEffect, useState } from "react";
import Card from "../components/common/Card";
import PageHeader from "../components/common/PageHeader";
import Icon from "../components/common/Icon";
import { getExports, exportUrl } from "../api/client";
import { C, ui } from "../styles/theme";
import { ChevronDown, ChevronRight, Download } from "lucide-react";

// Exports: every export the last update built, ready to download (GET /exports lists them; a download streams the stored
// file, so nothing is computed when someone clicks). Grouped as the backend lists them; each with its grain, rows, size,
// and its columns with what each holds.
const GROUP_ORDER = ["Monthly", "Yearly", "Registers", "Completions", "Land", "Summaries", "Target list"];
// a file size in MB from 1 MB, else in KB (at least 1)
const size = bytes => {
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1e3))} KB`;
};
const when = iso => {
  if (!iso) return "";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
};
// "2026-09" → "Sep 2026"
const monthName = m => {
  if (!m) return "";
  return new Date(`${m}-01T00:00`).toLocaleDateString(undefined, { month: "short", year: "numeric" });
};

export default function ExportsPage({ dataVersion }) {
  const [index, setIndex] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(null);  // the export whose columns are shown
  useEffect(() => {
    getExports().then(setIndex).catch(e => setError(e.message));
  }, [dataVersion]);  // rebuilt by each update

  // the exports by group, in GROUP_ORDER, leaving out empty groups
  let groups = [];
  if (index) {
    groups = GROUP_ORDER.map(g => [g, Object.entries(index.exports).filter(([, e]) => e.group === g)])
      .filter(([, rows]) => rows.length);
  }
  let sub = null;
  if (index) sub = `Built ${when(index.built_at)} · data to ${monthName(index.data_through)}`;
  return (
    <div style={ui.page}>
      <PageHeader title="Exports" sub={sub} />
      {error && <div style={ui.alert}>{error}</div>}
      {!index && !error && <div style={ui.muted}>Loading…</div>}
      {groups.map(([group, rows]) => (
        <Card key={group} title={group}>
          <div style={s.list}>
            {rows.map(([key, e]) => {
              const isOpen = open === key;
              // a compressed download also gives the CSV's own size
              let sizeText = size(e.bytes);
              if (e.csv_bytes) sizeText = `${size(e.csv_bytes)} CSV (${size(e.bytes)} download)`;
              let chevron = ChevronRight;
              if (isOpen) chevron = ChevronDown;
              // one export's columns open at a time: clicking the open one closes it
              const toggle = () => {
                if (isOpen) setOpen(null);
                else setOpen(key);
              };
              return (
                <div key={key} style={s.item}>
                  <div style={s.row}>
                    <div style={s.text}>
                      <div style={s.title}>{e.title}</div>
                      <div style={s.meta}>{e.grain} · {e.rows.toLocaleString()} rows ·{" "}
                        {sizeText}</div>
                      <div style={s.about}>{e.description}</div>
                    </div>
                    <div style={s.actions}>
                      <button type="button" style={ui.linkBtn} aria-expanded={isOpen} onClick={toggle}>
                        <Icon as={chevron} />{e.columns.length} columns
                      </button>
                      <a href={exportUrl(key)} style={{ ...ui.button, ...s.download }} download>
                        <Icon as={Download} />Download
                      </a>
                    </div>
                  </div>
                  {isOpen && (
                    <dl style={s.columns}>
                      {e.columns.map(c => (
                        <React.Fragment key={c.name}>
                          <dt style={s.name}>{c.name}</dt><dd style={s.doc}>{c.about || "—"}</dd>
                        </React.Fragment>
                      ))}
                    </dl>
                  )}
                </div>
              );
            })}
          </div>
        </Card>
      ))}
    </div>
  );
}

const s = {
  list: { display: "flex", flexDirection: "column" },
  item: { borderTop: `1px solid ${C.line}`, padding: "14px 0" },
  row: { display: "flex", flexWrap: "wrap", gap: 16, justifyContent: "space-between", alignItems: "center" },
  text: { display: "flex", flexDirection: "column", gap: 3, minWidth: 0, flex: "1 1 360px" },
  title: { fontSize: 15, fontWeight: 600, color: C.text },
  meta: { fontSize: 13, color: C.textSoft, fontVariantNumeric: "tabular-nums" },
  about: { fontSize: 13, color: C.muted },
  actions: { display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" },
  download: { textDecoration: "none" },
  columns: { display: "grid", gridTemplateColumns: "minmax(140px, max-content) 1fr", gap: "4px 16px", margin: "12px 0 0",
             fontSize: 13, maxHeight: 320, overflowY: "auto", padding: "10px 12px", background: C.surface, borderRadius: 4 },
  name: { fontFamily: "ui-monospace, SFMono-Regular, Consolas, monospace", color: C.text, overflowWrap: "anywhere" },
  doc: { margin: 0, color: C.muted }
};
