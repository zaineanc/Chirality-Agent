import React, { useEffect, useState } from "react";
import Sparkline from "../data/Sparkline";
import { STATUS } from "../../constants/map";
import { C, ui } from "../../styles/theme";
import { Box, Maximize2, SquareDashedMousePointer, X } from "lucide-react";
import Icon from "../common/Icon";
import WellFiles, { useWellFiles } from "./WellFiles";
import SubNav from "../layout/SubNav";
import { briefRows } from "../../utils/wellFacts";
import PublicTag from "../common/PublicTag";
import { monthAtRate, rateUnit } from "../../utils/rate";

// The right-hand panel for one clicked point: a well, a facility, a pipeline, an incident or a Crown land sale parcel
// (GET /map/detail; a parcel's "Wells inside" selects its outline as an area, onSelectArea(rings)). Related points
// (a well's facilities and nearby incidents, a facility's wells) are links that open their own details.
// a number with thousands separators, "—" when missing
const num = (v, digits = 0) => {
  if (v == null) return "—";
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: digits });
};
// "water injected" → "Water injected" (labels are written as they show; "Bonus/ha" keeps its lower case)
const sentenceCase = text => text.charAt(0).toUpperCase() + text.slice(1);
const statusLabel = Object.fromEntries(STATUS.map(([k, label]) => [k, label]));
const PRECISION = { "NTS unit": "approx. (NTS unit)", section: "approx. (section)", township: "approx. (township)" };

export default function DetailPanel({ detail, loading, error, onOpen, onClose, onMore, on3d, siblings = [], rate = "day",
                                     onSelectArea = null }) {
  if (loading && !detail) return <Panel onClose={onClose}><div style={ui.muted}>Loading…</div></Panel>;
  if (error) return <Panel onClose={onClose}><div style={ui.alert}>{error}</div></Panel>;
  if (!detail) return null;
  if (detail.kind === "well") return <Well d={detail} siblings={siblings} onOpen={onOpen} onClose={onClose} onMore={onMore} on3d={on3d} rate={rate} />;
  if (detail.kind === "facility") return <Facility d={detail} onOpen={onOpen} onClose={onClose} onMore={onMore} />;
  if (detail.kind === "pipeline") return <Pipeline d={detail} onClose={onClose} />;
  if (detail.kind === "land_sale") return <LandSale d={detail} onClose={onClose} onSelectArea={onSelectArea} />;
  if (detail.kind === "right") return <Right d={detail} onClose={onClose} onSelectArea={onSelectArea} />;
  return <Incident d={detail} onClose={onClose} />;
}

// onMore: a "More details" button under the title (opens the large details window); on3d: a "3D well view" button
// beside it (a well with client data: the prototype 3D view)
// tag: the operator whose ticker follows the line under the title, when it is listed
export function Panel({ title, sub, tag, onClose, onMore, on3d, children }) {
  return (
    <section style={s.panel} aria-label={title || "Details"}>
      <div style={s.head}>
        <div style={{ minWidth: 0 }}>
          {title && <h2 style={s.title}>{title}</h2>}
          {sub && <div style={ui.muted}>{sub} <PublicTag name={tag} /></div>}
        </div>
        {onClose && <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={18} /></button>}
      </div>
      {(onMore || on3d) && (
        <div style={s.actions}>
          {onMore && <button type="button" style={s.more} onClick={onMore}><Icon as={Maximize2} />More details</button>}
          {on3d && <button type="button" style={s.more} onClick={on3d}><Icon as={Box} />3D view</button>}
        </div>
      )}
      {children}
    </section>
  );
}

// a rights holder with its ticker when listed; nothing when the right names no holder (Rows leaves the line out)
function holderCell(holder) {
  if (!holder) return null;
  return <>{holder} <PublicTag name={holder} /></>;
}

function Rows({ rows }) {
  return (
    <dl style={s.rows}>
      {rows.filter(([, v]) => v != null && v !== "").map(([k, v]) => (
        <React.Fragment key={k}><dt style={s.dt}>{k}</dt><dd style={s.dd}>{v}</dd></React.Fragment>
      ))}
    </dl>
  );
}

function Links({ title, items, onOpen }) {
  if (!items?.length) return null;
  return (
    <div style={s.block}>
      <span style={ui.label}>{title}</span>
      {items.map(i => (
        <button key={i.id} type="button" style={s.link} onClick={() => onOpen(i.kind, i.id)}>{i.label}</button>
      ))}
    </div>
  );
}

// a series with no volume in any month (all zero or blank) is left out
export const anyValue = values => (values || []).some(v => v != null && Number(v) !== 0);

function Trend({ title, months, values, unit, digits = 0 }) {
  if (!months?.length || !anyValue(values)) return null;
  const last = values[values.length - 1];
  return (
    <div style={s.block}>
      <span style={ui.label}>{title}</span>
      <div style={s.trendValue}>{num(last, digits)} <span style={s.unit}>{unit}</span>
        <span style={s.unit}> · {months[months.length - 1]}</span></div>
      <Sparkline values={values} months={months} width={268} height={40} format={v => `${num(v, digits)} ${unit}`} />
    </div>
  );
}

// A well's number as its province gives it: BC's WA number, Alberta's and Saskatchewan's licence
const wellLabel = w => w.label || `WA ${w.id}`;
const REGULATOR = { BC: "BCER", AB: "AER", SK: "SK Energy and Resources" };
const INCIDENT_TITLE = { bcer: "Pipeline incident", aer: "Release", sk: "Incident" };

// a related well as a link: its name with its number, or just the number when it has no name
const wellLink = w => {
  let label = wellLabel(w);
  if (w.name) label = `${w.name} (${wellLabel(w)})`;
  return { kind: "well", id: w.id, label };
};

function Well({ d, siblings, onOpen, onClose, onMore, on3d, rate }) {
  // Details | Files (n): the files the account may see on this well get a tab of their own (none: no tabs)
  const files = useWellFiles(d.id);
  const [tab, setTab] = useState("details");
  useEffect(() => { setTab("details"); }, [d.id]);  // another well opens on its details
  let shownTab = "details";
  if (tab === "files" && files.length) shownTab = "files";
  return (
    <Panel title={d.name || `Well ${d.licence || d.id}`} sub={`${wellLabel(d)} · ${d.operator_name || d.operator || "No operator"}`} tag={d.operator_name} onClose={onClose} onMore={onMore} on3d={on3d}>
      {files.length > 0 && (
        <SubNav items={[["details", "Details"], ["files", `Files (${files.length})`]]} value={shownTab} onChange={setTab}
          label="Well" />
      )}
      {shownTab === "files" && <WellFiles files={files} />}
      {shownTab === "details" && <WellDetails d={d} siblings={siblings} onOpen={onOpen} rate={rate} />}
    </Panel>
  );
}

// The Details tab: the well's facts, production, drilling and completion, and the related points
function WellDetails({ d, siblings, onOpen, rate }) {
  const p = d.production || {};
  const boe = (p.boe_day || []).map((v, i) => monthAtRate(v, p.months[i], rate));
  let status = statusLabel[d.status] || d.status;
  if (d.fluid) status += ` (${d.fluid})`;
  // Alberta calls a well that stopped "inactive", BC "dormant"
  let dormantLabel = "Dormant since";
  if (d.dormant?.kind === "AB inactive") dormantLabel = "Inactive since";
  let fractured = null;
  if (d.fracs > 1) fractured = `${d.fracs} fracs since 2022`;
  else if (d.fracs) fractured = `${d.fracs} frac since 2022`;
  // a monthly volume is a whole number; a daily rate keeps one decimal
  let digits = 1;
  if (rate === "month") digits = 0;
  return (
    <>
      <Rows rows={[["Status", status], ["Field", d.field], ["Formation", d.formations?.join(", ")],
                   ["Location", d.location], ["Group", d.group], ["Spud", d.spud_dates?.join(", ")],
                   [dormantLabel, d.dormant?.dormancy_date],
                   ["Fractured", fractured],
                   ...Object.entries(d.injection || {}).map(([k, v]) => [sentenceCase(k.replace("_", " ")), num(v)])]} />
      <Trend title="Production" months={p.months} values={boe} unit={rateUnit(rate)} digits={digits} />
      {briefRows(d.drilling, d.frac_fluids, d.casings).length > 0 && (
        <div style={s.block}><div style={ui.label}>Drilling & completion</div>
          <Rows rows={briefRows(d.drilling, d.frac_fluids, d.casings)} /></div>
      )}
      <Links title="Same-point wells" onOpen={onOpen} items={siblings.map(wellLink)} />
      <Links title="Site facilities" onOpen={onOpen}
        items={d.facilities.map(f => ({ kind: "facility", id: f.id, label: `${f.name || f.id} (${f.id})` }))} />
      <Links title="Incidents ≤1 km" onOpen={onOpen}
        items={d.incidents_nearby.map(i => ({ kind: "incident", id: i.id, label: `${i.date} · ${i.product || "Incident"} · ${i.km} km` }))} />
    </>
  );
}

function Facility({ d, onOpen, onClose, onMore }) {
  const p = d.production || {};
  const gas = p.prod_gas || [];
  // the location with how precise it is when it is only a survey unit's centre
  let location = null;
  if (d.location) {
    location = d.location;
    if (PRECISION[d.precision]) location += `, ${PRECISION[d.precision]}`;
  }
  return (
    <Panel title={d.name || d.id} sub={`${d.id} · ${d.operator_name || d.operator || "No operator"}`} tag={d.operator_name} onClose={onClose} onMore={onMore}>
      <Rows rows={[["Type", d.type], ["Status", d.status],
                   ["Location", location]]} />
      <Trend title="Gas" months={p.months} values={gas} unit="10³m³/mo" />
      {p.flare_gas && <Trend title="Flared" months={p.months} values={p.flare_gas} unit="10³m³/mo" digits={1} />}
      {d.operators?.length > 0 && (
        <div style={s.block}>
          <span style={ui.label}>Operators</span>
          {d.operators.map((o, i) => {
            let end = " – now";
            if (o.end) end = ` – ${o.end}`;
            return (
              <div key={i} style={s.history}>
                <span>{o.name || o.operator}</span>
                <span style={s.unit}>{o.start}{end}</span>
              </div>
            );
          })}
        </div>
      )}
      <Links title="Site wells" onOpen={onOpen} items={d.wells.map(wellLink)} />
    </Panel>
  );
}

function Pipeline({ d, onClose }) {
  // BC names each pipeline's type; elsewhere only flowlines are told apart
  let title = "Pipeline";
  if (d.province === "BC") title = `${d.type || "Pipeline"} pipeline`;
  else if (d.type === "Flowline") title = "Flowline";
  let length = null;
  if (d.length_m != null) length = `${num(d.length_m / 1000, 2)} km`;
  let diameter = null;
  if (d.diameter_mm != null) diameter = `${num(d.diameter_mm, 1)} mm`;
  // federally regulated lines are the CER's, the rest the province's regulator
  let regulator = REGULATOR[d.province];
  if (d.authority === "CER") regulator = "CER";
  return (
    <Panel title={title} sub={`${d.licence || d.id} · ${d.operator_name || d.operator || ""}`} tag={d.operator_name} onClose={onClose}>
      <Rows rows={[["Name", d.name], ["Substance", d.substance], ["Status", d.status],
                   ["Length", length],
                   ["Diameter", diameter], ["Material", d.material],
                   ["From", d.from_location], ["To", d.to_location],
                   ["Approved", d.approval_date], ["Cancelled", d.cancel_date],
                   ["Regulator", regulator]]} />
    </Panel>
  );
}

// "$512,000" (none when missing)
const dollars = v => {
  if (v == null) return null;
  return `$${num(v)}`;
};
const PROVINCE_NAME = { AB: "Alberta", SK: "Saskatchewan", BC: "British Columbia" };

function LandSale({ d, onClose, onSelectArea }) {
  // Saskatchewan names who holds the disposition now (it may have changed hands since); Alberta the sale's bidder
  let holderLabel = "Buyer";
  let dateLabel = "Sale";
  if (d.province === "SK") {
    holderLabel = "Holder";
    dateLabel = "Issued";
  }
  let perHa = null;
  if (d.per_ha != null) perHa = `$${num(d.per_ha, 2)}`;
  let hectares = null;
  if (d.hectares != null) hectares = `${num(d.hectares, 1)} ha`;
  const canSelect = onSelectArea && d.rings?.length > 0;
  let lands = d.lands;  // Saskatchewan gives only an area, the same as the region
  if (lands === d.region) lands = null;
  return (
    <Panel title={`Parcel ${d.parcel}`} sub={`${dateLabel} ${d.sale_date || ""} · ${PROVINCE_NAME[d.province] || d.province}`}
      onClose={onClose}>
      {canSelect && (
        <div style={s.actions}>
          <button type="button" style={s.more} onClick={() => onSelectArea(d.rings)}>
            <Icon as={SquareDashedMousePointer} />Wells inside
          </button>
        </div>
      )}
      <Rows rows={[["Status", d.status], [holderLabel, d.buyer], ["Bonus", dollars(d.bonus)], ["Bonus/ha", perHa],
                   ["Area", hectares], ["Type", d.contract_type], ["Rights", d.rights], ["Lands", lands],
                   ["Region", d.region]]} />
    </Panel>
  );
}

// a Crown mineral right held today (AB agreement tract, SK disposition, BC title)
function Right({ d, onClose, onSelectArea }) {
  let hectares = null;
  if (d.hectares != null) hectares = `${num(d.hectares, 1)} ha`;
  const canSelect = onSelectArea && d.rings?.length > 0;
  let expiryLabel = "Expiry";  // BC gives the first term's end: long past for a continued title
  if (d.province === "BC") expiryLabel = "1st term";
  return (
    <Panel title={`Right ${d.agreement}`} sub={`Issued ${d.issued || "–"} · ${PROVINCE_NAME[d.province] || d.province}`}
      onClose={onClose}>
      {canSelect && (
        <div style={s.actions}>
          <button type="button" style={s.more} onClick={() => onSelectArea(d.rings)}>
            <Icon as={SquareDashedMousePointer} />Wells inside
          </button>
        </div>
      )}
      <Rows rows={[["Holder", holderCell(d.holder)], ["Type", d.type], ["Term", d.status], [expiryLabel, d.expiry], ["Area", hectares],
                   ["Rights", d.rights]]} />
    </Panel>
  );
}

function Incident({ d, onClose }) {
  // AER gives each volume's unit; BC's are m³; Saskatchewan's records don't say
  let unitText = " (no unit)";
  if (d.volume_unit === "103m3") unitText = " 10³m³";
  else if (d.volume_unit === "m3" || d.source === "bcer") unitText = " m³";
  const volume = v => {
    if (v == null) return null;
    return `${num(v, 1)}${unitText}`;
  };
  // the cause's description only when it adds to the cause
  let details = null;
  if (d.cause_description !== d.cause) details = d.cause_description;
  return (
    <Panel title={`${INCIDENT_TITLE[d.source] || "Incident"} ${d.number || d.id}`} sub={`${d.date || ""} · ${d.holder || d.operator || ""}`} onClose={onClose}>
      <Rows rows={[["Site", d.site_type], ["Product", d.product], ["Volume", volume(d.volume_m3) || d.volume_status],
                   ["Recovered", volume(d.volume_recovered)], ["Spill", d.spill], ["Location", d.location],
                   ["Status", d.status], ["Cause", d.cause], ["Details", details]]} />
    </Panel>
  );
}

const s = {
  panel: { display: "flex", flexDirection: "column", gap: 14, padding: 16 },
  head: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 },
  title: { margin: 0, fontSize: 18, color: C.text, fontWeight: 700, overflowWrap: "anywhere" },
  close: { background: "none", border: "none", color: C.muted, fontSize: 22, lineHeight: 1, cursor: "pointer", padding: 0 },
  rows: { display: "grid", gridTemplateColumns: "auto 1fr", gap: "4px 12px", margin: 0, fontSize: 13 },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
  block: { display: "flex", flexDirection: "column", gap: 4 },
  trendValue: { fontSize: 20, color: C.text, fontWeight: 700, fontVariantNumeric: "tabular-nums" },
  unit: { fontSize: 12, color: C.muted, fontWeight: 400 },
  link: { background: "none", border: "none", color: C.link, fontFamily: "inherit", fontSize: 13, textAlign: "left",
          padding: "2px 0", cursor: "pointer" },
  more: { ...ui.button, ...ui.buttonSecondary, padding: "6px 12px", alignSelf: "flex-start" },
  actions: { display: "flex", flexWrap: "wrap", gap: 8 },
  history: { display: "flex", justifyContent: "space-between", gap: 8, fontSize: 13, color: C.textSoft }
};
