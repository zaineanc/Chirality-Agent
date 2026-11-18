import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import Icon from "../common/Icon";
import useMediaQuery from "../../hooks/useMediaQuery";
import { QUARTILES } from "./quartiles";
import { METRIC_HELP, CHART_HELP, PCT, QUART } from "./help";
import { C, FONT_DISPLAY, R } from "../../styles/theme";

// The Benchmarks guide (the bar's Guide button): the whole method in one popup, a page per topic. Every rule follows
// backend/app/pages/bc_benchmark.py and the BCER source (bcer.py: PAD_M, CAMPAIGN_GAP_DAYS, the horizontal test, the
// first producing months); change them together. Esc, the close button or a click outside closes it.
//   metrics: the page's metric list [{ key, label, unit, better, group }]; start: the tab to open on (a PAGES key)
const CHART_NAMES = [["box", "Box"], ["histogram", "Histogram"], ["cross", "Cross-plot"], ["years", "History"],
                     ["wells", "Wells"], ["count", "Count"]];

// The tab to open on: `start` when it names a page, else the first page
function openingPage(start) {
  if (PAGES.some(p => p.key === start)) return start;
  return PAGES[0].key;
}

export default function BenchmarkGuide({ metrics, onClose, start }) {
  const [page, setPage] = useState(openingPage(start));
  const narrow = useMediaQuery("(max-width: 640px)");  // the metrics table stacks each formula under its name
  const box = useRef(null);
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    box.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const current = PAGES.find(p => p.key === page);
  const onTabKey = e => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    let step = -1;
    if (e.key === "ArrowRight") step = 1;
    const k = PAGES.indexOf(current) + step;
    if (PAGES[k]) { setPage(PAGES[k].key); e.currentTarget.querySelectorAll("[role=tab]")[k]?.focus(); }
  };
  return createPortal(
    <div style={s.backdrop} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label="Benchmarks guide" tabIndex={-1} style={s.dialog}>
        <div style={s.head}>
          <h2 style={s.title}>Guide</h2>
          <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={20} /></button>
        </div>
        <div style={s.tabs} role="tablist" aria-label="Topics" onKeyDown={onTabKey}>
          {PAGES.map(p => {
            // only the open tab is in the Tab order; the arrow keys move between tabs
            const on = p === current;
            let tabIndex = -1;
            let style = s.tab;
            if (on) {
              tabIndex = 0;
              style = { ...s.tab, ...s.tabOn };
            }
            return (
              <button key={p.key} type="button" role="tab" aria-selected={on} tabIndex={tabIndex}
                onClick={() => setPage(p.key)} style={style}>{p.label}</button>
            );
          })}
        </div>
        <div style={s.body} role="tabpanel" aria-label={current.label}>{current.render({ metrics, narrow })}</div>
      </div>
    </div>,
    document.body
  );
}

// A titled block of text; `formula` sets a line apart as a formula
function Part({ title, children }) {
  return <section style={s.part}><h3 style={s.partTitle}>{title}</h3><div style={s.text}>{children}</div></section>;
}
const Formula = ({ children }) => <div style={s.formula}>{children}</div>;
const Example = ({ children }) => <div style={s.example}><b style={s.exampleHead}>Example</b>{children}</div>;

// The Best column's word per direction; a metric with neither is a design choice
const BEST_WORDS = { low: "Low", high: "High" };

const PAGES = [
  { key: "peers", label: "Peers", render: () => (
    <>
      <Part title="Peer group">
        Every horizontal well in the chosen <b>formation</b> (target zone), <b>field</b> (or all fields) and <b>spud years</b>,
        whoever operates it. The chosen operator is scored against this group.
      </Part>
      <Part title="Horizontal">
        A well counts as horizontal when its name carries HZ, its reach (surface location to TD, horizontally) is 500 m+, or
        it is directional with 300 m+ treated.
      </Part>
      <Part title="Filters">
        Each list follows the operator: Formation = the formations it has drilled (any year); Field = the fields it drilled in
        that formation and those years; Years = the span of its wells there, from 2019 by default (from its first spud year
        there if later, its last if it stopped before 2019). Well = its wells in the group.
      </Part>
      <Part title="Operators">
        A well counts for its current operator, as its company group (parent and confirmed subsidiaries together). An
        operator is listed, given a box and ranked on a metric only with 5+ wells that have it. "&lt;5 ops" next to Peers =
        fewer than 5 operators in the group: read the rank with care.
      </Part>
      <Part title="Anonymity">
        Other operators are "Operator 1, 2, …" by well count in the group (Operator 1 = most wells). Only an admin can switch
        to Named; a member account always sees its own operator by name and every other one anonymously.
      </Part>
    </>
  ) },
  { key: "metrics", label: "Metrics", render: ({ metrics, narrow }) => {
    // narrow: the formula goes on its own line under the other cells
    let rowStyle = s.row;
    let formulaStyle;
    if (narrow) {
      rowStyle = { ...s.row, ...s.rowNarrow };
      formulaStyle = s.formulaNarrow;
    }
    return (
      <>
        <div style={s.table} role="table" aria-label="Metrics">
          <div role="row" style={{ ...rowStyle, ...s.rowHead }}>
            <span role="columnheader">Metric</span><span role="columnheader">Unit</span>
            {!narrow && <span role="columnheader">Formula</span>}<span role="columnheader">Best</span>
          </div>
          {metrics.map((m, i) => (
            <React.Fragment key={m.key}>
              {m.group !== metrics[i - 1]?.group && (
                <div role="row" style={s.groupRow}><span role="cell">{m.group}</span></div>
              )}
              <div role="row" style={rowStyle}>
                <span role="cell" style={s.metric}>{m.label}</span>
                <span role="cell" style={s.unit}>{m.unit}</span>
                <span role="cell" style={formulaStyle}>{METRIC_HELP[m.key]}</span>
                <span role="cell" style={s.unit}>{BEST_WORDS[m.better] || "Design"}</span>
              </div>
            </React.Fragment>
          ))}
        </div>
        <Part title="Design">
          Design metrics describe how a well was built, so they are compared with the peers but never scored, ranked or
          given a quartile.
        </Part>
      </>
    );
  } },
  { key: "scores", label: "Scores", render: () => (
    <>
      <Part title="Percentile">
        Where a value sits among the peer wells: the share it beats, a tie counting half.
        <Formula>{PCT.replace("Percentile ", "")}</Formula>
        Beaten = a worse value: higher where low is best (days), lower where high is best (rate, boe). The operator is placed
        at its <b>P50</b> (median of its wells) among every well in the group; a picked well at its own value among the
        <b> other operators'</b> wells.
        <Example>2,888 peer wells; 2,000 took longer than the well, 10 tied: P = 100 × (2,000 + ½ × 10) ÷ 2,888 = 69.</Example>
      </Part>
      <Part title="Quartile">
        <Formula>{QUART.replace("Quartile: ", "")}</Formula>
        <div style={s.keys}>
          {[1, 2, 3, 4].map(q => <span key={q} style={s.key}><span style={{ ...s.swatch, background: QUARTILES[q].colour }} />{QUARTILES[q].name}</span>)}
        </div>
        The example above (P 69) is 2nd quartile. Chart tints show the same four zones, cut at the peer wells' P25, P50 and P75.
      </Part>
      <Part title="Rank">
        Operator: its place by P50 among the operators with 5+ wells, best first ("7/13").
        <Formula>Well rank = 1 + other operators' wells with a better value, out of (their wells + 1)</Formula>
      </Part>
      <Part title="Peer P-values">
        P10 … P90 of the peer wells' values (P50 = median). The Overview lists them in <b>performance order</b>: P10 = the
        value the best 10% reach, so for a high-is-best metric P10 is the high end. Min, mean and max are over every peer well.
      </Part>
      <Part title="Ranking">
        Every operator on every scored metric at once.
        <Formula>Group score = avg P over the group's scored metrics · Score = avg P over all of them</Formula>
        An operator needs 5+ wells on at least half the scored metrics; a metric where it has fewer is left out of its averages.
        Level scores share a rank (1, 2, 2, 4).
        <Formula>Quartile = ⌊(rank − 1) × 4 ÷ operators⌋ + 1</Formula>
        <Example>13 operators: ranks 1–4 Top, 5–7 2nd, 8–10 3rd, 11–13 Bottom.</Example>
        Averages of percentiles crowd towards 50, so the Ranking's quartile is the place in the table, not a cut of the score.
      </Part>
    </>
  ) },
  { key: "views", label: "Views", render: () => (
    <>
      <Part title="Rail">
        Overview, Ranking, then each metric with the operator's (or the well's) value and a quartile square. ↑ ↓ move through
        it. On a phone it is the row of tabs above the chart.
      </Part>
      <Part title="Overview">
        Every metric in one table: own value, quartile, rank, then the peers' P10–P90 in performance order, min, mean, max and
        wells. Click a row to open that metric.
      </Part>
      <Part title="Ranking">
        Operators ranked on every scored metric together, with a score per group and overall (see Scores).
      </Part>
      <Part title="Metric">
        The figures under the title: own value (P50 or the well), peer P50, quartile, rank (or the peers' P10–P90 for a design
        metric) and wells. Then a chart:
      </Part>
      {CHART_NAMES.map(([key, name]) => <Part key={key} title={name}>{CHART_HELP[key][0]}</Part>)}
      <Part title="Table">
        Chart / Table switches any chart (and the Overview and Ranking) to its numbers, sortable and downloadable as CSV.
      </Part>
    </>
  ) },
  { key: "well", label: "Well", render: () => (
    <>
      <Part title="Pick a well">
        The Well menu lists the operator's wells in the peer group (type a WA number or name). All = back to the operator.
      </Part>
      <Part title="Compared with">
        The other operators' wells in the group only: the operator's own wells are left out, so the well is never scored
        against its siblings. Its rank is out of their wells + 1.
      </Part>
      <Part title="On the charts">
        The well is blue and labelled "Well &lt;value&gt;" everywhere; its operator's own marks turn light grey.
      </Part>
      {CHART_NAMES.filter(([key]) => key !== "count").map(([key, name]) => <Part key={key} title={name}>{CHART_HELP[key][1]}</Part>)}
      <Part title="Use">
        Find the outliers: open a metric, switch to Wells to see where the well sits among its operator's wells, then Box or
        Histogram to see it against everyone else's.
      </Part>
    </>
  ) },
  { key: "data", label: "Data", render: () => (
    <>
      <Part title="Source">
        BC Energy Regulator (BCER) public data: well, drilling (spud, rig release, MD), frac stages (dates, top and base) and
        monthly production since 2007. Rebuilt by each data update.
      </Part>
      <Part title="Pads">
        Wells whose surface locations are within 60 m of each other (chained) share a pad. A pad's wells spudded with gaps
        of 120 days or less are one drilling campaign; a longer gap starts the next. Days/well comes from the campaign.
      </Part>
      <Part title="12-mo">
        The first 12 months with any production (gas, oil + condensate, water or producing days). A well needs 12 such months
        and a known first month: wells already producing in Jan 2007 are left out.
      </Part>
      <Part title="Gaps">
        Not public, so not here: cost, NPT, proppant and fluid volumes, time-depth curves. Wells missing a value are left out
        of that metric only.
      </Part>
    </>
  ) }
];

const s = {
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: C.scrim, display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  dialog: { width: "min(860px, 100%)", height: "min(720px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: C.shadowDialog, display: "flex", flexDirection: "column", outline: "none", minWidth: 0,
            overflow: "hidden" },
  head: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "16px 22px 4px" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 24, color: C.text },
  close: { background: "none", border: "none", color: C.muted, lineHeight: 1, cursor: "pointer", padding: 0 },
  tabs: { display: "flex", gap: "0 4px", padding: "6px 22px 0", borderBottom: `1px solid ${C.line}`, flex: "none",
          overflowX: "auto", scrollbarWidth: "none" },
  tab: { background: "none", border: "none", borderBottom: "2px solid transparent", color: C.muted, cursor: "pointer",
         fontFamily: "inherit", fontSize: 14, padding: "6px 12px 8px", whiteSpace: "nowrap" },
  tabOn: { color: C.text, borderBottom: `2px solid ${C.text}`, fontWeight: 600 },
  body: { flex: 1, minHeight: 0, overflowY: "auto", padding: "16px 22px 22px", display: "flex", flexDirection: "column", gap: 16 },
  part: { display: "flex", flexDirection: "column", gap: 4, maxWidth: 720 },
  partTitle: { margin: 0, fontSize: 14, fontWeight: 700, color: C.text },
  text: { fontSize: 13.5, lineHeight: 1.55, color: C.textSoft },
  formula: { margin: "6px 0", padding: "8px 12px", background: C.bg, border: `1px solid ${C.line}`, borderRadius: R.control,
             color: C.text, fontSize: 13.5, fontVariantNumeric: "tabular-nums" },
  example: { margin: "6px 0", padding: "8px 12px", border: `1px solid ${C.line}`, borderRadius: R.control, fontSize: 13,
             color: C.textSoft, fontVariantNumeric: "tabular-nums" },
  exampleHead: { display: "block", fontSize: 12, color: C.muted, fontWeight: 600, marginBottom: 2 },
  keys: { display: "flex", flexWrap: "wrap", gap: "4px 16px", margin: "2px 0 6px" },
  key: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: C.text },
  swatch: { width: 10, height: 10, borderRadius: 2 },
  table: { display: "flex", flexDirection: "column", fontSize: 13, color: C.textSoft },
  row: { display: "grid", gridTemplateColumns: "minmax(110px, 0.9fr) minmax(60px, 0.5fr) minmax(0, 2.6fr) 56px", gap: 12,
         padding: "7px 0", borderBottom: `1px solid ${C.line}`, alignItems: "baseline" },
  // narrow: metric, unit and best on one line, the formula under them (grid-area order: metric unit formula best)
  rowNarrow: { gridTemplateColumns: "minmax(0, 1fr) auto 52px", gridTemplateAreas: '"m u b" "f f f"', rowGap: 2 },
  formulaNarrow: { gridArea: "f" },
  rowHead: { fontSize: 12, color: C.muted, fontWeight: 600 },
  groupRow: { fontSize: 12, fontWeight: 600, color: C.muted, padding: "12px 0 2px" },
  metric: { color: C.text, fontWeight: 600 },
  unit: { color: C.muted }
};
