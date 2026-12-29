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
import { compact, whole } from "../utils/units";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import { getIndustryWater } from "../api/client";
import { C, ui, styleIf } from "../styles/theme";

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

const PAGES = [["sources", "Sources"], ["efficiency", "Efficiency"], ["sharing", "Sharing"], ["permits", "Permits"],
               ["movements", "Movements"]];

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
    sources: data.sources.length > 0 || data.operators.length > 0,
    efficiency: Boolean(data.efficiency?.by_year?.length),
    sharing: Boolean(data.sharing?.rows?.length || data.suppliers.length || data.nearby?.rows?.length),
    permits: Boolean(data.permits?.rows?.length),
    movements: Boolean(data.movements || data.disposal)
  };
  return PAGES.filter(([key]) => has[key]);
}

export default function WaterPage({ status, dataVersion }) {
  const phone = useMediaQuery(PHONE);
  const wide = !phone;
  const [province, setProvince] = useRemembered("atlas.water.province", "All");
  const [savedPage, setPage] = useRemembered("atlas.water.page", "sources");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [provinces, setProvinces] = useState(null);
  let shownProvince = province;
  if (provinces && !provinces.includes(province)) shownProvince = "All";

  useEffect(() => {
    let live = true;
    setError(null);
    const params = {};
    if (shownProvince !== "All") params.province = shownProvince;
    getIndustryWater(params)
      .then(d => {
        if (!live) return;
        setData(d);
        setProvinces(d.provinces);
      })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [shownProvince, dataVersion]);

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const provinceOptions = [];
  if (provinces && provinces.length > 1) provinceOptions.push(["All", "All"]);
  (provinces || []).forEach(p => provinceOptions.push([p, p]));

  let pages = [];
  if (data) pages = pagesOf(data);
  let page = savedPage;
  if (pages.length && !pages.some(([key]) => key === page)) page = pages[0][0];

  let content = <div style={ui.muted}>Loading…</div>;
  if (error) content = <div style={ui.alert}>{error}</div>;
  else if (data && !pages.length) content = <div style={ui.muted}>No frac water filed.</div>;
  else if (data) content = <Board data={data} page={page} wide={wide} province={shownProvince} />;

  let sub;
  if (data?.figures) sub = `to ${data.figures.end}`;
  return (
    <ViewFrame full style={styleIf(s.pagePhone, wide, s.page)}>
      <PageHeader band title="Water" sub={sub}>
        {provinceOptions.length > 1 && (
          <Chips label="Province" options={provinceOptions} value={shownProvince} onChange={setProvince} />
        )}
        {pages.length > 1 && <Chips compact label="Page" options={pages} value={page} onChange={setPage} />}
        <InfoTip label="About water">
          Frac water as filed: AER disclosures and water sources (AB), BCER frac treatments (BC; the saline / non-saline
          split filed since 2024, earlier jobs by base fluid). Haul: straight line from the filed source to the well
          (AB). Figures: the 12 months to the latest filing; tables: since the start of the window. Sharing: different
          operators' jobs within 5 km and 30 days. Nearby: produced water within 10 km in the last 12 months.
          Permits: BC short-term water use permits in force, against the BC frac water filed (other supply: saline
          wells, licences, reuse). Movements: Petrinex deliveries (each counted once, by its deliverer). Disposal: AER
          active disposal wells by Directive 051 class.
        </InfoTip>
      </PageHeader>
      {content}
    </ViewFrame>
  );
}

function Board({ data, page, wide, province }) {
  const f = data.figures;
  const tiles = [];
  if (f) {
    tiles.push({ key: "water", label: "Water", value: compact(f.water_m3), sub: "m³, 12 mo" });
    tiles.push({ key: "jobs", label: "Jobs", value: whole(f.jobs), sub: "12 mo" });
    if (f.reused_pct !== null) tiles.push({ key: "reused", label: "Reused", value: pct(f.reused_pct), sub: "of water" });
    if (f.saline_pct !== null) tiles.push({ key: "saline", label: "Saline", value: pct(f.saline_pct), sub: "of water" });
    if (f.haul_km !== null) tiles.push({ key: "haul", label: "Haul", value: km(f.haul_km), sub: "P50, by m³" });
  }
  const props = { data, wide, province };
  let body = <SourcesPage {...props} />;
  if (page === "efficiency") body = <EfficiencyPage {...props} />;
  if (page === "sharing") body = <SharingPage {...props} />;
  if (page === "permits") body = <PermitsPage {...props} />;
  if (page === "movements") body = <MovementsPage {...props} />;
  return (
    <>
      {tiles.length > 0 && <div style={s.figures}><StatTiles segmented tiles={tiles} /></div>}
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
function Panel({ title, count, onSave, wide, grow = 1, children }) {
  let style = s.panel;
  if (wide) style = { ...s.panel, ...s.panelFill, flexGrow: grow };
  return (
    <section style={style} aria-label={title}>
      <PanelHead title={title} count={count} onSave={onSave} />
      {children}
    </section>
  );
}

// A number column blank in every row (BC files no haul or reuse) is left out
function Table({ columns, rows, wide }) {
  let step = 20;
  if (wide) step = 200;
  const shown = columns.filter(c => !c.num || rows.some(r => c.csv(r) !== null && c.csv(r) !== undefined));
  return <RankedTable columns={shown} rows={rows} fill={wide} step={step} />;
}

function since(data) {
  return `since ${data.window_start.slice(0, 4)}`;
}

// ── Sources ─────────────────────────────────────────────────────────────────────────────────────────────────────

function SourcesPage({ data, wide, province }) {
  const items = data.sources.map(x => ({ key: x.kind, label: kindLabel(x.kind), value: x.water_m3, share: x.share }));
  const years = [...data.by_year].reverse().map(y => ({ ...y, key: y.year }));
  const yearColumns = [
    { key: "year", label: "Year", width: 60, csv: y => y.year, render: y => <span style={s.strong}>{y.year}</span> },
    { key: "water", label: "Water (m³)", num: true, sort: y => y.water_m3, csv: y => y.water_m3, render: y => whole(y.water_m3) },
    { key: "reused", label: "Reused", num: true, width: 72, sort: y => y.reused_pct, csv: y => y.reused_pct,
      csvLabel: "Reused (%)", render: y => dash(y.reused_pct, pct) },
    { key: "saline", label: "Saline", num: true, width: 72, sort: y => y.saline_pct, csv: y => y.saline_pct,
      csvLabel: "Saline (%)", render: y => dash(y.saline_pct, pct) },
    { key: "haul", label: "Haul P50", num: true, width: 84, sort: y => y.haul_km, csv: y => y.haul_km,
      csvLabel: "Haul P50 (km)", render: y => dash(y.haul_km, km) }
  ];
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
        <Panel title="Years" count={`${years.length}`} wide={wide}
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

const s = {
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
  muted: { color: C.muted }
};
