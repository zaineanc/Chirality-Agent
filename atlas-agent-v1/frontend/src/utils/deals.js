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
    const merger = kind === "merger" ? " (merger)" : "";
    const text = side === "Sold" ? `Sold ${whole(n)} facilities to ${buyer}${merger}`
      : side ? `Bought ${whole(n)} facilities from ${seller}${merger}`
      : `${seller} → ${buyer}: ${whole(n)} facilities${merger}`;
    const mark = byMonth.get(i) || { i, kind: "sell", deals: [] };
    if (side !== "Sold") mark.kind = side ? "buy" : "change";
    mark.deals.push([n, text]);
    byMonth.set(i, mark);
  }
  return [...byMonth.values()].map(m => {
    const deals = m.deals.sort((a, b) => b[0] - a[0]);
    const lines = deals.slice(0, MAX_LINES).map(d => d[1]);
    if (deals.length > MAX_LINES) lines.push(`and ${deals.length - MAX_LINES} more`);
    return { i: m.i, kind: m.kind, lines };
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
