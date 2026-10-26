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
const GROUP_ORDER = ["Monthly", "Yearly", "Registers", "Summaries", "Target list"];
const size = bytes => (bytes >= 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1e3))} KB`);
const when = iso => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "");
const monthName = m => (m ? new Date(`${m}-01T00:00`).toLocaleDateString(undefined, { month: "short", year: "numeric" }) : "");

export default function ExportsPage({ dataVersion }) {
  const [index, setIndex] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(null);  // the export whose columns are shown
  useEffect(() => {
    getExports().then(setIndex).catch(e => setError(e.message));
  }, [dataVersion]);  // rebuilt by each update

  const groups = index ? GROUP_ORDER.map(g => [g, Object.entries(index.exports).filter(([, e]) => e.group === g)])
    .filter(([, rows]) => rows.length) : [];
  return (
    <div style={ui.page}>
      <PageHeader title="Exports"
        sub={index ? `Built ${when(index.built_at)} · data through ${monthName(index.data_through)}` : null} />
      {error && <div style={ui.alert}>{error}</div>}
      {!index && !error && <div style={ui.muted}>Loading…</div>}
      {groups.map(([group, rows]) => (
        <Card key={group} title={group}>
          <div style={s.list}>
            {rows.map(([key, e]) => (
              <div key={key} style={s.item}>
                <div style={s.row}>
                  <div style={s.text}>
                    <div style={s.title}>{e.title}</div>
                    <div style={s.meta}>{e.grain} · {e.rows.toLocaleString()} rows ·{" "}
                      {e.csv_bytes ? `${size(e.csv_bytes)} CSV (${size(e.bytes)} download)` : size(e.bytes)}</div>
                    <div style={s.about}>{e.description}</div>
                  </div>
                  <div style={s.actions}>
                    <button type="button" style={ui.linkBtn} aria-expanded={open === key}
                      onClick={() => setOpen(open === key ? null : key)}>
                      <Icon as={open === key ? ChevronDown : ChevronRight} />{e.columns.length} columns
                    </button>
                    <a href={exportUrl(key)} style={{ ...ui.button, ...s.download }} download>
                      <Icon as={Download} />Download CSV
                    </a>
                  </div>
                </div>
                {open === key && (
                  <dl style={s.columns}>
                    {e.columns.map(c => (
                      <React.Fragment key={c.name}>
                        <dt style={s.name}>{c.name}</dt><dd style={s.doc}>{c.about || "—"}</dd>
                      </React.Fragment>
                    ))}
                  </dl>
                )}
              </div>
            ))}
          </div>
        </Card>
      ))}
    </div>
  );
}

const s = {
  list: { display: "flex", flexDirection: "column" },
  item: { borderTop: `1px solid ${C.border}`, padding: "14px 0" },
  row: { display: "flex", flexWrap: "wrap", gap: 16, justifyContent: "space-between", alignItems: "center" },
  text: { display: "flex", flexDirection: "column", gap: 3, minWidth: 0, flex: "1 1 360px" },
  title: { fontSize: 15, fontWeight: 600, color: C.text },
  meta: { fontSize: 13, color: C.cyanText, fontVariantNumeric: "tabular-nums" },
  about: { fontSize: 13, color: C.muted },
  actions: { display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" },
  download: { textDecoration: "none" },
  columns: { display: "grid", gridTemplateColumns: "minmax(140px, max-content) 1fr", gap: "4px 16px", margin: "12px 0 0",
             fontSize: 13, maxHeight: 320, overflowY: "auto", padding: "10px 12px", background: C.header, borderRadius: 8 },
  name: { fontFamily: "ui-monospace, SFMono-Regular, Consolas, monospace", color: C.text, overflowWrap: "anywhere" },
  doc: { margin: 0, color: C.muted }
};
