import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Download, X } from "lucide-react";
import { toast } from "sonner";
import Icon from "../common/Icon";
import DataTable, { fileName } from "../tables/DataTable";
import { monthLabel } from "../charts/TimeSeriesChart";
import { whole } from "../../utils/units";
import { BOE_D } from "../../utils/rate";
import { downloadMoveAssets, getMoveAssets } from "../../api/client";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../../styles/theme";

// Transfers' Assets window for one move (month × seller × buyer, /data/acquisitions/assets): the wells behind its
// facilities (Alberta, Saskatchewan: the wells reporting to them; BC: the wells at their surface location) with each
// well's licence, surface location and today's licensee, the Alberta pipelines from or to those wells' locations with
// their licence and line, from and to, and the facilities themselves. "Now" says whether today's licensee is the
// buyer's, the seller's or another company's (by company group): what corroborates the move, and what hasn't moved.
// Each table filters, sorts and exports its CSV; Download saves all three as one zip (every row, no cap). Esc, the
// close button or a click outside closes it.
//   move: { month, from_ba, to_ba, from_name, to_name }
const NOW_COLOUR = { Buyer: C.good, Seller: C.caution, Other: C.muted };

const col = (key, label, extra) => ({ key, label, value: r => r.get(key), ...extra });
const nowColumn = col("side", "Now", { format: v => <span style={{ color: NOW_COLOUR[v] || C.text, fontWeight: 600 }}>{v}</span> });
// a well's rate: one decimal under 10 (small wells), else whole
const rate = v => {
  if (Math.abs(v) < 10) return Number(v).toFixed(1);
  return whole(v);
};
const WELL_COLUMNS = [
  col("licence_number", "Licence"), col("uwi", "UWI"), col("province", "Prov."), col("surface_location", "Surface location"),
  col("bh_location", "BH location"),
  col("boe_d_before", `Before (${BOE_D})`, { format: rate, digits: 1 }),
  col("boe_d_after", `After (${BOE_D})`, { format: rate, digits: 1 }),
  col("boe_d_latest", `Latest (${BOE_D})`, { format: rate, digits: 1 }),
  col("well_name", "Name"), col("status_mode", "Status"), col("status_fluid", "Fluid"),
  col("licensee", "Licensee"), col("licensee_ba", "BA"), nowColumn, col("facility_id", "Facility")];
const PIPE_COLUMNS = [
  col("licence_line", "Licence-line"), col("from_location", "From"), col("to_location", "To"),
  col("substance", "Substance"), col("status", "Status"), col("length_m", "Length (m)", { format: v => whole(v), digits: 0 }),
  col("diameter_mm", "OD (mm)", { digits: 1 }), col("licensee", "Licensee"), col("operator_ba", "BA"), nowColumn];
const FACILITY_COLUMNS = [col("facility_id", "Facility"), col("facility_name", "Name"), col("subtype", "Type"),
                          col("province", "Prov.")];

// a payload's { fields, rows } as rows with .get(field)
function asRows(block) {
  if (!block) return [];
  const at = Object.fromEntries(block.fields.map((f, i) => [f, i]));
  return block.rows.map(r => ({ get: f => r[at[f]] }));
}

// "412 · 401 buyer's, 3 seller's": a list's count and where it stands now
function standing(c) {
  if (!c || !c.total) return "0";
  const parts = [`${whole(c.Buyer)} buyer's`];
  if (c.Seller) parts.push(`${whole(c.Seller)} seller's`);
  if (c.Other) parts.push(`${whole(c.Other)} other`);
  return `${whole(c.total)} · ${parts.join(", ")}`;
}

export default function MoveAssets({ move, onClose }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [tab, setTab] = useState("wells");
  const [saving, setSaving] = useState(false);
  // the zip of wells.csv, pipelines.csv and facilities.csv
  const save = () => {
    setSaving(true);
    downloadMoveAssets(move).catch(e => toast.error(`Download failed: ${e.message}`)).finally(() => setSaving(false));
  };
  const box = useRef(null);
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    box.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    let live = true;
    getMoveAssets(move).then(d => { if (live) setData(d); }).catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [move.month, move.from_ba, move.to_ba]);  // eslint-disable-line react-hooks/exhaustive-deps

  const tabs = [];
  if (data) {
    if (data.counts.wells.total) tabs.push(["wells", "Wells", asRows(data.wells), WELL_COLUMNS, data.truncated.wells]);
    if (data.counts.pipelines.total) {
      tabs.push(["pipelines", "Pipelines", asRows(data.pipelines), PIPE_COLUMNS, data.truncated.pipelines]);
    }
    tabs.push(["facilities", "Facilities", asRows(data.facilities), FACILITY_COLUMNS, false]);
  }
  const current = tabs.find(t => t[0] === tab) || tabs[0];
  const slug = fileName(move.month, move.from_ba, move.to_ba);

  let body = <div style={ui.muted}>Loading…</div>;
  if (error) body = <div style={ui.alert}>{error}</div>;
  else if (current) {
    const [key, , rows, columns, truncated] = current;
    body = (
      <>
        {truncated && <div style={ui.muted}>First {whole(rows.length)} rows</div>}
        <DataTable key={key} columns={columns} rows={rows} collapsible={false} height="100%"
          file={fileName("transfer", key, slug)} />
      </>
    );
  }
  return createPortal(
    <div style={s.backdrop} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label="Transfer assets" tabIndex={-1} style={s.dialog}>
        <div style={s.head}>
          <div style={{ minWidth: 0 }}>
            <h2 style={s.title}>{move.from_name || move.from_ba} → {move.to_name || move.to_ba}</h2>
            <div style={s.sub}>{monthLabel(move.month)} · {move.from_ba} → {move.to_ba}</div>
          </div>
          <div style={s.headActions}>
            {data && (
              <button type="button" style={s.download} disabled={saving} onClick={save}>
                <Icon as={Download} />Download
              </button>
            )}
            <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={20} /></button>
          </div>
        </div>
        {data && (
          <div style={s.figures}>
            <span><span style={s.figLabel}>Facilities</span>{whole(data.counts.facilities)}</span>
            <span><span style={s.figLabel}>Wells</span>{standing(data.counts.wells)}</span>
            {data.counts.pipelines.total > 0 && (
              <span><span style={s.figLabel}>Pipelines</span>{standing(data.counts.pipelines)}</span>
            )}
          </div>
        )}
        {tabs.length > 1 && (
          <div style={s.tabs} role="tablist" aria-label="Assets">
            {tabs.map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={current[0] === key}
                style={styleIf(s.tab, current[0] === key, s.tabOn)} onClick={() => setTab(key)}>{label}</button>
            ))}
          </div>
        )}
        <div style={s.stage}>{body}</div>
      </div>
    </div>,
    document.body
  );
}

const s = {
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: C.scrim, display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  dialog: { width: "min(1180px, 100%)", height: "min(760px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: C.shadowDialog, display: "flex", flexDirection: "column", outline: "none", minWidth: 0,
            overflow: "hidden" },
  head: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, padding: "16px 22px 6px" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, color: C.text, overflowWrap: "anywhere" },
  sub: { fontSize: 13, color: C.muted },
  close: { background: "none", border: "none", color: C.muted, lineHeight: 1, cursor: "pointer", padding: 0 },
  headActions: { display: "flex", alignItems: "center", gap: 14, flex: "none" },
  download: { ...ui.button, ...ui.buttonSecondary, padding: "5px 12px", fontSize: 13 },
  figures: { display: "flex", flexWrap: "wrap", gap: "4px 22px", padding: "0 22px 8px", fontSize: 13, color: C.text,
             fontVariantNumeric: "tabular-nums" },
  figLabel: { color: C.muted, marginRight: 6 },
  tabs: { display: "flex", gap: "0 4px", padding: "0 22px", borderBottom: `1px solid ${C.line}`, flex: "none" },
  tab: { background: "none", border: "none", borderBottom: "2px solid transparent", color: C.muted, cursor: "pointer",
         fontFamily: "inherit", fontSize: 14, padding: "6px 12px 8px", whiteSpace: "nowrap" },
  tabOn: { color: C.text, borderBottom: `2px solid ${C.text}`, fontWeight: 600 },
  stage: { flex: "1 1 0", minHeight: 0, overflow: "auto", padding: "12px 22px 18px", display: "flex",
           flexDirection: "column", gap: 6 }
};
