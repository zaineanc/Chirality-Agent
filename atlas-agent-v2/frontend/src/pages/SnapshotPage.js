import React, { useEffect, useRef, useState } from "react";
import { LayoutGrid } from "lucide-react";
import { Filter } from "../components/layout/FilterBar";
import PageHeader from "../components/common/PageHeader";
import InfoTip from "../components/common/InfoTip";
import Icon from "../components/common/Icon";
import SearchBox from "../components/map/SearchBox";
import OperatorSelect from "../components/common/OperatorSelect";
import useSiteOperator from "../hooks/useSiteOperator";
import PublicTag from "../components/common/PublicTag";
import { ViewFrame } from "../components/layout/Frame";
import StatTiles from "../components/charts/StatTiles";
import { monthLabel } from "../components/charts/TimeSeriesChart";
import { PROVINCES } from "../constants/provinces";
import { whole, signedPct } from "../utils/units";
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
// backend (each province uses its own latest month, which the page can't add up itself). Size, Type and the operator
// narrow the operator lists only: the figures and the chart stay industry-wide. Search = the Operators page's wells and
// facilities search (the picked operator's, else every one's), a pick opening on the Map. On a desktop the page fits the
// window: the panels come in pages (GROUPS) that fill what the figures leave, and each panel's list scrolls inside.

const WINDOWS = [[3, "3-mo"], [6, "6-mo"], [12, "12-mo"]];
const SIZES = [["all", "All"], ["large", "Large"], ["mid", "Mid"], ["small", "Small"]];
const KINDS = [["all", "All"], ["public", "Public"], ["private", "Private"]];

// Every panel, in the page's order, with its Panels menu name: the two at the top, then the activity lists
const TOP_PANELS = [["chart", "Production"], ["top", "Top operators"]];
const LOWER_PANELS = [["rising", "Rising"], ["declining", "Declining"], ["new_wells", "New wells"], ["buyers", "Buyers"],
                      ["sellers", "Sellers"], ["transfers", "Transfers"], ["entrants", "Entrants"], ["exits", "Exits"],
                      ["drilling", "Drilling"], ["flaring", "Flaring"], ["incidents", "Incidents"], ["rights", "Rights"],
                      ["land_sales", "Land sales"]];

// The pages of panels, each sized to fill the window: [key, tab, panels]
const GROUPS = [["overview", "Overview", ["chart", "top"]],
                ["movers", "Movers", ["rising", "declining", "new_wells"]],
                ["deals", "Deals", ["buyers", "sellers", "transfers", "entrants", "exits"]],
                ["activity", "Activity", ["drilling", "flaring", "incidents", "rights", "land_sales"]]];

// a remembered value still among the choices, else the default
function oneOf(value, options, fallback) {
  if (options.some(([key]) => key === value)) return value;
  return fallback;
}

export default function SnapshotPage({ status, dataVersion, onOperator, onShowOnMap }) {
  const [province, setProvince] = useRemembered("atlas.snapshot.province", "All");
  const [rate, setRate] = useRemembered("atlas.snapshot.rate", "day");
  const [savedWindow, setWindow] = useRemembered("atlas.snap.window", 12);
  const [savedSize, setSize] = useRemembered("atlas.snap.size", "all");
  const [savedKind, setKind] = useRemembered("atlas.snap.kind", "all");
  const [savedHidden, setHidden] = useRemembered("atlas.snap.panels", []);
  const [savedGroup, setGroup] = useRemembered("atlas.snap.page", "overview");
  const [operator, setOperator] = useSiteOperator();  // the site's operator (hooks/useSiteOperator.js)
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
  // the site's operator when it isn't among the names (another province, size or type): All, still chosen
  const names = data?.names || [];
  let shownOperator = operator;
  if (data && !names.includes(operator)) shownOperator = "";

  useEffect(() => {
    if (!status) return undefined;
    let live = true;
    setLoading(true);
    const params = { province, rate, window: months, size, kind };
    if (shownOperator) params.operator = shownOperator;
    getSnapshot(params)
      .then(d => { if (live) { setData(d); setError(""); } })
      .catch(e => {
        if (!live) return;
        // a remembered province without data (no data, no option): back to All
        if (province !== "All") setProvince("All");
        else setError(e.message || String(e));
      })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [status, dataVersion, province, rate, months, size, kind, shownOperator]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const provinces = data?.provinces || [];
  let provinceChips = null;
  if (provinces.length > 1) {
    provinceChips = (
      <Filter label="Province">
        <Chips label="Province" options={["All", ...provinces].map(p => [p, PROVINCES[p] || p])} value={province}
          onChange={setProvince} />
      </Filter>
    );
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
    // a page with none of its panels shown is left out (no data, no option)
    const groups = GROUPS.filter(([, , keys]) => keys.some(k => shown.includes(k)));
    let group = groups[0];
    const saved = groups.find(([key]) => key === savedGroup);
    if (saved) group = saved;
    let tabs = null;
    if (groups.length > 1) {
      tabs = <Chips compact scroll={phone} label="Page" options={groups.map(([key, name]) => [key, name])} value={group[0]}
        onChange={setGroup} />;
    }
    let keys = [];
    if (group) keys = group[2].filter(k => shown.includes(k));
    body = <Board data={data} keys={keys} tabs={tabs} wide={wide} dim={loading} onOperator={onOperator} />;
  }

  // a well or facility from the search: shown and opened on the Map
  const openPick = item => {
    if (!onShowOnMap) return;
    const pick = { kind: item.kind, id: item.id, lat: item.lat, lon: item.lon };
    onShowOnMap({ targets: [], province: provinceOrNull(province), pick });
  };

  const toggle = key => {
    if (hidden.includes(key)) setHidden(hidden.filter(k => k !== key));
    else setHidden([...hidden, key]);
  };

  return (
    <ViewFrame full style={styleIf(s.page, wide, s.pageFit)}>
      <PageHeader band title="Snapshot" sub={sub}
        actions={present.length > 0 && <PanelsMenu panels={present} hidden={hidden} onToggle={toggle} />}>
        {provinceChips}
        <Filter label="Rate">
          <Chips label="Rate" options={RATES} value={rate} onChange={setRate} />
          <InfoTip label="About the rate">Petrinex reports monthly totals: daily = month total ÷ days in month.</InfoTip>
        </Filter>
        <Filter label="Window"><Chips label="Window" options={WINDOWS} value={months} onChange={setWindow} /></Filter>
        <Filter label="Size">
          <Chips label="Size" options={SIZES} value={size} onChange={setSize} />
          <InfoTip label="About size">Latest month, avg boe/d: Large 10,000+, Mid 1,000–10,000, Small under 1,000.
            Narrows the lists, not the totals.</InfoTip>
        </Filter>
        {hasListed && <Filter label="Type"><Chips label="Type" options={KINDS} value={kind} onChange={setKind} /></Filter>}
        {names.length > 0 && (
          <OperatorSelect targets={names.map(name => ({ name }))} value={shownOperator} onChange={setOperator} all
            labelClassName="filter-label" />
        )}
        {shownOperator && <PublicTag name={shownOperator} />}
        <Filter label="Search">
          <div style={s.search}>
            <SearchBox key={shownOperator} operator={shownOperator} province={provinceOrNull(province)} onChoose={openPick} />
            <InfoTip label="How to search">Wells and fac. of the operator picked, else every one: 2+ characters of a name,
              number, code or location. Opens on the Map.</InfoTip>
          </div>
        </Filter>
      </PageHeader>
      {body}
    </ViewFrame>
  );
}

// "All" = every province (null), else the province's code
function provinceOrNull(province) {
  if (province === "All") return null;
  return province;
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

// A page's column spans on the 12-column grid: the chart beside the top operators; else three a row (four: two a row;
// a last row of two shares it, one alone fills it). Returns [spans, rows].
function layout(keys) {
  const count = keys.length;
  if (keys.includes("chart") && keys.includes("top")) return [[7, 5], 1];
  if (count === 4) return [[6, 6, 6, 6], 2];
  if (count <= 3) return [Array(count).fill(12 / Math.max(count, 1)), 1];
  const out = Array(count).fill(4);
  if (count % 3 === 2) { out[count - 1] = 6; out[count - 2] = 6; }
  if (count % 3 === 1) out[count - 1] = 12;
  return [out, Math.ceil(count / 3)];
}

// The figures, the page tabs, then the page's panels filling the rest of the window (a phone stacks them)
function Board({ data, keys, tabs, wide, dim, onOperator }) {
  const lists = activityPanels(data, onOperator);
  const [spans, rows] = layout(keys);
  let boardStyle = s.boardPhone;
  if (wide) boardStyle = { ...s.board, gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))` };
  let opacity = 1;
  if (dim) opacity = 0.5;

  const panel = (key, span) => {
    const common = { data, wide, span, onOperator };
    if (key === "chart") return <ProductionPanel key={key} data={data} wide={wide} span={span} />;
    if (key === "top") return <TopPanel key={key} {...common} />;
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
      {tabs && <div style={s.tabs}>{tabs}</div>}
      <div style={{ ...boardStyle, opacity }}>
        {keys.map((key, i) => panel(key, spans[i]))}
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

const s = {
  page: { width: "100%", display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  // a desktop: the window's height, the panels taking what the header and figures leave
  pageFit: { flex: 1, minHeight: 0 },
  tabs: { flex: "none" },
  search: { display: "flex", alignItems: "center", gap: 6, width: 300, maxWidth: "100%" },
  menuWrap: { position: "relative", display: "inline-flex" },
  menu: { position: "absolute", top: "calc(100% + 4px)", right: 0, zIndex: 40, padding: 8, display: "grid",
          gridTemplateColumns: "repeat(2, max-content)", gap: "2px 16px", background: C.surface,
          border: `1px solid ${C.line}`, borderRadius: R.control, boxShadow: C.shadowFloat },
  menuItem: { display: "flex", alignItems: "center", gap: 8, padding: "5px 4px", fontSize: 13, color: C.textSoft,
              whiteSpace: "nowrap", cursor: "pointer" },
  figures: { flex: "none", transition: "opacity 120ms" },
  board: { flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "repeat(12, minmax(0, 1fr))", gap: 12,
           transition: "opacity 120ms" },
  boardPhone: { display: "flex", flexDirection: "column", gap: 12, transition: "opacity 120ms" }
};
