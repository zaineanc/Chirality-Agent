import React, { useEffect, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import Icon from "../components/common/Icon";
import ViewList from "../components/common/ViewList";
import { SlateRail, ViewFrame } from "../components/layout/Frame";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import { getExports, exportUrl } from "../api/client";
import { C, FONT_DISPLAY, ui } from "../styles/theme";
import { ChevronDown, ChevronRight, Download } from "lucide-react";

// Exports: every export the last update built, ready to download (GET /exports lists them; a download streams the stored
// file, so nothing is computed when someone clicks). Grouped as the backend lists them; each with its grain, rows, size,
// and its columns with what each holds.
const GROUP_ORDER = ["Monthly", "Yearly", "Registers", "Linked", "Completions", "Land", "Summaries", "Check", "Target list"];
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
  const phone = useMediaQuery("(max-width: 860px)");
  const [index, setIndex] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(null);  // the export whose columns are shown
  const [saved, setGroup] = useRemembered("atlas.exports.group", GROUP_ORDER[0]);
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
  // the group shown: the remembered one while it has exports, else the first
  let current = groups.find(([g]) => g === saved);
  if (!current) current = groups[0];

  // one export's columns open at a time: clicking the open one closes it
  const toggle = key => {
    if (open === key) setOpen(null);
    else setOpen(key);
  };
  let body = null;
  if (current) {
    const [group, rows] = current;
    const views = groups.map(([g, list]) => ({ key: g, label: g, value: fileCount(list.length),
                                               sub: size(list.reduce((sum, [, e]) => sum + e.bytes, 0)) }));
    // wide screen: the groups in a slate rail beside the stage (its list scrolls inside); phone: a row of tabs
    let list = (
      <SlateRail style={s.rail}>
        <ViewList views={views} value={group} onChange={setGroup} controls="exports-stage" label="Groups" />
      </SlateRail>
    );
    let layout = s.layout, scroll = s.scroll;
    if (phone) {
      list = <ViewList views={views.map(v => ({ key: v.key, label: v.label }))} value={group} onChange={setGroup}
               horizontal controls="exports-stage" label="Groups" />;
      layout = s.layoutPhone;
      scroll = undefined;
    }
    body = (
      <div style={layout}>
        {list}
        <section id="exports-stage" role="tabpanel" aria-label={group} style={s.stage}>
          <h2 style={s.groupTitle}>{group}</h2>
          <div style={scroll}>
            {rows.map(([key, e]) => (
              <ExportRow key={key} e={e} href={exportUrl(key)} isOpen={open === key}
                onToggle={() => toggle(key)} />
            ))}
          </div>
        </section>
      </div>
    );
  }
  let pageStyle = s.page;
  if (phone) pageStyle = s.pagePhone;
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Exports" sub={sub} />
      {error && <div style={ui.alert}>{error}</div>}
      {!index && !error && <div style={ui.muted}>Loading…</div>}
      {body}
    </ViewFrame>
  );
}

// "1 file" / "n files"
function fileCount(n) {
  if (n === 1) return "1 file";
  return `${n} files`;
}

// One export: its title, grain, rows and size, what it holds, its columns (folded) and Download
function ExportRow({ e, href, isOpen, onToggle }) {
  // a compressed download also gives the CSV's own size
  let sizeText = size(e.bytes);
  if (e.csv_bytes) sizeText = `${size(e.csv_bytes)} CSV (${size(e.bytes)} download)`;
  if (e.parquet_bytes) sizeText = `${sizeText} · ${size(e.parquet_bytes)} Parquet`;
  // the large exports are also built as Parquet (no address in the demo, as for the CSV)
  let parquetHref = null;
  if (e.parquet_bytes && href) parquetHref = `${href}.parquet`;
  let chevron = ChevronRight;
  if (isOpen) chevron = ChevronDown;
  return (
    <div style={s.item}>
      <div style={s.row}>
        <div style={s.text}>
          <div style={s.title}>{e.title}</div>
          <div style={s.meta}>{e.grain} · {e.rows.toLocaleString()} rows · {sizeText}</div>
          <div style={s.about}>{e.description}</div>
        </div>
        <div style={s.actions}>
          <button type="button" style={ui.linkBtn} aria-expanded={isOpen} onClick={onToggle}>
            <Icon as={chevron} />{e.columns.length} columns
          </button>
          {parquetHref && (
            <a href={parquetHref} style={{ ...ui.button, ...s.download }} download>
              <Icon as={Download} />Parquet
            </a>
          )}
          <a href={href} style={{ ...ui.button, ...s.download }} download>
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
}

const s = {
  // a wide window: the whole window, edge to edge (a ViewFrame full), one screen (App's fixed layout): the title band,
  // then the groups' rail beside the stage, whose list scrolls inside; a phone scrolls
  page: { flex: 1, minHeight: 0, width: "100%", boxSizing: "border-box", display: "flex", flexDirection: "column", gap: 12 },
  pagePhone: { flex: 1, width: "100%", boxSizing: "border-box", display: "flex", flexDirection: "column", gap: 12 },
  layout: { flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "264px minmax(0, 1fr)", gap: 24 },
  layoutPhone: { display: "flex", flexDirection: "column", gap: 12 },
  rail: { display: "flex", flexDirection: "column", gap: 12, minHeight: 0, overflowY: "auto" },
  stage: { minHeight: 0, minWidth: 0, display: "flex", flexDirection: "column", gap: 4 },
  groupTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text },
  scroll: { flex: "1 1 0", minHeight: 0, overflowY: "auto", marginRight: -8, paddingRight: 8 },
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
