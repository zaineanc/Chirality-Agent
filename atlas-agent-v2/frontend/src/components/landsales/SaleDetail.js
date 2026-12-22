import React, { useEffect, useState } from "react";
import { ChevronLeft, MapPin } from "lucide-react";
import Button from "../common/Button";
import Icon from "../common/Icon";
import StatTiles from "../charts/StatTiles";
import { fileName } from "../tables/DataTable";
import { whole } from "../../utils/units";
import RankedTable, { saveTable } from "../areas/RankedTable";
import { PanelHead, panelStyle } from "../areas/AreaDetail";
import { getIndustryLandSale } from "../../api/client";
import { C, ui } from "../../styles/theme";
import { money, perHa, saleLabel, mapPeriod } from "./landSales";

// One land sale on the Land Sales page: its figures and parcels (largest bonus first); Map opens Home's land layer on
// the sale's period with its largest parcel picked. Opened from the Sales table in the same frame ("‹ Land Sales").
export default function SaleDetail({ sale, wide, dataVersion, onBack, onShowOnMap }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    getIndustryLandSale({ province: sale.province, key: sale.key })
      .then(d => { if (live) setData(d); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [sale.province, sale.key, dataVersion]);

  let body = <div style={ui.muted}>Loading…</div>;
  if (error) body = <div style={ui.alert}>{error}</div>;
  if (data) body = <Body data={data} wide={wide} />;
  const placed = data?.parcels_list.find(p => p.lat != null && p.lon != null);
  const showOnMap = () => {
    const request = { targets: [], province: sale.province, land: { period: mapPeriod(sale) } };
    if (placed) request.pick = { kind: "land_sale", id: placed.id, lat: placed.lat, lon: placed.lon };
    onShowOnMap(request);
  };
  let pageStyle = s.pagePhone;
  if (wide) pageStyle = s.page;
  return (
    <div style={pageStyle}>
      <div style={s.head}>
        <button type="button" style={ui.linkBtn} onClick={onBack}><Icon as={ChevronLeft} />Land Sales</button>
        <h2 style={s.name}>{saleLabel(sale)}</h2>
        <span style={s.prov}>{sale.province}</span>
        <span style={s.spacer} />
        {placed && onShowOnMap && (
          <Button variant="secondary" style={s.button} onClick={showOnMap}><Icon as={MapPin} />Map</Button>
        )}
      </div>
      {body}
    </div>
  );
}

function Body({ data, wide }) {
  const parcels = data.parcels_list.map((p, i) => ({ ...p, key: p.id, rank: i + 1 }));
  const top = Math.max(0, ...parcels.map(p => p.per_ha || 0));
  const tiles = [{ key: "parcels", label: "Parcels", value: whole(data.parcels) }];
  if (!data.offered) {
    tiles.push({ key: "sold", label: "Sold", value: whole(data.sold), sub: `${whole(data.no_bid)} no bid` });
    tiles.push({ key: "bonus", label: "Bonus", value: money(data.bonus) });
    tiles.push({ key: "perha", label: "Avg $/ha", value: perHa(data.per_ha) });
    if (top > 0) tiles.push({ key: "top", label: "Top $/ha", value: perHa(top) });
  }
  tiles.push({ key: "ha", label: "ha", value: whole(data.hectares) });
  if (data.top_buyer) tiles.push({ key: "buyer", label: "Top buyer", value: data.top_buyer, text: true });

  const columns = [
    { key: "parcel", label: "Parcel", width: 110, csv: p => p.parcel, render: p => <span style={s.strong}>{p.parcel}</span> },
    { key: "status", label: "Status", width: 90, csv: p => p.status, render: p => p.status },
    { key: "ha", label: "ha", num: true, width: 80, sort: p => p.hectares, csv: p => p.hectares,
      render: p => whole(p.hectares || 0) },
    { key: "bonus", label: "Bonus", num: true, width: 96, sort: p => p.bonus, csv: p => p.bonus, csvLabel: "Bonus ($)",
      render: p => money(p.bonus) },
    { key: "perha", label: "$/ha", num: true, width: 84, sort: p => p.per_ha, csv: p => p.per_ha, render: p => perHa(p.per_ha) },
    { key: "buyer", label: "Buyer", width: 240, csv: p => p.buyer, render: p => p.buyer || <span style={s.dash}>—</span> },
    { key: "contract", optional: true, label: "Type", width: 120, csv: p => p.contract, render: p => p.contract || "—" },
    { key: "rights", optional: true, label: "Rights", csv: p => p.rights, render: p => <span title={p.rights || ""}>{p.rights || "—"}</span> },
    { key: "lands", label: "Lands", csv: p => p.lands, render: p => <span title={p.lands || ""}>{p.lands || "—"}</span> }
  ];
  const save = () => saveTable(fileName("land-sale", data.province, data.key), columns, parcels);
  let panel = s.panel;
  if (wide) panel = { ...s.panel, ...s.fill };
  return (
    <>
      <div style={s.figures}><StatTiles segmented tiles={tiles} /></div>
      <section style={panel} aria-label="Parcels">
        <PanelHead title="Parcels" count={parcels.length.toLocaleString()} onSave={save} />
        <RankedTable columns={columns} rows={parcels} fill={wide} step={stepFor(wide)} />
      </section>
    </>
  );
}

// rows shown before "Show more": the wide table scrolls inside, a phone's takes its own height
function stepFor(wide) {
  if (wide) return 300;
  return 40;
}

const s = {
  page: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 12 },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  head: { display: "flex", alignItems: "baseline", gap: 12, flexWrap: "wrap", flex: "none" },
  name: { margin: 0, fontSize: 18, fontWeight: 600, color: C.text },
  prov: { fontSize: 12.5, color: C.muted },
  spacer: { flex: 1 },
  button: { padding: "5px 12px" },
  figures: { flex: "none" },
  panel: panelStyle,
  fill: { flex: 1, minHeight: 0 },
  strong: { fontWeight: 600 },
  dash: { color: C.muted }
};
