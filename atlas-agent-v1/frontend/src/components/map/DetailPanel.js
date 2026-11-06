import React from "react";
import Sparkline from "../data/Sparkline";
import { STATUS } from "../../constants/map";
import { C, ui } from "../../styles/theme";
import { Box, Maximize2, X } from "lucide-react";
import Icon from "../common/Icon";
import { monthAtRate, rateUnit } from "../../utils/rate";

// The right-hand panel for one clicked point: a well, a facility or a pipeline incident (GET /map/detail). Related points
// (a well's facilities and nearby incidents, a facility's wells) are links that open their own details.
const num = (v, digits = 0) => (v == null ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits }));
const statusLabel = Object.fromEntries(STATUS.map(([k, label]) => [k, label]));
const PRECISION = { "NTS unit": "approximate (NTS unit)", section: "approximate (section)", township: "approximate (township)" };

export default function DetailPanel({ detail, loading, error, onOpen, onClose, onMore, on3d, siblings = [], rate = "day" }) {
  if (loading && !detail) return <Panel onClose={onClose}><div style={ui.muted}>Loading…</div></Panel>;
  if (error) return <Panel onClose={onClose}><div style={ui.alert}>{error}</div></Panel>;
  if (!detail) return null;
  if (detail.kind === "well") return <Well d={detail} siblings={siblings} onOpen={onOpen} onClose={onClose} onMore={onMore} on3d={on3d} rate={rate} />;
  if (detail.kind === "facility") return <Facility d={detail} onOpen={onOpen} onClose={onClose} onMore={onMore} />;
  if (detail.kind === "pipeline") return <Pipeline d={detail} onClose={onClose} />;
  if (detail.kind === "title") return <Title d={detail} onOpen={onOpen} onClose={onClose} />;
  return <Incident d={detail} onClose={onClose} />;
}

// onMore: a "More details" button under the title (opens the large details window); on3d: a "3D well view" button
// beside it (a well with client data: the prototype 3D view)
export function Panel({ title, sub, onClose, onMore, on3d, children }) {
  return (
    <section style={s.panel} aria-label={title || "Details"}>
      <div style={s.head}>
        <div style={{ minWidth: 0 }}>
          {title && <h2 style={s.title}>{title}</h2>}
          {sub && <div style={ui.muted}>{sub}</div>}
        </div>
        {onClose && <button type="button" style={s.close} onClick={onClose} aria-label="Close"><Icon as={X} size={18} /></button>}
      </div>
      {(onMore || on3d) && (
        <div style={s.actions}>
          {onMore && <button type="button" style={s.more} onClick={onMore}><Icon as={Maximize2} />More details</button>}
          {on3d && <button type="button" style={s.more} onClick={on3d}><Icon as={Box} />3D well view</button>}
        </div>
      )}
      {children}
    </section>
  );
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

function Trend({ title, months, values, unit, digits = 0 }) {
  if (!months?.length) return null;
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
export const wellLabel = w => w.label || `WA ${w.id}`;
const REGULATOR = { BC: "BC Energy Regulator", AB: "Alberta Energy Regulator", SK: "Saskatchewan Ministry of Energy and Resources" };
const INCIDENT_TITLE = { bcer: "Pipeline incident", aer: "Release", sk: "Incident" };

function Well({ d, siblings, onOpen, onClose, onMore, on3d, rate }) {
  const p = d.production || {};
  const boe = (p.boe_day || []).map((v, i) => monthAtRate(v, p.months[i], rate));
  return (
    <Panel title={d.name || `Well ${d.licence || d.id}`} sub={`${wellLabel(d)} · ${d.operator_name || d.operator || "No operator"}`} onClose={onClose} onMore={onMore} on3d={on3d}>
      <Rows rows={[["Status", `${statusLabel[d.status] || d.status}${d.fluid ? ` (${d.fluid})` : ""}`], ["Field", d.field], ["Formation", d.formations?.join(", ")],
                   ["Location", d.location], ["Company group", d.group], ["Spud", d.spud_dates?.join(", ")],
                   [d.dormant?.kind === "AB inactive" ? "Inactive since" : "Dormant since", d.dormant?.dormancy_date],
                   ["Fractured", d.fracs ? `${d.fracs} operation${d.fracs > 1 ? "s" : ""} since 2022` : null],
                   ...Object.entries(d.injection || {}).map(([k, v]) => [k.replace("_", " "), num(v)])]} />
      <Trend title="Production" months={p.months} values={boe} unit={rateUnit(rate)} digits={rate === "month" ? 0 : 1} />
      <Links title="Other wells at this point" onOpen={onOpen}
        items={siblings.map(w => ({ kind: "well", id: w.id, label: `${w.name || wellLabel(w)}${w.name ? ` (${wellLabel(w)})` : ""}` }))} />
      <Links title="Facilities at this site" onOpen={onOpen}
        items={d.facilities.map(f => ({ kind: "facility", id: f.id, label: `${f.name || f.id} (${f.id})` }))} />
      <Links title="Incidents within 1 km" onOpen={onOpen}
        items={d.incidents_nearby.map(i => ({ kind: "incident", id: i.id, label: `${i.date} · ${i.product || "Incident"} · ${i.km} km` }))} />
    </Panel>
  );
}

function Facility({ d, onOpen, onClose, onMore }) {
  const p = d.production || {};
  const gas = p.prod_gas || [];
  return (
    <Panel title={d.name || d.id} sub={`${d.id} · ${d.operator_name || d.operator || "No operator"}`} onClose={onClose} onMore={onMore}>
      <Rows rows={[["Type", d.type], ["Status", d.status],
                   ["Location", d.location ? `${d.location}${PRECISION[d.precision] ? `, ${PRECISION[d.precision]}` : ""}` : null]]} />
      {gas.length > 0 && <Trend title="Gas produced" months={p.months} values={gas} unit="10³m³/month" />}
      {p.flare_gas && <Trend title="Gas flared" months={p.months} values={p.flare_gas} unit="10³m³/month" digits={1} />}
      {d.operators?.length > 0 && (
        <div style={s.block}>
          <span style={ui.label}>Operators</span>
          {d.operators.map((o, i) => (
            <div key={i} style={s.history}>
              <span>{o.name || o.operator}</span>
              <span style={s.unit}>{o.start}{o.end ? ` – ${o.end}` : " – now"}</span>
            </div>
          ))}
        </div>
      )}
      <Links title="Wells at this site" onOpen={onOpen}
        items={d.wells.map(w => ({ kind: "well", id: w.id, label: `${w.name || wellLabel(w)}${w.name ? ` (${wellLabel(w)})` : ""}` }))} />
    </Panel>
  );
}

function Pipeline({ d, onClose }) {
  const title = d.province === "BC" ? `${d.type || "Pipeline"} pipeline` : d.type === "Flowline" ? "Flowline" : "Pipeline";
  return (
    <Panel title={title} sub={`${d.licence || d.id} · ${d.operator_name || d.operator || ""}`} onClose={onClose}>
      <Rows rows={[["Name", d.name], ["Substance", d.substance], ["Status", d.status],
                   ["Length", d.length_m != null ? `${num(d.length_m / 1000, 2)} km` : null],
                   ["Diameter", d.diameter_mm != null ? `${num(d.diameter_mm, 1)} mm` : null], ["Material", d.material],
                   ["From", d.from_location], ["To", d.to_location],
                   ["Approved", d.approval_date], ["Cancelled", d.cancel_date],
                   ["Regulator", d.authority === "CER" ? "Canada Energy Regulator" : REGULATOR[d.province]]]} />
    </Panel>
  );
}

// The registry's title types seen in active titles
const TITLE_TYPES = { PNG: "Petroleum and natural gas lease", NG: "Natural gas lease", DL: "Drilling licence", PD: "Permit",
                      GP: "Geothermal permit", GL: "Geothermal lease" };
const RIGHTS = { PNG: "Petroleum and natural gas", NG: "Natural gas", PET: "Petroleum", G: "Geothermal", U: "Underground storage" };

function Title({ d, onOpen, onClose }) {
  const today = new Date().toISOString().slice(0, 10);
  const money = v => (v ? `$${num(v)}` : null);
  return (
    <Panel title={`Title ${d.id}`} sub={TITLE_TYPES[d.type] || d.type} onClose={onClose}>
      <Rows rows={[["Status", d.status === "A" ? "Active" : "Cancelled"], ["Area", d.area_ha != null ? `${num(d.area_ha, 1)} ha` : null],
                   ["Issued", d.issue_date], ["Term", d.term ? `${d.term} years` : null],
                   [d.term_ends && d.term_ends < today ? "First term ended" : "First term ends", d.term_ends],
                   ["Ended", d.ended], ["Bonus paid", money(d.bonus_paid)],
                   ["Per hectare", d.dollar_per_ha ? `$${num(d.dollar_per_ha, 2)}` : null],
                   ["Fractional cells", d.fractional ? `${d.fractional}, drawn whole` : null]]} />
      {d.holders?.length > 0 && (
        <div style={s.block}>
          <span style={ui.label}>{d.holders.length > 1 ? `Held by ${d.holders.length} companies` : "Held by"}</span>
          {d.holders.map(h => (
            <div key={h.client_code} style={s.holder}>
              <div style={s.history}>
                <span>{h.group || h.name}{h.group && h.group !== h.name ? <span style={s.unit}> ({h.name})</span> : null}</span>
                <span style={s.share}>{h.share != null ? `${num(h.share, 2)}%` : "share not given"}</span>
              </div>
              {h.share != null && <div style={s.track}><div style={{ ...s.bar, width: `${Math.max(h.share, 0.5)}%` }} /></div>}
            </div>
          ))}
        </div>
      )}
      {d.rights?.length > 0 && (
        <div style={s.block}>
          <span style={ui.label}>Rights</span>
          {d.rights.map((r, i) => (
            <div key={i} style={s.right}>
              {r.include ? "" : "Excludes "}{RIGHTS[r.right] || r.right || "Rights"}{r.zone ? `: ${r.zone}` : ""}
              {d.tracts.length > 1 && <span style={s.unit}> · tract {r.tract}</span>}
            </div>
          ))}
        </div>
      )}
      {d.tracts?.length > 0 && (
        <div style={s.block}>
          <span style={ui.label}>Land</span>
          {d.tracts.map((t, i) => (
            <div key={i} style={s.right}>{t.system === "TWP" ? `Township ${t.where}, sections` : `NTS ${t.where}, units`} {t.cells}</div>
          ))}
        </div>
      )}
      <Links title="Wells" onOpen={onOpen}
        items={(d.wells || []).map(w => ({ kind: "well", id: w.id, label: `${w.name || w.id} (WA ${w.id})` }))} />
    </Panel>
  );
}

function Incident({ d, onClose }) {
  // AER gives each volume's unit; BC's are m³; Saskatchewan's records don't say
  const unit = d.volume_unit === "103m3" ? "10³m³" : d.volume_unit === "m3" || d.source === "bcer" ? "m³" : null;
  const volume = v => (v != null ? `${num(v, 1)}${unit ? ` ${unit}` : " (unit not given)"}` : null);
  return (
    <Panel title={`${INCIDENT_TITLE[d.source] || "Incident"} ${d.number || d.id}`} sub={`${d.date || ""} · ${d.holder || d.operator || ""}`} onClose={onClose}>
      <Rows rows={[["Site", d.site_type], ["Product", d.product], ["Volume", volume(d.volume_m3) || d.volume_status],
                   ["Recovered", volume(d.volume_recovered)], ["Spill", d.spill], ["Location", d.location],
                   ["Status", d.status], ["Cause", d.cause], ["Details", d.cause_description !== d.cause ? d.cause_description : null]]} />
    </Panel>
  );
}

const s = {
  panel: { display: "flex", flexDirection: "column", gap: 14, padding: 16 },
  head: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 },
  title: { margin: 0, fontSize: 18, color: C.text, fontWeight: 700, overflowWrap: "anywhere" },
  close: { background: "none", border: "none", color: C.muted, fontSize: 22, lineHeight: 1, cursor: "pointer", padding: 0 },
  rows: { display: "grid", gridTemplateColumns: "auto 1fr", gap: "4px 12px", margin: 0, fontSize: 13 },
  dt: { color: C.muted, textTransform: "capitalize" },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
  block: { display: "flex", flexDirection: "column", gap: 4 },
  trendValue: { fontSize: 20, color: C.text, fontWeight: 700, fontVariantNumeric: "tabular-nums" },
  unit: { fontSize: 12, color: C.muted, fontWeight: 400 },
  link: { background: "none", border: "none", color: C.gold, fontFamily: "inherit", fontSize: 13, textAlign: "left",
          padding: "2px 0", cursor: "pointer" },
  more: { ...ui.button, ...ui.buttonSecondary, padding: "6px 12px", alignSelf: "flex-start" },
  actions: { display: "flex", flexWrap: "wrap", gap: 8 },
  history: { display: "flex", justifyContent: "space-between", gap: 8, fontSize: 13, color: C.textSoft },
  right: { fontSize: 13, color: C.textSoft, overflowWrap: "anywhere" },
  holder: { display: "flex", flexDirection: "column", gap: 3 },
  share: { fontSize: 13, color: C.text, fontVariantNumeric: "tabular-nums", flex: "none" },
  track: { height: 4, background: C.header, borderRadius: 2 },
  bar: { height: 4, background: C.gold, borderRadius: 2 }
};
