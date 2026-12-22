// Shared by the Land Sales page and its sale detail: money, a sale's name and the period the map shows it in
import { compact } from "../../utils/units";

export const PROVINCE_COLOURS = { AB: "var(--series-blue)", BC: "var(--series-green)", SK: "var(--series-orange)" };
const YEAR_MS = 365 * 24 * 3600 * 1000;

// "$1.58B", "$993M", "$12.3k"
export function money(v) {
  if (v == null) return "—";
  if (Math.abs(v) >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
  return `$${compact(v)}`;
}

// $/ha as a whole number of dollars
export function perHa(v) {
  if (v == null) return "—";
  return `$${Math.round(v).toLocaleString()}`;
}

// A sale's name: its date ("Nov 18, 2026"), or its month for a month-grouped province ("Oct 2026")
export function saleLabel(sale) {
  if (sale.key.length === 7) {
    return new Date(`${sale.key}-01T00:00:00`).toLocaleDateString(undefined, { month: "short", year: "numeric" });
  }
  return dayLabel(sale.key);
}

export function dayLabel(date) {
  return new Date(`${date}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

// The map's land layer period that shows a sale: the next sales, the last 12 months, else every sale
export function mapPeriod(sale) {
  if (sale.offered) return "next";
  if (Date.now() - new Date(`${sale.date}T00:00:00`).getTime() < YEAR_MS) return "year";
  return "all";
}
