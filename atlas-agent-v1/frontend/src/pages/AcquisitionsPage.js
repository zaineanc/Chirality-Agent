import React, { useEffect, useMemo, useState } from "react";
import { BOE_D } from "../utils/rate";
import Card from "../components/common/Card";
import Figures from "../components/common/Figures";
import OperatorSelect from "../components/common/OperatorSelect";
import PageHeader from "../components/common/PageHeader";
import useTargetPage from "../hooks/useTargetPage";
import DataTable, { fileName } from "../components/data/DataTable";
import { namedRows } from "../utils/rows";
import { monthLabel } from "../components/data/TimeSeriesChart";
import { whole, signedPct } from "../components/data/units";
import DealTimeline, { timelineMoves } from "../components/data/DealTimeline";
import { downloadTransferWells, getAcquisitions, getProduction, getTransferWells } from "../api/client";
import MoveAssets from "../components/data/MoveAssets";
import { Download, Layers3 } from "lucide-react";
import { toast } from "sonner";
import Icon from "../components/common/Icon";
import { ui, styleIf } from "../styles/theme";

// Acquisitions: every operator move in Petrinex Facility Operator History (month × seller × buyer: asset transfers,
// mergers, internal moves), for every operator or one target's company group. For moves inside the volume data, the
// moved facilities' production in the 6 months after the move against the 6 months before, next to "typical" (what
// facilities of the same kind that didn't change hands did over the same months) and "vs typical" (actual ÷ expected).
// Headline figures, the moves, then a table per buyer.
const PROVINCES = { AB: "Alberta", SK: "Saskatchewan", BC: "British Columbia" };
const KINDS = { "asset transfer": "Asset transfer", merger: "Merger", internal: "Internal" };
const pct = v => signedPct(v);
const avg = v => whole(v);

const col = (key, label, format, digits) => ({ key, label, value: r => r.get(key), format, digits });
// The Assets filter: every move, or only those with wells (or pipelines at their wells' sites), by /data/acquisitions/wells
const ASSETS = [["all", "All"], ["wells", "Wells"], ["pipelines", "Pipelines"]];
const moveKey = (month, from, to) => `${month}|${from}|${to}`;
// one row per well and move: its licence, surface location and the Alberta pipelines starting or ending there
const WELL_COLUMNS = [
  col("month", "Month", monthLabel), col("from_name", "Seller"), col("to_name", "Buyer"), col("province", "Prov."),
  col("licence_number", "Licence"), col("surface_location", "Surface location"),
  col("pipe_from", "Pipeline from"), col("pipe_to", "Pipeline to"), col("pipe_lines", "Licence-line"),
  col("pipe_count", "Pipelines", whole, 0), col("licensee", "Licensee now"), col("side", "Now")];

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
    col("from_name", "Seller"),
    col("from_ba", "BA")]],
  ["Buyer", [
    col("to_name", "Buyer"),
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
    col("buyer", "Buyer")]],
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
  const moves = useMemo(() => namedRows(data?.moves), [data]);
  const buyers = useMemo(() => namedRows(data?.buyers), [data]);
  const [production, setProduction] = useState(null);  // the target group's monthly rows, all provinces
  useEffect(() => {
    if (!target) return setProduction(null);
    let current = true;
    getProduction(target).then(d => { if (current) setProduction(d.rows.filter(r => r.province === "All")); })
      .catch(() => { if (current) setProduction(null); });
    return () => { current = false; };
  }, [target, dataVersion]);
  const [assetsOf, setAssetsOf] = useState(null);  // the move whose wells and pipelines are open
  const [asset, setAsset] = useState("all");        // the Assets filter
  const [wellsData, setWellsData] = useState(null); // every move's wells (fetched with the operator's moves)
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
  // the filter's options with data (no data, no option)
  const assetOptions = useMemo(() => {
    const has = { all: true, wells: false, pipelines: false };
    counts.forEach(c => {
      if (c.wells) has.wells = true;
      if (c.pipelines) has.pipelines = true;
    });
    return ASSETS.filter(([key]) => has[key]);
  }, [counts]);
  let assetOn = asset;  // an option the operator has no data for falls back to All
  if (!assetOptions.some(([key]) => key === asset)) assetOn = "all";
  const countOf = (r, what) => (counts.get(moveKey(r.get("month"), r.get("from_ba"), r.get("to_ba"))) || {})[what] || 0;
  const shownMoves = useMemo(() => {
    if (assetOn === "all") return moves;
    return moves.filter(r => countOf(r, assetOn) > 0);
  }, [moves, assetOn, counts]);  // eslint-disable-line react-hooks/exhaustive-deps
  const wellRows = useMemo(() => {
    const rows = namedRows(wellsData?.wells);
    if (assetOn === "pipelines") return rows.filter(r => r.get("pipe_count") > 0);
    return rows;
  }, [wellsData, assetOn]);
  const saveWells = () => {
    setSaving(true);
    downloadTransferWells(target).catch(e => toast.error(`Download failed: ${e.message}`)).finally(() => setSaving(false));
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
                         <Icon as={Layers3} size={13} />Wells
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
  const timeline = !target || timelineMoves(moves).length > 0 || (production || []).some(r => r.boe_per_day);
  const slug = target || "all_operators";

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  // the months the production comparison covers, once the data has them
  let compared = "";
  if (range) compared = ` · prod. compared ${monthLabel(range.compared_from)} – ${monthLabel(range.compared_to)}`;
  let opacity = 1;  // faded while another operator loads
  if (loading) opacity = 0.5;

  return (
    <div style={ui.page}>
      <PageHeader title="Transfers" sub={`Petrinex${compared}`}>
        <OperatorSelect targets={targets} value={target} onChange={setTarget} all />
      </PageHeader>

      {error && <div style={ui.alert}>{error}</div>}
      {!data && loading && <div style={ui.muted}>Loading… (~20 s after an update)</div>}
      {sum && !none && (
        <Figures dim={loading} items={figureItems(sum, target)} />
      )}

      {data && none && <div style={{ ...ui.muted, opacity }}>No moves recorded.</div>}
      {data && !none && (
        <div style={{ ...s.stack, opacity }}>
          {timeline && (
            <Card title="Timeline" aside={data.group_name && <span style={ui.muted}>{data.group_name}</span>}>
              <DealTimeline key={target} target={target} moves={moves} production={production} />
            </Card>
          )}

          {assetOptions.length > 1 && (
            <div style={s.filter} role="group" aria-label="Assets">
              <span style={ui.muted}>Assets</span>
              {assetOptions.map(([key, label]) => (
                <button key={key} type="button" aria-pressed={assetOn === key}
                  style={styleIf(ui.chip, assetOn === key, ui.chipOn)} onClick={() => setAsset(key)}>{label}</button>
              ))}
            </div>
          )}

          <Card title="Moves" aside={data.group_name && <span style={ui.muted}>{data.group_name}</span>}>
            <DataTable key={`${target}|${assetOn}`} columns={moveColumns} rows={shownMoves} newestFirst
              collapsible={false} height={480} file={fileName("acquisitions", slug, assetOn)} />
          </Card>

          {assetOn !== "all" && wellsData && (
            <Card title="Wells" aside={(
              <span style={s.aside}>
                {wellsData.truncated && <span style={ui.muted}>Newest {whole(wellsData.wells.rows.length)} of {whole(wellsData.total)}</span>}
                <button type="button" style={s.download} disabled={saving} onClick={saveWells}>
                  <Icon as={Download} />CSV
                </button>
              </span>)}>
              <DataTable key={`${target}|${assetOn}`} columns={WELL_COLUMNS} rows={wellRows}
                collapsible={false} height={480} file={fileName("transferred_wells", slug, assetOn)} />
            </Card>
          )}

          {assetsOf && <MoveAssets move={assetsOf} onClose={() => setAssetsOf(null)} />}

          {buyers.length > 0 && (
            <Card title="By buyer">
              <DataTable key={target} columns={BUYER_COLUMNS} rows={buyers} collapsible={false} height={420}
                file={fileName("acquisitions_by_buyer", slug)} />
            </Card>
          )}
        </div>
      )}
    </div>
  );
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 16 },
  assets: { ...ui.linkBtn, fontSize: 12, whiteSpace: "nowrap" },
  filter: { display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" },
  aside: { display: "flex", alignItems: "center", gap: 12 },
  download: { ...ui.button, ...ui.buttonSecondary, padding: "4px 10px", fontSize: 13 }
};
