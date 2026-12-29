import React, { useEffect, useState } from "react";
import { getWaterDisclosure } from "../../api/client";
import { whole } from "../../utils/units";
import { C } from "../../styles/theme";

// One frac well's disclosure as filed with the regulator (GET /industry/water/disclosure): its frac jobs (AB: AER,
// with end date and stages; BC: BCER, proppant estimated from the filed mass shares) and every water source disclosed
// for them (type as filed, supplier, diversion licence, m³, straight haul to the well). The tables scroll inside.
const KINDS = { fresh_surface: "Surface", fresh_ground: "Groundwater", central: "Central", reused: "Reused",
                wastewater: "Wastewater", municipal: "Municipal", saline: "Saline", fresh: "Fresh", other: "Other" };

const dash = (v, format) => {
  if (v === null || v === undefined || v === "") return "—";
  if (format) return format(v);
  return v;
};
const km = v => `${v.toFixed(1)} km`;

export default function WellDisclosure({ province, licence }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    getWaterDisclosure({ province, licence })
      .then(d => { if (live) setData(d); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [province, licence]);

  if (error) return <div style={s.note}>{error}</div>;
  if (!data) return <div style={s.note}>Loading…</div>;
  let proppant = "Proppant (t)";
  if (province === "BC") proppant = "Proppant (t, est.)";
  const hasEnd = data.jobs.some(j => j.end), hasStages = data.jobs.some(j => j.stages != null);
  const hasHaul = data.sources.some(x => x.haul_km != null);
  const hasSupplier = data.sources.some(x => x.supplier), hasPermit = data.sources.some(x => x.permit_id);
  return (
    <div style={s.wrap}>
      <h4 style={s.head}>Jobs <span style={s.count}>{data.jobs.length}</span></h4>
      {data.jobs.length === 0 && <div style={s.note}>None disclosed.</div>}
      {data.jobs.length > 0 && (
        <div style={s.box}>
          <table className="atlas-table" style={s.table}>
            <thead><tr>
              <th style={s.th}>Start</th>
              {hasEnd && <th style={s.th}>End</th>}
              {hasStages && <th style={s.thNum}>Stages</th>}
              <th style={s.thNum}>Water (m³)</th>
              <th style={s.thNum}>{proppant}</th>
            </tr></thead>
            <tbody>
              {data.jobs.map((j, i) => (
                <tr key={i}>
                  <td style={s.td}>{j.start}</td>
                  {hasEnd && <td style={s.td}>{dash(j.end)}</td>}
                  {hasStages && <td style={s.tdNum}>{dash(j.stages)}</td>}
                  <td style={s.tdNum}>{dash(j.water_m3, whole)}</td>
                  <td style={s.tdNum}>{dash(j.proppant_t, whole)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <h4 style={s.head}>Sources <span style={s.count}>{data.sources.length}</span></h4>
      {data.sources.length === 0 && <div style={s.note}>None disclosed.</div>}
      {data.sources.length > 0 && (
        <div style={{ ...s.box, ...s.grow }}>
          <table className="atlas-table" style={s.table}>
            <thead><tr>
              <th style={s.th}>Date</th>
              <th style={s.th}>Type</th>
              {hasSupplier && <th style={s.th}>Supplier</th>}
              {hasPermit && <th style={s.th}>Licence</th>}
              <th style={s.thNum}>m³</th>
              {hasHaul && <th style={s.thNum}>Haul</th>}
            </tr></thead>
            <tbody>
              {data.sources.map((x, i) => (
                <tr key={i}>
                  <td style={s.td}>{dash(x.date)}</td>
                  <td style={{ ...s.td, ...s.wrapText }} title={KINDS[x.kind] || x.kind}>{dash(x.source_type)}</td>
                  {hasSupplier && <td style={{ ...s.td, ...s.wrapText }}>{dash(x.supplier)}</td>}
                  {hasPermit && <td style={s.td} title={x.permit_type || ""}>{dash(x.permit_id)}</td>}
                  <td style={s.tdNum}>{dash(x.water_m3, whole)}</td>
                  {hasHaul && <td style={s.tdNum}>{dash(x.haul_km, km)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const s = {
  wrap: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", gap: 6 },
  head: { margin: "4px 0 0", fontSize: 13, fontWeight: 600, color: C.text, flex: "none" },
  count: { fontWeight: 400, color: C.muted, marginLeft: 4 },
  box: { flex: "none", maxHeight: 180, overflow: "auto", minWidth: 0 },
  grow: { flex: 1, maxHeight: "none", minHeight: 120 },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 12 },
  th: { textAlign: "left", color: C.muted, fontWeight: 500, padding: "2px 6px", whiteSpace: "nowrap" },
  thNum: { textAlign: "right", color: C.muted, fontWeight: 500, padding: "2px 6px", whiteSpace: "nowrap" },
  td: { padding: "3px 6px", color: C.text, whiteSpace: "nowrap" },
  tdNum: { padding: "3px 6px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  wrapText: { whiteSpace: "normal", minWidth: 100 },
  note: { fontSize: 13, color: C.muted }
};
