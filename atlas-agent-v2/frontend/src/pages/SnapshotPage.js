import React, { useEffect, useRef, useState } from "react";
import { LayoutGrid, Search } from "lucide-react";
import PageHeader from "../components/common/PageHeader";
import InfoTip from "../components/common/InfoTip";
import Icon from "../components/common/Icon";
import { ViewFrame } from "../components/layout/Frame";
import StatTiles from "../components/data/StatTiles";
import { monthLabel } from "../components/data/TimeSeriesChart";
import { PROVINCES } from "../components/data/views";
import { whole, signedPct } from "../components/data/units";
import { barButton } from "../components/benchmark/BenchmarkControls";
import Chips from "../components/common/Chips";
import { ProductionPanel, TopPanel, MoverPanel, ListPanel, TransfersPanel, LandPanel, activityPanels }
  from "../components/snapshot/SnapshotPanels";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import usePublicCompanies from "../hooks/usePublicCompanies";
import { RATES } from "../utils/rate";
import { getSnapshot } from "../api/client";
import { C, R, ui, styleIf } from "../styles/theme";

// Snapshot: the whole industry at a glance and what moved in the last 3, 6 or 12 months (GET /industry/snapshot;
// design docs/superpowers/specs/2026-12-21-compare-snapshot-public-design.md). Province and rate are asked of the
// backend (each province uses its own latest month, which the page can't add up itself). Size, Type and the search box
// narrow the operator lists only: the figures and the chart stay industry-wide. The page scrolls; each panel's list
// scrolls inside on a desktop.

const WINDOWS = [[3, "3-mo"], [6, "6-mo"], [12, "12-mo"]];
const SIZES = [["all", "All"], ["large", "Large"], ["mid", "Mid"], ["small", "Small"]];
const KINDS = [["all", "All"], ["public", "Public"], ["private", "Private"]];
const SEARCH_WAIT_MS = 300;

// Every panel, in the page's order, with its Panels menu name: the two at the top, then the activity lists
const TOP_PANELS = [["chart", "Production"], ["top", "Top operators"]];
const LOWER_PANELS = [["rising", "Rising"], ["declining", "Declining"], ["new_wells", "New wells"], ["buyers", "Buyers"],
                      ["sellers", "Sellers"], ["transfers", "Transfers"], ["entrants", "Entrants"], ["exits", "Exits"],
                      ["drilling", "Drilling"], ["flaring", "Flaring"], ["incidents", "Incidents"], ["rights", "Rights"],
                      ["land_sales", "Land sales"]];

// a remembered value still among the choices, else the default
function oneOf(value, options, fallback) {
  if (options.some(([key]) => key === value)) return value;
  return fallback;
}

export default function SnapshotPage({ status, dataVersion, onOperator }) {
  const [province, setProvince] = useRemembered("atlas.snapshot.province", "All");
  const [rate, setRate] = useRemembered("atlas.snapshot.rate", "day");
  const [savedWindow, setWindow] = useRemembered("atlas.snap.window", 12);
  const [savedSize, setSize] = useRemembered("atlas.snap.size", "all");
  const [savedKind, setKind] = useRemembered("atlas.snap.kind", "all");
  const [savedHidden, setHidden] = useRemembered("atlas.snap.panels", []);
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const phone = useMediaQuery("(max-width: 860px)");
  const wide = !phone;
  const listed = usePublicCompanies();
  const hasListed = Object.keys(listed).length > 0;

  const months = oneOf(savedWindow, WINDOWS, 12);
  const size = oneOf(savedSize, SIZES, "all");
  // no listed company yet: no Type filter (no data, no option), and a remembered Public / Private isn't applied
  let kind = "all";
  if (hasListed) kind = oneOf(savedKind, KINDS, "all");
  let hidden = [];
  if (Array.isArray(savedHidden)) hidden = savedHidden;

  // the search box asks the backend once typing pauses
  useEffect(() => {
    const timer = setTimeout(() => setQ(text.trim()), SEARCH_WAIT_MS);
    return () => clearTimeout(timer);
  }, [text]);

  useEffect(() => {
    if (!status) return undefined;
    let live = true;
    setLoading(true);
    getSnapshot({ province, rate, window: months, size, kind, q })
      .then(d => { if (live) { setData(d); setError(""); } })
      .catch(e => {
        if (!live) return;
        // a remembered province without data (no data, no option): back to All
        if (province !== "All") setProvince("All");
        else setError(e.message || String(e));
      })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [status, dataVersion, province, rate, months, size, kind, q]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const provinces = data?.provinces || [];
  let provinceChips = null;
  if (provinces.length > 1) {
    provinceChips = <Chips compact label="Province" options={["All", ...provinces].map(p => [p, PROVINCES[p] || p])} value={province}
      onChange={setProvince} />;
  }
  let sub = "";
  const all = data?.figures?.[0];
  if (all) sub = monthLabel(all.month);

  let body = null;
  let present = [];
  if (error) {
    body = <div style={ui.alert}>{error}</div>;
  } else if (!data) {
    body = <div style={ui.muted}>Loading…</div>;
  } else if (!data.figures.length) {
    body = <div style={ui.muted}>No production data yet.</div>;
  } else {
    present = panelsWithData(data);
    const shown = present.filter(([key]) => !hidden.includes(key)).map(([key]) => key);
    body = <Board data={data} shown={shown} wide={wide} dim={loading} onOperator={onOperator} />;
  }

  const toggle = key => {
    if (hidden.includes(key)) setHidden(hidden.filter(k => k !== key));
    else setHidden([...hidden, key]);
  };

  return (
    <ViewFrame full style={s.page}>
      <div style={styleIf({}, wide, s.sticky)}>
        <PageHeader band title="Snapshot" sub={sub}>
          {provinceChips}
          <div style={s.group}>
            <Chips compact label="Rate" options={RATES} value={rate} onChange={setRate} />
            <InfoTip label="About the rate">Petrinex reports monthly totals: daily = month total ÷ days in month.</InfoTip>
          </div>
          <Chips compact label="Window" options={WINDOWS} value={months} onChange={setWindow} />
          <div style={s.group}>
            <Chips compact label="Size" options={SIZES} value={size} onChange={setSize} />
            <InfoTip label="About size">Latest month, avg boe/d: Large 10,000+, Mid 1,000–10,000, Small under 1,000.
              Narrows the lists, not the totals.</InfoTip>
          </div>
          {hasListed && <Chips compact label="Type" options={KINDS} value={kind} onChange={setKind} />}
          <label style={s.search}>
            <Icon as={Search} />
            <input type="search" value={text} onChange={e => setText(e.target.value)} placeholder="Operator"
              aria-label="Find an operator" style={s.searchInput} />
          </label>
          {present.length > 0 && <PanelsMenu panels={present} hidden={hidden} onToggle={toggle} />}
        </PageHeader>
      </div>
      {body}
    </ViewFrame>
  );
}

// The panels with something to show (no data, no option), in the page's order: [[key, name]]
function panelsWithData(data) {
  const out = [...TOP_PANELS];
  for (const [key, name] of LOWER_PANELS) {
    if (data[key]?.length) out.push([key, name]);
  }
  return out;
}

// Panels: a checkbox per panel, in columns sized to their names (never scrolls)
function PanelsMenu({ panels, hidden, onToggle }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", key); };
  }, [open]);
  return (
    <span ref={box} style={s.menuWrap}>
      <button type="button" style={barButton} aria-haspopup="true" aria-expanded={open} onClick={() => setOpen(o => !o)}>
        <Icon as={LayoutGrid} />Panels
      </button>
      {open && (
        <div style={s.menu} role="group" aria-label="Panels">
          {panels.map(([key, name]) => (
            <label key={key} style={s.menuItem}>
              <input type="checkbox" checked={!hidden.includes(key)} onChange={() => onToggle(key)} />{name}
            </label>
          ))}
        </div>
      )}
    </span>
  );
}

// The lower panels' column spans on the 12-column grid: three a row; a last row of two shares it, one alone fills it
function spans(count) {
  const out = Array(count).fill(4);
  if (count % 3 === 2) { out[count - 1] = 6; out[count - 2] = 6; }
  if (count % 3 === 1) out[count - 1] = 12;
  return out;
}

// The figures, then the chart and the top operators side by side, then the activity panels three a row
function Board({ data, shown, wide, dim, onOperator }) {
  const lists = activityPanels(data, onOperator);
  const topRow = TOP_PANELS.map(([key]) => key).filter(key => shown.includes(key));
  const lower = LOWER_PANELS.map(([key]) => key).filter(key => shown.includes(key));
  const lowerSpans = spans(lower.length);
  let topSpans = { chart: 7, top: 5 };
  if (topRow.length === 1) topSpans = { chart: 12, top: 12 };
  let boardStyle = s.boardPhone;
  if (wide) {
    let rows = "";
    if (topRow.length) rows = `${TOP_ROW_H}px`;
    boardStyle = { ...s.board, gridTemplateRows: rows };
  }
  let opacity = 1;
  if (dim) opacity = 0.5;

  const panel = (key, span) => {
    const common = { data, wide, span, onOperator };
    if (key === "rising") return <MoverPanel key={key} {...common} title="Rising" items={data.rising} />;
    if (key === "declining") return <MoverPanel key={key} {...common} title="Declining" items={data.declining} />;
    if (key === "transfers") return <TransfersPanel key={key} {...common} />;
    if (key === "land_sales") return <LandPanel key={key} {...common} />;
    const list = lists[key];
    return <ListPanel key={key} wide={wide} span={span} rows={data[key]} {...list} />;
  };

  return (
    <>
      <div style={{ ...s.figures, opacity }}><StatTiles segmented tiles={tilesOf(data)} /></div>
      <div style={{ ...boardStyle, opacity }}>
        {topRow.includes("chart") && <ProductionPanel data={data} wide={wide} span={topSpans.chart} />}
        {topRow.includes("top") && <TopPanel data={data} wide={wide} span={topSpans.top} onOperator={onOperator} />}
        {lower.map((key, i) => panel(key, lowerSpans[i]))}
      </div>
    </>
  );
}

// "MoM +1.2% · YoY -3.4%" (the changes there are)
function changes(f) {
  const parts = [];
  if (f.mom != null) parts.push(`MoM ${signedPct(f.mom)}`);
  if (f.yoy != null) parts.push(`YoY ${signedPct(f.yoy)}`);
  return parts.join(" · ");
}

// The figures: every province's latest month (with All first when several), else the one province's figure with its
// MoM and YoY as change tiles; then the operators reporting
function tilesOf(data) {
  const { figures, unit } = data;
  const tiles = [];
  if (figures.length > 1) {
    for (const f of figures) {
      let label = PROVINCES[f.province] || f.province;
      if (f.province === "All") label = "Total";
      const sub = [unit, changes(f)].filter(Boolean).join(" · ");
      tiles.push({ key: f.province, label, value: whole(f.value), sub });
    }
  } else {
    const f = figures[0];
    tiles.push({ key: f.province, label: PROVINCES[f.province] || f.province, value: whole(f.value), sub: unit });
    tiles.push({ key: "mom", label: "MoM", change: { pct: f.mom }, sub: monthLabel(f.month) });
    tiles.push({ key: "yoy", label: "YoY", change: { pct: f.yoy } });
  }
  const first = figures[0];
  tiles.push({ key: "operators", label: "Operators", value: whole(first.operators), sub: monthLabel(first.month) });
  return tiles;
}

// a desktop's row heights: the chart and top operators, then each row of activity panels (their lists scroll inside)
const TOP_ROW_H = 440;
const LOWER_ROW_H = 300;

const s = {
  page: { width: "100%", display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  // pinned under the top bar on a desktop; a phone lets it scroll away (it would take a third of the screen)
  sticky: { position: "sticky", top: "var(--nav-h, 0px)", zIndex: 20, background: C.bg, padding: "4px 0 8px" },
  group: { display: "flex", alignItems: "center", gap: 6 },
  search: { ...ui.input, minWidth: 0, width: 170, padding: "4px 9px", display: "inline-flex", alignItems: "center", gap: 6,
            color: C.muted },
  searchInput: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "none", color: C.text, font: "inherit",
                 fontSize: 13 },
  menuWrap: { position: "relative", display: "inline-flex" },
  menu: { position: "absolute", top: "calc(100% + 4px)", right: 0, zIndex: 40, padding: 8, display: "grid",
          gridTemplateColumns: "repeat(2, max-content)", gap: "2px 16px", background: C.surface,
          border: `1px solid ${C.line}`, borderRadius: R.control, boxShadow: C.shadowFloat },
  menuItem: { display: "flex", alignItems: "center", gap: 8, padding: "5px 4px", fontSize: 13, color: C.textSoft,
              whiteSpace: "nowrap", cursor: "pointer" },
  figures: { flex: "none", transition: "opacity 120ms" },
  board: { display: "grid", gridTemplateColumns: "repeat(12, minmax(0, 1fr))", gridAutoRows: `${LOWER_ROW_H}px`, gap: 12,
           transition: "opacity 120ms" },
  boardPhone: { display: "flex", flexDirection: "column", gap: 12, transition: "opacity 120ms" }
};
