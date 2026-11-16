import React, { useEffect, useMemo } from "react";
import Card from "../components/common/Card";
import Figures from "../components/common/Figures";
import OperatorSelect from "../components/common/OperatorSelect";
import PageHeader from "../components/common/PageHeader";
import useTargetPage from "../hooks/useTargetPage";
import DataTable, { fileName } from "../components/data/DataTable";
import { namedRows } from "../utils/rows";
import { getIncidents } from "../api/client";
import { ui } from "../styles/theme";

// Incidents: every release AER has recorded (FIS Incident Release Report), for every operator or one target's company
// group, as one table with search, the filter menu, pages and a CSV export. Rows come as arrays in the order of
// `fields` (GET /data/incidents); the newest release is shown first.
const units = v => v.toLocaleString(undefined, { maximumFractionDigits: 2 });
const count = v => v.toLocaleString();
// Volumes are reported in m³ (liquids) or 10³m³ (gases), never to be added together: one column per unit
const volume = (field, unit) => r => (r.get("volume_unit") === unit ? r.get(field) : null);

// The log's columns, in groups (the table's header band; Columns shows or hides a group), each [key, label, value(row),
// format, the field it needs]; a column whose field the backend didn't send (the richer columns before the next
// update) is left out
const GROUPS = [
  ["Release", [
    ["incident_date", "Date"],
    ["incident_number", "Incident"],
    ["source", "Source"]]],
  ["Licensee", [
    ["licensee_name", "Licensee"],
    ["ba_code", "BA code"],
    ["group_name", "Company group"]]],
  ["Cause", [
    ["cause_category", "Cause category"],
    ["cause_type", "Cause"],
    ["failure_type", "Failure type"]]],
  ["Substance and volume", [
    ["substance", "Substance"],
    ["released_m3", "Released (m³)", volume("volume_released", "m3"), units, "volume_released"],
    ["released_e3m3", "Released (10³m³)", volume("volume_released", "103m3"), units, "volume_released"],
    ["recovered_m3", "Recovered (m³)", volume("volume_recovered", "m3"), units, "volume_recovered"],
    ["recovered_e3m3", "Recovered (10³m³)", volume("volume_recovered", "103m3"), units, "volume_recovered"],
    ["other_substances", "Other substances"]]],
  ["Where", [
    ["location", "Location"],
    ["field_centre", "Field centre"],
    ["jurisdiction", "Jurisdiction"],
    ["licence_number", "Licence"],
    ["licence_type", "Licence type"]]],
  ["Impact", [
    ["injuries", "Injuries", null, count],
    ["fatalities", "Fatalities", null, count],
    ["sensitive_area", "Sensitive area"],
    ["release_offsite", "Off-site"],
    ["environment_affected", "Environment affected"],
    ["area_affected", "Area affected"],
    ["public_affected", "Public affected"],
    ["wildlife_affected", "Wildlife / livestock"]]],
  ["Follow-up", [
    ["cleanup_date", "Cleanup date"],
    ["complete_date", "Completed"]]]
];

export default function IncidentsPage({ status, dataVersion }) {
  const { targets, target, setTarget, data, loading, error } = useTargetPage(status, "atlas.incidents.operator", getIncidents, dataVersion);
  const rows = useMemo(() => namedRows(data), [data]);
  // the log is AER's (Alberta) only: just the operators with Alberta data (all of them while the provinces are unknown,
  // a fresh database); a remembered pick without Alberta data goes back to All operators
  const albertan = useMemo(() => (targets.some(t => t.provinces?.length)
    ? targets.filter(t => (t.provinces || []).includes("AB")) : targets), [targets]);
  useEffect(() => {
    if (target && albertan.length && !albertan.some(t => t.name === target)) setTarget("");
  }, [albertan, target]);  // eslint-disable-line react-hooks/exhaustive-deps
  const columns = useMemo(() => {
    if (!data) return [];
    const has = new Set(data.fields);
    return GROUPS.flatMap(([group, cols]) => cols.filter(([key, , , , needs]) => has.has(needs || key))
      .map(([key, label, value, format]) => ({ key, label, group, value: value || (r => r.get(key)), format, digits: 2 })));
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
      <PageHeader title="Incidents" sub={`AER releases${data?.retrieved_at ? ` · retrieved ${data.retrieved_at}` : ""}`}>
        <OperatorSelect targets={albertan} value={target} onChange={setTarget} all />
      </PageHeader>

      {error && <div style={ui.alert}>{error}</div>}
      {figures && (
        <Figures dim={loading} items={[
          { label: "Releases", value: count(figures.releases) },
          { label: "In the last 12 months", value: count(figures.lastYear), note: `to ${figures.latest}` },
          { label: "Licensees", value: count(figures.licensees) },
          { label: "Recorded since", value: figures.first.slice(0, 4) }]} />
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
