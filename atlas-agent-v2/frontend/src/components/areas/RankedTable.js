import React, { useState } from "react";
import { C, styleIf, tint } from "../../styles/theme";
import { signedPct, changeColor, changeGlyph } from "../../utils/units";
import { saveCsv } from "../tables/DataTable";
import useWidth from "../../hooks/useWidth";
import PublicTag from "../common/PublicTag";
import OperatorLogo from "../common/OperatorLogo";

// The Areas page's tables (the Operators page's Areas board as the model): rows in their given order (largest first)
// with a rank, sortable headers (largest first, a second click the other way, blanks last), a row click, and the
// first `step` rows with "Show more" (an area list is ~2,000 rows of sparklines). `fill`: the rows scroll inside the
// space given (a wide screen); else the table takes its own height (a phone).
//   columns: [{ key, label, num (right-aligned, sortable), sort: row => number, render: row => contents,
//               csv: row => value (left out of the CSV when missing), width, optional }]
// A column marked `optional` (a sparkline, MoM) is left out while the table would not fit its box, the last first, so
// a narrow window drops detail instead of scrolling sideways.
const STEP = 200;
const RANK_W = 34;     // px: the # column
const NAME_MIN = 150;  // px: a column without a set width (names) at the least

// Saves the rows (in their given order) as a CSV of the columns that have a csv value
export function saveTable(file, columns, rows) {
  const kept = columns.filter(c => c.csv);
  saveCsv(`${file}.csv`, [kept.map(c => c.csvLabel || c.label), ...rows.map(r => kept.map(c => c.csv(r)))]);
}

export default function RankedTable({ columns, rows, onRow, rowTitle, fill = true, step = STEP, picked }) {
  const [sort, setSort] = useState(null);  // { key, dir }; null = the given order
  const [count, setCount] = useState(step);
  let shown = rows;
  if (sort) {
    const col = columns.find(c => c.key === sort.key);
    shown = [...rows].sort((a, b) => {
      const x = col.sort(a), y = col.sort(b);
      if (x == null && y == null) return 0;
      if (x == null) return 1;
      if (y == null) return -1;
      return (x - y) * sort.dir;
    });
  }
  const sortBy = key => {
    if (sort?.key === key && sort.dir === -1) setSort({ key, dir: 1 });
    else if (sort?.key === key) setSort(null);
    else setSort({ key, dir: -1 });
  };
  // fixed columns keep their widths and the rest at least NAME_MIN each; optional columns go while that is wider than
  // the box (only past them does the table scroll sideways)
  const [boxRef, boxWidth] = useWidth();
  const shownColumns = fitColumns(columns, boxWidth);
  const minWidth = widthNeeded(shownColumns);
  return (
    <div ref={boxRef} style={styleIf(s.wrap, fill, s.wrapFill)}>
      <div style={styleIf(s.scroll, fill, s.scrollFill)}>
        <table className="atlas-table" style={{ ...s.table, minWidth }}>
          <colgroup>
            <col style={{ width: RANK_W }} />
            {shownColumns.map(c => <col key={c.key} style={widthOf(c)} />)}
          </colgroup>
          <thead>
            <tr>
              <th style={s.thNum}>#</th>
              {shownColumns.map(c => <Head key={c.key} c={c} sort={sort} onSort={sortBy} />)}
            </tr>
          </thead>
          <tbody>
            {shown.slice(0, count).map(r => (
              <tr key={r.key} style={rowStyle(!!onRow, r.key === picked)} onClick={() => onRow && onRow(r)}
                title={rowTitle && rowTitle(r)}>
                <td style={s.tdRank}>{r.rank}</td>
                {shownColumns.map(c => <td key={c.key} style={cellStyle(c)}>{c.render(r)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
        {shown.length > count && (
          <button type="button" style={s.more} onClick={() => setCount(n => n + step)}>
            Show more ({(shown.length - count).toLocaleString()})
          </button>
        )}
      </div>
    </div>
  );
}

// a row's look: a pointer when it opens something; raised when it is the picked one
function rowStyle(link, isPicked) {
  let style = styleIf(s.row, link, s.rowLink);
  if (isPicked) style = { ...style, background: C.raised };
  return style;
}

// the px a set of columns needs: the # column, each set width, NAME_MIN for the others
function widthNeeded(columns) {
  return columns.reduce((t, c) => t + (c.width || NAME_MIN), RANK_W);
}

// the columns that fit `width` (0 = not measured yet: all of them): optional ones dropped from the last while too wide
function fitColumns(columns, width) {
  let kept = columns;
  if (!width) return kept;
  const optional = columns.filter(c => c.optional).reverse();
  for (const c of optional) {
    if (widthNeeded(kept) <= width) break;
    kept = kept.filter(k => k !== c);
  }
  return kept;
}

function widthOf(c) {
  if (!c.width) return undefined;
  return { width: c.width };
}
function cellStyle(c) {
  if (c.num) return s.tdNum;
  return s.td;
}

function Head({ c, sort, onSort }) {
  let headStyle = s.th;
  if (c.num) headStyle = s.thNum;
  if (!c.sort) return <th style={headStyle}>{c.label}</th>;
  const on = sort?.key === c.key;
  let arrow = "";
  let ariaSort = "none";
  if (on && sort.dir === -1) {
    arrow = " ↓";
    ariaSort = "descending";
  }
  if (on && sort.dir === 1) {
    arrow = " ↑";
    ariaSort = "ascending";
  }
  return (
    <th style={headStyle} aria-sort={ariaSort}>
      <button type="button" style={styleIf(s.sortBtn, on, s.sortOn)} onClick={() => onSort(c.key)}>{c.label}{arrow}</button>
    </th>
  );
}

// A change in %, green or red with its arrow; a dash when there is none
export function ChangeText({ pct }) {
  if (pct == null) return <span style={s.none}>—</span>;
  const color = changeColor(pct, true);
  return (
    <span style={{ ...s.change, ...(color && { color }) }}>
      <span aria-hidden="true" style={s.glyph}>{changeGlyph(pct)}</span>{signedPct(pct)}
    </span>
  );
}

// A share in %, over a bar as long as its part of the column's largest (top)
export function ShareBar({ share, top }) {
  let width = 0;
  if (top > 0) width = Math.min(100, (share / top) * 100);
  return (
    <span style={s.shareCell}>
      <span style={s.shareTrack} aria-hidden="true"><span style={{ ...s.shareBar, width: `${width}%` }} /></span>
      <span style={s.shareText}>{share.toFixed(1)}%</span>
    </span>
  );
}

// An operator's name: a link to the Operators page when it is on the target list, else plain text
export function OperatorName({ name, target, onOperator, note }) {
  const text = <>{name}{note && <span style={s.note}>{note}</span>}</>;
  if (!target || !onOperator) {
    return (
      <span style={s.opRow}>
        <OperatorLogo name={name} /><span style={s.opName} title={name}>{text}</span><PublicTag name={name} />
      </span>
    );
  }
  const open = e => {
    e.stopPropagation();  // not the row's own click
    onOperator(target);
  };
  return (
    <span style={s.opRow}>
      <OperatorLogo name={name} />
      <button type="button" style={s.opLink} onClick={open} title={`Open ${target} on Operators`}>{text}</button>
      <PublicTag name={name} />
    </span>
  );
}

const s = {
  wrap: { display: "flex", flexDirection: "column", minWidth: 0 },
  wrapFill: { flex: 1, minHeight: 0 },
  scroll: { overflowX: "auto", minWidth: 0 },
  scrollFill: { flex: 1, minHeight: 0, overflow: "auto" },
  table: { width: "100%", tableLayout: "fixed", borderCollapse: "collapse", fontSize: 13,
           fontVariantNumeric: "tabular-nums" },
  th: { position: "sticky", top: 0, zIndex: 1, textAlign: "left", fontWeight: 500, fontSize: 12, padding: "6px 8px",
        whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  thNum: { position: "sticky", top: 0, zIndex: 1, textAlign: "right", fontWeight: 500, fontSize: 12, padding: "6px 8px",
           whiteSpace: "nowrap" },
  sortBtn: { border: "none", background: "none", padding: 0, font: "inherit", color: "inherit", cursor: "pointer" },
  sortOn: { color: C.text, fontWeight: 600 },
  row: { borderTop: `1px solid ${C.line}` },
  rowLink: { cursor: "pointer" },
  tdRank: { padding: "5px 8px", textAlign: "right", color: C.muted },
  td: { padding: "5px 8px", color: C.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  tdNum: { padding: "5px 8px", textAlign: "right", color: C.text, whiteSpace: "nowrap" },
  change: { fontWeight: 600 },
  glyph: { fontSize: 10, marginRight: 3 },
  none: { color: C.muted },
  shareCell: { display: "inline-flex", alignItems: "center", gap: 8, justifyContent: "flex-end" },
  shareTrack: { display: "inline-block", width: 56, height: 6, borderRadius: 3, background: C.raised, overflow: "hidden" },
  shareBar: { display: "block", height: "100%", background: tint(C.subject, 75), borderRadius: 3 },
  shareText: { display: "inline-block", minWidth: 42, textAlign: "right", color: C.textSoft },
  opRow: { display: "flex", alignItems: "center", gap: 7, minWidth: 0 },
  opName: { minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  opLink: { border: "none", background: "none", padding: 0, font: "inherit", color: C.link, cursor: "pointer",
            maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", textAlign: "left" },
  note: { marginLeft: 6, fontSize: 11.5, color: C.muted },
  more: { display: "block", width: "100%", padding: "8px 0", border: "none", borderTop: `1px solid ${C.line}`,
          background: "none", color: C.link, fontSize: 12.5, fontFamily: "inherit", cursor: "pointer" }
};
