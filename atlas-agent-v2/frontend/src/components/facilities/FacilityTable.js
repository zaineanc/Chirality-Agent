import React, { useMemo, useState } from "react";
import Sparkline from "../charts/Sparkline";
import { saveCsv } from "../tables/DataTable";
import OperatorLogo from "../common/OperatorLogo";
import useWidth from "../../hooks/useWidth";
import { C, R, tint } from "../../styles/theme";
import PublicTag from "../common/PublicTag";
import { whole, signedPct, changeColor, changeGlyph, BLUE, ORANGE, AQUA } from "../../utils/units";

// The Facilities page's ranked table: the rows /industry/facilities sent (largest latest month first), sortable by any
// figure (a header click: largest first, again to reverse, a third time back to the rank), a row opens the facility,
// an operator on the target list opens the Operators page. The rows scroll inside (`height`); a narrow table leaves out
// Type, 24 mo and MoM, and a phone scrolls sideways.

// each asset type keeps its colour (as the Operators Summary's Top assets)
export const TYPE_COLOURS = { Thermal: "var(--series-5)", Bitumen: "var(--series-4)", Heavy: ORANGE, Crude: BLUE, Gas: AQUA,
                              Other: "var(--muted)" };

const COLUMNS = [
  { key: "rank", label: "#", num: true, width: 44 },
  { key: "label", label: "Facility" },
  { key: "operator", label: "Operator", width: "18%" },
  { key: "subtype", label: "Type", width: "14%", optional: true },
  { key: "area", label: "Area", width: "11%" },
  { key: "province", label: "Prov.", width: 52 },
  { key: "trend", label: "24 mo", width: 70, optional: true },
  { key: "latest", label: "Latest", num: true, width: 84 },
  { key: "mom", label: "MoM", num: true, width: 70, optional: true },
  { key: "yoy", label: "YoY", num: true, width: 70 },
  { key: "share", label: "Share", num: true, width: 92 },
  { key: "wells", label: "Wells", num: true, width: 58 }
];
const SORTABLE = new Set(["latest", "mom", "yoy", "share", "wells"]);
// a table narrower than this (a laptop) leaves out the optional columns, so the names keep their room
const ALL_COLUMNS_MIN = 1100;

export function Change({ pct }) {
  if (pct == null) return <span style={s.dash}>—</span>;
  const color = changeColor(pct, true);
  return (
    <span style={{ ...s.change, ...(color && { color }) }}>
      <span aria-hidden="true" style={s.glyph}>{changeGlyph(pct)}</span>{signedPct(pct)}
    </span>
  );
}

// next sort for a header click: desc, then asc, then the rank again
function nextSort(sort, key) {
  if (!sort || sort.key !== key) return { key, dir: "desc" };
  if (sort.dir === "desc") return { key, dir: "asc" };
  return null;
}

function sorted(rows, sort) {
  const ranked = rows.map((r, i) => ({ ...r, rank: i + 1 }));
  if (!sort) return ranked;
  const blank = v => v == null;
  return [...ranked].sort((a, b) => {
    const x = a[sort.key], y = b[sort.key];
    if (blank(x) || blank(y)) return blank(x) - blank(y);
    if (sort.dir === "asc") return x - y;
    return y - x;
  });
}

export function saveFacilities(file, rows, unit) {
  const header = ["Rank", "Facility ID", "Facility", "Operator", "Asset type", "Subtype", "Area", "Province",
                  `Latest (${unit})`, "MoM %", "YoY %", "Share %", "Wells"];
  saveCsv(`${file}.csv`, [header, ...rows.map((r, i) => [i + 1, r.id, r.label, r.operator, r.type, r.subtype, r.area,
    r.province, r.latest, r.mom, r.yoy, r.share, r.wells])]);
}

export default function FacilityTable({ rows, unit, height, onOpen, onOperator }) {
  const [sort, setSort] = useState(null);
  const shown = useMemo(() => sorted(rows, sort), [rows, sort]);
  const topShare = Math.max(0, ...rows.map(r => r.share || 0));
  const [boxRef, boxWidth] = useWidth();
  let columns = COLUMNS;
  if (boxWidth && boxWidth < ALL_COLUMNS_MIN) columns = COLUMNS.filter(c => !c.optional);
  const kept = new Set(columns.map(c => c.key));
  let wrapStyle = s.wrap;
  if (height) wrapStyle = { ...s.wrap, height };
  return (
    <div ref={boxRef} style={wrapStyle}>
      <table className="atlas-table data-table" style={s.table}>
        <colgroup>{columns.map(c => <col key={c.key} style={{ width: c.width }} />)}</colgroup>
        <thead>
          <tr>
            {columns.map(c => {
              let label = c.label;
              if (c.key === "latest") label = unit;
              let th = s.th;
              if (c.num) th = s.thNum;
              if (!SORTABLE.has(c.key)) return <th key={c.key} style={th}>{label}</th>;
              let mark = "";
              let aria = "none";
              if (sort?.key === c.key && sort.dir === "desc") { mark = " ▼"; aria = "descending"; }
              if (sort?.key === c.key && sort.dir === "asc") { mark = " ▲"; aria = "ascending"; }
              return (
                <th key={c.key} style={th} aria-sort={aria}>
                  <button type="button" style={s.sortBtn} onClick={() => setSort(nextSort(sort, c.key))}>
                    {label}{mark}
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {shown.map(r => (
            <tr key={r.id} style={s.row} onClick={() => onOpen(r)}>
              <td style={s.tdRank}>{r.rank}</td>
              <td style={s.tdName}>
                <span style={s.nameCell}>
                  <span style={{ ...s.dot, background: TYPE_COLOURS[r.type] || TYPE_COLOURS.Other }} />
                  <button type="button" style={s.nameBtn} title={`${r.label} · ${r.id}`}
                    onClick={e => { e.stopPropagation(); onOpen(r); }}>{r.label}</button>
                </span>
              </td>
              <td style={s.td}><Operator row={r} onOperator={onOperator} /></td>
              {kept.has("subtype") && <td style={s.tdSoft} title={r.subtype}>{r.subtype}</td>}
              <td style={s.tdSoft} title={r.area || ""}>{r.area || "—"}</td>
              <td style={s.tdSoft}>{r.province}</td>
              {kept.has("trend") && <td style={s.tdSpark}><Sparkline values={r.trend} width={60} height={18} zero={false} /></td>}
              <td style={s.tdNum}>{formatNumber(r.latest)}</td>
              {kept.has("mom") && <td style={s.tdNum}><Change pct={r.mom} /></td>}
              <td style={s.tdNum}><Change pct={r.yoy} /></td>
              <td style={s.tdNum}><ShareBar share={r.share} top={topShare} /></td>
              <td style={s.tdNum}>{formatNumber(r.wells)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// an operator on the target list opens the Operators page; others are plain text
export function Operator({ row, onOperator, style }) {
  if (row.target && onOperator) {
    return (
      <span style={s.opRow}>
        <OperatorLogo name={row.operator} size={16} />
        <button type="button" style={{ ...s.link, ...style }} title={row.operator}
          onClick={e => { e.stopPropagation(); onOperator(row.target); }}>{row.operator}</button>
        <PublicTag name={row.operator} />
      </span>
    );
  }
  return (
    <span style={s.opRow}>
      <OperatorLogo name={row.operator} size={16} />
      <span style={{ ...s.plain, ...style }} title={row.operator}>{row.operator}</span>
      <PublicTag name={row.operator} />
    </span>
  );
}

function ShareBar({ share, top }) {
  if (share == null) return <span style={s.dash}>—</span>;
  let width = 0;
  if (top > 0) width = Math.min(100, (share / top) * 100);
  return (
    <span style={s.barCell}>
      <span aria-hidden="true" style={{ ...s.bar, width: `${width.toFixed(1)}%` }} />
      <span style={s.barText}>{share.toFixed(2)}%</span>
    </span>
  );
}

function formatNumber(v) {
  if (v == null) return "—";
  return whole(v);
}

const cut = { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };
const s = {
  wrap: { overflow: "auto", border: `1px solid ${C.line}`, borderRadius: R.panel, background: C.surface, minHeight: 0 },
  table: { width: "100%", minWidth: 1080, tableLayout: "fixed", borderCollapse: "collapse", fontSize: 12.5,
           fontVariantNumeric: "tabular-nums" },
  th: { position: "sticky", top: 0, zIndex: 1, textAlign: "left", fontWeight: 500, fontSize: 12, padding: "6px 6px",
        whiteSpace: "nowrap" },
  thNum: { position: "sticky", top: 0, zIndex: 1, textAlign: "right", fontWeight: 500, fontSize: 12, padding: "6px 6px",
           whiteSpace: "nowrap" },
  sortBtn: { background: "none", border: "none", padding: 0, font: "inherit", color: "inherit", cursor: "pointer",
             whiteSpace: "nowrap" },
  row: { cursor: "pointer" },
  td: { padding: "5px 6px", color: C.text, ...cut },
  tdSoft: { padding: "5px 6px", color: C.textSoft, ...cut },
  tdRank: { padding: "5px 6px", textAlign: "right", color: C.muted },
  tdName: { padding: "5px 6px", color: C.text, fontWeight: 500, overflow: "hidden" },
  nameCell: { display: "flex", alignItems: "center", gap: 6, minWidth: 0 },
  nameBtn: { background: "none", border: "none", padding: 0, font: "inherit", fontWeight: 500, color: C.text,
             cursor: "pointer", textAlign: "left", minWidth: 0, ...cut },
  dot: { width: 8, height: 8, borderRadius: 2, flex: "none", display: "inline-block" },
  link: { background: "none", border: "none", padding: 0, font: "inherit", color: C.link, cursor: "pointer",
          textAlign: "left", maxWidth: "100%", ...cut },
  plain: { display: "block", minWidth: 0, ...cut },
  opRow: { display: "flex", alignItems: "center", gap: 6, minWidth: 0 },
  tdSpark: { padding: "3px 6px" },
  tdNum: { padding: "5px 6px", textAlign: "right", whiteSpace: "nowrap", color: C.text },
  change: { fontWeight: 500 },
  glyph: { fontSize: 9, marginRight: 3 },
  dash: { color: C.muted },
  barCell: { position: "relative", display: "block", textAlign: "right" },
  bar: { position: "absolute", left: 0, top: 1, bottom: 1, background: tint(C.subject, 22),
         borderRadius: 2 },
  barText: { position: "relative" }
};
