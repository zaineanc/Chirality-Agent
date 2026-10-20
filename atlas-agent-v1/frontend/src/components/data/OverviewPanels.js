import React, { useMemo } from "react";
import Card from "../common/Card";
import TimeSeriesChart, { monthLabel } from "./TimeSeriesChart";
import ColumnChart from "./ColumnChart";
import BarList from "./BarList";
import DataTable from "./DataTable";
import { C, ui } from "../../styles/theme";
import { BLUE, ORANGE, AQUA, BBL_PER_M3, boeOf, whole, perRate, unitFor } from "./units";

// The Data overview's panels under the production chart. Each follows the page's picks: `shown` = the months in the
// range for the chosen province (rows with days, volumes and event counts), `rate` = per day (average) or per month.
// Each has "Show as table" with the numbers it draws; fileFor(what, perRate) names its CSV.
const TOP_AREAS = 10;
const ratioTicks = (v, step) => v.toFixed(step < 0.1 ? 2 : step < 1 ? 1 : 0);
const PROVINCE_NAMES = { AB: "Alberta", SK: "Saskatchewan", BC: "British Columbia" };
// A monthly table's rows ({ r: the month's row, i: its index in the series }) and its month column
const monthRows = shown => shown.map((r, i) => ({ r, i }));
const MONTH = { key: "month", label: "Month", value: ({ r }) => r.month, format: monthLabel };
const ratio = v => v.toFixed(2);

function Legend({ items }) {
  return (
    <div style={s.legend}>
      {items.map(i => <span key={i.label} style={s.legendItem}><span style={{ ...s.key, background: i.color }} />{i.label}</span>)}
    </div>
  );
}

function Mini({ title, children, note }) {
  return (
    <div style={s.mini}>
      <div style={s.miniTitle}>{title}</div>
      {children}
      {note && <div style={s.note}>{note}</div>}
    </div>
  );
}

// Where the group produces: the range's production by area, largest first, the rest folded into "Other"
export function AreaPanel({ areas, loading, shown, province, rate, fileFor }) {
  const { items, all } = useMemo(() => {
    if (!areas || !shown.length) return { items: [], all: [] };
    const months = new Set(shown.map(r => r.month));
    const latest = shown[shown.length - 1].month;
    const totals = new Map();
    for (const [month, p, a, boe, facilities] of areas.rows) {
      if (!months.has(month) || (province !== "All" && p !== province)) continue;
      const key = `${a}|${p}`;
      const t = totals.get(key) || { name: areas.areas[a], province: p, boe: 0, facilities: 0 };
      t.boe += boe;
      if (month === latest) t.facilities = facilities;
      totals.set(key, t);
    }
    const days = shown.reduce((sum, r) => sum + r.days, 0);
    const scale = total => (rate === "day" ? total / days : total / shown.length);
    const sum = [...totals.values()].reduce((t, a) => t + Math.max(0, a.boe), 0);
    const all = [...totals.values()].filter(t => t.boe > 0).sort((a, b) => b.boe - a.boe)
      .map(a => ({ ...a, value: scale(a.boe), share: (a.boe / sum) * 100 }));
    const both = new Set(all.map(a => a.province)).size > 1;
    const top = all.slice(0, TOP_AREAS).map(a => ({
      key: `${a.name}|${a.province}`, label: both && a.province !== "AB" ? `${a.name} (${a.province})` : a.name,
      value: a.value, share: a.share / 100,
      detail: `${PROVINCE_NAMES[a.province] || a.province} · ${a.facilities ? `${a.facilities} reporting facilities in ${shown[shown.length - 1].month}` : "no facilities reporting in the last month shown"}`
    }));
    const rest = all.slice(TOP_AREAS);
    if (rest.length) {
      const boe = rest.reduce((t, a) => t + a.boe, 0);
      top.push({ key: "other", label: `Other (${rest.length} areas)`, value: scale(boe), share: boe / sum, muted: true,
                 detail: "Every other area, together" });
    }
    return { items: top, all };
  }, [areas, shown, province, rate]);
  const unit = unitFor("boe", rate);
  const latest = shown.length ? monthLabel(shown[shown.length - 1].month) : "";
  const columns = [
    { key: "area", label: "Area", value: a => a.name },
    { key: "province", label: "Province", value: a => PROVINCE_NAMES[a.province] || a.province },
    { key: "value", label: `Production over the range (${unit})`, value: a => a.value, format: whole },
    { key: "share", label: "Share of production", value: a => a.share, format: v => `${v.toFixed(1)}%`, digits: 2 },
    { key: "facilities", label: `Reporting facilities (${latest})`, value: a => a.facilities, format: whole, digits: 0 }
  ];
  return (
    <Card title="Where it's produced" aside={<span style={ui.muted}>{unit}, over the range</span>}>
      {loading && !areas ? <div style={ui.muted}>Loading areas…</div>
        : items.length ? (
          <>
            <BarList items={items} color={BLUE} formatValue={whole} unit={unit} />
            <DataTable columns={columns} rows={all} file={fileFor("production_by_area")} />
          </>
        ) : <div style={ui.muted}>No area data for these months.</div>}
    </Card>
  );
}

// Produced and injected water, water per boe produced, and (thermal operators) the steam-oil ratio
export function WaterPanel({ shown, rate, fileFor }) {
  const months = shown.map(r => r.month);
  const has = key => shown.some(r => r[key] > 0);
  const lines = [
    { key: "water_produced_m3", label: "Water produced", color: BLUE },
    { key: "water_injected_m3", label: "Water injected", color: ORANGE },
    { key: "source_water_m3", label: "Source water (fresh + brackish)", color: AQUA }
  ].filter(l => has(l.key)).map(l => ({ ...l, values: shown.map(r => perRate(r[l.key] || 0, r.days, rate)) }));
  const perBoe = shown.map(r => { const b = boeOf(r); return b > 0 ? (r.water_produced_m3 * BBL_PER_M3) / b : null; });
  const steam = has("steam_injected_m3");
  const sor = shown.map(r => (r.oil_m3 > 0 && r.steam_injected_m3 > 0 ? r.steam_injected_m3 / r.oil_m3 : null));
  const unit = unitFor("m³", rate);
  const columns = [
    MONTH,
    ...lines.map(l => ({ key: l.key, label: `${l.label} (${unit})`, value: ({ i }) => l.values[i], format: whole })),
    { key: "perboe", label: "Water per boe produced (bbl/boe)", value: ({ i }) => perBoe[i], format: ratio, digits: 3 },
    ...(steam ? [{ key: "sor", label: "Steam-oil ratio", value: ({ i }) => sor[i], format: ratio, digits: 3 }] : [])
  ];
  return (
    <Card title="Water" aside={<span style={ui.muted}>{unit}</span>}>
      {lines.length ? (
        <>
          {lines.length > 1 && <Legend items={lines} />}
          <TimeSeriesChart months={months} series={lines} unit={lines.length === 1 ? unit : ""} formatValue={whole} height={210} />
          <div style={s.minis}>
            <Mini title="Water per boe produced (bbl of water per boe)">
              <TimeSeriesChart months={months} height={150} formatValue={v => v.toFixed(2)} tickFormat={ratioTicks} unit=""
                series={[{ key: "perboe", label: "Water per boe", color: BLUE, values: perBoe }]} />
            </Mini>
            {steam && (
              <Mini title="Steam-oil ratio (steam ÷ oil)">
                <TimeSeriesChart months={months} height={150} formatValue={v => v.toFixed(2)} tickFormat={ratioTicks} unit=""
                  series={[{ key: "sor", label: "Steam-oil ratio", color: BLUE, values: sor }]} />
              </Mini>
            )}
          </div>
          <DataTable columns={columns} rows={monthRows(shown)} file={fileFor("water")} newestFirst />
        </>
      ) : <div style={ui.muted}>No water reported in these months.</div>}
    </Card>
  );
}

// Flared, vented and fuel gas, and flared + vented as a share of the gas produced
export function FlaringPanel({ shown, rate, fileFor }) {
  const months = shown.map(r => r.month);
  const lines = [
    { key: "flared_e3m3", label: "Flared", color: BLUE },
    { key: "vented_e3m3", label: "Vented", color: ORANGE },
    { key: "fuel_e3m3", label: "Used as fuel", color: AQUA }
  ].map(l => ({ ...l, values: shown.map(r => perRate(r[l.key] || 0, r.days, rate)) }));
  const share = shown.map(r => (r.gas_e3m3 > 0 ? ((r.flared_e3m3 + r.vented_e3m3) / r.gas_e3m3) * 100 : null));
  const unit = unitFor("10³m³", rate);
  const any = shown.some(r => r.flared_e3m3 || r.vented_e3m3 || r.fuel_e3m3);
  const columns = [
    MONTH,
    ...lines.map(l => ({ key: l.key, label: `${l.label} (${unit})`, value: ({ i }) => l.values[i], format: whole })),
    { key: "share", label: "Flared + vented (% of gas produced)", value: ({ i }) => share[i], format: v => `${v.toFixed(2)}%`,
      digits: 3 }
  ];
  return (
    <Card title="Flaring, venting and fuel gas" aside={<span style={ui.muted}>{unit}</span>}>
      {any ? (
        <>
          <Legend items={lines} />
          <TimeSeriesChart months={months} series={lines} unit="" formatValue={whole} height={210} />
          <div style={s.minis}>
            <Mini title="Flared + vented, % of gas produced">
              <TimeSeriesChart months={months} height={150} unit="" formatValue={v => `${v.toFixed(2)}%`}
                tickFormat={(v, step) => `${v.toFixed(step < 1 ? 1 : 0)}%`}
                series={[{ key: "share", label: "Flared + vented share", color: BLUE, values: share }]} />
            </Mini>
          </div>
          <DataTable columns={columns} rows={monthRows(shown)} file={fileFor("flaring_venting_fuel")} newestFirst />
        </>
      ) : <div style={ui.muted}>No flared, vented or fuel gas reported in these months.</div>}
    </Card>
  );
}

// Activity per month: wellbores spudded, facilities bought (up) and sold (down), AER releases (Alberta only)
export function ActivityPanel({ shown, province, fileFor }) {
  const months = shown.map(r => r.month);
  const total = key => shown.reduce((t, r) => t + (r[key] || 0), 0);
  const series = key => shown.map(r => r[key] || 0);
  const releasesShown = province !== "SK" && province !== "BC";
  const count = (key, label) => ({ key, label, value: ({ r }) => r[key] || 0, format: whole, digits: 0 });
  const columns = [
    MONTH, count("wells_spudded", "Wellbores spudded"), count("facilities_acquired", "Facilities bought"),
    count("facilities_divested", "Facilities sold"), ...(releasesShown ? [count("releases", "AER releases")] : [])
  ];
  return (
    <Card title="Activity" aside={<span style={ui.muted}>counts per month</span>}>
      <div style={s.activity}>
        <Mini title={`Wellbores spudded · ${whole(total("wells_spudded"))} in the range`}>
          <ColumnChart months={months} height={150} series={[{ key: "spud", label: "Wellbores spudded", color: BLUE, values: series("wells_spudded") }]} />
        </Mini>
        <Mini title={`Facilities bought ${whole(total("facilities_acquired"))} · sold ${whole(total("facilities_divested"))} in the range`}>
          <Legend items={[{ label: "Bought (above the line)", color: BLUE }, { label: "Sold (below)", color: ORANGE }]} />
          <ColumnChart months={months} height={170} series={[
            { key: "bought", label: "Facilities bought", color: BLUE, values: series("facilities_acquired") },
            { key: "sold", label: "Facilities sold", color: ORANGE, values: series("facilities_divested"), down: true }]} />
        </Mini>
        <Mini title={releasesShown ? `AER releases · ${whole(total("releases"))} in the range` : "AER releases"}
          note={releasesShown ? null : `No release data for ${PROVINCE_NAMES[province]} (the AER covers Alberta).`}>
          {releasesShown && <ColumnChart months={months} height={150} series={[{ key: "rel", label: "AER releases", color: BLUE, values: series("releases") }]} />}
        </Mini>
      </div>
      <DataTable columns={columns} rows={monthRows(shown)} file={fileFor("activity", false)} newestFirst />
    </Card>
  );
}

const s = {
  legend: { display: "flex", flexWrap: "wrap", gap: "4px 16px", marginBottom: 8 },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  key: { width: 14, height: 3, borderRadius: 2, flex: "none" },
  minis: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(260px, 100%), 1fr))", gap: 12, marginTop: 12 },
  mini: { display: "flex", flexDirection: "column", gap: 6, minWidth: 0 },
  miniTitle: { fontSize: 12, fontWeight: 700, color: C.textSoft },
  note: { fontSize: 12, color: C.muted },
  activity: { display: "flex", flexDirection: "column", gap: 14 }
};
