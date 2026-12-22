import React, { useEffect, useMemo } from "react";
import Figures from "../components/common/Figures";
import OperatorSelect from "../components/common/OperatorSelect";
import PageHeader from "../components/common/PageHeader";
import { ViewFrame } from "../components/layout/Frame";
import useTargetPage from "../hooks/useTargetPage";
import { fileName } from "../components/tables/DataTable";
import FillTable from "../components/tables/FillTable";
import useMediaQuery from "../hooks/useMediaQuery";
import { namedRows } from "../utils/rows";
import { getIncidents } from "../api/client";
import { ui } from "../styles/theme";

// Incidents: every release AER has recorded (FIS Incident Release Report), for every operator or one target's company
// group, as one table with search, the filter menu, pages and a CSV export. Rows come as arrays in the order of
// `fields` (GET /data/incidents); the newest release is shown first.
const units = v => v.toLocaleString(undefined, { maximumFractionDigits: 2 });
const count = v => v.toLocaleString();
// Volumes are reported in m³ (liquids) or 10³m³ (gases), never to be added together: one column per unit
const volume = (field, unit) => r => {
  if (r.get("volume_unit") === unit) return r.get(field);
  return null;
};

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
    ["group_name", "Group"]]],
  ["Cause", [
    ["cause_category", "Category"],
    ["cause_type", "Cause"],
    ["failure_type", "Failure"]]],
  ["Substance", [
    ["substance", "Substance"],
    ["released_m3", "Released (m³)", volume("volume_released", "m3"), units, "volume_released"],
    ["released_e3m3", "Released (10³m³)", volume("volume_released", "103m3"), units, "volume_released"],
    ["recovered_m3", "Recovered (m³)", volume("volume_recovered", "m3"), units, "volume_recovered"],
    ["recovered_e3m3", "Recovered (10³m³)", volume("volume_recovered", "103m3"), units, "volume_recovered"],
    ["other_substances", "Other"]]],
  ["Where", [
    ["location", "Location"],
    ["field_centre", "Field centre"],
    ["jurisdiction", "Jurisdiction"],
    ["licence_number", "Lic."],
    ["licence_type", "Lic. type"]]],
  ["Impact", [
    ["injuries", "Injuries", null, count],
    ["fatalities", "Fatalities", null, count],
    ["sensitive_area", "Sensitive area"],
    ["release_offsite", "Off-site"],
    ["environment_affected", "Environment"],
    ["area_affected", "Area"],
    ["public_affected", "Public"],
    ["wildlife_affected", "Wildlife/livestock"]]],
  ["Follow-up", [
    ["cleanup_date", "Cleanup"],
    ["complete_date", "Completed"]]]
];

export default function IncidentsPage({ status, dataVersion }) {
  const { targets, target, setTarget, data, loading, error } = useTargetPage(status, "atlas.incidents.operator", getIncidents, dataVersion);
  const rows = useMemo(() => namedRows(data), [data]);
  const phone = useMediaQuery("(max-width: 860px)");  // a phone: the page scrolls, the table keeps a set height
  const fill = !phone;
  // the log is AER's (Alberta) only: just the operators with Alberta data (all of them while the provinces are unknown,
  // a fresh database); a remembered pick without Alberta data goes back to All operators
  const albertan = useMemo(() => {
    if (!targets.some(t => t.provinces?.length)) return targets;
    return targets.filter(t => (t.provinces || []).includes("AB"));
  }, [targets]);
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

  let retrieved = "";
  if (data?.retrieved_at) retrieved = ` · retrieved ${data.retrieved_at}`;
  // the Releases card: loading, none recorded, or the table (faded while another operator loads)
  let releases = null;
  if (!data && loading) {
    releases = <div style={ui.muted}>Loading…</div>;
  } else if (data && !rows.length) {
    releases = <div style={ui.muted}>No releases recorded.</div>;
  } else if (data) {
    let opacity = 1;
    if (loading) opacity = 0.5;
    releases = (
      <div style={{ ...s.section, opacity }}>
        <FillTable fill={fill} fallback={640} key={target} columns={columns} rows={rows} newestFirst collapsible={false}
          file={fileName("aer_releases", target || "all_operators", figures?.first, figures?.latest)} />
      </div>
    );
  }

  let pageStyle = s.page;  // one screen on a wide window (App's fixed layout); a phone scrolls
  if (phone) pageStyle = s.pagePhone;
  let sub = `AER releases${retrieved}`;
  if (data?.group_name) sub = `${sub} · ${data.group_name}`;
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Incidents" sub={sub}>
        <OperatorSelect targets={albertan} value={target} onChange={setTarget} all inline />
      </PageHeader>

      {error && <div style={ui.alert}>{error}</div>}
      {figures && (
        <Figures dim={loading} compact={fill} items={[
          { label: "Releases", value: count(figures.releases) },
          { label: "Last 12-mo", value: count(figures.lastYear), note: `to ${figures.latest}` },
          { label: "Licensees", value: count(figures.licensees) },
          { label: "Since", value: figures.first.slice(0, 4) }]} />
      )}
      {data && !data.detailed && (
        <div style={ui.warning}>Location, lic. and impact columns: after next update.</div>
      )}

      {releases}
    </ViewFrame>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%",   // the whole window, edge to edge (a ViewFrame full)
          display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  section: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }
};
