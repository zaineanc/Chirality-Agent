import React, { useEffect, useMemo, useState } from "react";
import TimeSeriesChart, { monthLabel } from "../data/TimeSeriesChart";
import AlignedChart from "./AlignedChart";
import InfoTip from "../common/InfoTip";
import { postMapCompare } from "../../api/client";
import { BBL_PER_M3, whole, compact, signedPct, pctChange, changeColor } from "../data/units";
import { BOE_D } from "../../utils/rate";
import { markStyle } from "../../constants/map";
import { Lasso, Maximize2, MousePointerClick, X } from "lucide-react";
import Icon from "../common/Icon";
import { C, R, ui, styleIf } from "../../styles/theme";

// Home's Compare panel: two operators side by side. Each side is the operator's wells as the map shows them (All), or
// the wells picked for it (Picked): a well clicked or inside an area drawn while a pick tool is on joins its own
// operator's side, and a side turns to Picked with its first pick. Two views:
//   Aligned: by producing month (month 1 = each well's first), the median well with its P10-P90 band (each well's own
//     line under 3 wells), and per-well figures: 3-month rate, 12-month cumulative, latest rate, BC reach and stages;
//     a side of one well gets its percentile among the other side's wells
//   Calendar: by month, the side's total or its average per producing well, with the totals' figures
// Every number comes from /map/compare (map_data.compare / compare_wells); the panel only draws them.
//   operators: [{ name, colour, shape }] (two, or [] while fewer are picked); query: the map's filters; rate: "day" |
//   "month" (Calendar only: Aligned is always per day); picker: the operator picker while fewer than two are picked;
//   picks: the well IDs picked, onPicks(list); tool: "click" | "area" | null, onTool(tool); onMore: More details
const MEASURES = [["boe", "Total", "boe"], ["liquids", "Liquids", "bbl"], ["gas", "Gas", "10³m³"], ["water", "Water", "m³"]];
const RANGES = [["12", "1-yr", 12], ["36", "3-yr", 36], ["all", "All", null]];
const CHIPS_SHOWN = 6;  // picked wells shown per side before "+n"
const daysIn = m => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();
// a part's share of the total in %, or null without a total
const share = (part, total) => {
  if (total > 0) return (part / total) * 100;
  return null;
};
const dash = "—";

// each side's scope for /map/compare: "all" when switched back to All, else "auto" (Picked once it has a pick)
export function compareScopes(allSides) {
  return allSides.map(all => {
    if (all) return "all";
    return "auto";
  });
}

export default function ComparePanel({ operators, picked = [], query, rate, dataVersion, picker, onMore, picks = [],
                                       onPicks, tool, onTool, allSides = [false, false], onAllSides }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [chosenView, setView] = useState(null);              // null = Aligned with picks, Calendar without
  const [chosenMeasure, setMeasure] = useState("boe");
  const body = { ...query, picks, scopes: compareScopes(allSides) };
  const key = JSON.stringify(body);
  const ready = operators.length === 2;

  useEffect(() => {
    if (!ready) return;
    let current = true;
    setError(null);
    postMapCompare(body)
      .then(d => { if (current) setData(d); })
      .catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [key, ready, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps
  // a side with no picks left goes back to following its picks (its next pick makes it Picked again)
  useEffect(() => {
    if (!data || !allSides.some(Boolean)) return;
    const next = allSides.map((all, i) => all && (data.groups[i]?.picks || []).length > 0);
    if (next.some((v, i) => v !== allSides[i])) onAllSides(next);
  }, [data]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!ready) {
    // what's missing: every operator is on the map (none picked), or one more is needed; the same picks as Filters
    let ask = "Pick two operators.";
    if (picked.length === 1) ask = "Pick one more operator.";
    return <div style={s.stack}><span style={ui.muted}>{ask}</span>{picker}</div>;
  }
  if (error) return <div style={s.stack}><div style={ui.alert}>{error}</div></div>;
  if (!data) return <div style={s.stack}><span style={ui.muted}>Loading…</span></div>;

  const groups = data.groups;
  const anyPicked = groups.some(g => g.scope === "picked");
  const aligned = groups.some(g => g.aligned);
  let view = "calendar";
  if (aligned) {
    if (chosenView) view = chosenView;
    else if (anyPicked) view = "aligned";
  }
  const removePick = id => onPicks(picks.filter(p => p !== id));
  const setSideAll = (i, all) => onAllSides(allSides.map((v, k) => {
    if (k === i) return all;
    return v;
  }));
  const toggleTool = t => {
    if (tool === t) onTool(null);
    else onTool(t);
  };

  return (
    <div style={s.stack}>
      {operators.map((op, i) => (
        <SideCard key={op.name} op={op} group={groups[i]} onRemove={removePick} onAll={all => setSideAll(i, all)} />
      ))}
      <div style={s.toolRow}>
        <span style={ui.label}>Pick</span>
        <div style={s.seg} role="group" aria-label="Pick wells">
          <button type="button" aria-pressed={tool === "click"} style={styleIf(s.segBtn, tool === "click", s.segOn)}
            onClick={() => toggleTool("click")}><Icon as={MousePointerClick} />Click</button>
          <button type="button" aria-pressed={tool === "area"} style={styleIf(s.segBtn, tool === "area", s.segOn)}
            onClick={() => toggleTool("area")}><Icon as={Lasso} />Area</button>
        </div>
        {picks.length > 0 && <button type="button" style={ui.linkBtn} onClick={() => onPicks([])}>Clear</button>}
        <InfoTip label="Picking wells">
          Click wells or draw an area: each well joins its own operator's side, and a side shows only its picks once it
          has one. Click a picked well again to drop it. With no pick tool on, a click opens the well's details.
        </InfoTip>
      </div>
      <div style={s.rule} />
      {view === "aligned" && (
        <AlignedView groups={groups} operators={operators} place={data.place} measure={chosenMeasure}
          onMeasure={setMeasure} onView={setView} onMore={onMore} />
      )}
      {view === "calendar" && (
        <CalendarView data={data} operators={operators} rate={rate} measure={chosenMeasure} onMeasure={setMeasure}
          canAlign={aligned} onView={setView} onMore={onMore} />
      )}
    </div>
  );
}

// One operator's side: its mark and name, All / Picked (only once it has picks) and its picked wells as chips
function SideCard({ op, group, onRemove, onAll }) {
  const [open, setOpen] = useState(false);  // every chip shown, not just the first few
  const picks = group.picks || [];
  const picked = group.scope === "picked";
  let shown = picks;
  if (!open) shown = picks.slice(0, CHIPS_SHOWN);
  const hidden = picks.length - shown.length;
  return (
    <section style={s.side} aria-label={op.name}>
      <div style={s.sideHead}>
        <span style={markStyle(op.shape, op.colour, 12)} />
        <span style={s.sideName} title={op.name}>{op.name}</span>
        {picks.length > 0 && (
          <div style={s.seg} role="group" aria-label={`${op.name} wells`}>
            <button type="button" aria-pressed={!picked} style={styleIf(s.segBtn, !picked, s.segOn)}
              onClick={() => onAll(true)}>All</button>
            <button type="button" aria-pressed={picked} style={styleIf(s.segBtn, picked, s.segOn)}
              onClick={() => onAll(false)}>Picked {picks.length}</button>
          </div>
        )}
        {!picks.length && <span style={s.sideCount}>{whole(group.wells)} wells</span>}
      </div>
      {picks.length > 0 && (
        <div style={s.chips}>
          {shown.map(([id, label]) => (
            <span key={id} style={s.chip}>
              <span style={s.chipText} title={label}>{label}</span>
              <button type="button" style={s.chipX} onClick={() => onRemove(id)} aria-label={`Drop ${label}`}>
                <Icon as={X} size={12} />
              </button>
            </span>
          ))}
          {hidden > 0 && <button type="button" style={s.more} onClick={() => setOpen(true)}>+{hidden}</button>}
          {open && picks.length > CHIPS_SHOWN && <button type="button" style={s.more} onClick={() => setOpen(false)}>Less</button>}
        </div>
      )}
    </section>
  );
}

// The view's switch (Aligned only when either side has wells with a known start) and More details
function ViewBar({ view, canAlign, onView, onMore }) {
  return (
    <div style={s.viewBar}>
      {canAlign && (
        <div style={s.seg} role="group" aria-label="View">
          <button type="button" aria-pressed={view === "aligned"} style={styleIf(s.segBtn, view === "aligned", s.segOn)}
            onClick={() => onView("aligned")}>Aligned</button>
          <button type="button" aria-pressed={view === "calendar"} style={styleIf(s.segBtn, view === "calendar", s.segOn)}
            onClick={() => onView("calendar")}>Calendar</button>
        </div>
      )}
      {onMore && <button type="button" style={s.moreBtn} onClick={onMore}><Icon as={Maximize2} />More details</button>}
    </div>
  );
}

// "BOREAL" for a side's header cell: its well's name when it's one picked well
function sideTitle(op, group) {
  if (group.scope === "picked" && group.wells === 1 && group.picks?.length) return group.picks[0][1];
  return op.name;
}

// By producing month: the chart, then per-well medians side by side with B's difference from A
function AlignedView({ groups, operators, place, measure: chosen, onMeasure, onView, onMore }) {
  // the measures either side has any of (Total always)
  const has = MEASURES.map(([k]) => k).filter(k => k === "boe" || groups.some(g => {
    if (!g.aligned) return false;
    return g.aligned[k].p90.some(v => v > 0) || (g.aligned.lines || []).some(l => l[k].some(v => v > 0));
  }));
  let measure = "boe";
  if (has.includes(chosen)) measure = chosen;
  const [, , unitBase] = MEASURES.find(([k]) => k === measure);
  let unit = `${unitBase}/d`;
  if (measure === "boe") unit = BOE_D;
  const sides = operators.map((op, i) => {
    const a = groups[i].aligned;
    let band = null, lines = null;
    if (a && a.lines) lines = a.lines.map(l => ({ id: l.id, label: l.label, values: l[measure] }));
    else if (a) band = { ...a[measure], count: a.count };
    return { key: op.name, name: sideTitle(op, groups[i]), colour: op.colour, band, lines };
  }).filter(sd => sd.band || sd.lines);

  const f = groups.map(g => g.figures);
  const latestMonth = f[0].latest_month;
  let latestSub = BOE_D;
  if (latestMonth) latestSub = `${BOE_D} · ${monthLabel(latestMonth)}`;
  const rows = [
    { label: "Wells", cells: groups.map(g => whole(g.wells)) },
    { label: "Aligned", sub: "wells", cells: groups.map(g => whole(g.aligned_wells)),
      tip: "Wells whose first producing month is in the data (since Jan 2022), so they line up from month 1. Month N is a well's Nth month with production (downtime isn't counted). Older wells are left out of the chart and the 3-mo and 12-mo figures." },
    figureRow("3-mo", BOE_D, f, "ip3", v => whole(v)),
    figureRow("12-mo", "cum Mboe", f, "cum12", v => (v / 1000).toFixed(1)),
    figureRow("Latest", latestSub, f, "latest", v => whole(v))
  ];
  if (f.some(x => x.reach_n)) rows.push(figureRow("Reach", "m", f, "reach", v => whole(v)));
  if (f.some(x => x.stages_n)) rows.push(figureRow("Stages", null, f, "stages", v => whole(v)));

  return (
    <>
      <ViewBar view="aligned" canAlign onView={onView} onMore={onMore} />
      {has.length > 1 && <Chips label="Show" options={MEASURES.filter(([k]) => has.includes(k)).map(([k, l]) => [k, l])}
        value={measure} onChange={onMeasure} />}
      <Legend sides={operators.map((op, i) => ({ ...op, title: sideTitle(op, groups[i]) }))} />
      <AlignedChart sides={sides} unit={unit} yTitle={`Prod. (${unit})`} />
      <FigureTable operators={operators} rows={rows} delta />
      {place && <PlaceLine place={place} operators={operators} groups={groups} />}
    </>
  );
}

// A per-well median row: the value per side (dash without one) and B's difference from A
function figureRow(label, sub, figures, key, format) {
  const values = figures.map(x => x[key]);
  const cells = values.map(v => {
    if (v == null) return dash;
    return format(v);
  });
  let delta = null;
  if (values[0] != null && values[1] != null && values[0] !== 0) delta = signedPct(pctChange(values[1], values[0]));
  return { label, sub, cells, delta, tip: null };
}

// "WELL 12: Pctl 78 among 14 BOREAL wells, by 12-mo"
function PlaceLine({ place, operators, groups }) {
  const mine = groups[place.side];
  const name = mine.picks?.[0]?.[1] || "The well";
  const other = operators[1 - place.side].name;
  let metric = "12-mo";
  if (place.metric === "ip3") metric = "3-mo";
  return (
    <div style={s.place}>
      <span style={markStyle(operators[place.side].shape, operators[place.side].colour, 10)} />
      <span><b>{name}</b> · Pctl {place.pctl} among {place.of} {other} wells by {metric}</span>
    </div>
  );
}

function Legend({ sides }) {
  return (
    <div style={s.legend}>
      {sides.map(o => (
        <span key={o.name} style={s.legendItem}><span style={markStyle(o.shape, o.colour, 12)} />
          <span style={s.legendText} title={o.title}>{o.title}</span></span>
      ))}
    </div>
  );
}

// Figures side by side: a row per figure (label, its unit under it), a column per operator (its mark), and with
// `delta` B's difference from A
function FigureTable({ operators, rows, delta = false }) {
  return (
    <table style={s.table}>
      <thead>
        <tr><th style={s.th} />{operators.map(o => (
          <th key={o.name} style={{ ...s.th, ...s.num }} aria-label={o.name}><span style={markStyle(o.shape, o.colour, 12)} /></th>
        ))}{delta && <th style={{ ...s.th, ...s.num, ...s.deltaHead }}>Δ</th>}</tr>
      </thead>
      <tbody>
        {rows.map(r => (
          <tr key={r.label}>
            <td style={s.td}>
              <span style={s.rowLabel}>{r.label}{r.tip && <InfoTip label={r.label}>{r.tip}</InfoTip>}</span>
              {r.sub && <span style={s.sub}>{r.sub}</span>}
            </td>
            {r.cells.map((c, i) => <td key={i} style={{ ...s.td, ...s.num, color: r.colours?.[i] || C.text }}>{c}</td>)}
            {delta && <td style={{ ...s.td, ...s.num, ...s.delta }}>{r.delta || ""}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// By calendar month: each side's total, or its average per producing well, over a range, with the totals' figures
function CalendarView({ data, operators, rate, measure: chosenMeasure, onMeasure, canAlign, onView, onMore }) {
  const [range, setRange] = useState("36");
  const [mode, setMode] = useState("total");  // "total" | "well": the side's sum, or per producing well
  // per month and operator, per day: boe, liquids (bbl), gas, water; the months end at the last one with any volume
  // (BC's newest month can still be all zeros)
  const view = useMemo(() => {
    const per = data.groups.map(g => {
      const m = g.monthly;
      return data.months.map((_, i) => ({ boe: m.boe_day[i], liquids: m.oil_bbl_day[i] + m.cond_bbl_day[i],
                                          gas: m.gas_e3m3_day[i], water: m.water_m3_day[i], reporting: m.wells_reporting[i] }));
    });
    const reported = i => per.some(p => p[i].boe > 0 || p[i].water > 0);
    let last = data.months.length - 1;
    while (last >= 0 && !reported(last)) last--;
    const all = data.months.slice(0, last + 1);
    const count = RANGES.find(([k]) => k === range)[2];
    // the range's first month (All starts at the first)
    let from = 0;
    if (count) from = Math.max(0, all.length - count);
    // the measures either operator has any volume of, over all its months (Total always)
    const has = new Set(MEASURES.map(([k]) => k).filter(k => k === "boe" || per.some(p => p.some(r => r[k] > 0))));
    return { per, all, from, has, wells: data.groups.map(g => g.wells) };
  }, [data, range]);

  const { per, all, from, has, wells } = view;
  // a measure neither operator has falls back to Total
  let measure = "boe";
  if (has.has(chosenMeasure)) measure = chosenMeasure;
  const bar = <ViewBar view="calendar" canAlign={canAlign} onView={onView} onMore={onMore} />;
  if (!all.length) return <>{bar}<span style={ui.muted}>No prod. from either on the map.</span></>;

  const months = all.slice(from);
  const [, , unitBase] = MEASURES.find(([k]) => k === measure);
  let unit = `${unitBase}/mo`;
  if (rate === "day") unit = `${unitBase}/d`;
  if (rate === "day" && measure === "boe") unit = BOE_D;
  // the series are per day; a monthly rate multiplies by the month's days; Per well divides by the wells producing
  const scaled = (v, i) => {
    if (v == null) return null;
    if (rate === "day") return v;
    return v * daysIn(all[i]);
  };
  const at = (o, i, k = measure) => scaled(per[o][i][k], i);
  const perWell = (o, i) => {
    const n = per[o][i].reporting;
    if (!n) return null;
    return at(o, i) / n;
  };
  const lines = operators.map((op, o) => ({ key: op.name, label: op.name, color: op.colour,
                                            values: months.map((_, j) => {
                                              if (mode === "well") return perWell(o, from + j);
                                              return at(o, from + j);
                                            }) }));
  const end = all.length - 1, yearAgo = end - 12;
  // over the range: totals in per-day × days, so months of different lengths weigh right
  const sum = (o, k) => months.reduce((t, m, j) => t + (per[o][from + j][k] || 0) * daysIn(m), 0);
  const days = months.reduce((t, m) => t + daysIn(m), 0);
  const figures = operators.map((_, o) => {
    const boe = sum(o, "boe"), liquids = sum(o, "liquids"), water = sum(o, "water");
    // YoY needs a month a year before the last
    let year = null;
    if (yearAgo >= 0) year = pctChange(at(o, end), at(o, yearAgo));
    // the average: per day over the range's days, or per month over its months
    const total = sum(o, measure);
    let average = total / months.length;
    if (rate === "day") average = total / days;
    return { latest: at(o, end), year, average, liquids: share(liquids, boe),
             cut: share(water, water + liquids / BBL_PER_M3), wells: wells[o], reporting: per[o][end].reporting };
  });
  // a missing figure shows as a dash; a share has one decimal under 10 %
  const pct = v => {
    if (v == null) return dash;
    if (v < 10) return `${v.toFixed(1)}%`;
    return `${v.toFixed(0)}%`;
  };
  const num = v => {
    if (v == null) return dash;
    return whole(v);
  };
  const change = v => {
    if (v == null) return dash;
    return signedPct(v);
  };
  const rows = [
    { label: monthLabel(all[end]), sub: unit, cells: figures.map(f => num(f.latest)) },
    { label: "YoY", cells: figures.map(f => change(f.year)),
      colours: figures.map(f => changeColor(f.year, measure !== "water")) },
    { label: "Avg", sub: unit, cells: figures.map(f => num(f.average)) }
  ];
  // the liquids and water rows only when either operator has some
  if (has.has("liquids")) rows.push({ label: "Liquids", sub: "% of boe", cells: figures.map(f => pct(f.liquids)) });
  if (has.has("water")) rows.push({ label: "WC", sub: null, cells: figures.map(f => pct(f.cut)) });
  rows.push({ label: "Wells · reporting", sub: monthLabel(all[end]),
              cells: figures.map(f => `${whole(f.wells)} · ${whole(f.reporting)}`) });
  let yUnit = unit;
  if (mode === "well") yUnit = `${unit} per well`;

  return (
    <>
      {bar}
      {has.size > 1 && <Chips label="Show" options={MEASURES.filter(([k]) => has.has(k)).map(([k, l]) => [k, l])} value={measure}
        onChange={onMeasure} />}
      <div style={s.chipRows}>
        <Chips label="Sum" options={[["total", "Total"], ["well", "Per well"]]} value={mode} onChange={setMode} />
        <Chips label="Range" options={RANGES.map(([k, l]) => [k, l])} value={range} onChange={setRange} />
      </div>
      <Legend sides={operators.map(op => ({ ...op, title: op.name }))} />
      <TimeSeriesChart months={months} series={lines} unit={yUnit} formatValue={whole} formatEnd={compact} height={220}
        yTitle={`Prod. (${yUnit})`} />
      <FigureTable operators={operators} rows={rows} />
      <span style={s.note}>{monthLabel(months[0])} – {monthLabel(all[end])}</span>
    </>
  );
}

function Chips({ label, options, value, onChange }) {
  return (
    <div style={s.chips} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          style={styleIf(s.chipBtn, value === key, ui.chipOn)}>{text}</button>
      ))}
    </div>
  );
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 10, padding: "12px 14px 16px" },
  side: { display: "flex", flexDirection: "column", gap: 8, padding: "8px 10px", border: `1px solid ${C.line}`,
          borderRadius: R.panel },
  sideHead: { display: "flex", alignItems: "center", gap: 8, minWidth: 0 },
  sideName: { flex: 1, minWidth: 0, fontSize: 13, fontWeight: 600, color: C.text, overflow: "hidden", textOverflow: "ellipsis",
              whiteSpace: "nowrap" },
  sideCount: { fontSize: 12, color: C.muted, whiteSpace: "nowrap" },
  seg: { display: "inline-flex", flex: "none", border: `1px solid ${C.lineControl}`, borderRadius: R.control, overflow: "hidden" },
  segBtn: { display: "inline-flex", alignItems: "center", gap: 5, background: "transparent", color: C.textSoft, border: "none",
            borderRadius: 0, padding: "3px 9px", fontFamily: "inherit", fontSize: 12, cursor: "pointer", whiteSpace: "nowrap" },
  segOn: { background: C.text, color: C.onInk },
  chips: { display: "flex", flexWrap: "wrap", gap: 4 },
  chip: { display: "inline-flex", alignItems: "center", gap: 2, maxWidth: "100%", background: C.raised, borderRadius: R.chip,
          padding: "1px 2px 1px 7px", fontSize: 12, color: C.textSoft },
  chipText: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 150 },
  chipX: { display: "inline-flex", background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 2 },
  more: { ...ui.linkBtn, fontSize: 12 },
  toolRow: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  rule: { borderTop: `1px solid ${C.line}` },
  viewBar: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  moreBtn: { ...ui.button, ...ui.buttonSecondary, padding: "4px 10px", fontSize: 12, marginLeft: "auto" },
  chipRows: { display: "flex", flexWrap: "wrap", gap: "6px 12px" },
  chipBtn: { ...ui.chip, padding: "3px 10px" },
  legend: { display: "flex", flexDirection: "column", gap: 4 },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, minWidth: 0 },
  legendText: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { padding: "4px 6px", borderBottom: `1px solid ${C.line}`, fontWeight: 600 },
  td: { padding: "6px", borderBottom: `1px solid ${C.line}`, verticalAlign: "top" },
  num: { textAlign: "right", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", fontWeight: 600 },
  deltaHead: { color: C.muted, fontWeight: 500 },
  delta: { color: C.textSoft, fontWeight: 500 },
  rowLabel: { display: "inline-flex", alignItems: "center", gap: 4, color: C.text },
  sub: { display: "block", fontSize: 11, color: C.muted },
  place: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft, padding: "8px 10px",
           background: C.raised, borderRadius: R.control },
  note: { fontSize: 12, color: C.muted }
};
