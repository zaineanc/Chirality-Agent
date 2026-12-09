import React, { useEffect, useMemo, useState } from "react";
import { Search } from "lucide-react";
import PageHeader from "../components/common/PageHeader";
import InfoTip from "../components/common/InfoTip";
import Icon from "../components/common/Icon";
import { ViewFrame } from "../components/layout/Frame";
import StatTiles from "../components/data/StatTiles";
import Sparkline from "../components/data/Sparkline";
import { fileName } from "../components/data/DataTable";
import { monthLabel } from "../components/data/TimeSeriesChart";
import { whole, pctChange } from "../components/data/units";
import RankedTable, { ChangeText, ShareBar, OperatorName, saveTable } from "../components/areas/RankedTable";
import AreaDetail, { PanelHead, panelStyle } from "../components/areas/AreaDetail";
import { atRate } from "../components/areas/areaRates";
import { rankOperators, OperatorList, OperatorAreas } from "../components/areas/OperatorBoard";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import { rateUnit } from "../utils/rate";
import { getIndustryAreas } from "../api/client";
import { C, R, ui, styleIf } from "../styles/theme";

// Areas: every area (Petrinex field, SK pool, BC area, else township) ranked across operators by each province's own
// latest month (GET /industry/areas: operator names once, rows as arrays), with a 24-month sparkline, MoM, YoY, share,
// the operators producing and the largest of them, and the facilities reporting. A row opens the area in the same
// frame (components/areas/AreaDetail.js). By Operators: the operators ranked by the areas they produce from
// (components/areas/OperatorBoard.js); a row opens its areas. One screen on a wide window (App's fixed pages); a phone
// stacks and scrolls.
const RATES = [["day", "Daily"], ["month", "Monthly"]];
const VIEWS = [["areas", "Areas"], ["operators", "Operators"]];
const PROVINCE_ORDER = ["AB", "BC", "SK"];
const PHONE = "(max-width: 860px)";
const TOP_AREAS = 5;  // the figures' top-5 share

export default function AreasPage({ status, dataVersion, onOperator, onShowOnMap }) {
  const phone = useMediaQuery(PHONE);
  const wide = !phone;
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [province, setProvince] = useRemembered("atlas.areas.province", "All");
  const [rate, setRate] = useRemembered("atlas.areas.rate", "day");
  const [query, setQuery] = useState("");
  const [by, setBy] = useRemembered("atlas.areas.by", "areas");
  const [open, setOpen] = useState(null);  // { name, province } of the area shown, else the list
  const [openOp, setOpenOp] = useState(null);  // the operator whose areas are shown (Operators view)

  useEffect(() => {
    let live = true;
    setError(null);
    getIndustryAreas()
      .then(d => { if (live) setData(d); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [dataVersion]);

  // the provinces with data, in Atlas's order; a remembered province without data goes back to All
  const provinces = useMemo(() => {
    if (!data) return [];
    return PROVINCE_ORDER.filter(p => data.rows.some(r => r[1] === p));
  }, [data]);
  let shownProvince = province;
  if (!provinces.includes(province)) shownProvince = "All";
  if (provinces.length === 1) shownProvince = provinces[0];

  const stats = useMemo(() => data && rankAreas(data, shownProvince, rate), [data, shownProvince, rate]);
  const unit = rateUnit(rate);
  const both = shownProvince === "All" && provinces.length > 1;

  const opStats = useMemo(() => {
    if (!data || by !== "operators") return null;
    return rankOperators(data, shownProvince, rate);
  }, [data, shownProvince, rate, by]);

  const shown = useMemo(() => matching(stats, query), [stats, query]);
  const shownOps = useMemo(() => matching(opStats, query), [opStats, query]);
  let op = null;
  if (opStats && openOp) op = opStats.list.find(o => o.name === openOp) || null;

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const provinceOptions = [];
  if (provinces.length > 1) provinceOptions.push(["All", "All"]);
  for (const p of provinces) provinceOptions.push([p, p]);

  let content = <div style={ui.muted}>Loading…</div>;
  if (error) content = <div style={ui.alert}>{error}</div>;
  else if (open) {
    content = (
      <AreaDetail area={open} rate={rate} unit={unit} wide={wide} dataVersion={dataVersion} onBack={() => setOpen(null)}
        onOperator={onOperator} onShowOnMap={onShowOnMap} />
    );
  } else if (stats && !stats.list.length) {
    content = <div style={ui.muted}>No production.</div>;
  } else if (op) {
    content = (
      <OperatorAreas op={op} unit={unit} both={both} wide={wide} province={shownProvince} latest={stats.latest}
        onBack={() => setOpenOp(null)} onArea={a => setOpen({ name: a.name, province: a.province })}
        onOperator={onOperator} />
    );
  } else if (opStats) {
    content = (
      <OperatorList stats={opStats} shown={shownOps} unit={unit} both={both} wide={wide} province={shownProvince}
        latest={stats.latest} onOpen={o => setOpenOp(o.name)} onOperator={onOperator} />
    );
  } else if (stats) {
    content = (
      <List stats={stats} shown={shown} unit={unit} both={both} wide={wide} province={shownProvince}
        onOpen={a => setOpen({ name: a.name, province: a.province })} onOperator={onOperator} />
    );
  }

  let pageStyle = s.page;
  if (phone) pageStyle = s.pagePhone;
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Areas" sub={stats && latestText(data, provinces, shownProvince)}>
        {!open && !op && <Chips label="By" options={VIEWS} value={by} onChange={v => { setBy(v); setOpenOp(null); }} />}
        {!open && provinceOptions.length > 1 && (
          <Chips label="Province" options={provinceOptions} value={shownProvince} onChange={setProvince} />
        )}
        <div style={s.rate}>
          <Chips label="Rate" options={RATES} value={rate} onChange={setRate} />
          <InfoTip label="About the rate">Daily = a month's boe ÷ its days. Each province from its own latest month.</InfoTip>
        </div>
        {!open && !op && (
          <label style={s.search}>
            <Icon as={Search} size={14} />
            <input style={s.searchInput} value={query} onChange={e => setQuery(e.target.value)}
              placeholder="Area or operator" aria-label="Search areas or operators" />
          </label>
        )}
      </PageHeader>
      {content}
    </ViewFrame>
  );
}

// "Sep 2026", or each province's latest month when they differ
function latestText(data, provinces, province) {
  const latest = p => data.provinces[p].latest;
  let kept = provinces;
  if (province !== "All") kept = [province];
  if (!kept.length) return undefined;
  if (new Set(kept.map(latest)).size === 1) return monthLabel(latest(kept[0]));
  return kept.map(p => `${p} ${monthLabel(latest(p))}`).join(" · ");
}

// Every area of the province picked (or all) at the rate shown: latest, MoM, YoY, sparkline, share of the total, the
// operators producing (the largest first, with its share), the facilities reporting; ranked by the latest month
function rankAreas(data, province, rate) {
  const f = Object.fromEntries(data.fields.map((name, i) => [name, i]));
  const list = [];
  let total = 0;
  let latest = "";
  for (const r of data.rows) {
    const p = r[f.province];
    if (province !== "All" && p !== province) continue;
    const months = data.provinces[p].months;
    if (data.provinces[p].latest > latest) latest = data.provinces[p].latest;
    const raw = r[f.values];
    const values = raw.map((v, i) => atRate(v, months[i], rate));
    const last = values.length - 1;
    const ids = r[f.operators];
    const boe = r[f.operator_boe];
    const operators = ids.map(i => data.operators[i]);
    let topShare = null;
    if (ids.length && raw[last] > 0) topShare = (boe[0] / raw[last]) * 100;
    const name = r[f.name];
    const area = {
      key: `${name}|${p}`, name, province: p, values, latest: values[last],
      mom: changeOf(values[last], values[last - 1]), yoy: changeOf(values[last], values[last - 12]),
      facilities: r[f.facilities], operators: ids.length, top: operators[0], topTarget: data.targets[ids[0]],
      topShare, search: `${name}\n${operators.join("\n")}`.toLowerCase()
    };
    total += Math.max(0, area.latest);
    list.push(area);
  }
  list.sort((a, b) => b.latest - a.latest || a.name.localeCompare(b.name));
  list.forEach((a, k) => {
    a.rank = k + 1;
    a.share = 0;
    if (total > 0) a.share = (Math.max(0, a.latest) / total) * 100;
  });
  const producing = list.filter(a => a.latest > 0);
  const topFive = producing.slice(0, TOP_AREAS).reduce((t, a) => t + a.share, 0);
  return { list, total, producing: producing.length, topFive, top: producing[0], latest };
}

// the list's rows whose names (area or operator) hold the search text
function matching(stats, query) {
  if (!stats) return [];
  const q = query.trim().toLowerCase();
  if (!q) return stats.list;
  return stats.list.filter(row => row.search.includes(q));
}

function changeOf(a, b) {
  if (a == null || !b) return null;
  return pctChange(a, b);
}

function List({ stats, shown, unit, both, wide, province, onOpen, onOperator }) {
  const topShare = Math.max(...stats.list.map(a => a.share), 1);
  const columns = [
    { key: "name", label: "Area", csv: a => a.name,
      render: a => <span style={s.nameCell} title={a.name}><span style={s.name}>{a.name}</span>{both && <span style={s.prov}>{a.province}</span>}</span> },
    { key: "province", label: "Province", csv: a => a.province, hidden: true },
    { key: "spark", optional: true, label: "24 mo", width: 100, render: a => <Sparkline values={a.values} width={84} height={20} zero={false} /> },
    { key: "rate", label: unit, num: true, width: 100, sort: a => a.latest, csv: a => Math.round(a.latest),
      render: a => whole(a.latest) },
    { key: "mom", optional: true, label: "MoM", num: true, width: 76, sort: a => a.mom, csv: a => roundPct(a.mom), csvLabel: "MoM (%)",
      render: a => <ChangeText pct={a.mom} /> },
    { key: "yoy", label: "YoY", num: true, width: 76, sort: a => a.yoy, csv: a => roundPct(a.yoy), csvLabel: "YoY (%)",
      render: a => <ChangeText pct={a.yoy} /> },
    { key: "share", label: "Share", num: true, width: 120, sort: a => a.share, csv: a => a.share.toFixed(2),
      csvLabel: "Share (%)", render: a => <ShareBar share={a.share} top={topShare} /> },
    { key: "ops", optional: true, label: "Ops", num: true, width: 52, sort: a => a.operators, csv: a => a.operators,
      csvLabel: "Operators", render: a => a.operators || "—" },
    { key: "top", optional: true, label: "Top op.", width: 260, csv: a => a.top, csvLabel: "Top operator",
      render: a => topCell(a, onOperator) },
    { key: "topShare", label: "Top op. share (%)", csv: a => roundPct(a.topShare), hidden: true },
    { key: "fac", optional: true, label: "Fac.", num: true, width: 52, sort: a => a.facilities, csv: a => a.facilities,
      csvLabel: "Facilities", render: a => a.facilities || "—" }
  ];
  const tableColumns = columns.filter(c => !c.hidden);
  let topName = null;
  if (stats.top) topName = stats.top.name;
  const tiles = [
    { key: "areas", label: "Areas", value: whole(stats.producing) },
    { key: "total", label: "Prod.", value: whole(stats.total), sub: unit },
    { key: "top", label: "Top area", value: topName, text: true, sub: topSub(stats.top, both) },
    { key: "five", label: "Top 5", value: `${stats.topFive.toFixed(1)}%`, sub: "share" }
  ];
  let count = stats.list.length.toLocaleString();
  if (shown.length !== stats.list.length) count = `${shown.length.toLocaleString()} of ${count}`;
  const save = () => saveTable(fileName("areas", province, stats.latest), columns, shown);
  return (
    <>
      <StatTiles segmented tiles={tiles} />
      <section style={styleIf(s.panel, wide, s.listPanel)} aria-label="Areas">
        <PanelHead title="Ranking" count={count} onSave={save} />
        {shown.length > 0 && (
          <RankedTable columns={tableColumns} rows={shown} onRow={onOpen} rowTitle={a => `Open ${a.name}`} fill={wide}
            step={stepFor(wide)} />
        )}
        {!shown.length && <div style={ui.muted}>No match.</div>}
      </section>
    </>
  );
}

function stepFor(wide) {
  if (wide) return 200;
  return 30;
}
function roundPct(pct) {
  if (pct == null) return null;
  return pct.toFixed(1);
}
function topSub(a, both) {
  if (!a) return undefined;
  if (both) return `${a.province} · ${a.share.toFixed(1)}%`;
  return `${a.share.toFixed(1)}%`;
}
function topCell(a, onOperator) {
  if (!a.top) return <span style={s.dash}>—</span>;
  let note = null;
  if (a.topShare != null && a.operators > 1) note = `${a.topShare.toFixed(0)}%`;
  return <OperatorName name={a.top} target={a.topTarget} onOperator={onOperator} note={note} />;
}

// A row of toggle buttons, one picked (the Operators page's Chips)
function Chips({ label, options, value, onChange }) {
  return (
    <div style={s.chips} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" onClick={() => onChange(key)} aria-pressed={value === key}
          style={styleIf(s.chip, value === key, s.chipOn)}>{text}</button>
      ))}
    </div>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%", display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  panel: panelStyle,
  listPanel: { flex: 1, minHeight: 0 },
  rate: { display: "flex", alignItems: "center", gap: 6 },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  chip: { ...ui.chip, padding: "4px 11px", flex: "none" },
  chipOn: { ...ui.chipOn, fontWeight: 600 },
  search: { display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", border: `1px solid ${C.line}`,
            borderRadius: R.control, background: C.input, color: C.muted, width: 220, maxWidth: "100%",
            boxSizing: "border-box" },
  searchInput: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "none", color: C.text, fontSize: 13,
                 fontFamily: "inherit" },
  nameCell: { display: "flex", alignItems: "baseline", gap: 6, minWidth: 0 },
  name: { fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  prov: { fontSize: 11, color: C.muted, flex: "none" },
  dash: { color: C.muted }
};
