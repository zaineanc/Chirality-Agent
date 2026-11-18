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
import { getAcquisitions, getProduction } from "../api/client";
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

const col = (key, label, format, digits) => ({ key, label, value: r => r.get(key), format, digits });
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
  const moveColumns = useMemo(() => MOVE_COLUMNS.filter(c => data?.moves.fields.includes(c.key) || c.key === "kind"
    || c.key === "province"), [data]);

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
      <PageHeader title="Acquisitions" sub={`Petrinex${compared}`}>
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

          <Card title="Moves" aside={data.group_name && <span style={ui.muted}>{data.group_name}</span>}>
            <DataTable key={target} columns={moveColumns} rows={moves} newestFirst collapsible={false} height={480}
              file={fileName("acquisitions", slug)} />
          </Card>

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
  stack: { display: "flex", flexDirection: "column", gap: 16 }
};
