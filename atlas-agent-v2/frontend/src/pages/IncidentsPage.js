import React, { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import Figures from "../components/common/Figures";
import OperatorSelect from "../components/common/OperatorSelect";
import PageHeader from "../components/common/PageHeader";
import { ViewFrame } from "../components/layout/Frame";
import useTargetPage from "../hooks/useTargetPage";
import { fileName } from "../components/tables/DataTable";
import FillTable from "../components/tables/FillTable";
import useMediaQuery from "../hooks/useMediaQuery";
import { namedRows } from "../utils/rows";
import { downloadIncidents, getIncidents, postIncidentRows } from "../api/client";
import { ui } from "../styles/theme";

// Incidents: every release AER has recorded (FIS Incident Release Report), for every operator or one target's company
// group, as one table with search, the filter menu, pages and a CSV export. The log is too large to send whole
// (130,000+ releases): GET /data/incidents gives the columns, figures and filter choices, and the table asks
// POST /data/incidents/rows for each page (search, filters and sorting run on the backend); newest release first.
const units = v => v.toLocaleString(undefined, { maximumFractionDigits: 2 });
const count = v => v.toLocaleString();
const SEARCH_WAIT = 250;  // ms after the last key typed before the search is sent

// The log's columns, in groups (the table's header band; Columns shows or hides a group), each [key, label, format];
// volumes come one column per unit (m³ liquids, 10³m³ gases, never added together); a column the backend didn't send
// (the richer columns before the next update) is left out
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
    ["released_m3", "Released (m³)", units],
    ["released_e3m3", "Released (10³m³)", units],
    ["recovered_m3", "Recovered (m³)", units],
    ["recovered_e3m3", "Recovered (10³m³)", units],
    ["other_substances", "Other"]]],
  ["Where", [
    ["location", "Location"],
    ["field_centre", "Field centre"],
    ["jurisdiction", "Jurisdiction"],
    ["licence_number", "Lic."],
    ["licence_type", "Lic. type"]]],
  ["Impact", [
    ["injuries", "Injuries", count],
    ["fatalities", "Fatalities", count],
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
    return GROUPS.flatMap(([group, cols]) => cols.filter(([key]) => has.has(key))
      .map(([key, label, format]) => ({ key, label, group, value: r => r.get(key), format, digits: 2 })));
  }, [data]);

  // The page of rows the table shows: { fields, rows, page, matched, total }. Each query gets a number; an answer to
  // an older one (a slow reply overtaken by the next key typed) is dropped. A new search waits for typing to pause.
  const [page, setPage] = useState(null);
  const [pageError, setPageError] = useState(null);
  const asked = useRef(0);
  const last = useRef(null);   // the last query sent: asked again when the data changes
  const timer = useRef(null);
  const fetchPage = query => {
    const id = ++asked.current;
    last.current = query;
    postIncidentRows(query)
      .then(answer => {
        if (id !== asked.current) return;
        setPage(answer);
        setPageError(null);
      })
      .catch(e => {
        if (id === asked.current) setPageError(e.message);
      });
  };
  const onQuery = query => {
    const withTarget = { ...query, target };
    clearTimeout(timer.current);
    if (last.current && last.current.target === target && last.current.search !== query.search) {
      timer.current = setTimeout(() => fetchPage(withTarget), SEARCH_WAIT);
    } else {
      fetchPage(withTarget);
    }
  };
  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => {
    if (last.current) fetchPage(last.current);
  }, [dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps
  const rows = useMemo(() => namedRows(page), [page]);
  const figures = data?.figures;
  const file = fileName("aer_releases", target || "all_operators", figures?.first, figures?.latest);
  const onExport = (query, exported) => {
    downloadIncidents({ ...query, target }, exported, `${file}.csv`).catch(e => toast.error(`Download failed: ${e.message}`));
  };

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  let retrieved = "";
  if (data?.retrieved_at) retrieved = ` · retrieved ${data.retrieved_at}`;
  // the Releases card: loading, none recorded, or the table (faded while another operator loads)
  let releases = null;
  if (!data && loading) {
    releases = <div style={ui.muted}>Loading…</div>;
  } else if (data && !figures) {
    releases = <div style={ui.muted}>No releases recorded.</div>;
  } else if (data) {
    let opacity = 1;
    if (loading) opacity = 0.5;
    // until the first page arrives: no rows, the scope's count
    let server = { kinds: data.kinds, rows: [], page: 0, matched: 0, total: figures.releases, onQuery, onExport };
    if (page) server = { ...server, rows, page: page.page, matched: page.matched, total: page.total };
    releases = (
      <div style={{ ...s.section, opacity }}>
        <FillTable fill={fill} fallback={640} key={target} columns={columns} server={server} collapsible={false}
          file={file} />
      </div>
    );
  }

  let pageStyle = s.page;  // one screen on a wide window (App's fixed layout); a phone scrolls
  if (phone) pageStyle = s.pagePhone;
  let sub = `AER releases${retrieved}`;
  if (data?.group_name) sub = `${sub} · ${data.group_name}`;
  let since = "";
  if (figures?.first) since = figures.first.slice(0, 4);
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Incidents" sub={sub}>
        <OperatorSelect targets={albertan} value={target} onChange={setTarget} all labelClassName="filter-label" />
      </PageHeader>

      {(error || pageError) && <div style={ui.alert}>{error || pageError}</div>}
      {figures && (
        <Figures dim={loading} compact={fill} items={[
          { label: "Releases", value: count(figures.releases) },
          { label: "Last 12-mo", value: count(figures.last_year), note: `to ${figures.latest}` },
          { label: "Licensees", value: count(figures.licensees) },
          { label: "Since", value: since }]} />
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
