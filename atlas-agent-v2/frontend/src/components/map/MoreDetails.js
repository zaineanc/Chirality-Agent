import React, { useEffect, useRef, useState } from "react";
import { useDarkClass } from "./darkZone";
import { createPortal } from "react-dom";
import { postMapSelectionDetails, postMapCompare } from "../../api/client";
import { C, FONT_DISPLAY, R, ui, styleIf } from "../../styles/theme";
import { X } from "lucide-react";
import Icon from "../common/Icon";
import useRemembered from "../../hooks/useRemembered";
import { anyValue } from "../../utils/rows";
import { NARROW, useSize, Overview, Sections, NoData, ChartCard } from "./detailsWindow/parts";
import { wellView, facilityView } from "./detailsWindow/pointViews";
import { selectionView } from "./detailsWindow/selectionView";
import { compareView } from "./detailsWindow/compareView";

// "More details" on Home: a window over the map for the clicked well or facility (from its /map/detail, already loaded)
// or the selection (POST /map/selection/details). It never scrolls: a fixed-size window with pages (tabs, ← → when
// they have focus; the last page picked is remembered). Overview = the key figures, a production chart and the facts;
// Charts = every chart with its picks and a range brush (operator changes marked on their months); then pages of lists
// (each section's `page`), each list filling its space and paged with ‹ › instead of scrolling. On a narrow screen the
// facts get a page of their own. Esc, the × or a click outside closes it.
//   kind: "well" | "facility" | "selection" | "compare"; detail: the point's details; body: the selection's request
//   (compare: the map's filters, /map/compare); result: its combined numbers (/map/selection); operators: compare's two
//   ({ name, colour, shape }); onOpen(kind, id) opens a listed point's details (and closes this)

// rate / onRate: Home's production rate (its switch in Layers); without them the window keeps its own. startPage: the
// page to open on ("Wells:<operator>" = Compare's Wells page, that operator's own page when narrow)
export default function MoreDetails({ kind, detail, body, result, operators, onOpen, onClose, rate: homeRate, onRate,
                                      startPage }) {
  const darkClass = useDarkClass();
  const box = useRef(null);
  const [extra, setExtra] = useState({ data: null, error: null });
  const [pageKey, setPageKey] = useRemembered("atlas.more.page", "overview");
  const [ownRate, setOwnRate] = useRemembered("atlas.more.rate", "day");
  const rate = homeRate || ownRate, setRate = onRate || setOwnRate;
  const [setStage, stage] = useSize();
  useEffect(() => {
    if (startPage) setPageKey(startPage);
  }, [startPage]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    box.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    if (kind !== "selection" && kind !== "compare") return;
    let current = true;
    let ask;
    if (kind === "compare") ask = postMapCompare({ ...body, details: true });
    else ask = postMapSelectionDetails(body);
    ask.then(d => { if (current) setExtra({ data: d, error: null }); })
      .catch(e => { if (current) setExtra({ data: null, error: e.message }); });
    return () => { current = false; };
  }, [kind, JSON.stringify(body)]);  // eslint-disable-line react-hooks/exhaustive-deps

  const view = withData(viewFor(kind, detail, result, extra.data, operators));
  let title = detail?.name || detail?.id;
  if (kind === "selection") title = "Selection";
  else if (kind === "compare") title = "Compare";
  // a point: its code, (type) and operator; a selection or compare: the view's own line
  let sub = view?.sub;
  if (kind === "well") {
    sub = `${detail.label || `WA ${detail.id}`} · ${detail.operator_name || detail.operator || "No operator"}`;
  } else if (kind === "facility") {
    sub = `${detail.id} · ${detail.type || ""} · ${detail.operator_name || detail.operator || "No operator"}`;
  }
  const narrow = stage.w > 0 && stage.w < NARROW;
  let pages = [];
  if (view) pages = buildPages(view, narrow, rate, setRate);
  // the page asked for; "Wells:<operator>" falls back to the one Wells page when the operators share it (wide)
  const asked = String(pageKey || "");
  const page = pages.find(pg => pg.key === asked) || pages.find(pg => asked.startsWith(`${pg.key}:`)) || pages[0];
  let stageRole;
  if (page) stageRole = "tabpanel";
  const onTabKey = e => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    let step = -1;
    if (e.key === "ArrowRight") step = 1;
    const k = pages.indexOf(page) + step;
    if (pages[k]) { setPageKey(pages[k].key); e.currentTarget.querySelectorAll("[role=tab]")[k]?.focus(); }
  };

  // on the page's body, so no panel's stacking (Home's layout) can put the top bar over it
  return createPortal(
    <div style={s.backdrop} className={darkClass} onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label={`More details: ${title}`} tabIndex={-1}
        style={styleIf(s.dialog, kind === "compare", s.dialogCompact)}>
        <div style={s.head}>
          <div style={{ minWidth: 0 }}>
            <h2 style={s.title}>{title}</h2>
            {sub && <div style={s.sub}>{sub}</div>}
          </div>
          <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={20} /></button>
        </div>
        {pages.length > 1 && (
          <div style={s.tabs} role="tablist" aria-label="Pages" onKeyDown={onTabKey}>
            {pages.map(pg => {
              // only the open tab is in the Tab order (← → move between tabs)
              let tabIndex = -1;
              let style = { ...s.tab };
              if (pg === page) {
                tabIndex = 0;
                style = { ...s.tab, ...s.tabOn };
              }
              return (
                <button key={pg.key} type="button" role="tab" aria-selected={pg === page} tabIndex={tabIndex}
                  onClick={() => setPageKey(pg.key)} style={style}>{pg.label}</button>
              );
            })}
          </div>
        )}
        <div ref={setStage} style={s.stage} role={stageRole} aria-label={page?.label}>
          {extra.error && <div style={ui.alert}>{extra.error}</div>}
          {!view && !extra.error && <div style={ui.muted}>Loading…</div>}
          {page && page.render({ onOpen, narrow })}
        </div>
      </div>
    </div>,
    document.body
  );
}

// the window's content for its kind (null while a selection's or compare's numbers load)
function viewFor(kind, detail, result, extra, operators) {
  if (kind === "well") return wellView(detail);
  if (kind === "facility") return facilityView(detail);
  if (!extra) return null;
  if (kind === "compare") return compareView(extra, operators);
  return selectionView(result, extra);
}

// Only what has data: a chart with no volume in any month, a tile marked `hide` (a total of nothing) and a list section
// with no rows (`size` 0) are left out, so a page whose lists are all empty has no tab. A section with an `empty` text
// stays and says it (the well window: every page always there, the user's choice 2026-12-02, for consistency)
const hasData = chart => chart.series.some(x => anyValue(x.values));
function withData(view) {
  if (!view) return null;
  return { ...view, charts: view.charts.filter(hasData), kpis: view.kpis.filter(k => !k.hide),
           sections: view.sections.filter(sec => sec && (sec.size !== 0 || sec.empty)) };
}

// The view's pages: Overview, Charts, then one page per `page` named by its sections (two side by side, stacked when
// narrow). The view's first section without a page = its facts: on Overview, or on its own page when narrow.
function buildPages(view, narrow, rate, onRate) {
  const sections = view.sections.filter(Boolean);
  const facts = sections.find(sec => !sec.page);
  let overviewFacts = facts;
  if (narrow) overviewFacts = null;
  const pages = [{ key: "overview", label: "Overview",
                   render: () => (
                     <Overview view={view} facts={overviewFacts} narrow={narrow} rate={rate} onRate={onRate} />) }];
  if (facts && narrow) pages.push({ key: "facts", label: facts.title, render: ({ onOpen }) => <Sections list={[facts]} narrow onOpen={onOpen} /> });
  // pages a view puts before its charts (Compare's Aligned)
  (view.pages || []).forEach(page => pages.push(page));
  if (view.charts.length) pages.push({ key: "charts", label: view.chartsLabel || "Charts", render: () => <ChartCard charts={view.charts} marks={view.marks || []} rate={rate} onRate={onRate} /> });
  else if (view.chartsEmpty) pages.push({ key: "charts", label: view.chartsLabel || "Charts", render: () => <NoData text={view.chartsEmpty} /> });
  const groups = [];
  sections.filter(sec => sec.page).forEach(sec => {
    const g = groups.find(x => x.label === sec.page);
    if (g) g.list.push(sec);
    else groups.push({ label: sec.page, list: [sec] });
  });
  groups.forEach(g => {
    // a page whose sections are marked `split` (Compare's operators) gets a page per section when narrow: stacked,
    // each would be too short for its list
    if (narrow && g.list.length > 1 && g.list.every(sec => sec.split)) {
      g.list.forEach(sec => pages.push({ key: `${g.label}:${sec.title}`, label: sec.split,
                                         render: ({ onOpen }) => <Sections list={[sec]} narrow onOpen={onOpen} /> }));
      return;
    }
    pages.push({ key: g.label, label: g.label,
                 render: ({ onOpen }) => <Sections list={g.list} narrow={narrow} onOpen={onOpen} /> });
  });
  return pages;
}

const s = {
  backdrop: { position: "fixed", inset: 0, zIndex: 50, background: C.scrim, display: "flex",
              alignItems: "center", justifyContent: "center", padding: 16 },
  // a fixed size: the pages fit it, nothing scrolls
  dialog: { width: "min(1560px, 100%)", height: "min(960px, 100%)", background: C.surface, borderRadius: R.float,
            boxShadow: C.shadowDialog, display: "flex", flexDirection: "column", outline: "none", minWidth: 0,
            overflow: "hidden" },
  head: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, padding: "16px 22px 4px" },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 24, color: C.text, overflow: "hidden", textOverflow: "ellipsis",
           whiteSpace: "nowrap" },
  sub: { fontSize: 13, color: C.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  close: { background: "none", border: "none", color: C.muted, fontSize: 26, lineHeight: 1, cursor: "pointer", padding: 0 },
  tabs: { display: "flex", flexWrap: "wrap", gap: "0 4px", padding: "6px 22px 0", borderBottom: `1px solid ${C.line}`,
          flex: "none" },
  tab: { background: "none", border: "none", borderBottom: "2px solid transparent", color: C.muted, cursor: "pointer",
         fontFamily: "inherit", fontSize: 14, padding: "6px 12px 8px", whiteSpace: "nowrap" },
  tabOn: { color: C.text, borderBottom: `2px solid ${C.text}`, fontWeight: 600 },
  stage: { flex: 1, minHeight: 0, overflow: "hidden", padding: "14px 22px 18px", display: "flex", flexDirection: "column" },
  // Compare's window is smaller: its pages hold less
  dialogCompact: { width: "min(1000px, 100%)", height: "min(640px, 100%)" }
};
