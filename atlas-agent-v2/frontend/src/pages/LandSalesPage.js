import React, { useEffect, useState } from "react";
import { Filter } from "../components/layout/FilterBar";
import { PROVINCES } from "../constants/provinces";
import PageHeader from "../components/common/PageHeader";
import InfoTip from "../components/common/InfoTip";
import OperatorSelect from "../components/common/OperatorSelect";
import useSiteOperator from "../hooks/useSiteOperator";
import { ViewFrame } from "../components/layout/Frame";
import StatTiles from "../components/charts/StatTiles";
import ColumnChart from "../components/charts/ColumnChart";
import { fileName } from "../components/tables/DataTable";
import { whole } from "../utils/units";
import RankedTable, { saveTable } from "../components/areas/RankedTable";
import { PanelHead, panelStyle } from "../components/areas/AreaDetail";
import Chips from "../components/common/Chips";
import Fill from "../components/common/Fill";
import SaleDetail from "../components/landsales/SaleDetail";
import { PROVINCE_COLOURS, money, perHa, saleLabel, dayLabel } from "../components/landsales/landSales";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import { getIndustryLandSales } from "../api/client";
import { C, ui, styleIf } from "../styles/theme";

// Land Sales: Crown P&NG land sales across Alberta, BC and Saskatchewan (GET /industry/land-sales): the last 12 months'
// figures, the bonus (or hectares, or $/ha) sold per month, the buyers of the last 12 months and every sale since 2024
// (the next ones first); the Operator picker (OperatorSelect, the buyers as filed) narrows it all to one buyer. A sale opens its parcels in the same frame (components/landsales/SaleDetail.js); a buyer opens
// Home's land layer filtered to it. One screen on a wide window (App's fixed pages); a phone stacks and scrolls.
const PHONE = "(max-width: 860px)";
const MEASURES = [["bonus", "Bonus"], ["ha", "ha"], ["perha", "$/ha"]];
const MEASURE_TITLES = { bonus: "Bonus ($)", ha: "Sold (ha)", perha: "Avg ($/ha)" };
const MEASURE_FORMATS = { bonus: money, ha: whole, perha: perHa };

export default function LandSalesPage({ status, dataVersion, onShowOnMap }) {
  const phone = useMediaQuery(PHONE);
  const wide = !phone;
  const [province, setProvince] = useRemembered("atlas.landSales.province", "All");
  const [measure, setMeasure] = useRemembered("atlas.landSales.measure", "bonus");
  const [operator, setOperator] = useSiteOperator();  // the site's operator (hooks/useSiteOperator.js)
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(null);  // the sale shown, else the page

  // the provinces with sales (from the every-province answer); a remembered one without sales goes back to All
  const [provinces, setProvinces] = useState(null);
  let shownProvince = province;
  if (provinces && !provinces.includes(province)) shownProvince = "All";
  if (provinces && provinces.length === 1) shownProvince = provinces[0];
  // the province's buyers (every sale since 2024); a remembered one that bought nothing there goes back to All
  const [names, setNames] = useState(null);
  let shownOperator = operator;
  if (names && !names.includes(operator)) shownOperator = "";

  useEffect(() => {
    let live = true;
    setError(null);
    const params = {};
    if (shownProvince !== "All") params.province = shownProvince;
    if (shownOperator) params.operator = shownOperator;
    getIndustryLandSales(params)
      .then(d => {
        if (!live) return;
        setData(d);
        setProvinces(d.provinces);
        setNames(d.names);
      })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [shownProvince, shownOperator, dataVersion]);

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const provinceOptions = [];
  if (provinces && provinces.length > 1) provinceOptions.push(["All", "All"]);
  (provinces || []).forEach(p => provinceOptions.push([p, PROVINCES[p] || p]));
  const both = shownProvince === "All" && (provinces || []).length > 1;

  let content = <div style={ui.muted}>Loading…</div>;
  if (error) content = <div style={ui.alert}>{error}</div>;
  else if (open) {
    content = <SaleDetail sale={open} wide={wide} dataVersion={dataVersion} onBack={() => setOpen(null)} onShowOnMap={onShowOnMap} />;
  } else if (data && !data.sales.length) {
    content = <div style={ui.muted}>No land sales.</div>;
  } else if (data) {
    content = (
      <Board data={data} wide={wide} both={both} province={shownProvince} measure={measure} onMeasure={setMeasure}
        onOpen={setOpen} onShowOnMap={onShowOnMap} />
    );
  }

  let sub;
  if (data?.figures?.latest) sub = `to ${dayLabel(data.figures.latest)}`;
  let pageStyle = s.page;
  if (phone) pageStyle = s.pagePhone;
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Land Sales" sub={sub} actions={(
        <InfoTip label="About land sales">
          Crown P&amp;NG sales since 2024. SK by month (dispositions' issue dates). Figures: the 12 months to the latest
          sale. Buyers are often land brokers; joint bids split by share. Operator: the buyer as filed.
        </InfoTip>
      )}>
        {!open && names && names.length > 0 && (
          <OperatorSelect targets={names.map(name => ({ name }))} value={shownOperator} onChange={setOperator} all
            labelClassName="filter-label" />
        )}
        {!open && provinceOptions.length > 1 && (
          <Filter label="Province">
            <Chips label="Province" options={provinceOptions} value={shownProvince} onChange={setProvince} />
          </Filter>
        )}
      </PageHeader>
      {content}
    </ViewFrame>
  );
}

function Board({ data, wide, both, province, measure, onMeasure, onOpen, onShowOnMap }) {
  const f = data.figures;
  const tiles = [];
  if (f.latest) {
    tiles.push({ key: "parcels", label: "Sold", value: whole(f.parcels), sub: "parcels, 12 mo" });
    tiles.push({ key: "bonus", label: "Bonus", value: money(f.bonus), sub: "12 mo" });
    tiles.push({ key: "perha", label: "Avg $/ha", value: perHa(f.per_ha), sub: "12 mo" });
    tiles.push({ key: "ha", label: "ha", value: whole(f.hectares), sub: "12 mo" });
  }
  if (f.next) {
    tiles.push({ key: "next", label: "Next", value: dayLabel(f.next.date), text: true,
                 sub: `${f.next.province} · ${whole(f.next.parcels)} parcels` });
  }
  let upper = s.stack;
  if (wide) upper = s.upper;
  return (
    <>
      <div style={s.figures}><StatTiles segmented tiles={tiles} /></div>
      {data.months.length > 0 && (
        <div style={upper}>
          <MonthPanel data={data} wide={wide} measure={measure} onMeasure={onMeasure} />
          <BuyersPanel data={data} wide={wide} province={province} onShowOnMap={onShowOnMap} />
        </div>
      )}
      <SalesPanel data={data} wide={wide} both={both} province={province} onOpen={onOpen} />
    </>
  );
}

// Sold per month and province: the bonus, the hectares or the average $/ha (bonus ÷ hectares, blank without sales)
function MonthPanel({ data, wide, measure, onMeasure }) {
  const series = data.monthly.map(m => {
    let values = m.bonus;
    if (measure === "ha") values = m.hectares;
    if (measure === "perha") values = m.bonus.map((b, i) => perHaOf(b, m.hectares[i]));
    return { key: m.province, label: m.province, color: PROVINCE_COLOURS[m.province], values };
  });
  return (
    <section style={styleIf(s.panel, wide, s.monthPanel)} aria-label="By month">
      <div style={s.panelHead}>
        <h3 style={s.title}>By month</h3>
        {series.length > 1 && series.map(x => (
          <span key={x.key} style={s.legendItem}><span style={{ ...s.swatch, background: x.color }} />{x.label}</span>
        ))}
        <span style={s.spacer} />
        <Chips label="Measure" options={MEASURES} value={measure} onChange={onMeasure} />
      </div>
      <Fill fixed={!wide} draw={h => (
        <ColumnChart months={data.months} series={series} height={h} formatValue={MEASURE_FORMATS[measure]}
          yTitle={MEASURE_TITLES[measure]} />
      )} />
    </section>
  );
}

function perHaOf(bonus, hectares) {
  if (!hectares) return 0;
  return bonus / hectares;
}

function BuyersPanel({ data, wide, province, onShowOnMap }) {
  const rows = data.buyers.map((b, i) => ({ ...b, key: b.name, rank: i + 1 }));
  const top = Math.max(1, ...rows.map(b => b.bonus));
  const columns = [
    { key: "name", label: "Buyer", csv: b => b.name, render: b => <span style={s.strong} title={b.name}>{b.name}</span> },
    { key: "parcels", label: "Parcels", num: true, width: 64, sort: b => b.parcels, csv: b => b.parcels, render: b => whole(b.parcels) },
    { key: "bonus", label: "Bonus", num: true, width: 120, sort: b => b.bonus, csv: b => b.bonus, csvLabel: "Bonus ($)",
      render: b => <Bar value={b.bonus} top={top} text={money(b.bonus)} /> },
    { key: "perha", label: "$/ha", num: true, width: 72, sort: b => b.per_ha, csv: b => b.per_ha, render: b => perHa(b.per_ha) }
  ];
  const save = () => saveTable(fileName("land-sale-buyers", province, data.figures.latest), [
    ...columns, { key: "ha", label: "ha", csv: b => b.hectares }, { key: "prov", label: "Provinces", csv: b => b.provinces.join(" ") },
    { key: "last", label: "Last sale", csv: b => b.last }], rows);
  const openBuyer = b => onShowOnMap({ targets: [], province: provinceOf(province), land: { period: "year", buyer: b.name } });
  return (
    <section style={styleIf(s.panel, wide, s.buyerPanel)} aria-label="Buyers">
      <PanelHead title="Buyers" count={`${rows.length.toLocaleString()} · 12 mo`} onSave={save} />
      {rows.length > 0 && (
        <RankedTable columns={columns} rows={rows} onRow={openBuyer} rowTitle={b => `${b.name} on the map`} fill={wide}
          step={stepFor(wide)} />
      )}
      {!rows.length && <div style={ui.muted}>No sales in the last 12 months.</div>}
    </section>
  );
}

function provinceOf(province) {
  if (province === "All") return null;
  return province;
}

function SalesPanel({ data, wide, both, province, onOpen }) {
  const rows = data.sales.map((x, i) => ({ ...x, key: `${x.province}|${x.key}`, rank: i + 1, sale: x }));
  const columns = [
    { key: "date", label: "Sale", width: 130, csv: x => x.sale.key,
      render: x => <span style={s.strong}>{saleLabel(x.sale)}</span> },
    { key: "prov", label: "Prov.", width: 56, csv: x => x.province, render: x => x.province, hidden: !both },
    { key: "status", label: "Status", width: 84, csv: x => statusOf(x),
      render: x => <span style={styleIf(s.muted, x.offered, s.offered)}>{statusOf(x)}</span> },
    { key: "parcels", label: "Parcels", num: true, width: 72, sort: x => x.parcels, csv: x => x.parcels, render: x => whole(x.parcels) },
    { key: "sold", label: "Sold", num: true, width: 60, sort: x => x.sold, csv: x => x.sold, render: x => soldText(x) },
    { key: "ha", label: "ha", num: true, width: 90, sort: x => x.hectares, csv: x => x.hectares, render: x => whole(x.hectares) },
    { key: "bonus", label: "Bonus", num: true, width: 96, sort: x => x.bonus, csv: x => x.bonus, csvLabel: "Bonus ($)",
      render: x => soldValue(x, money(x.bonus)) },
    { key: "perha", label: "$/ha", num: true, width: 84, sort: x => x.per_ha, csv: x => x.per_ha,
      render: x => soldValue(x, perHa(x.per_ha)) },
    { key: "buyer", label: "Top buyer", csv: x => x.top_buyer, render: x => x.top_buyer || <span style={s.muted}>—</span> }
  ];
  const shown = columns.filter(c => !c.hidden);
  const save = () => saveTable(fileName("land-sales", province, data.figures?.latest), shown, rows);
  return (
    <section style={styleIf(s.panel, wide, s.salesPanel)} aria-label="Sales">
      <PanelHead title="Sales" count={rows.length.toLocaleString()} onSave={save} />
      <RankedTable columns={shown} rows={rows} onRow={x => onOpen(x.sale)} rowTitle={x => `Open ${saleLabel(x.sale)}`} fill={wide}
        step={stepFor(wide)} />
    </section>
  );
}

function statusOf(sale) {
  if (sale.offered) return "Offered";
  return "Held";
}
function soldText(sale) {
  if (sale.offered) return "—";
  return whole(sale.sold);
}
function soldValue(sale, text) {
  if (sale.offered) return <span style={s.muted}>—</span>;
  return text;
}
function stepFor(wide) {
  if (wide) return 200;
  return 20;
}

// A value over a bar as long as its part of the column's largest
function Bar({ value, top, text }) {
  const width = `${Math.min(100, (value / top) * 100)}%`;
  return (
    <span style={s.barCell}>
      <span style={s.barTrack} aria-hidden="true"><span style={{ ...s.bar, width }} /></span>
      <span style={s.barText}>{text}</span>
    </span>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%", display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  figures: { flex: "none" },  // the panels below share what is left, never the figures' height
  upper: { flex: "1 1 44%", minHeight: 0, display: "flex", gap: 12 },
  stack: { display: "flex", flexDirection: "column", gap: 12 },
  panel: panelStyle,
  monthPanel: { flex: "1.4 1 0", minHeight: 0 },
  buyerPanel: { flex: "1 1 0", minHeight: 0 },
  salesPanel: { flex: "1 1 56%", minHeight: 0 },
  panelHead: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", flex: "none", minHeight: 28 },
  title: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text },
  spacer: { flex: 1 },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  strong: { fontWeight: 600 },
  muted: { color: C.muted },
  offered: { color: C.link, fontWeight: 600 },
  barCell: { display: "inline-flex", alignItems: "center", gap: 8, justifyContent: "flex-end" },
  barTrack: { display: "inline-block", width: 44, height: 6, borderRadius: 3, background: C.raised, overflow: "hidden" },
  bar: { display: "block", height: "100%", background: C.subject, borderRadius: 3 },
  barText: { display: "inline-block", minWidth: 54, textAlign: "right" }
};
