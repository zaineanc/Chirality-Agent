import { daysIn } from "../../utils/rate";

// A month's boe at the rate shown: "day" = the month's boe ÷ its days (avg boe/d), "month" = as is (boe/mo)
export function atRate(boe, month, rate) {
  if (rate === "day") return boe / daysIn(month);
  return boe;
}

// The calendar month `back` months before month ("YYYY-MM")
export function monthBefore(month, back) {
  const index = Number(month.slice(0, 4)) * 12 + Number(month.slice(5, 7)) - 1 - back;
  const year = Math.floor(index / 12);
  return `${year}-${String((index % 12) + 1).padStart(2, "0")}`;
}

// a change in % as the CSV gives it: one decimal, blank when there is none
export function roundPct(pct) {
  if (pct == null) return null;
  return pct.toFixed(1);
}
