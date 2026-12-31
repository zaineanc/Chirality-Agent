import React, { useEffect, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import InfoTip from "../components/common/InfoTip";
import { ViewFrame } from "../components/layout/Frame";
import StatTiles from "../components/charts/StatTiles";
import BarList from "../components/charts/BarList";
import { fileName } from "../components/tables/DataTable";
import RankedTable, { saveTable } from "../components/areas/RankedTable";
import { PanelHead, panelStyle } from "../components/areas/AreaDetail";
import Chips from "../components/common/Chips";
import SearchSelect from "../components/benchmark/SearchSelect";
import { Filter } from "../components/layout/FilterBar";
import OperatorSelect from "../components/common/OperatorSelect";
import useSiteOperator, { shownIn } from "../hooks/useSiteOperator";
import { PROVINCES } from "../constants/provinces";
import { compact, whole, BLUE, ORANGE, AQUA } from "../utils/units";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import { getIndustryWater } from "../api/client";
import { C, ui, styleIf } from "../styles/theme";
import Fill from "../components/common/Fill";
import ScatterChart from "../components/charts/ScatterChart";
import ChartLegend from "../components/charts/ChartLegend";
import TimeSeriesChart from "../components/charts/TimeSeriesChart";
import RouteMap from "../components/water/RouteMap";
import WellDisclosure from "../components/water/WellDisclosure";
import WellDetails from "../components/water/WellDetails";
import Button from "../components/common/Button";
import Icon from "../components/common/Icon";
import { MapPin } from "lucide-react";

// Water: frac water by source, haul, reuse and efficiency, operators completing near each other, produced water near
// new completions and water moved between facilities (GET /industry/water; design
// docs/superpowers/specs/2026-12-29-water-design.md). Every number comes from backend/app/pages/water.py. One screen on
// a wide window (App's fixed pages): the figures, then one page of panels (PAGES) at a time; a phone stacks and scrolls.
const PHONE = "(max-width: 860px)";

const KINDS = { fresh_surface: "Surface", fresh_ground: "Groundwater", central: "Central", reused: "Reused",
                wastewater: "Wastewater", municipal: "Municipal", saline: "Saline", fresh: "Fresh", other: "Other" };
// Petrinex facility subtypes on the receiving side of a delivery
const FACILITY_TYPES = { IF: "Injection / disposal", BT: "Battery", GS: "Gathering", GP: "Gas plant", WS: "Water source",
                         PL: "Pipeline", TM: "Terminal", CT: "Custom treating", hidden: "Not shown" };

const WINDOWS = { 1: "1y", 3: "3y", 5: "5y" };
const SOURCES = { fresh: "Fresh", ground: "Ground", saline: "Saline", reused: "Reused" };
const TYPES = [["all", "All"], ["public", "Public"], ["private", "Private"]];

const PAGES = [["operators", "Operators"], ["wells", "Wells"], ["peers", "Peers"], ["sources", "Sources"],
               ["efficiency", "Efficiency"], ["sharing", "Sharing"], ["permits", "Permits"], ["movements", "Movements"],
               ["balance", "Balance"]];

function kindLabel(kind) {
  return KINDS[kind] || kind;
}
function typeLabel(type) {
  return FACILITY_TYPES[type] || type;
}
function dash(value, format) {
  if (value === null || value === undefined) return <span style={s.muted}>—</span>;
  return format(value);
}
const pct = v => `${v.toFixed(1)}%`;
const km = v => `${v.toFixed(1)} km`;
const one = v => v.toFixed(1);

// The pages with something to show (no data, no option)
function pagesOf(data) {
  const has = {
    operators: data.ranking.length > 0,
    wells: data.wells.length > 0,
    peers: Boolean(data.operator),
    sources: data.sources.length > 0 || data.operators.length > 0,
    efficiency: Boolean(data.efficiency?.by_year?.length),
    sharing: Boolean(data.sharing?.rows?.length || data.suppliers.length || data.nearby?.rows?.length),
    permits: Boolean(data.permits?.rows?.length),
    movements: Boolean(data.movements || data.disposal),
    balance: Boolean(data.balance?.areas?.length)
  };
  return PAGES.filter(([key]) => has[key]);
}

export default function WaterPage({ status, dataVersion, onShowOnMap }) {
  const phone = useMediaQuery(PHONE);
  const wide = !phone;
  const [province, setProvince] = useRemembered("atlas.water.province", "All");
  const [savedPage, setPage] = useRemembered("atlas.water.page", "operators");
  const [operator, setOperator] = useSiteOperator();  // the site's operator (hooks/useSiteOperator.js)
  const [years, setYears] = useRemembered("atlas.water.years", 3);
  const [formation, setFormation] = useRemembered("atlas.water.formation", "");
  const [source, setSource] = useRemembered("atlas.water.source", "all");
  const [kind, setKind] = useRemembered("atlas.water.kind", "all");
  const [names, setNames] = useState([]);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [provinces, setProvinces] = useState(null);
  let shownProvince = province;
  if (provinces && !provinces.includes(province)) shownProvince = "All";
  const shownOperator = shownIn(names, operator);  // not ranked here: every operator, still chosen

  useEffect(() => {
    let live = true;
    setError(null);
    const params = {};
    if (shownProvince !== "All") params.province = shownProvince;
    if (shownOperator) params.operator = shownOperator;
    params.years = years;
    if (formation) params.formation = formation;
    if (source !== "all") params.source = source;
    if (kind !== "all") params.kind = kind;
    getIndustryWater(params)
      .then(d => {
        if (!live) return;
        setData(d);
        setProvinces(d.provinces);
        const ranked = d.ranking.map(r => r.name);
        if (ranked.length) setNames(ranked.sort());
      })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [shownProvince, shownOperator, years, formation, source, kind, dataVersion]);

  const pick = name => {
    setOperator(name);
    setPage("peers");
  };

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const provinceOptions = [];
  if (provinces && provinces.length > 1) provinceOptions.push(["All", "All"]);
  (provinces || []).forEach(p => provinceOptions.push([p, PROVINCES[p] || p]));

  let pages = [];
  if (data) pages = pagesOf(data);
  let page = savedPage;
  if (pages.length && !pages.some(([key]) => key === page)) page = pages[0][0];

  let tabs = null;
  if (pages.length > 1) tabs = <Chips compact scroll={phone} label="Page" options={pages} value={page} onChange={setPage} />;
  let content = <div style={ui.muted}>Loading…</div>;
  if (error) content = <div style={ui.alert}>{error}</div>;
  else if (data && !pages.length) content = <div style={ui.muted}>No frac water for these filters.</div>;
  else if (data) content = <Board data={data} page={page} tabs={tabs} wide={wide} province={shownProvince} onOperator={pick}
    onShowOnMap={onShowOnMap} />;

  // the filters offered (no data, no option): decided on the province's whole history by the backend
  const options = data?.options || { formations: [], sources: [], listed: false };
  const sourceOptions = [["all", "All"], ...options.sources.map(k => [k, SOURCES[k] || k])];

  let sub;
  if (data?.figures) sub = `to ${data.figures.end}`;
  return (
    <ViewFrame full style={styleIf(s.pagePhone, wide, s.page)}>
      <PageHeader band title="Water" sub={sub} actions={(
          <InfoTip label="About water">
            Frac water as disclosed: AER disclosures and water sources (AB), BCER frac treatments (BC; the saline / non-saline
            split filed since 2024, earlier jobs by base fluid). Haul: straight line from the filed source to the well
            (AB). Window: the figures and tables cover the last 1, 3 or 5 years of filings, the latest counted in full.
            Formation, Source and Type narrow the water, wells and jobs; Permits, Movements and Disposal take the
            province only. Sharing: different
            operators' jobs within 5 km and 30 days. Nearby: produced water within 10 km in the last 12 months.
            Permits: BC short-term water use permits in force, against the BC frac water filed (other supply: saline
            wells, licences, reuse). Movements: Petrinex deliveries (each counted once, by its deliverer). Disposal: AER
            active disposal wells by Directive 051 class. Operators: company groups with 5+ wells completed in the window; Pctl = share of the groups at or below. Wells: Pctl among the province's wells completed the same
            year. Road: NRN road km to the filed sources, by m³ (AB), plus the straight walk to the nearest road.
            Nearest: road km to the closest point any job drew from in the last 5 years (AB) or a BC water use permit;
            not necessarily open to the operator. Excess = Road − Nearest. boe 12-mo: the first 12 producing months of a
            new well fracked once. Lake / river: CanVec permanent water bodies, straight line.
          </InfoTip>
      )}>
        {names.length > 0 && <OperatorSelect targets={names.map(name => ({ name }))} value={shownOperator}
          onChange={setOperator} all labelClassName="filter-label" />}
        {provinceOptions.length > 1 && (
          <Filter label="Province">
            <Chips label="Province" options={provinceOptions} value={shownProvince} onChange={setProvince} />
          </Filter>
        )}
        <Filter label="Window">
          <Chips label="Window" options={Object.entries(WINDOWS).map(([k, v]) => [Number(k), v])} value={years}
            onChange={setYears} />
        </Filter>
        {(options.formations.length > 0 || formation) && (
          <SearchSelect label="Formation" value={formation} onChange={setFormation} width={200} placeholder="Formation"
            options={[["", "All formations", null], ...options.formations.map(f => [f, f, null])]} />
        )}
        {sourceOptions.length > 2 && (
          <Filter label="Source">
            <Chips label="Source" options={sourceOptions} value={source} onChange={setSource} />
          </Filter>
        )}
        {options.listed && <Filter label="Type"><Chips label="Type" options={TYPES} value={kind} onChange={setKind} /></Filter>}
      </PageHeader>
      {content}
    </ViewFrame>
  );
}

function Board({ data, page, tabs, wide, province, onOperator, onShowOnMap }) {
  const f = data.figures;
  const span = `${data.years} yr`;
  let tiles = [];
  if (data.operator?.figures) tiles = operatorTiles(data.operator.figures, span);
  else if (f) {
    tiles.push({ key: "water", label: "Water", value: compact(f.water_m3), sub: `m³, ${span}` });
    tiles.push({ key: "jobs", label: "Jobs", value: whole(f.jobs), sub: span });
    if (f.reused_pct !== null) tiles.push({ key: "reused", label: "Reused", value: pct(f.reused_pct), sub: "of water" });
    if (f.saline_pct !== null) tiles.push({ key: "saline", label: "Saline", value: pct(f.saline_pct), sub: "of water" });
    if (f.haul_km !== null) tiles.push({ key: "haul", label: "Haul", value: km(f.haul_km), sub: "P50, by m³" });
  }
  const props = { data, wide, province, onOperator, onShowOnMap };
  let body = <SourcesPage {...props} />;
  if (page === "operators") body = <OperatorsPage {...props} />;
  if (page === "wells") body = <WellsPage {...props} />;
  if (page === "peers") body = <PeersPage {...props} />;
  if (page === "efficiency") body = <EfficiencyPage {...props} />;
  if (page === "sharing") body = <SharingPage {...props} />;
  if (page === "permits") body = <PermitsPage {...props} />;
  if (page === "movements") body = <MovementsPage {...props} />;
  if (page === "balance") body = <BalancePage {...props} />;
  return (
    <>
      {tiles.length > 0 && <div style={s.figures}><StatTiles segmented tiles={tiles} /></div>}
      {tabs && <div style={s.tabs}>{tabs}</div>}
      {body}
    </>
  );
}

// Two rows of panels filling the window: `top` side by side, `bottom` under them
function Rows({ wide, top, bottom }) {
  if (!wide) return <div style={s.stack}>{top}{bottom}</div>;
  return (
    <div style={s.rows}>
      <div style={s.row}>{top}</div>
      {bottom && <div style={s.row}>{bottom}</div>}
    </div>
  );
}

// grow: the panel's share of its row's width (1 = an equal share)
function Panel({ title, count, onSave, actions, wide, grow = 1, children }) {
  let style = s.panel;
  if (wide) style = { ...s.panel, ...s.panelFill, flexGrow: grow };
  return (
    <section style={style} aria-label={title}>
      <PanelHead title={title} count={count} onSave={onSave} actions={actions} />
      {children}
    </section>
  );
}

// A number column blank in every row (BC files no haul or reuse) is left out
function Table({ columns, rows, wide, onRow, picked, rowTitle }) {
  let step = 20;
  if (wide) step = 200;
  const shown = columns.filter(c => !c.num || rows.some(r => c.csv(r) !== null && c.csv(r) !== undefined));
  return <RankedTable columns={shown} rows={rows} fill={wide} step={step} onRow={onRow} picked={picked} rowTitle={rowTitle} />;
}

function since(data) {
  return `since ${data.window_start.slice(0, 4)}`;
}

const pctl = v => `Pctl ${whole(v)}`;
const two = v => v.toFixed(2);

function operatorTiles(o, span) {
  const tiles = [{ key: "wells", label: "Wells", value: whole(o.wells), sub: span }];
  if (o.m3_per_well !== null) tiles.push({ key: "m3", label: "m³ / well", value: whole(o.m3_per_well), sub: pctl(o.pctl_m3_per_well) });
  if (o.boe_per_m3 !== null) tiles.push({ key: "boe", label: "boe / m³", value: two(o.boe_per_m3), sub: pctl(o.pctl_boe_per_m3) });
  if (o.road_km !== null) tiles.push({ key: "road", label: "Road", value: km(o.road_km), sub: pctl(o.pctl_road_km) });
  if (o.excess_km !== null) tiles.push({ key: "excess", label: "Excess", value: km(o.excess_km), sub: pctl(o.pctl_excess_km) });
  if (o.excess_m3_km !== null) {
    tiles.push({ key: "xmk", label: "Excess m³·km", value: compact(o.excess_m3_km), sub: pctl(o.pctl_excess_m3_km) });
  }
  if (o.lake_km !== null) tiles.push({ key: "lake", label: "Lake", value: km(o.lake_km), sub: "P50" });
  return tiles;
}

function rankedRows(rows, key) {
  return rows.map((r, i) => ({ ...r, key: key(r), rank: i + 1 }));
}

// ── Operators: company groups ranked, with each figure's percentile among them ─────────────────────────────────

function pctlColumn(key, label, field) {
  return { key, label, num: true, width: 52, sort: r => r[field], csv: r => r[field], csvLabel: `${label} (Pctl)`,
           render: r => dash(r[field], whole), optional: true };
}

function OperatorsPage({ data, wide, province, onOperator }) {
  const chosen = data.operator?.name;
  const rows = rankedRows(data.ranking, r => r.name);
  const columns = [
    { key: "name", label: "Operator", csv: r => r.name, render: r => <span style={s.strong} title={r.name}>{r.name}</span> },
    { key: "wells", label: "Wells", num: true, width: 60, sort: r => r.wells, csv: r => r.wells, render: r => whole(r.wells) },
    { key: "water", label: "Water (m³)", num: true, width: 104, sort: r => r.water_m3, csv: r => r.water_m3,
      render: r => compact(r.water_m3) },
    { key: "per", label: "m³ / well", num: true, width: 84, sort: r => r.m3_per_well, csv: r => r.m3_per_well,
      csvLabel: "P50 m³ per well", render: r => dash(r.m3_per_well, whole) },
    pctlColumn("pper", "Pctl", "pctl_m3_per_well"),
    { key: "boe", label: "boe / m³", num: true, width: 76, sort: r => r.boe_per_m3, csv: r => r.boe_per_m3,
      csvLabel: "P50 boe (12-mo) per m³", render: r => dash(r.boe_per_m3, two) },
    pctlColumn("pboe", "Pctl", "pctl_boe_per_m3"),
    { key: "road", label: "Road", num: true, width: 72, sort: r => r.road_km, csv: r => r.road_km,
      csvLabel: "P50 road haul (km)", render: r => dash(r.road_km, km) },
    { key: "best", label: "Nearest", num: true, width: 76, sort: r => r.best_road_km, csv: r => r.best_road_km,
      csvLabel: "P50 road km to the nearest known source", render: r => dash(r.best_road_km, km), optional: true },
    { key: "excess", label: "Excess", num: true, width: 72, sort: r => r.excess_km, csv: r => r.excess_km,
      csvLabel: "P50 excess haul (km)", render: r => dash(r.excess_km, km) },
    { key: "m3km", label: "m³·km", num: true, width: 84, sort: r => r.m3_km, csv: r => r.m3_km,
      render: r => dash(r.m3_km, compact), optional: true },
    { key: "lake", label: "Lake", num: true, width: 68, sort: r => r.lake_km, csv: r => r.lake_km,
      csvLabel: "P50 km to a lake", render: r => dash(r.lake_km, km), optional: true }
  ];
  const points = data.ranking.map(r => ({ key: r.name, label: r.name, x: r.m3_per_well, y: r.boe_per_m3,
                                           group: groupOf(r.name, chosen) }));
  const groups = { peer: { color: C.peer, radius: 4 } };
  const legend = [{ key: "peer", label: "Operators", color: C.peer }];
  if (chosen) {
    groups.own = { color: C.subject, radius: 6 };
    legend.unshift({ key: "own", label: chosen, color: C.subject });
  }
  return (
    <Rows wide={wide}
      top={<Panel title="Ranking" count={`${rows.length} · 5+ wells · ${data.years} yr`} wide={wide} grow={1.8}
        onSave={() => saveTable(fileName("water-ranking", province, data.figures?.end), columns, rows)}>
        <Table columns={columns} rows={rows} wide={wide} onRow={r => onOperator(r.name)} picked={chosen}
          rowTitle={r => `${r.name}: against its peers`} />
      </Panel>}
      bottom={points.some(p => p.x && p.y) && (
        <ChartPanel title="Water against production" count="P50 per operator" legend={legend} wide={wide}
          draw={h => (
            <ScatterChart points={points} groups={groups} height={h} xTitle="m³ / well" yTitle="boe 12-mo / m³"
              formatY={two} onPoint={p => onOperator(p.key)} picked={chosen} />
          )} />
      )} />
  );
}

function groupOf(name, chosen) {
  if (name === chosen) return "own";
  return "peer";
}

// ── Wells: each frac well's water, haul and production, with its haul on a map ─────────────────────────────────

function WellsPage({ data, wide, province, onShowOnMap }) {
  const [picked, setPicked] = useState(null);
  const [view, setView] = useRemembered("atlas.water.wellView", "haul");  // the picked well's Haul map or Disclosure
  const [details, setDetails] = useState(null);  // the map id of the well whose details window is open
  const one = Boolean(data.operator);
  const rows = rankedRows(data.wells, w => w.id);
  let well = rows.find(w => w.key === picked);
  if (!well) well = rows[0];
  const columns = [
    { key: "id", label: "Well", width: 112, csv: w => w.id, render: w => <span style={s.strong}>{w.id}</span> },
    { key: "op", label: "Operator", csv: w => w.operator, render: w => <span title={w.operator}>{w.operator}</span>,
      hidden: one },
    { key: "date", label: "Disclosed", width: 112, csv: w => w.last_date, render: w => w.last_date, optional: true },
    { key: "form", label: "Formation", width: 120, csv: w => w.formation, render: w => dash(w.formation, x => x),
      optional: true },
    { key: "water", label: "Water (m³)", num: true, width: 96, sort: w => w.water_m3, csv: w => w.water_m3,
      render: w => whole(w.water_m3) },
    { key: "stage", label: "m³ / stage", num: true, width: 84, sort: w => w.m3_per_stage, csv: w => w.m3_per_stage,
      render: w => dash(w.m3_per_stage, whole), optional: true },
    { key: "boe", label: "boe 12-mo", num: true, width: 88, sort: w => w.boe_12, csv: w => w.boe_12,
      render: w => dash(w.boe_12, whole), optional: true },
    { key: "per", label: "boe / m³", num: true, width: 76, sort: w => w.boe_per_m3, csv: w => w.boe_per_m3,
      render: w => dash(w.boe_per_m3, two) },
    { key: "road", label: "Road", num: true, width: 72, sort: w => w.road_km, csv: w => w.road_km,
      csvLabel: "Road haul (km)", render: w => dash(w.road_km, km) },
    { key: "best", label: "Nearest", num: true, width: 76, sort: w => w.best_road_km, csv: w => w.best_road_km,
      csvLabel: "Road km to the nearest known source", render: w => dash(w.best_road_km, km) },
    { key: "excess", label: "Excess", num: true, width: 72, sort: w => w.excess_km, csv: w => w.excess_km,
      csvLabel: "Excess haul (km)", render: w => dash(w.excess_km, km), optional: true },
    { key: "lake", label: "Lake", num: true, width: 68, sort: w => w.lake_km, csv: w => w.lake_km,
      csvLabel: "Km to a lake", render: w => dash(w.lake_km, km), optional: true },
    { key: "river", label: "River", num: true, width: 68, sort: w => w.river_km, csv: w => w.river_km,
      csvLabel: "Km to a river", render: w => dash(w.river_km, km), optional: true },
    pctlColumn("pw", "Water", "pctl_water"),
    pctlColumn("pb", "boe", "pctl_boe"),
    pctlColumn("ph", "Haul", "pctl_haul")
  ].filter(c => !c.hidden);
  let count = `${whole(rows.length)} · ${data.years} yr`;
  if (one) count = `${count} · longest excess first`;
  else if (rows.length === 500) count = `top 500 by water · ${data.years} yr`;
  let wellTitle = "Well";
  if (well) wellTitle = well.id;
  let wellBody = null;
  if (well && view === "disclosure") wellBody = <WellDisclosure province={well.province} licence={well.licence} />;
  else if (well) wellBody = <RouteMap province={well.province} licence={well.licence} wide={wide} />;
  const wellActions = (
    <>
      <Chips compact label="Well view" options={WELL_VIEWS} value={view} onChange={setView} />
      <Button variant="secondary" style={s.detailsButton} onClick={() => setDetails(well.id)}>Details</Button>
      {onShowOnMap && (
        <Button variant="secondary" style={s.detailsButton}
          onClick={() => onShowOnMap({ targets: [], province: well.province,
                                       pick: { kind: "well", id: well.id, lat: well.lat, lon: well.lon } })}>
          <Icon as={MapPin} />Map
        </Button>
      )}
    </>
  );
  return (
    <Rows wide={wide}
      top={<>
        <Panel title="Wells" count={count} wide={wide} grow={1.7}
          onSave={() => saveTable(fileName("water-wells", province, data.figures?.end), columns, rows)}>
          <Table columns={columns} rows={rows} wide={wide} onRow={w => setPicked(w.key)} picked={well?.key} />
        </Panel>
        {well && <Panel title={wellTitle} wide={wide} actions={wellActions}>{wellBody}</Panel>}
        {details && <WellDetails id={details} onClose={() => setDetails(null)} />}
      </>} />
  );
}

// ── Peers: one company group against the others, by year and well by well ──────────────────────────────────────

function PeersPage({ data, wide }) {
  const o = data.operator;
  const years = o.by_year.map(y => y.year);
  const legend = [{ key: "own", label: o.name, color: C.subject }, { key: "peer", label: "Peers", color: C.peer }];
  const line = field => [
    { key: "own", label: o.name, color: C.subject, values: o.by_year.map(y => y[field]) },
    { key: "peer", label: "Peers P50", color: C.peer, values: o.by_year.map(y => y[`peer_${field}`]) }
  ];
  const lines = (field, yTitle, format) => h => (
    <TimeSeriesChart months={years} series={line(field)} unit={yTitle} formatValue={format} formatEnd={format}
      xTitle="Year" yTitle={yTitle} height={h} />
  );
  const points = o.scatter.map(p => ({ key: p.id, label: p.id, x: p.x, y: p.y, group: p.group }));
  const groups = { peer: { color: C.peer, radius: 3 }, own: { color: C.subject, radius: 4 } };
  const panels = [
    <ChartPanel key="m3" title="m³ / well" count="P50 by year" legend={legend} wide={wide}
      draw={lines("m3_per_well", "m³ / well", whole)} />,
    <ChartPanel key="boe" title="boe / m³" count="P50 by year" legend={legend} wide={wide}
      draw={lines("boe_per_m3", "boe / m³", two)} />
  ];
  if (o.by_year.some(y => y.road_km !== null)) {
    panels.push(<ChartPanel key="road" title="Road haul" count="P50 by year" legend={legend} wide={wide}
      draw={lines("road_km", "km", one)} />);
  }
  if (o.scatter.length > 0) {
    panels.push(<ChartPanel key="wells" title="Wells" count={`each well, ${data.years} yr`} legend={legend} wide={wide}
      draw={h => <ScatterChart points={points} groups={groups} height={h} xTitle="Water (m³)" yTitle="boe 12-mo" />} />);
  }
  return <Rows wide={wide} top={<>{panels.slice(0, 2)}</>} bottom={panels.length > 2 && <>{panels.slice(2)}</>} />;
}

// A chart's panel: its legend row, then the chart filling the rest (every chart on the page the same way)
function ChartPanel({ title, count, legend, wide, draw }) {
  return (
    <Panel title={title} count={count} wide={wide}>
      <ChartLegend items={legend} />
      <Fill fixed={!wide} draw={draw} />
    </Panel>
  );
}

// ── Sources ─────────────────────────────────────────────────────────────────────────────────────────────────────

function SourcesPage({ data, wide, province }) {
  const items = data.sources.map(x => ({ key: x.kind, label: kindLabel(x.kind), value: x.water_m3, share: x.share }));
  // the chosen operator's years beside the industry's shares, else the industry's
  const industry = Object.fromEntries(data.by_year.map(y => [y.year, y]));
  const chosen = data.operator?.name;
  let yearRows = data.by_year;
  if (chosen && data.operator_years.length) yearRows = data.operator_years;
  const years = [...yearRows].reverse().map(y => ({ ...y, key: y.year, all: industry[y.year] || {} }));
  const versus = Boolean(chosen && data.operator_years.length);
  const yearColumns = [
    { key: "year", label: "Year", width: 60, csv: y => y.year, render: y => <span style={s.strong}>{y.year}</span> },
    { key: "water", label: "Water (m³)", num: true, sort: y => y.water_m3, csv: y => y.water_m3, render: y => whole(y.water_m3) },
    { key: "reused", label: "Reused", num: true, width: 72, sort: y => y.reused_pct, csv: y => y.reused_pct,
      csvLabel: "Reused (%)", render: y => dash(y.reused_pct, pct) },
    { key: "saline", label: "Saline", num: true, width: 72, sort: y => y.saline_pct, csv: y => y.saline_pct,
      csvLabel: "Saline (%)", render: y => dash(y.saline_pct, pct) },
    { key: "haul", label: "Haul P50", num: true, width: 84, sort: y => y.haul_km, csv: y => y.haul_km,
      csvLabel: "Haul P50 (km)", render: y => dash(y.haul_km, km) },
    { key: "areused", label: "All reused", num: true, width: 84, sort: y => y.all.reused_pct, csv: y => y.all.reused_pct,
      csvLabel: "Every operator: reused (%)", render: y => dash(y.all.reused_pct, pct), hidden: !versus, optional: true },
    { key: "asaline", label: "All saline", num: true, width: 84, sort: y => y.all.saline_pct, csv: y => y.all.saline_pct,
      csvLabel: "Every operator: saline (%)", render: y => dash(y.all.saline_pct, pct), hidden: !versus, optional: true }
  ].filter(c => !c.hidden);
  let yearTitle = "Years";
  if (versus) yearTitle = `Years · ${chosen}`;
  const operators = data.operators.map(o => ({ ...o, key: o.name }));
  const opColumns = [
    { key: "name", label: "Operator", csv: o => o.name, render: o => <span style={s.strong} title={o.name}>{o.name}</span> },
    { key: "prov", label: "Prov.", width: 64, csv: o => o.provinces.join(" "), render: o => o.provinces.join(" "),
      optional: true },
    { key: "water", label: "Water (m³)", num: true, width: 110, sort: o => o.water_m3, csv: o => o.water_m3,
      render: o => whole(o.water_m3) },
    { key: "reused", label: "Reused", num: true, width: 72, sort: o => o.reused_pct, csv: o => o.reused_pct,
      csvLabel: "Reused (%)", render: o => dash(o.reused_pct, pct) },
    { key: "saline", label: "Saline", num: true, width: 72, sort: o => o.saline_pct, csv: o => o.saline_pct,
      csvLabel: "Saline (%)", render: o => dash(o.saline_pct, pct) },
    { key: "haul", label: "Haul P50", num: true, width: 84, sort: o => o.haul_km, csv: o => o.haul_km,
      csvLabel: "Haul P50 (km)", render: o => dash(o.haul_km, km) },
    { key: "m3km", label: "m³·km", num: true, width: 100, sort: o => o.m3_km, csv: o => o.m3_km, optional: true,
      render: o => dash(o.m3_km, compact) }
  ];
  const end = data.figures?.end;
  return (
    <Rows wide={wide}
      top={<>
        <Panel title="Sources" count={since(data)} wide={wide}>
          <div style={s.scroll}><BarList items={items} formatValue={whole} unit="m³" shareOf="of water" /></div>
        </Panel>
        <Panel title={yearTitle} count={`${years.length}`} wide={wide}
          onSave={() => saveTable(fileName("water-years", province, end), yearColumns, years)}>
          <Table columns={yearColumns} rows={years} wide={wide} />
        </Panel>
      </>}
      bottom={operators.length > 0 && (
        <Panel title="Operators" count={`${operators.length} · ${since(data)}`} wide={wide}
          onSave={() => saveTable(fileName("water-operators", province, end), opColumns, operators)}>
          <Table columns={opColumns} rows={operators} wide={wide} />
        </Panel>
      )} />
  );
}

// ── Efficiency (BC: frac water against the first 12 producing months) ─────────────────────────────────────────

function EfficiencyPage({ data, wide, province }) {
  const e = data.efficiency;
  const years = [...e.by_year].reverse().map(y => ({ ...y, key: y.year }));
  const yearColumns = [
    { key: "year", label: "First prod.", width: 84, csv: y => y.year, render: y => <span style={s.strong}>{y.year}</span> },
    { key: "wells", label: "Wells", num: true, width: 64, sort: y => y.wells, csv: y => y.wells, render: y => whole(y.wells) },
    { key: "water", label: "m³ / well", num: true, sort: y => y.water_m3, csv: y => y.water_m3, csvLabel: "P50 m³ per well",
      render: y => dash(y.water_m3, whole) },
    { key: "stage", label: "m³ / stage", num: true, sort: y => y.m3_per_stage, csv: y => y.m3_per_stage,
      csvLabel: "P50 m³ per stage", render: y => dash(y.m3_per_stage, whole) },
    { key: "boe", label: "boe / m³", num: true, width: 80, sort: y => y.boe_per_m3, csv: y => y.boe_per_m3,
      csvLabel: "P50 boe (12-mo) per m³", render: y => dash(y.boe_per_m3, one) },
    { key: "back", label: "Back 12-mo", num: true, width: 92, sort: y => y.back_pct, csv: y => y.back_pct,
      csvLabel: "P50 water back in 12 mo (%)", render: y => dash(y.back_pct, pct) }
  ];
  const quartiles = e.quartiles.map(q => ({ ...q, key: q.quarter }));
  const qColumns = [
    { key: "q", label: "Water", width: 64, csv: q => q.quarter, render: q => <span style={s.strong}>{q.quarter}</span> },
    { key: "wells", label: "Wells", num: true, width: 64, csv: q => q.wells, render: q => whole(q.wells) },
    { key: "water", label: "m³ / well", num: true, csv: q => q.water_m3, csvLabel: "P50 m³ per well", render: q => whole(q.water_m3) },
    { key: "boe", label: "boe 12-mo", num: true, csv: q => q.boe_12, csvLabel: "P50 boe first 12 mo",
      render: q => dash(q.boe_12, whole) },
    { key: "per", label: "boe / m³", num: true, width: 80, csv: q => q.boe_per_m3, csvLabel: "P50 boe per m³",
      render: q => dash(q.boe_per_m3, one) },
    { key: "back", label: "Back 12-mo", num: true, width: 92, csv: q => q.back_pct, csvLabel: "P50 water back (%)",
      render: q => dash(q.back_pct, pct) }
  ];
  const end = data.figures?.end;
  let quartileTitle = "Quartiles";
  if (e.formation) quartileTitle = `Quartiles · ${e.formation}`;
  return (
    <Rows wide={wide}
      top={<Panel title="By year" count="BC · P50" wide={wide}
        onSave={() => saveTable(fileName("water-efficiency", province, end), yearColumns, years)}>
        <Table columns={yearColumns} rows={years} wide={wide} />
      </Panel>}
      bottom={quartiles.length > 0 && (
        <Panel title={quartileTitle} count="last 5 yr · by water used" wide={wide}
          onSave={() => saveTable(fileName("water-quartiles", province, end), qColumns, quartiles)}>
          <Table columns={qColumns} rows={quartiles} wide={wide} />
        </Panel>
      )} />
  );
}

// ── Sharing: jobs close together, suppliers already shared, produced water nearby ───────────────────────────────

function SharingPage({ data, wide, province }) {
  const sh = data.sharing;
  const end = data.figures?.end;
  const pairs = (sh?.rows || []).map(r => ({ ...r, key: `${r.province}|${r.a}|${r.b}` }));
  const both = province === "All";
  const pairColumns = [
    { key: "a", label: "Operator", csv: r => r.a, render: r => <span style={s.strong} title={r.a}>{r.a}</span> },
    { key: "b", label: "With", csv: r => r.b, render: r => <span title={r.b}>{r.b}</span> },
    { key: "prov", label: "Prov.", width: 52, csv: r => r.province, render: r => r.province, hidden: !both, optional: true },
    { key: "jobs", label: "Jobs", num: true, width: 56, sort: r => r.jobs, csv: r => r.jobs, render: r => whole(r.jobs) },
    { key: "km", label: "km", num: true, width: 56, sort: r => r.km, csv: r => r.km, csvLabel: "Closest (km)",
      render: r => one(r.km) },
    { key: "date", label: "Latest", width: 92, csv: r => r.date, render: r => r.date, optional: true },
    { key: "water", label: "Water (m³)", num: true, width: 100, sort: r => r.water_m3, csv: r => r.water_m3,
      render: r => whole(r.water_m3) }
  ].filter(c => !c.hidden);
  const suppliers = data.suppliers.map(x => ({ ...x, key: x.name }));
  const supplierColumns = [
    { key: "name", label: "Supplier", csv: x => x.name, render: x => <span style={s.strong} title={x.name}>{x.name}</span> },
    { key: "ops", label: "Operators", num: true, width: 84, sort: x => x.operators, csv: x => x.operators,
      render: x => <span title={x.names.join(", ")}>{whole(x.operators)}</span> },
    { key: "water", label: "Water (m³)", num: true, width: 100, sort: x => x.water_m3, csv: x => x.water_m3,
      render: x => whole(x.water_m3) },
    { key: "haul", label: "Haul P50", num: true, width: 84, sort: x => x.haul_km, csv: x => x.haul_km,
      csvLabel: "Haul P50 (km)", render: x => dash(x.haul_km, km), optional: true }
  ];
  const near = data.nearby;
  const nearRows = (near?.rows || []).map(r => ({ ...r, key: r.province, produced: near.produced_12m[r.province] }));
  const nearColumns = [
    { key: "prov", label: "Prov.", width: 56, csv: r => r.province, render: r => <span style={s.strong}>{r.province}</span> },
    { key: "jobs", label: "Jobs", num: true, width: 60, csv: r => r.jobs, render: r => whole(r.jobs) },
    { key: "water", label: "Used (m³)", num: true, csv: r => r.water_m3, render: r => compact(r.water_m3) },
    { key: "near", label: `P50 within ${near?.km} km`, num: true, csv: r => r.nearby_median_m3,
      csvLabel: "P50 produced water nearby (m³)", render: r => compact(r.nearby_median_m3) },
    { key: "covered", label: "Covered", num: true, width: 76, csv: r => r.covered_pct, csvLabel: "Jobs covered (%)",
      render: r => dash(r.covered_pct, pct) },
    { key: "produced", label: "Produced 12-mo", num: true, csv: r => r.produced, csvLabel: "Produced water 12 mo (m³)",
      render: r => dash(r.produced, compact), optional: true }
  ];
  let pairCount;
  if (sh) pairCount = `${whole(sh.paired)} of ${whole(sh.jobs)} jobs · ${sh.km} km, ${sh.days} d`;
  const top = [];
  if (pairs.length) {
    top.push(
      <Panel key="pairs" title="Neighbours" count={pairCount} wide={wide} grow={1.5}
        onSave={() => saveTable(fileName("water-neighbours", province, end), pairColumns, pairs)}>
        <Table columns={pairColumns} rows={pairs} wide={wide} />
      </Panel>
    );
  }
  if (suppliers.length) {
    top.push(
      <Panel key="suppliers" title="Suppliers" count={`2+ operators · ${since(data)}`} wide={wide}
        onSave={() => saveTable(fileName("water-suppliers", province, end), supplierColumns, suppliers)}>
        <Table columns={supplierColumns} rows={suppliers} wide={wide} />
      </Panel>
    );
  }
  let bottom = null;
  if (nearRows.length) {
    bottom = (
      <Panel title="Produced nearby" count="jobs, last 12 mo" wide={wide}
        onSave={() => saveTable(fileName("water-nearby", province, end), nearColumns, nearRows)}>
        <Table columns={nearColumns} rows={nearRows} wide={wide} />
      </Panel>
    );
  }
  return <Rows wide={wide} top={<>{top}</>} bottom={bottom} />;
}

function crossCount(m) {
  if (m.cross_pct === null) return `${compact(m.cross_m3)} m³`;
  return `${compact(m.cross_m3)} m³ · ${pct(m.cross_pct)} of deliveries`;
}

// ── Movements: Petrinex water deliveries between facilities ─────────────────────────────────────────────────────

function MovementsPage({ data, wide, province }) {
  const m = data.movements;
  const disposal = <DisposalPanel data={data} wide={wide} province={province} />;
  if (!m) return <Rows wide={wide} top={data.disposal && disposal} />;
  const items = m.by_type.map(t => ({ key: t.type, label: typeLabel(t.type), value: t.m3, share: t.share }));
  const flows = m.flows.map((r, i) => ({ ...r, key: `${i}` }));
  const flowColumns = [
    { key: "from", label: "From", csv: r => r.from, render: r => <span style={s.strong} title={r.from}>{r.from}</span> },
    { key: "to", label: "To", csv: r => r.to, render: r => <span title={r.to}>{r.to}</span> },
    { key: "type", label: "Into", width: 130, csv: r => r.type, render: r => typeLabel(r.type), optional: true },
    { key: "fac", label: "Facilities", num: true, width: 80, sort: r => r.facilities, csv: r => r.facilities,
      render: r => whole(r.facilities), optional: true },
    { key: "m3", label: "Water (m³)", num: true, width: 110, sort: r => r.m3, csv: r => r.m3, render: r => whole(r.m3) }
  ];
  const sources = m.sources.map(r => ({ ...r, key: r.name }));
  const sourceColumns = [
    { key: "name", label: "Operator", csv: r => r.name, render: r => <span style={s.strong} title={r.name}>{r.name}</span> },
    { key: "m3", label: "Received (m³)", num: true, width: 120, sort: r => r.m3, csv: r => r.m3, render: r => whole(r.m3) }
  ];
  const period = `${m.start} to ${m.end}`;
  return (
    <Rows wide={wide}
      top={<>
        <Panel title="Delivered to" count={`${compact(m.delivered_m3)} m³ · ${period}`} wide={wide}>
          <div style={s.scroll}><BarList items={items} formatValue={whole} unit="m³" shareOf="of deliveries" /></div>
        </Panel>
        {sources.length > 0 && (
          <Panel title="From water sources" count={period} wide={wide}
            onSave={() => saveTable(fileName("water-source-receipts", province, m.end), sourceColumns, sources)}>
            <Table columns={sourceColumns} rows={sources} wide={wide} />
          </Panel>
        )}
      </>}
      bottom={<>
        {flows.length > 0 && (
          <Panel title="Between companies" count={crossCount(m)} wide={wide} grow={1.6}
            onSave={() => saveTable(fileName("water-flows", province, m.end), flowColumns, flows)}>
            <Table columns={flowColumns} rows={flows} wide={wide} />
          </Panel>
        )}
        {data.disposal && disposal}
      </>} />
  );
}

// ── Balance: water used, produced, disposed and injected by area (playbook use case 2) ─────────────────────────

const BALANCE_SERIES = [["demand", "Frac", BLUE], ["produced", "Produced", AQUA], ["disposal", "Disposal", ORANGE],
                        ["injected", "Injected", "var(--series-4)"]];
const millions = v => {
  if (v >= 1e6) return `${Math.round(v / 1e6)}M`;
  return compact(v);
};
const m3 = v => {
  if (v === 0) return "0";
  return compact(v);
};

function BalancePage({ data, wide, province }) {
  const b = data.balance;
  const period = `${b.start} to ${b.end} · per yr`;
  const months = b.monthly.map(m => m.month);
  const series = BALANCE_SERIES.map(([key, label, color]) => ({ key, label, color, values: b.monthly.map(m => m[key]) }))
    .filter(line => line.values.some(v => v > 0));
  const legend = series.map(line => ({ key: line.key, label: line.label, color: line.color }));
  const rows = b.areas.map(r => ({ ...r, key: `${r.province}|${r.area}` }));
  const columns = [
    { key: "area", label: "Area", csv: r => r.area, render: r => <span style={s.strong} title={r.area}>{r.area}</span> },
    { key: "prov", label: "Prov", width: 52, csv: r => r.province, render: r => r.province, optional: true },
    { key: "demand", label: "Frac", num: true, width: 92, sort: r => r.demand, csv: r => r.demand,
      csvLabel: "Frac water (m³/yr)", render: r => m3(r.demand) },
    { key: "produced", label: "Produced", num: true, width: 92, sort: r => r.produced, csv: r => r.produced,
      csvLabel: "Produced water (m³/yr)", render: r => m3(r.produced) },
    { key: "disposal", label: "Disposal", num: true, width: 92, sort: r => r.disposal, csv: r => r.disposal,
      csvLabel: "Disposal (m³/yr)", render: r => m3(r.disposal), optional: true },
    { key: "injected", label: "Injected", num: true, width: 92, sort: r => r.injected, csv: r => r.injected,
      csvLabel: "Injected (m³/yr)", render: r => m3(r.injected), optional: true },
    { key: "remainder", label: "Remainder", num: true, width: 96, sort: r => r.remainder, csv: r => r.remainder,
      csvLabel: "Remainder, derived (m³/yr)", render: r => m3(r.remainder), optional: true },
    { key: "surplus", label: "Surplus", num: true, width: 92, sort: r => r.surplus, csv: r => r.surplus,
      csvLabel: "Produced less frac (m³/yr)", render: r => m3(r.surplus) },
    { key: "reused", label: "Reused", num: true, width: 84, sort: r => r.reused, csv: r => r.reused,
      csvLabel: "Reused, filed (m³/yr)", render: r => dash(r.reused, m3), optional: true },
    { key: "extra", label: "Reuse", num: true, width: 84, sort: r => r.extra, csv: r => r.extra,
      csvLabel: "Extra reuse potential, derived (m³/yr)", render: r => m3(r.extra) }
  ];
  const points = b.areas.filter(r => r.demand > 0 && r.produced > 0).map(r => ({
    key: `${r.province}|${r.area}`, label: r.area, x: r.demand, y: r.produced, group: surplusGroup(r) }));
  const groups = { short: { color: ORANGE, radius: 4 }, surplus: { color: AQUA, radius: 4 } };
  const pointLegend = [{ key: "surplus", label: "Surplus", color: AQUA }, { key: "short", label: "Short", color: ORANGE }];
  const t = b.totals;
  const p = b.prices;
  const costs = [
    { key: "disp", label: "Disposal", value: `$${p.disposal}`, sub: `$${p.blended_low}–${p.blended_high} blended / m³` },
    { key: "net", label: "Net", value: `$${p.net_low}–${p.net_high}`, sub: `/ m³ · fresh $${p.fresh} · treat $${p.treatment}` },
    { key: "extra", label: "Reuse", value: compact(t.extra), sub: "m³ / yr" },
    { key: "save", label: "Savings", value: `${millions(t.savings_low)}–${millions(t.savings_high)}`, sub: "$ / yr" }
  ];
  return (
    <Rows wide={wide}
      top={<>
        <ChartPanel title="Balance" count={`${b.start} to ${b.end}`} legend={legend} wide={wide}
          draw={h => <TimeSeriesChart months={months} series={series} unit="m³" formatValue={whole} formatEnd={compact}
            xTitle="Month" yTitle="m³ / mo" height={h} includeZero />} />
        {points.length > 0 && (
          <ChartPanel title="Frac against produced" count="by area · per yr" legend={pointLegend} wide={wide}
            draw={h => <ScatterChart points={points} groups={groups} height={h} xTitle="Frac (m³/yr)"
              yTitle="Produced (m³/yr)" />} />
        )}
      </>}
      bottom={<>
        <Panel title="Areas" count={`${whole(b.area_count)} · ${period}`} wide={wide} grow={2}
          onSave={() => saveTable(fileName("water-balance", province, b.end), columns, rows)}>
          <Table columns={columns} rows={rows} wide={wide} />
        </Panel>
        <Panel title="Cost" count="Assumed" wide={wide}
          actions={<InfoTip label="About the cost">
            Placeholder prices from the Montney playbook, not real costs. Savings per m³ reused = disposal + fresh −
            treatment. Reuse = the smaller of frac and produced water in the same area and window, less what is
            already filed as reused (BC files none). Remainder = produced − disposal − injected. Areas, not causes.
          </InfoTip>}>
          <StatTiles tiles={costs} />
        </Panel>
      </>} />
  );
}

function surplusGroup(r) {
  if (r.produced >= r.demand) return "surplus";
  return "short";
}

// Alberta's active disposal wells by holder (AER list), with the median distance from a recent job to the nearest
function DisposalPanel({ data, wide, province }) {
  const d = data.disposal;
  if (!d) return null;
  const rows = d.rows.map(r => ({ ...r, key: r.name }));
  const columns = [
    { key: "name", label: "Holder", csv: r => r.name, render: r => <span style={s.strong} title={r.name}>{r.name}</span> },
    { key: "wells", label: "Wells", num: true, width: 60, sort: r => r.wells, csv: r => r.wells, render: r => whole(r.wells) },
    { key: "ii", label: "II", num: true, width: 48, sort: r => r.class_ii, csv: r => r.class_ii, csvLabel: "Class II",
      render: r => whole(r.class_ii) },
    { key: "i", label: "I", num: true, width: 44, sort: r => r.class_i, csv: r => r.class_i, csvLabel: "Class I",
      render: r => whole(r.class_i), optional: true },
    { key: "iii", label: "III", num: true, width: 48, sort: r => r.class_iii, csv: r => r.class_iii, csvLabel: "Class III",
      render: r => whole(r.class_iii), optional: true }
  ];
  let count = `${whole(d.wells)} AB`;
  if (d.nearest_km !== null) count = `${whole(d.wells)} AB · ${km(d.nearest_km)} P50 to a job`;
  return (
    <Panel title="Disposal wells" count={count} wide={wide}
      onSave={() => saveTable(fileName("water-disposal-wells", province, data.figures?.end), columns, rows)}>
      <Table columns={columns} rows={rows} wide={wide} />
    </Panel>
  );
}

// ── Permits: BC short-term water use permits in force against the frac water each company used ────────────────

function PermitsPage({ data, wide, province }) {
  const p = data.permits;
  const rows = p.rows.map(r => ({ ...r, key: r.name }));
  const columns = [
    { key: "name", label: "Operator", csv: r => r.name, render: r => <span style={s.strong} title={r.name}>{r.name}</span> },
    { key: "permits", label: "Permits", num: true, width: 72, sort: r => r.permits, csv: r => r.permits,
      render: r => whole(r.permits) },
    { key: "approved", label: "Approved (m³)", num: true, width: 120, sort: r => r.approved_m3, csv: r => r.approved_m3,
      render: r => whole(r.approved_m3) },
    { key: "used", label: "Frac (m³)", num: true, width: 110, sort: r => r.used_m3, csv: r => r.used_m3,
      csvLabel: "Frac water used (m³)", render: r => dash(r.used_m3, whole) },
    { key: "pct", label: "Of approved", num: true, width: 96, sort: r => r.used_pct, csv: r => r.used_pct,
      csvLabel: "Frac water of approved (%)", render: r => dash(r.used_pct, pct) },
    { key: "source", label: "Mostly", width: 150, csv: r => r.source, render: r => r.source, optional: true }
  ];
  return (
    <Rows wide={wide}
      top={<Panel title="Permits" count={`${whole(p.permits)} BC · ${compact(p.approved_m3)} m³ · ${p.start} to ${p.end}`}
        wide={wide} onSave={() => saveTable(fileName("water-permits", province, p.end), columns, rows)}>
        <Table columns={columns} rows={rows} wide={wide} />
      </Panel>} />
  );
}

const WELL_VIEWS = [["haul", "Haul"], ["disclosure", "Disclosure"]];

const s = {
  detailsButton: { padding: "4px 10px" },
  page: { flex: 1, minHeight: 0, width: "100%", display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  figures: { flex: "none" },
  rows: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 },
  row: { flex: "1 1 0", minHeight: 0, display: "flex", gap: 12 },
  stack: { display: "flex", flexDirection: "column", gap: 12 },
  panel: panelStyle,
  panelFill: { flex: "1 1 0", minHeight: 0 },
  scroll: { flex: 1, minHeight: 0, overflowY: "auto" },
  strong: { fontWeight: 600 },
  muted: { color: C.muted },
  tabs: { flex: "none" }
};
