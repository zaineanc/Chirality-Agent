import React, { useEffect, useState } from "react";
import { PROVINCES } from "../constants/provinces";
import { Filter } from "../components/layout/FilterBar";
import SearchBox from "../components/common/SearchBox";
import PageHeader from "../components/common/PageHeader";
import Chips from "../components/common/Chips";
import InfoTip from "../components/common/InfoTip";
import { ViewFrame } from "../components/layout/Frame";
import StatTiles from "../components/charts/StatTiles";
import { fileName } from "../components/tables/DataTable";
import { monthLabel } from "../components/charts/TimeSeriesChart";
import { whole } from "../utils/units";
import RankedTable, { OperatorName, saveTable } from "../components/areas/RankedTable";
import { PanelHead, panelStyle } from "../components/areas/AreaDetail";
import SearchSelect from "../components/benchmark/SearchSelect";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import useSiteOperator, { shownIn } from "../hooks/useSiteOperator";
import OperatorSelect from "../components/common/OperatorSelect";
import { RATES, rateUnit, daysIn } from "../utils/rate";
import { getWellRankings } from "../api/client";
import usePublicCompanies from "../hooks/usePublicCompanies";
import { kindMatches } from "../components/common/PublicTag";
import { C, ui, styleIf, tint } from "../styles/theme";

// Well Rankings (user, 2026-12-04): every producing well across operators ranked by its 12-month average rate (the
// map's Rate filter; GET /industry/well-rankings, built on the map cache), within the province, formation and field
// picked (each list cascades from the one before; only values with producing wells). The search keeps each well's
// place in the full ranking. A row opens the well on the map. One screen on a desktop (the table scrolls inside).
const SEARCH_WAIT_MS = 300;    // the search waits for a pause in typing
const PROVINCE_ORDER = ["AB", "BC", "SK"];
const ALL = "";                // the Formation / Field "every one" choice

const KINDS = [["all", "All"], ["public", "Public"], ["private", "Private"]];

export default function WellRankingsPage({ status, dataVersion, onOperator, onShowOnMap }) {
  const phone = useMediaQuery("(max-width: 860px)");
  const wide = !phone;
  const [province, setProvince] = useRemembered("atlas.wellRank.province", "All");
  const [rate, setRate] = useRemembered("atlas.wellRank.rate", "day");
  const [formation, setFormation] = useState(ALL);
  const [field, setField] = useState(ALL);
  const [query, setQuery] = useState("");
  const [savedKind, setKind] = useRemembered("atlas.wellRank.kind", "all");
  const listed = usePublicCompanies();
  const [words, setWords] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [operator, setOperator] = useSiteOperator();  // the site's operator (hooks/useSiteOperator.js)
  // not among the province's operators: every operator, still chosen (no data yet: ask with it)
  // (a server from before 2026-12-31 sends no names: no picker)
  const names = data?.names || [];
  let shownOperator = operator;
  if (data) shownOperator = shownIn(names, operator);

  useEffect(() => {
    const wait = setTimeout(() => setWords(query.trim()), SEARCH_WAIT_MS);
    return () => clearTimeout(wait);
  }, [query]);

  useEffect(() => {
    let live = true;
    const params = { q: words };
    if (province !== "All") params.province = province;
    if (formation) params.formation = formation;
    if (field) params.field = field;
    if (shownOperator) params.operator = shownOperator;
    setLoading(true);
    getWellRankings(params)
      .then(d => { if (live) { setData(d); setError(null); } })
      .catch(e => { if (live) setError(e.message); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [province, formation, field, words, shownOperator, dataVersion]);

  // a remembered province, or a formation / field the narrower data no longer has: back to All (no data, no option)
  useEffect(() => {
    if (!data) return;
    const has = (list, value) => list.some(o => o[0] === value);
    if (province !== "All" && !has(data.provinces, province)) setProvince("All");
    if (formation && !has(data.formations, formation)) setFormation(ALL);
    if (field && !has(data.fields, field)) setField(ALL);
  }, [data]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const provinces = PROVINCE_ORDER.filter(p => (data?.provinces || []).some(o => o[0] === p));
  const provinceOptions = [];
  if (provinces.length > 1) provinceOptions.push(["All", "All"]);
  for (const p of provinces) provinceOptions.push([p, PROVINCES[p] || p]);
  const pickProvince = p => {
    setProvince(p);
    setFormation(ALL);
    setField(ALL);
  };
  const pickFormation = f => {
    setFormation(f);
    setField(ALL);
  };

  // Type: only once a listed company is known (no data, no option); the ranked rows narrowed by their operator
  const hasListed = Object.keys(listed).length > 0;
  let kind = "all";
  if (hasListed && KINDS.some(([k]) => k === savedKind)) kind = savedKind;
  let shown = data;
  if (data && kind !== "all") shown = { ...data, rows: data.rows.filter(r => kindMatches(listed, r.operator, kind)) };

  let content = <div style={ui.muted}>Loading…</div>;
  if (error) content = <div style={ui.alert}>{error}</div>;
  else if (data && !data.figures.wells) content = <div style={ui.muted}>No producing wells.</div>;
  else if (data) {
    content = (
      <Board data={shown} rate={rate} wide={wide} both={province === "All" && provinces.length > 1} loading={loading}
        province={province} onOperator={onOperator} onShowOnMap={onShowOnMap} />
    );
  }

  let sub;
  if (data) sub = `12-mo to ${monthLabel(data.latest)}`;
  let pageStyle = s.page;
  if (phone) pageStyle = s.pagePhone;
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Well Rankings" sub={sub}>
        {provinceOptions.length > 1 && (
          <Filter label="Province">
            <Chips label="Province" options={provinceOptions} value={province} onChange={pickProvince} />
          </Filter>
        )}
        {names.length > 0 && (
          <OperatorSelect targets={names.map(name => ({ name }))} value={shownOperator}
            onChange={name => { setOperator(name); setFormation(ALL); setField(ALL); }} all labelClassName="filter-label" />
        )}
        {data && data.formations.length > 0 && (
          <SearchSelect label="Formation" value={formation} onChange={pickFormation} width={200} placeholder="Formation"
            options={[[ALL, "All formations", data.figures.wells], ...data.formations]} />
        )}
        {data && data.fields.length > 0 && (
          <SearchSelect label="Field" value={field} onChange={setField} width={200} placeholder="Field"
            options={[[ALL, "All fields", data.figures.wells], ...data.fields]} />
        )}
        <Filter label="Rate">
          <Chips label="Rate" options={RATES} value={rate} onChange={setRate} />
          <InfoTip label="About the ranking">
            Ranked by the last 12 months' boe ÷ their days (the map's Rate). Latest = each province's last reported month.
            Injection wells (gas storage) are left out.
          </InfoTip>
        </Filter>
        {hasListed && <Filter label="Type"><Chips label="Type" options={KINDS} value={kind} onChange={setKind} /></Filter>}
        <Filter label="Search">
          <SearchBox value={query} onChange={setQuery} placeholder="Well, licence or operator" label="Search wells"
            width={300} />
        </Filter>
      </PageHeader>
      {content}
    </ViewFrame>
  );
}

// The figures and the ranked wells
function Board({ data, rate, wide, both, loading, province, onOperator, onShowOnMap }) {
  const unit = rateUnit(rate);
  const at = r => rateOf(r, rate);
  const top = Math.max(...data.rows.map(at), 1);
  const columns = [
    { key: "well", label: "Well", csv: r => r.label, render: r => <WellName r={r} /> },
    { key: "name", label: "Name", csv: r => r.name, hidden: true },
    { key: "operator", label: "Operator", width: 240, csv: r => r.operator,
      render: r => <OperatorName name={r.operator} target={r.target} onOperator={onOperator} /> },
    { key: "province", label: "Prov.", width: 56, csv: r => r.province, render: r => r.province },
    { key: "formation", optional: true, label: "Formation", width: 150, csv: r => r.formation, render: r => <Soft text={r.formation} /> },
    { key: "field", optional: true, label: "Field", width: 150, csv: r => r.field, render: r => <Soft text={r.field} /> },
    { key: "rate", label: `12-mo ${unit}`, num: true, width: 150, sort: at, csv: r => Math.round(at(r)),
      render: r => <RateBar value={at(r)} top={top} /> },
    { key: "latest", optional: true, label: "Latest", num: true, width: 84, sort: r => latestOf(r, rate), csv: r => roundOrNull(latestOf(r, rate)),
      csvLabel: `Latest (${unit})`, render: r => numOrDash(latestOf(r, rate)) },
    { key: "liquids", optional: true, label: "Liq. %", num: true, width: 64, sort: r => r.liquids, csv: r => r.liquids,
      csvLabel: "Liquids (% of boe)", render: r => numOrDash(r.liquids) },
    { key: "boe12", optional: true, label: "12-mo boe", num: true, width: 100, sort: r => r.boe_12m, csv: r => r.boe_12m,
      render: r => whole(r.boe_12m) },
    { key: "status", label: "Status", csv: r => r.status, hidden: true },
    { key: "lat", label: "Latitude", csv: r => r.lat, hidden: true },
    { key: "lon", label: "Longitude", csv: r => r.lon, hidden: true }
  ];
  let shownColumns = columns.filter(c => !c.hidden);
  if (!both) shownColumns = shownColumns.filter(c => c.key !== "province");
  const f = data.figures;
  const perMonth = rate === "month";
  const tiles = [
    { key: "wells", label: "Wells", value: whole(f.wells), sub: "producing" },
    { key: "total", label: "Prod.", value: whole(scale(f.total, perMonth)), sub: unit },
    { key: "median", label: "P50", value: whole(scale(f.median, perMonth)), sub: `${unit} per well` },
    { key: "top10", label: "Top 10", value: shareText(f.top10_share), sub: "share" }
  ];
  if (data.rows.length && data.rows[0].rank === 1) {
    tiles.splice(3, 0, { key: "best", label: "Top well", value: data.rows[0].name || data.rows[0].label, text: true,
                         sub: `${whole(at(data.rows[0]))} ${unit}` });
  }
  let count = f.wells.toLocaleString();
  if (data.rows.length < f.wells) count = `${data.rows.length.toLocaleString()} of ${count}`;
  const save = () => saveTable(fileName("well-rankings", province, data.latest), columns, data.rows);
  const open = r => onShowOnMap({ targets: [], province: r.province,
                                  pick: { kind: "well", id: r.id, lat: r.lat, lon: r.lon } });
  return (
    <>
      <StatTiles segmented tiles={tiles} />
      <section style={styleIf(s.panel, wide, s.listPanel)} aria-label="Wells" aria-busy={loading}>
        <PanelHead title="Ranking" count={count} onSave={save} />
        {data.rows.length > 0 && (
          <RankedTable key={`${province}|${data.rows.length}|${data.rows[0].id}`} columns={shownColumns} rows={rowsWithKeys(data.rows)}
            onRow={open} rowTitle={r => `Show ${r.label} on the map`} fill={wide} step={stepFor(wide)} />
        )}
        {!data.rows.length && <div style={ui.muted}>No match.</div>}
      </section>
    </>
  );
}

// A well: its name when it has one (BC's), else its label; the label underneath for a named well
function WellName({ r }) {
  if (!r.name) return <span style={s.wellName} title={r.label}>{r.label}</span>;
  return (
    <span style={s.wellCell} title={`${r.name} · ${r.label}`}>
      <span style={s.wellName}>{r.name}</span>
      <span style={s.wellSub}>{r.label}</span>
    </span>
  );
}
// the rate over a bar as long as its part of the best well's
function RateBar({ value, top }) {
  const width = Math.min(100, (Math.max(0, value) / top) * 100);
  return (
    <span style={s.rateCell}>
      <span style={s.track} aria-hidden="true"><span style={{ ...s.bar, width: `${width}%` }} /></span>
      <b style={s.rateNum}>{whole(value)}</b>
    </span>
  );
}
function Soft({ text }) {
  if (!text) return <span style={s.dash}>—</span>;
  return <span style={s.soft} title={text}>{text}</span>;
}

// the row's 12-month rate at the rate shown: avg boe/d, or the 12 months' boe ÷ 12 (boe/mo)
function rateOf(r, rate) {
  if (rate === "month") return r.boe_12m / 12;
  return r.boe_day;
}
// the latest month at the rate shown: its boe/d, or the month's boe
function latestOf(r, rate) {
  if (r.latest == null) return null;
  if (rate === "month") return r.latest * daysIn(r.latest_month);
  return r.latest;
}
// a figure in avg boe/d shown per month: × (365.25 ÷ 12) days
function scale(value, perMonth) {
  if (value == null) return null;
  if (perMonth) return (value * 365.25) / 12;
  return value;
}
function rowsWithKeys(rows) {
  return rows.map(r => ({ ...r, key: r.id }));
}
function shareText(pct) {
  if (pct == null) return "—";
  return `${pct.toFixed(1)}%`;
}
function numOrDash(v) {
  if (v == null) return <span style={s.dash}>—</span>;
  return whole(v);
}
function roundOrNull(v) {
  if (v == null) return null;
  return Math.round(v);
}
function stepFor(wide) {
  if (wide) return 200;
  return 30;
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%", display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  panel: panelStyle,
  listPanel: { flex: 1, minHeight: 0 },
  wellCell: { display: "flex", flexDirection: "column", minWidth: 0, lineHeight: 1.25 },
  wellName: { fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  wellSub: { fontSize: 11.5, color: C.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  soft: { color: C.textSoft, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", display: "block" },
  rateCell: { display: "inline-flex", alignItems: "center", gap: 8, justifyContent: "flex-end" },
  rateNum: { fontWeight: 600, minWidth: 48, textAlign: "right" },
  track: { display: "inline-block", width: 56, height: 6, borderRadius: 3, background: C.raised, overflow: "hidden" },
  bar: { display: "block", height: "100%", background: tint(C.subject, 75), borderRadius: 3 },
  dash: { color: C.muted }
};
