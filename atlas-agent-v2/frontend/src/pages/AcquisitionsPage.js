import React, { useEffect, useMemo, useState } from "react";
import { BOE_D } from "../utils/rate";
import Figures from "../components/common/Figures";
import OperatorSelect from "../components/common/OperatorSelect";
import { Filter } from "../components/layout/FilterBar";
import PageHeader from "../components/common/PageHeader";
import useTargetPage from "../hooks/useTargetPage";
import { fileName } from "../components/tables/DataTable";
import { namedRows } from "../utils/rows";
import { monthLabel } from "../components/charts/TimeSeriesChart";
import { whole, signedPct } from "../utils/units";
import DealTimeline, { timelineMoves } from "../components/transfers/DealTimeline";
import { downloadTransferAssets, downloadTransferWells, getAcquisitions, getProduction, getTransferAssets,
         getTransferWells } from "../api/client";
import MoveAssets from "../components/transfers/MoveAssets";
import FillTable from "../components/tables/FillTable";
import SubNav from "../components/layout/SubNav";
import { ViewFrame } from "../components/layout/Frame";
import useMediaQuery from "../hooks/useMediaQuery";
import { Download, Layers3 } from "lucide-react";
import { toast } from "sonner";
import Icon from "../components/common/Icon";
import usePublicCompanies from "../hooks/usePublicCompanies";
import useRemembered from "../hooks/useRemembered";
import { kindMatches } from "../components/common/PublicTag";
import Chips from "../components/common/Chips";
import { ui } from "../styles/theme";

// Acquisitions: every operator move in Petrinex Facility Operator History (month × seller × buyer: asset transfers,
// mergers, internal moves), for every operator or one target's company group. For moves inside the volume data, the
// moved facilities' production in the 6 months after the move against the 6 months before, next to "typical" (what
// facilities of the same kind that didn't change hands did over the same months) and "vs typical" (actual ÷ expected).
// Headline figures, the moves, then a table per buyer.
const PROVINCES = { AB: "Alberta", SK: "Saskatchewan", BC: "British Columbia" };
const KINDS = { "asset transfer": "Asset transfer", merger: "Merger", internal: "Internal" };
const pct = v => signedPct(v);
const avg = v => whole(v);
// a well's rate: one decimal under 10 (small wells), else whole
const wellRate = v => {
  if (Math.abs(v) < 10) return Number(v).toFixed(1);
  return whole(v);
};

const col = (key, label, format, digits) => ({ key, label, value: r => r.get(key), format, digits });
// a company column: its ticker after the name when listed
const company = (key, label) => ({ ...col(key, label), tag: true });
// The page's sections, in its sub navigation: the timeline, the moves, every move's wells, facilities and pipelines
// (each a table with a CSV of every row) and the buyers; a section the operator has nothing for is left out
const TABS = [["timeline", "Timeline"], ["moves", "Moves"], ["wells", "Wells"], ["facilities", "Facilities"],
              ["pipelines", "Pipelines"], ["buyers", "Buyers"]];
const ASSET_TABS = ["wells", "facilities", "pipelines"];
const TYPES = [["all", "All"], ["public", "Public"], ["private", "Private"]];
const moveKey = (month, from, to) => `${month}|${from}|${to}`;
// one row per well event (UWI) and move: licence, UWI, surface and bottom-hole location, its production in the 12
// months before and after the move month and the latest month, and how many Alberta pipelines start or end at its site
// (one value per cell: the lines themselves are the Pipelines tab's rows, matched by site = the surface location)
const WELL_COLUMNS = [
  col("month", "Month", monthLabel), company("from_name", "Seller"), company("to_name", "Buyer"), col("province", "Prov."),
  col("licence_number", "Licence"), col("uwi", "UWI"), col("surface_location", "Surface location"),
  col("bh_location", "BH location"),
  col("boe_d_before", `Before (${BOE_D})`, wellRate, 1), col("boe_d_after", `After (${BOE_D})`, wellRate, 1),
  col("boe_d_latest", `Latest (${BOE_D})`, wellRate, 1),
  col("pipe_count", "Pipelines", whole, 0), col("licensee", "Licensee now"), col("side", "Now")];
// one row per facility and move: what it is, where, how many of the move's wells report to it, who operates it today
const FACILITY_COLUMNS = [
  col("month", "Month", monthLabel), company("from_name", "Seller"), company("to_name", "Buyer"), col("province", "Prov."),
  col("facility_id", "Facility"), col("facility_name", "Name"), col("subtype", "Type"), col("location", "Location"),
  col("wells", "Wells", whole, 0), col("operator_now", "Operator now"), col("side", "Now")];
// one row per Alberta pipeline and move: a line starting or ending at one of the move's well sites
const PIPELINE_COLUMNS = [
  col("month", "Month", monthLabel), company("from_name", "Seller"), company("to_name", "Buyer"),
  col("licence_line", "Licence-line"), col("from_location", "Pipeline from"), col("to_location", "Pipeline to"),
  col("site", "Well site"), col("substance", "Substance"), col("status", "Status"),
  col("length_m", "Length (m)", whole, 0), col("diameter_mm", "OD (mm)", undefined, 1),
  col("licensee", "Licensee now"), col("side", "Now")];
const ASSET_COLUMNS = { wells: WELL_COLUMNS, facilities: FACILITY_COLUMNS, pipelines: PIPELINE_COLUMNS };

// Columns in groups (the table's header band; Columns shows or hides a group)
const grouped = groups => groups.flatMap(([group, cols]) => cols.map(c => ({ ...c, group })));
// The production comparison, in both tables; `before` names the first column (a move's "Before", a buyer's "Taken on")
const production = before => ["Prod., 6-mo before vs after", [
  col("boe_d_before", `${before} (${BOE_D})`, avg),
  col("boe_d_after", `After (${BOE_D})`, avg),
  col("change", "Change", pct, 2),
  col("typical_change", "Typical", pct, 2),
  col("vs_typical", "vs typical", pct, 2)]];

const MOVE_COLUMNS = grouped([
  ["Move", [
    col("month", "Month", monthLabel),
    { key: "kind", label: "Kind", value: r => KINDS[r.get("kind")] || r.get("kind") },
    col("side", "Side"),
    { key: "province", label: "Province", value: r => PROVINCES[r.get("province")] || r.get("province") }]],
  ["Seller", [
    company("from_name", "Seller"),
    col("from_ba", "BA")]],
  ["Buyer", [
    company("to_name", "Buyer"),
    col("to_ba", "BA"),
    col("to_group", "Group")]],
  ["Facilities", [
    col("facilities", "Moved", whole, 0),
    col("producing", "Producing", whole, 0),
    col("facility_types", "Types")]],
  production("Before")
]);
const BUYER_COLUMNS = grouped([
  ["Buyer", [
    company("buyer", "Buyer")]],
  ["Activity", [
    col("moves", "Moves", whole, 0),
    col("facilities", "Facilities", whole, 0),
    col("producing", "Producing", whole, 0),
    col("first_month", "First", monthLabel),
    col("last_month", "Last", monthLabel)]],
  production("Taken on")
]);

// The headline figures from /data/acquisitions' summary; a figure the data can't give is left out (no value)
function figureItems(sum, target) {
  let latestNote = null;
  if (sum.latest_deal) latestNote = `latest ${monthLabel(sum.latest_deal)}`;
  let prodLabel = "Prod. moved";  // every operator: what changed hands; a target: what it took on
  if (target) prodLabel = "Prod. taken on";
  let prodBefore = null;
  if (sum.boe_d_before != null) prodBefore = whole(sum.boe_d_before);
  let after = null;
  if (sum.change != null) after = pct(sum.change);
  let typicalNote = null;
  if (sum.typical_change != null) {
    typicalNote = `typical ${pct(sum.typical_change)} · vs typical ${pct(sum.vs_typical)}`;
  }
  return [
    { label: "Deals (10+ fac.)", value: whole(sum.deals), note: `${whole(sum.moves)} moves` },
    { label: "Fac. moved", value: whole(sum.facilities) },
    { label: "Mergers", value: whole(sum.mergers), note: latestNote },
    { label: prodLabel, value: prodBefore, note: `${BOE_D}, 6-mo before` },
    { label: "After", value: after, note: typicalNote }];
}

export default function AcquisitionsPage({ status, dataVersion }) {
  const { targets, target, setTarget, data, loading, error } = useTargetPage(status, "atlas.acquisitions.operator",
                                                                            getAcquisitions, dataVersion);
  // Type: once a listed company is known (no data, no option); a move stays when either side is of the kind
  const listed = usePublicCompanies();
  const hasListed = Object.keys(listed).length > 0;
  const [savedKind, setKind] = useRemembered("atlas.acquisitions.kind", "all");
  let kind = "all";
  if (hasListed && TYPES.some(([k]) => k === savedKind)) kind = savedKind;
  const moves = useMemo(() => namedRows(data?.moves).filter(r => kindMatches(listed, r.get("from_name"), kind)
    || kindMatches(listed, r.get("to_name"), kind)), [data, listed, kind]);
  const buyers = useMemo(() => namedRows(data?.buyers).filter(r => kindMatches(listed, r.get("buyer"), kind)),
    [data, listed, kind]);
  const [production, setProduction] = useState(null);  // the target group's monthly rows, all provinces
  useEffect(() => {
    if (!target) return setProduction(null);
    let current = true;
    getProduction(target).then(d => { if (current) setProduction(d.rows.filter(r => r.province === "All")); })
      .catch(() => { if (current) setProduction(null); });
    return () => { current = false; };
  }, [target, dataVersion]);
  const [assetsOf, setAssetsOf] = useState(null);  // the move whose wells and pipelines are open
  const [tab, setTab] = useState("timeline");       // the section shown
  const phone = useMediaQuery("(max-width: 860px)"); // a phone: the page scrolls, tables keep a set height
  const [wellsData, setWellsData] = useState(null); // every move's wells (fetched with the operator's moves)
  const [assetData, setAssetData] = useState({});   // every move's facilities / pipelines, asked for when opened
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    let current = true;
    setWellsData(null);
    getTransferWells(target).then(d => { if (current) setWellsData(d); })
      .catch(() => { if (current) setWellsData(null); });
    return () => { current = false; };
  }, [target, dataVersion]);
  // each move's well and pipeline counts by its key
  const counts = useMemo(() => {
    const out = new Map();
    namedRows(wellsData?.counts).forEach(r => out.set(moveKey(r.get("month"), r.get("from_ba"), r.get("to_ba")),
      { wells: r.get("wells"), pipelines: r.get("pipelines") }));
    return out;
  }, [wellsData]);
  // the timeline: a move it can draw or (a target's) production
  const showTimeline = !target || timelineMoves(moves).length > 0 || (production || []).some(r => r.boe_per_day);
  // the sections with data (no data, no option): wells and pipelines by the moves' counts, facilities with any move
  const tabs = useMemo(() => {
    const has = { timeline: showTimeline, moves: true, facilities: true, wells: false, pipelines: false,
                  buyers: buyers.length > 0 };
    counts.forEach(c => {
      if (c.wells) has.wells = true;
      if (c.pipelines) has.pipelines = true;
    });
    return TABS.filter(([key]) => has[key]);
  }, [counts, showTimeline, buyers]);
  let tabOn = tab;  // a section the operator has nothing for falls back to the first it has
  if (!tabs.some(([key]) => key === tab)) tabOn = tabs[0][0];
  const countOf = (r, what) => (counts.get(moveKey(r.get("month"), r.get("from_ba"), r.get("to_ba"))) || {})[what] || 0;
  // a new operator: the facilities and pipelines tables are asked for again when opened
  useEffect(() => { setAssetData({}); }, [target, dataVersion]);
  useEffect(() => {
    if (tabOn !== "facilities" && tabOn !== "pipelines") return;
    if (assetData[tabOn]) return;
    let current = true;
    getTransferAssets(tabOn, target).then(d => { if (current) setAssetData(all => ({ ...all, [tabOn]: d })); })
      .catch(e => { if (current) toast.error(e.message); });
    return () => { current = false; };
  }, [tabOn, target, assetData]);  // eslint-disable-line react-hooks/exhaustive-deps
  // the open asset table's rows, total and whether only the newest are shown
  let assetTable = null;
  if (tabOn === "wells" && wellsData) {
    assetTable = { rows: namedRows(wellsData.wells), total: wellsData.total, truncated: wellsData.truncated };
  } else if (assetData[tabOn]) {
    const d = assetData[tabOn];
    assetTable = { rows: namedRows(d.rows), total: d.total, truncated: d.truncated };
  }
  const saveAssets = () => {
    setSaving(true);
    let download;  // the wells have their own CSV route; facilities and pipelines share one
    if (tabOn === "wells") download = downloadTransferWells(target);
    else download = downloadTransferAssets(tabOn, target);
    download.catch(e => toast.error(`Download failed: ${e.message}`)).finally(() => setSaving(false));
  };
  // the moves' columns the data has, after an Assets button per move (its wells, pipelines and their licences)
  const moveColumns = useMemo(() => {
    // the cell's value is the move's key (plain text, so search, sort and filters work); the button looks the move up
    const keyOf = r => `${r.get("month")}|${r.get("from_ba")}|${r.get("to_ba")}`;
    const byKey = new Map(moves.map(r => [keyOf(r), r]));
    const open = key => {
      const r = byKey.get(key);
      if (!r) return;
      setAssetsOf({ month: r.get("month"), from_ba: r.get("from_ba"), to_ba: r.get("to_ba"),
                    from_name: r.get("from_name"), to_name: r.get("to_name") });
    };
    const assets = { key: "assets", label: "Assets", tableOnly: true, value: keyOf,
                     format: key => (
                       <button type="button" style={s.assets} onClick={() => open(key)}>
                         <Icon as={Layers3} size={13} />Assets
                       </button>) };
    const columns = [assets, ...MOVE_COLUMNS.filter(c => data?.moves.fields.includes(c.key) || c.key === "kind"
      || c.key === "province")];
    if (counts.size) {  // each move's wells and the pipelines at their sites, beside its facilities
      const at = columns.findIndex(c => c.key === "facility_types") + 1;
      columns.splice(at, 0,
        { key: "wells", label: "Wells", group: "Facilities", value: r => countOf(r, "wells"), format: whole, digits: 0 },
        { key: "pipelines", label: "Pipelines", group: "Facilities", value: r => countOf(r, "pipelines"), format: whole,
          digits: 0 });
    }
    return columns;
  }, [data, moves, counts]);  // eslint-disable-line react-hooks/exhaustive-deps

  const sum = data?.summary;
  const range = data?.range;
  // only what has data: an operator with no moves gets one line instead of empty figures, charts and tables; the
  // timeline only with a move it can draw or (a target's) production
  const none = !!data && !moves.length;
  const slug = target || "all_operators";

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  // the months the production comparison covers, once the data has them
  let compared = "";
  if (range) compared = ` · prod. compared ${monthLabel(range.compared_from)} – ${monthLabel(range.compared_to)}`;
  let opacity = 1;  // faded while another operator loads
  if (loading) opacity = 0.5;
  // the sub navigation's right end: an asset table's CSV (and whether only its newest rows are shown), else the group
  let aside = null;
  if (ASSET_TABS.includes(tabOn) && assetTable) {
    aside = (
      <>
        {assetTable.truncated && (
          <span style={ui.muted}>Newest {whole(assetTable.rows.length)} of {whole(assetTable.total)}</span>
        )}
        <button type="button" style={s.download} disabled={saving} onClick={saveAssets}>
          <Icon as={Download} />CSV
        </button>
      </>
    );
  } else if (data?.group_name) {
    aside = <span style={ui.muted}>{data.group_name}</span>;
  }
  const fill = !phone;  // one screen on a wide window: the section fills the page below the sub navigation
  let pageStyle = s.page;
  if (phone) pageStyle = s.pagePhone;

  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Transfers" sub={`Petrinex${compared}`}>
        <OperatorSelect targets={targets} value={target} onChange={setTarget} all labelClassName="filter-label" />
        {hasListed && <Filter label="Type"><Chips label="Type" options={TYPES} value={kind} onChange={setKind} /></Filter>}
      </PageHeader>

      {error && <div style={ui.alert}>{error}</div>}
      {!data && loading && <div style={ui.muted}>Loading… (~20 s after an update)</div>}
      {sum && !none && <Figures dim={loading} items={figureItems(sum, target)} compact={fill} />}

      {data && none && <div style={{ ...ui.muted, opacity }}>No moves recorded.</div>}
      {data && !none && (
        <>
          <SubNav items={tabs} value={tabOn} onChange={setTab} label="Transfers" aside={aside} />
          <div style={{ ...s.section, opacity }}>
            {tabOn === "timeline" && (
              <div style={s.scroll}>
                <DealTimeline key={target} target={target} moves={moves} production={production} fill={fill} />
              </div>
            )}
            {tabOn === "moves" && (
              <FillTable fill={fill} key={target} columns={moveColumns} rows={moves} newestFirst collapsible={false}
                file={fileName("acquisitions", slug)} />
            )}
            {ASSET_TABS.includes(tabOn) && !assetTable && <div style={ui.muted}>Loading…</div>}
            {ASSET_TABS.includes(tabOn) && assetTable && (
              <FillTable fill={fill} key={`${target}|${tabOn}`} columns={ASSET_COLUMNS[tabOn]} rows={assetTable.rows}
                collapsible={false} file={fileName("transferred", tabOn, slug)} />
            )}
            {tabOn === "buyers" && (
              <FillTable fill={fill} key={target} columns={BUYER_COLUMNS} rows={buyers} collapsible={false}
                file={fileName("acquisitions_by_buyer", slug)} />
            )}
          </div>
        </>
      )}
      {assetsOf && <MoveAssets move={assetsOf} onClose={() => setAssetsOf(null)} />}
    </ViewFrame>
  );
}

const s = {
  // a wide window: the page fills the window under the top bar and never scrolls (App's fixed layout)
  page: { flex: 1, minHeight: 0, width: "100%",   // the whole window, edge to edge (a ViewFrame full)
          display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  section: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column" },
  scroll: { flex: 1, minHeight: 0, overflowY: "auto", paddingTop: 8 },
  assets: { ...ui.linkBtn, fontSize: 12, whiteSpace: "nowrap" },
  aside: { display: "flex", alignItems: "center", gap: 12 },
  download: { ...ui.button, ...ui.buttonSecondary, padding: "4px 10px", fontSize: 13 }
};
