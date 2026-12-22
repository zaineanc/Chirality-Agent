import { fracs } from "./fracView";
import { outlook, quarters } from "./outlookView";
import { summary } from "./summaryView";
import { production } from "./productionView";
import { areas } from "./areasView";
import { water } from "./waterView";
import { flaring } from "./flaringView";
import { activity } from "./activityView";

// The Data overview's views. Each is built from the page's picks (ctx) and gives the page what it shows:
//   { key, label, rail: { value, sub, trend }, kpis: [StatTiles tiles], controls: [{ key, label, options, value }],
//     legend: [{ label, color }], render(height) => the chart (height undefined: its natural height, on a phone),
//     flow: true when it is not a chart but content of its own height (scrolls in the stage), empty: text when there is
//     nothing to draw in the months shown, has: false when the operator (or item) has nothing for this view in any month
//     (the page then leaves the view out; chips and lines follow the same rule, over every month, so nothing jumps
//     as the range moves),
//     table: { columns, rows, file, newestFirst, actions } (Show as table) }
// ctx: { rows (every month of the province picked), shown (the months in range), startAt / end (indexes of the first
// and last month shown in rows), rate ("day" | "month"), province, opts (each view's own picks), areas, areasLoading,
// fileFor(what, perRate), exportAll, exporting, deals (the group's facility moves as namedRows: marked on the charts),
// wells (the group's wells by current status in the province: { producing, injection, suspended, ... }; null loading),
// item (a well's or facility's /map/detail when one is open instead of the whole operator; rows are then its months) }

export const VIEWS = [summary, production, quarters, outlook, areas, water, flaring, activity, fracs];
// one well or facility: no areas or activity (an operator's), and flaring only where a facility reports it
export const ITEM_VIEWS = [summary, production, water, flaring];
