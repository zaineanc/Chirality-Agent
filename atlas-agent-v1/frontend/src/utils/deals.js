import { whole } from "../components/data/units";

// Acquisitions as chart marks (TimeSeriesChart / ColumnChart `marks`): the deals among /data/acquisitions' moves
// (namedRows), on the months shown. A deal = DEAL_FACILITIES+ facilities in one move, or a merger; internal moves and
// moves within a target's group are left out. With a "side" (a target's moves) a month is a purchase when it has one,
// else a sale; without one (every operator) each line names seller and buyer.
export const DEAL_FACILITIES = 10;  // as backend/pipeline/gold/transfers.py
const MAX_LINES = 4;

export function dealMarks(moves, months, { min = DEAL_FACILITIES } = {}) {
  const at = new Map(months.map((m, i) => [m, i]));
  const byMonth = new Map();
  for (const r of moves) {
    const kind = r.get("kind"), side = r.get("side"), n = r.get("facilities") || 0;
    if (kind === "internal" || side === "Within the group" || (n < min && kind !== "merger")) continue;
    const i = at.get(r.get("month"));
    if (i == null) continue;
    const seller = r.get("from_name") || r.get("from_ba"), buyer = r.get("to_name") || r.get("to_ba");
    let merger = "";
    if (kind === "merger") merger = " (merger)";
    // a target's own sale or purchase, or (every operator) a change of hands
    let text = `${seller} → ${buyer}: ${whole(n)} fac.${merger}`;
    if (side === "Sold") text = `Sold ${whole(n)} fac. to ${buyer}${merger}`;
    else if (side) text = `Bought ${whole(n)} fac. from ${seller}${merger}`;
    const mark = byMonth.get(i) || { i, kind: "sell", deals: [] };
    // a month with a purchase is a purchase, even with a sale too; every operator's moves are changes of hands
    if (!side) mark.kind = "change";
    else if (side !== "Sold") mark.kind = "buy";
    // the short label the chart writes beside the flag (BarrelTrace's "From Bonavista Energy"): the other side
    let label = `${seller} → ${buyer}`;
    if (side === "Sold") label = `To ${buyer}`;
    else if (side) label = `From ${seller}`;
    mark.deals.push([n, text, label]);
    byMonth.set(i, mark);
  }
  return [...byMonth.values()].map(m => {
    const deals = m.deals.sort((a, b) => b[0] - a[0]);
    const lines = deals.slice(0, MAX_LINES).map(d => d[1]);
    if (deals.length > MAX_LINES) lines.push(`+${deals.length - MAX_LINES} more`);
    // size: the month's facilities, so a chart labels its largest deals first
    return { i: m.i, kind: m.kind, lines, label: deals[0][2], size: deals.reduce((t, d) => t + d[0], 0) };
  });
}

// Every month from `first` to `last` ("YYYY-MM"), for a chart's axis
export function monthsBetween(first, last) {
  const out = [];
  let [y, m] = first.split("-").map(Number);
  const [ly, lm] = last.split("-").map(Number);
  while (y < ly || (y === ly && m <= lm)) {
    out.push(`${y}-${String(m).padStart(2, "0")}`);
    m += 1;
    if (m > 12) { m = 1; y += 1; }
  }
  return out;
}
