import React, { useCallback, useRef, useState } from "react";
import useWidth from "../../hooks/useWidth";
import Sparkline from "../data/Sparkline";
import TimeSeriesChart, { monthLabel } from "../data/TimeSeriesChart";
import InfoTip from "../common/InfoTip";
import OperatorLogo from "../common/OperatorLogo";
import PublicTag from "../common/PublicTag";
import { PROVINCES } from "../data/views";
import { C, R, styleIf } from "../../styles/theme";
import { BOE_D } from "../../utils/rate";
import { whole, compact, signed, signedPct, changeColor, changeGlyph, BLUE, ORANGE, AQUA } from "../data/units";

// The Snapshot page's panels (pages/SnapshotPage.js), from GET /industry/snapshot: production by province, the top
// operators, the year's movers, the latest transfers and the next land sales. Panels as on the Operators page's Summary
// (components/data/SummaryBoard.js). `wide`: a desktop, where each panel fills its grid cell and its list scrolls
// inside; a phone stacks them at their own height.

// each province keeps its colour in the chart and its legend
const PROVINCE_COLOURS = { AB: BLUE, SK: ORANGE, BC: AQUA };
const OTHER_COLOUR = "var(--muted)";

// An operator's name: a link to the Operators page when it is on the target list, else plain text
export function OperatorName({ name, target, onOperator }) {
  if (target && onOperator) {
    return (
      <span style={s.nameRow}>
        <OperatorLogo name={name} size={16} />
        <button type="button" style={s.nameLink} title={name} onClick={e => { e.stopPropagation(); onOperator(target); }}>
          {name}
        </button>
        <PublicTag name={name} />
      </span>
    );
  }
  return (
    <span style={s.nameRow}>
      <OperatorLogo name={name} size={16} /><span style={s.name} title={name}>{name}</span><PublicTag name={name} />
    </span>
  );
}

export function Change({ pct, missing = "—" }) {
  if (pct == null) return <span style={s.dash}>{missing}</span>;
  const color = changeColor(pct, true);
  return (
    <span style={{ ...s.change, ...(color && { color }) }}>
      <span aria-hidden="true" style={s.glyph}>{changeGlyph(pct)}</span>{signedPct(pct)}
    </span>
  );
}

function Panel({ title, note, link, tip, wide, span, children }) {
  return (
    <section style={styleIf(s.panel, wide, { ...s.panelWide, gridColumn: `span ${span}` })} aria-label={title}>
      <div style={s.head}>
        <h3 style={s.title}>{title}</h3>
        {tip && <InfoTip label={`About ${title.toLowerCase()}`}>{tip}</InfoTip>}
        {note && <span style={s.note}>{note}</span>}
        <span style={s.spacer} />
        {link && <a href={link.href} style={s.allLink}>{link.text}</a>}
      </div>
      {children}
    </section>
  );
}

// A box as tall as its flex share (`draw(height)`); a fixed height on a phone
function Fill({ fixed, draw }) {
  const [boxHeight, setBoxHeight] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBoxHeight(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  if (fixed) return draw(260);
  return <div ref={ref} style={s.fill}>{boxHeight > 100 && draw(boxHeight)}</div>;
}

export function ProductionPanel({ data, wide, span }) {
  const series = data.series.map(x => ({
    key: x.province, label: PROVINCES[x.province] || x.province, color: PROVINCE_COLOURS[x.province] || OTHER_COLOUR,
    values: x.values
  }));
  return (
    <Panel title="Production" note={`${data.months.length} mo`} wide={wide} span={span}>
      {series.length > 1 && (
        <div style={s.legend}>
          {series.map(x => (
            <span key={x.key} style={s.legendItem}><span style={{ ...s.swatch, background: x.color }} />{x.label}</span>
          ))}
        </div>
      )}
      <Fill fixed={!wide} draw={h => (
        <TimeSeriesChart months={data.months} series={series} unit={data.unit} formatValue={whole} formatEnd={compact}
          labelEnds={false} yTitle={`Prod. (${data.unit})`} height={h} kind="stack" />
      )} />
    </Panel>
  );
}

// a narrow panel (a laptop) leaves out the sparkline, then MoM, so the names keep their room (no sideways scroll)
const SPARK_MIN_W = 480;
const MOM_MIN_W = 400;

export function TopPanel({ data, wide, span, onOperator }) {
  const [boxRef, boxWidth] = useWidth();
  const roomy = minWidth => !boxWidth || boxWidth >= minWidth;
  const spark = roomy(SPARK_MIN_W);
  const mom = roomy(MOM_MIN_W);
  return (
    <Panel title="Top operators" note={data.top.length} wide={wide} span={span}
      tip="Company groups, ranked by each province's latest month.">
      <div ref={boxRef} style={styleIf(s.tableWrap, wide, s.scrollY)}>
        <table className="atlas-table" style={s.table}>
          <colgroup>
            <col style={{ width: 26 }} />
            <col />
            {spark && <col style={{ width: 60 }} />}
            <col style={{ width: 84 }} />
            <col style={{ width: 54 }} />
            {mom && <col style={{ width: 66 }} />}
            <col style={{ width: 66 }} />
          </colgroup>
          <thead>
            <tr>
              <th style={s.thNum}>#</th>
              <th style={s.th}>Operator</th>
              {spark && <th style={s.th}>{data.months.length} mo</th>}
              <th style={s.thNum}>{data.unit}</th>
              <th style={s.thNum}>Share</th>
              {mom && <th style={s.thNum}>MoM</th>}
              <th style={s.thNum}>YoY</th>
            </tr>
          </thead>
          <tbody>
            {data.top.map((t, i) => (
              <tr key={t.operator} style={s.row}>
                <td style={s.tdRank}>{i + 1}</td>
                <td style={s.tdName}><OperatorName name={t.operator} target={t.target} onOperator={onOperator} /></td>
                {spark && (
                  <td style={s.tdSpark}>
                    <Sparkline values={t.values} width={52} height={18} zero={false} />
                  </td>
                )}
                <td style={s.tdNum}>{whole(t.latest)}</td>
                <td style={s.tdSoft}>{t.share.toFixed(1)}%</td>
                {mom && <td style={s.tdNum}><Change pct={t.mom} /></td>}
                <td style={s.tdNum}><Change pct={t.yoy} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

// The window's largest rises or falls by operator: the window's rate against the same months a year earlier
export function MoverPanel({ title, items, data, wide, span, onOperator }) {
  return (
    <Panel title={title} wide={wide} span={span}
      tip={`${data.window}-mo ${data.unit} against the same months a year earlier.`}>
      <div style={styleIf({}, wide, s.moversScroll)}>
        {/* the number columns size to their widest value; the name column takes what is left and is cut with "…" */}
        <table style={s.moverTable}>
          <tbody>
            {items.map(a => {
              const color = changeColor(a.delta, true);
              return (
                <tr key={a.operator} style={s.row}>
                  <td style={s.moverName}><OperatorName name={a.operator} target={a.target} onOperator={onOperator} /></td>
                  <td style={{ ...s.moverDelta, ...(color && { color }) }}>{signed(a.delta)}</td>
                  <td style={s.moverPct}><Change pct={a.change} missing="new" /></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

// A list of operators (or wells) with a few number columns: `columns` = [{ head, num, width, cell(row) }]
export function ListPanel({ title, tip, link, rows, columns, rowKey, wide, span }) {
  return (
    <Panel title={title} tip={tip} link={link} wide={wide} span={span}>
      <div style={styleIf(s.tableWrap, wide, s.scrollY)}>
        <table className="atlas-table" style={s.table}>
          <colgroup>
            {columns.map(c => <col key={c.head} style={styleIf({}, c.width, { width: c.width })} />)}
          </colgroup>
          <thead>
            <tr>{columns.map(c => <th key={c.head} style={styleIf(s.th, c.num, s.thNum)}>{c.head}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <tr key={rowKey(r)} style={s.row}>
                {columns.map(c => <td key={c.head} style={cellStyle(c)}>{c.cell(r)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

function cellStyle(column) {
  if (column.num) return s.tdNum;
  if (column.soft) return s.tdSoftLeft;
  return s.tdName;
}

// "—" for an unknown number
const maybe = v => {
  if (v == null) return <span style={s.dash}>—</span>;
  return whole(v);
};

// The activity lists' panels: key = the response's list, with its title, tip and columns
export function activityPanels(data, onOperator) {
  const operator = { head: "Operator", cell: r => <OperatorName name={r.operator} target={r.target} onOperator={onOperator} /> };
  const w = `${data.window}-mo`;
  return {
    new_wells: {
      title: "New wells", tip: `First producing in the last ${w}, 3+ producing months; avg boe/d over them.`,
      rowKey: r => r.id,
      columns: [
        { head: "Well", cell: r => <span title={r.label}>{r.label}</span> },
        operator,
        { head: "First", num: true, width: 64, cell: r => monthLabel(r.first) },
        { head: BOE_D, num: true, width: 84, cell: r => whole(r.boe_d) }
      ]
    },
    buyers: {
      title: "Buyers", tip: `Facilities taken over in the last ${w}; avg boe/d they produced before the move.`,
      link: { href: "#/acquisitions", text: "All ›" }, rowKey: r => r.operator,
      columns: [operator, { head: "Fac.", num: true, width: 48, cell: r => whole(r.facilities) },
                { head: BOE_D, num: true, width: 84, cell: r => maybe(r.boe_d) }]
    },
    sellers: {
      title: "Sellers", tip: `Facilities handed over in the last ${w}; avg boe/d they produced before the move.`,
      link: { href: "#/acquisitions", text: "All ›" }, rowKey: r => r.operator,
      columns: [operator, { head: "Fac.", num: true, width: 48, cell: r => whole(r.facilities) },
                { head: BOE_D, num: true, width: 84, cell: r => maybe(r.boe_d) }]
    },
    entrants: {
      title: "Entrants", tip: `First producing month in the last ${w}; boe that month.`, rowKey: r => r.operator,
      columns: [operator, { head: "First", num: true, width: 64, cell: r => monthLabel(r.month) },
                { head: "boe", num: true, width: 70, cell: r => whole(r.boe) }]
    },
    exits: {
      title: "Exits", tip: "Last producing month in the window, nothing reported for 3+ months since; boe that month.",
      rowKey: r => r.operator,
      columns: [operator, { head: "Last", num: true, width: 64, cell: r => monthLabel(r.month) },
                { head: "boe", num: true, width: 70, cell: r => whole(r.boe) }]
    },
    drilling: {
      title: "Drilling", tip: `Wells spudded in the last ${w}.`, rowKey: r => r.operator,
      columns: [operator, { head: "Spuds", num: true, width: 56, cell: r => whole(r.wells) }]
    },
    flaring: {
      title: "Flaring", tip: `Flared + vented gas, 10³m³/mo: the last ${w} against the same months a year earlier.`,
      rowKey: r => r.operator,
      columns: [operator, { head: "10³m³", num: true, width: 64, cell: r => whole(r.latest) },
                { head: "Δ", num: true, width: 60, cell: r => signed(r.delta) },
                { head: "Chg", num: true, width: 64, cell: r => <Change pct={r.change} missing="new" /> }]
    },
    incidents: {
      title: "Incidents", tip: `Releases and incidents reported in the last ${w}.`,
      link: { href: "#/incidents", text: "All ›" }, rowKey: r => r.operator,
      columns: [operator, { head: "Count", num: true, width: 56, cell: r => whole(r.incidents) }]
    },
    rights: {
      title: "Rights", tip: "Mineral rights expiring within a year, by holder.", rowKey: r => r.operator,
      columns: [operator, { head: "Tracts", num: true, width: 56, cell: r => whole(r.tracts) },
                { head: "ha", num: true, width: 72, cell: r => whole(r.hectares) }]
    }
  };
}

const KIND_LABELS = { merger: "Merger", "asset transfer": "Transfer" };

export function TransfersPanel({ data, wide, span, onOperator }) {
  return (
    <Panel title="Transfers" wide={wide} span={span} link={{ href: "#/acquisitions", text: "All ›" }}
      tip="The last three months' operator changes; deals (10+ facilities) first.">
      <div style={styleIf(s.list, wide, s.scrollY)}>
        {data.transfers.map(m => (
          <div key={`${m.month}-${m.seller}-${m.buyer}-${m.province}`} style={s.transfer}>
            <div style={s.transferNames}>
              <OperatorName name={m.seller} target={m.seller_target} onOperator={onOperator} />
              <span aria-label="to" style={s.arrow}>→</span>
              <OperatorName name={m.buyer} target={m.buyer_target} onOperator={onOperator} />
            </div>
            <div style={s.transferFacts}>
              <span>{monthLabel(m.month)} · {m.province} · {KIND_LABELS[m.kind] || m.kind}</span>
              <span style={styleIf(s.facilities, m.deal, s.deal)}>{whole(m.facilities)} fac.</span>
            </div>
          </div>
        ))}
      </div>
    </Panel>
  );
}

const dayLabel = date => new Date(`${date}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

export function LandPanel({ data, wide, span }) {
  return (
    <Panel title="Land sales" wide={wide} span={span} link={{ href: "#/land-sales", text: "All ›" }}
      tip="Crown P&NG parcels offered at the next sales.">
      <div style={styleIf(s.tableWrap, wide, s.scrollY)}>
        <table className="atlas-table" style={s.table}>
          <thead>
            <tr>
              <th style={s.th}>Sale</th>
              <th style={s.th}>Prov.</th>
              <th style={s.thNum}>Parcels</th>
              <th style={s.thNum}>ha</th>
            </tr>
          </thead>
          <tbody>
            {data.land_sales.map(x => (
              <tr key={`${x.province}-${x.date}`} style={s.row}>
                <td style={s.tdName}>{dayLabel(x.date)}</td>
                <td style={s.tdSoftLeft}>{x.province}</td>
                <td style={s.tdNum}>{whole(x.parcels)}</td>
                <td style={s.tdNum}>{whole(x.hectares)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

const s = {
  panel: { display: "flex", flexDirection: "column", gap: 8, padding: "12px 14px", background: C.surface,
           border: `1px solid ${C.line}`, borderRadius: R.panel, minWidth: 0, boxSizing: "border-box" },
  panelWide: { minHeight: 0 },
  head: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", flex: "none" },
  title: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text },
  note: { fontSize: 12, color: C.muted, fontVariantNumeric: "tabular-nums" },
  spacer: { flex: 1 },
  allLink: { fontSize: 12, fontWeight: 500, color: C.link, textDecoration: "none" },
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 14px", fontSize: 12, color: C.textSoft, flex: "none" },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6 },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  fill: { flex: 1, minHeight: 0 },
  scrollY: { flex: 1, minHeight: 0, overflow: "auto" },
  // Movers never scroll sideways: the names give way instead
  moversScroll: { flex: 1, minHeight: 0, overflowY: "auto", overflowX: "hidden" },
  tableWrap: { overflowX: "auto" },
  table: { width: "100%", tableLayout: "fixed", borderCollapse: "collapse", fontSize: 12.5,
           fontVariantNumeric: "tabular-nums" },
  th: { position: "sticky", top: 0, zIndex: 1, textAlign: "left", fontWeight: 500, fontSize: 12, padding: "5px 4px",
        whiteSpace: "nowrap" },
  thNum: { position: "sticky", top: 0, zIndex: 1, textAlign: "right", fontWeight: 500, fontSize: 12, padding: "5px 4px",
           whiteSpace: "nowrap" },
  row: { borderTop: `1px solid ${C.line}` },
  tdRank: { padding: "5px 4px", textAlign: "right", color: C.muted },
  tdName: { padding: "5px 4px", color: C.text, fontWeight: 500, overflow: "hidden", whiteSpace: "nowrap",
            textOverflow: "ellipsis" },
  tdSpark: { padding: "3px 4px" },
  tdNum: { padding: "5px 4px", textAlign: "right", whiteSpace: "nowrap", color: C.text },
  tdSoft: { padding: "5px 4px", textAlign: "right", whiteSpace: "nowrap", color: C.textSoft },
  tdSoftLeft: { padding: "5px 4px", whiteSpace: "nowrap", color: C.textSoft },
  nameRow: { display: "flex", alignItems: "center", gap: 6, minWidth: 0 },
  name: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  nameLink: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0, maxWidth: "100%",
              padding: 0, border: "none", background: "none", color: C.link, font: "inherit", fontWeight: 500,
              cursor: "pointer", textAlign: "left" },
  change: { fontWeight: 500 },
  glyph: { fontSize: 9, marginRight: 2 },
  dash: { color: C.muted },
  moverTable: { width: "100%", borderCollapse: "collapse", fontSize: 12.5, fontVariantNumeric: "tabular-nums" },
  // width 100% + max-width 0: the name column takes the room the numbers leave, never more
  moverName: { width: "100%", maxWidth: 0, padding: "4px 8px 4px 0", overflow: "hidden", whiteSpace: "nowrap",
               textOverflow: "ellipsis", color: C.text },
  moverDelta: { padding: "4px 0 4px 8px", textAlign: "right", whiteSpace: "nowrap", fontWeight: 500, color: C.text },
  moverPct: { padding: "4px 0 4px 10px", textAlign: "right", whiteSpace: "nowrap" },
  list: { display: "flex", flexDirection: "column" },
  transfer: { display: "flex", flexDirection: "column", gap: 2, padding: "6px 0", borderTop: `1px solid ${C.line}`,
              fontSize: 12.5 },
  transferNames: { display: "flex", alignItems: "baseline", gap: 6, minWidth: 0, color: C.text },
  arrow: { color: C.muted, flex: "none" },
  transferFacts: { display: "flex", justifyContent: "space-between", gap: 8, fontSize: 11.5, color: C.muted,
                   fontVariantNumeric: "tabular-nums" },
  facilities: { flex: "none" },
  deal: { flex: "none", color: C.text, fontWeight: 600 }
};
