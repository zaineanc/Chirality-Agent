import React from "react";
import { ChevronLeft } from "lucide-react";
import StatTiles from "../charts/StatTiles";
import { fileName } from "../tables/DataTable";
import { whole } from "../../utils/units";
import Icon from "../common/Icon";
import OperatorLogo from "../common/OperatorLogo";
import RankedTable, { ShareBar, OperatorName, saveTable } from "./RankedTable";
import { PanelHead, panelStyle } from "./AreaDetail";
import { atRate } from "./areaRates";
import { C, styleIf, ui } from "../../styles/theme";

// The Areas page's Operators view (user, 2026-12-04: "a leaderboard of operators by areas they operate across all
// provinces"), from the same GET /industry/areas answer: every area's operators producing in its province's latest
// month, with their boe. Each operator: the areas it produces from, its provinces, the areas it leads (largest
// producer), its production summed over them (each province at its own latest month) and its largest area. Ranked by
// areas, then production. A row opens the operator's areas (OperatorAreas), each a click from its area.
const PROVINCE_ORDER = ["AB", "BC", "SK"];

// Every operator of the province picked (or all) at the rate shown, ranked by areas then production
export function rankOperators(data, province, rate) {
  const f = Object.fromEntries(data.fields.map((name, i) => [name, i]));
  const byId = new Map();
  for (const r of data.rows) {
    const p = r[f.province];
    if (province !== "All" && p !== province) continue;
    const latest = data.provinces[p].latest;
    const values = r[f.values];
    const areaRate = atRate(values[values.length - 1], latest, rate);
    const ids = r[f.operators];
    const boe = r[f.operator_boe];
    ids.forEach((id, k) => {
      if (!byId.has(id)) {
        byId.set(id, { id, name: data.operators[id], target: data.targets[id], areas: [], provinces: new Set(),
                       leads: 0, latest: 0 });
      }
      const op = byId.get(id);
      const own = atRate(boe[k], latest, rate);
      let shareOfArea = null;
      if (areaRate > 0) shareOfArea = (own / areaRate) * 100;
      op.areas.push({ key: `${r[f.name]}|${p}`, name: r[f.name], province: p, latest: own, areaLatest: areaRate,
                      shareOfArea, place: k + 1, of: ids.length });
      op.provinces.add(p);
      op.latest += own;
      if (k === 0) op.leads += 1;
    });
  }
  let total = 0;
  const list = [];
  for (const op of byId.values()) {
    op.areas.sort((a, b) => b.latest - a.latest || a.name.localeCompare(b.name));
    op.areas.forEach((a, k) => {
      a.rank = k + 1;
      a.share = 0;
      if (op.latest > 0) a.share = (Math.max(0, a.latest) / op.latest) * 100;
    });
    op.key = op.name;
    op.count = op.areas.length;
    op.provinceList = PROVINCE_ORDER.filter(p => op.provinces.has(p));
    op.top = op.areas[0];
    op.search = `${op.name}\n${op.areas.map(a => a.name).join("\n")}`.toLowerCase();
    total += Math.max(0, op.latest);
    list.push(op);
  }
  list.sort((a, b) => b.count - a.count || b.latest - a.latest || a.name.localeCompare(b.name));
  list.forEach((op, k) => {
    op.rank = k + 1;
    op.share = 0;
    if (total > 0) op.share = (Math.max(0, op.latest) / total) * 100;
  });
  let multi = 0;
  for (const op of list) {
    if (op.provinceList.length > 1) multi += 1;
  }
  return { list, total, multi, top: list[0] };
}

// The leaderboard: figures, then the operators ranked
export function OperatorList({ stats, shown, unit, both, wide, province, latest, onOpen, onOperator }) {
  const topShare = Math.max(...stats.list.map(o => o.share), 1);
  const columns = [
    { key: "name", label: "Operator", csv: o => o.name,
      render: o => <OperatorName name={o.name} target={o.target} onOperator={onOperator} /> },
    { key: "areas", label: "Areas", num: true, width: 72, sort: o => o.count, csv: o => o.count, render: o => whole(o.count) },
    { key: "leads", optional: true, label: "Leads", num: true, width: 72, sort: o => o.leads, csv: o => o.leads,
      csvLabel: "Areas led", render: o => o.leads || "—" },
    { key: "provinces", optional: true, label: "Prov.", width: 96, csv: o => o.provinceList.join(" "), csvLabel: "Provinces",
      render: o => <span style={s.provs}>{o.provinceList.join(" · ")}</span> },
    { key: "rate", label: unit, num: true, width: 110, sort: o => o.latest, csv: o => Math.round(o.latest),
      render: o => whole(o.latest) },
    { key: "share", label: "Share", num: true, width: 120, sort: o => o.share, csv: o => o.share.toFixed(2),
      csvLabel: "Share (%)", render: o => <ShareBar share={o.share} top={topShare} /> },
    { key: "top", optional: true, label: "Top area", width: 240, csv: o => o.top && o.top.name, render: o => topArea(o, both) },
    { key: "topShare", label: "Top area share (%)", csv: o => o.top && o.top.share.toFixed(1), hidden: true }
  ];
  if (!both) {
    const at = columns.findIndex(c => c.key === "provinces");
    columns.splice(at, 1);
  }
  const tableColumns = columns.filter(c => !c.hidden);
  const tiles = [
    { key: "ops", label: "Operators", value: whole(stats.list.length) },
    { key: "top", label: "Most areas", value: stats.top && stats.top.name, text: true,
      sub: stats.top && `${whole(stats.top.count)} areas` },
    { key: "total", label: "Prod.", value: whole(stats.total), sub: unit }
  ];
  if (both) tiles.push({ key: "multi", label: "Multi-prov.", value: whole(stats.multi), sub: "operators" });
  let count = stats.list.length.toLocaleString();
  if (shown.length !== stats.list.length) count = `${shown.length.toLocaleString()} of ${count}`;
  const save = () => saveTable(fileName("area-operators", province, latest), columns, shown);
  return (
    <>
      <StatTiles segmented tiles={tiles} />
      <section style={styleIf(s.panel, wide, s.listPanel)} aria-label="Operators">
        <PanelHead title="Leaderboard" count={count} onSave={save} />
        {shown.length > 0 && (
          <RankedTable columns={tableColumns} rows={shown} onRow={onOpen} rowTitle={o => `${o.name}'s areas`} fill={wide}
            step={stepFor(wide)} />
        )}
        {!shown.length && <div style={ui.muted}>No match.</div>}
      </section>
    </>
  );
}

// One operator's areas: figures, then each area with its own production, its share of the area and its place there
export function OperatorAreas({ op, unit, both, wide, province, latest, onBack, onArea, onOperator }) {
  const columns = [
    { key: "name", label: "Area", csv: a => a.name,
      render: a => <span style={s.nameCell} title={a.name}><span style={s.name}>{a.name}</span>{both && <span style={s.prov}>{a.province}</span>}</span> },
    { key: "province", label: "Province", csv: a => a.province, hidden: true },
    { key: "rate", label: unit, num: true, width: 110, sort: a => a.latest, csv: a => Math.round(a.latest),
      render: a => whole(a.latest) },
    { key: "share", label: "Of op.", num: true, width: 120, sort: a => a.share, csv: a => a.share.toFixed(2),
      csvLabel: "Share of operator (%)", render: a => <ShareBar share={a.share} top={Math.max(op.top?.share || 0, 1)} /> },
    { key: "ofArea", label: "Of area", num: true, width: 84, sort: a => a.shareOfArea, csv: a => pct(a.shareOfArea),
      csvLabel: "Share of area (%)", render: a => pctText(a.shareOfArea) },
    { key: "place", label: "Place", num: true, width: 84, sort: a => -a.place, csv: a => a.place,
      render: a => `${a.place} of ${a.of}` },
    { key: "areaRate", label: "Area", num: true, width: 110, sort: a => a.areaLatest, csv: a => Math.round(a.areaLatest),
      csvLabel: `Area (${unit})`, render: a => whole(a.areaLatest) }
  ];
  const tableColumns = columns.filter(c => !c.hidden);
  const tiles = [
    { key: "areas", label: "Areas", value: whole(op.count) },
    { key: "leads", label: "Leads", value: whole(op.leads), sub: "areas" },
    { key: "total", label: "Prod.", value: whole(op.latest), sub: unit },
    { key: "top", label: "Top area", value: op.top && op.top.name, text: true, sub: op.top && `${op.top.share.toFixed(1)}%` }
  ];
  if (both) tiles.splice(2, 0, { key: "prov", label: "Prov.", value: op.provinceList.join(" · "), text: true });
  const save = () => saveTable(fileName(`areas-${op.name}`, province, latest), columns, op.areas);
  return (
    <>
      <div style={s.head}>
        <button type="button" style={s.back} onClick={onBack}><Icon as={ChevronLeft} size={14} />Operators</button>
        <OperatorLogo name={op.name} size={22} />
        <h2 style={s.title}>{op.name}</h2>
        {op.target && onOperator && (
          <button type="button" style={s.link} onClick={() => onOperator(op.target)}>Operators ›</button>
        )}
      </div>
      <StatTiles segmented tiles={tiles} />
      <section style={styleIf(s.panel, wide, s.listPanel)} aria-label={`${op.name}'s areas`}>
        <PanelHead title="Areas" count={op.count.toLocaleString()} onSave={save} />
        <RankedTable columns={tableColumns} rows={op.areas} onRow={onArea} rowTitle={a => `Open ${a.name}`} fill={wide}
          step={stepFor(wide)} />
      </section>
    </>
  );
}

function topArea(o, both) {
  if (!o.top) return <span style={s.dash}>—</span>;
  let where = "";
  if (both) where = ` ${o.top.province}`;
  return (
    <span style={s.nameCell} title={o.top.name}>
      <span style={s.areaName}>{o.top.name}</span>
      <span style={s.prov}>{where} {o.top.share.toFixed(0)}%</span>
    </span>
  );
}
function stepFor(wide) {
  if (wide) return 200;
  return 30;
}
function pct(v) {
  if (v == null) return null;
  return v.toFixed(1);
}
function pctText(v) {
  if (v == null) return <span style={s.dash}>—</span>;
  return `${v.toFixed(0)}%`;
}

const s = {
  panel: panelStyle,
  listPanel: { flex: 1, minHeight: 0 },
  head: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", flex: "none" },
  back: { ...ui.linkBtn, display: "inline-flex", alignItems: "center", gap: 2 },
  title: { margin: 0, fontSize: 18, fontWeight: 700, color: C.text },
  link: { ...ui.linkBtn },
  provs: { color: C.textSoft, whiteSpace: "nowrap" },
  nameCell: { display: "flex", alignItems: "baseline", gap: 6, minWidth: 0 },
  name: { fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  areaName: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 },
  prov: { fontSize: 11, color: C.muted, flex: "none" },
  dash: { color: C.muted }
};
