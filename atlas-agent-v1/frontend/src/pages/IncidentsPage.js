import React, { useEffect, useMemo, useState } from "react";
import Card from "../components/common/Card";
import DataTable, { fileName } from "../components/data/DataTable";
import { getIncidents } from "../api/client";
import { C, ui } from "../styles/theme";

// Incidents: every release AER has recorded (FIS Incident Release Report), for every operator or one target's company
// group, as one table with search, the filter menu, pages and a CSV export. Rows come as arrays in the order of
// `fields` (GET /data/incidents); the newest release is shown first.
const units = v => v.toLocaleString(undefined, { maximumFractionDigits: 2 });
const count = v => v.toLocaleString();
// Volumes are reported in m³ (liquids) or 10³m³ (gases), never to be added together: one column per unit
const volume = (field, unit) => r => (r.get("volume_unit") === unit ? r.get(field) : null);

// The log's columns, in order: [key, label, value(row), format]; a column whose fields the backend didn't send (the
// richer columns before the next update) is left out
const COLUMNS = [
  ["incident_date", "Date"],
  ["incident_number", "Incident"],
  ["licensee_name", "Licensee"],
  ["ba_code", "BA code"],
  ["group_name", "Company group"],
  ["source", "Source"],
  ["cause_category", "Cause category"],
  ["cause_type", "Cause"],
  ["failure_type", "Failure type"],
  ["substance", "Substance"],
  ["released_m3", "Released (m³)", volume("volume_released", "m3"), units, "volume_released"],
  ["released_e3m3", "Released (10³m³)", volume("volume_released", "103m3"), units, "volume_released"],
  ["recovered_m3", "Recovered (m³)", volume("volume_recovered", "m3"), units, "volume_recovered"],
  ["recovered_e3m3", "Recovered (10³m³)", volume("volume_recovered", "103m3"), units, "volume_recovered"],
  ["other_substances", "Other substances"],
  ["location", "Location"],
  ["licence_number", "Licence"],
  ["licence_type", "Licence type"],
  ["field_centre", "Field centre"],
  ["injuries", "Injuries", null, count],
  ["fatalities", "Fatalities", null, count],
  ["sensitive_area", "Sensitive area"],
  ["release_offsite", "Off-site"],
  ["environment_affected", "Environment affected"],
  ["area_affected", "Area affected"],
  ["public_affected", "Public affected"],
  ["wildlife_affected", "Wildlife / livestock"],
  ["jurisdiction", "Jurisdiction"],
  ["cleanup_date", "Cleanup date"],
  ["complete_date", "Completed"]
];

export default function IncidentsPage({ status }) {
  const targets = useMemo(() => status?.target_operators || [], [status]);
  const [target, setTarget] = useState("");  // "" = every operator
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    getIncidents(target)
      .then(d => { if (current) setData(d); })
      .catch(err => { if (current) setError(err.message); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [target]);

  // Each row is an array; get(field) reads it by name
  const rows = useMemo(() => {
    if (!data) return [];
    const at = Object.fromEntries(data.fields.map((f, i) => [f, i]));
    return data.rows.map(a => ({ get: field => (field in at ? a[at[field]] : null) }));
  }, [data]);
  const columns = useMemo(() => {
    if (!data) return [];
    const has = new Set(data.fields);
    return COLUMNS.filter(([key, , , , needs]) => has.has(needs || key)).map(([key, label, value, format]) => (
      { key, label, value: value || (r => r.get(key)), format, digits: 2 }));
  }, [data]);

  const figures = useMemo(() => {
    if (!rows.length) return null;
    const dates = rows.map(r => r.get("incident_date")).filter(Boolean);
    const latest = dates[dates.length - 1];
    const yearAgo = new Date(new Date(latest).getTime() - 365 * 864e5).toISOString().slice(0, 10);
    return {
      releases: rows.length, licensees: new Set(rows.map(r => r.get("ba_code"))).size,
      first: dates[0], latest, lastYear: dates.filter(d => d > yearAgo).length
    };
  }, [rows]);

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  return (
    <div style={ui.page}>
      <div style={s.head}>
        <div style={s.titleBlock}>
          <h1 style={s.title}>Incidents</h1>
          <div style={s.sub}>AER releases{data?.retrieved_at ? ` · retrieved ${data.retrieved_at}` : ""}</div>
        </div>
        <label style={s.control}>
          <span style={ui.label}>Operator</span>
          <select style={s.select} value={target} onChange={e => setTarget(e.target.value)} aria-label="Operator">
            <option value="">All operators</option>
            {targets.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}
          </select>
        </label>
      </div>

      {error && <div style={ui.alert}>{error}</div>}
      {figures && (
        <div style={{ ...s.figures, opacity: loading ? 0.5 : 1 }}>
          <Figure label="Releases" value={count(figures.releases)} />
          <Figure label="In the last 12 months" value={count(figures.lastYear)} note={`to ${figures.latest}`} />
          <Figure label="Licensees" value={count(figures.licensees)} />
          <Figure label="Recorded since" value={figures.first.slice(0, 4)} />
        </div>
      )}
      {data && !data.detailed && (
        <div style={ui.warning}>Location, licence and impact columns appear after the next Update data.</div>
      )}

      <Card title="Release log" aside={data?.group_name && <span style={ui.muted}>{data.group_name}</span>}>
        {!data && loading ? <div style={ui.muted}>Loading…</div>
          : data && !rows.length ? <div style={ui.muted}>No releases recorded.</div>
            : data && (
              <div style={{ opacity: loading ? 0.5 : 1 }}>
                <DataTable key={target} columns={columns} rows={rows} newestFirst collapsible={false} height={640}
                  file={fileName("aer_releases", target || "all_operators", figures?.first, figures?.latest)} />
              </div>
            )}
      </Card>
    </div>
  );
}

function Figure({ label, value, note }) {
  return (
    <div style={s.figure}>
      <span style={ui.label}>{label}</span>
      <span style={s.value}>{value}</span>
      {note && <span style={s.note}>{note}</span>}
    </div>
  );
}

const s = {
  head: { display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: 16, marginBottom: 16 },
  titleBlock: { display: "flex", flexDirection: "column", gap: 4 },
  title: { margin: 0, fontSize: 28, color: C.text, fontWeight: 700 },
  sub: { fontSize: 13, color: C.muted },
  control: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 },
  select: { ...ui.input, minWidth: 260, maxWidth: "100%", padding: "5px 8px" },
  figures: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 1, background: C.border,
             border: `1px solid ${C.border}`, marginBottom: 16 },
  figure: { display: "flex", flexDirection: "column", gap: 4, padding: "12px 16px", background: C.panel },
  value: { fontSize: 26, fontWeight: 700, color: C.text, fontVariantNumeric: "tabular-nums" },
  note: { fontSize: 12, color: C.muted }
};
