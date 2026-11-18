// Home's production rate (one switch in Layers, shared with More details): the average per day, as Atlas keeps
// production, or per month. A month's own figure becomes its total (× its days); a 12-month average becomes the
// average month (× 365.25 / 12).
export const RATES = [["day", "Daily"], ["month", "Monthly"]];
export const DAYS_PER_MONTH = 365.25 / 12;
export const daysIn = m => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();

// a 12-month average daily rate at the rate picked
export const avgAtRate = (perDay, rate) => (perDay == null ? null : rate === "month" ? perDay * DAYS_PER_MONTH : perDay);
// one month's average daily rate at the rate picked
export const monthAtRate = (perDay, month, rate) => (perDay == null || !month ? perDay
  : rate === "month" ? perDay * daysIn(month) : perDay);
// boe a day is always an average (a month's volume ÷ its days, or a 12-month average): every label says so (user,
// 2026-11-18). A month's total (boe/mo) is not.
export const BOE_D = "avg boe/d";
// "avg boe/d" (a month's or a 12-month average day) / "boe/mo"
export const rateUnit = (rate, unit = "boe") => (rate === "month" ? `${unit}/mo` : unit === "boe" ? BOE_D : `${unit}/d`);
