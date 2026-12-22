import { useEffect, useMemo, useState } from "react";
import { getLandSaleProvinces, getLandSales } from "../../api/client";
import { LAND_SALE_PERIODS } from "../../constants/map";

// Land sales: the period chips' filters on a parcel's status (s) and sale date (d); "all" = no filter
const SOLD_OR_NOT = ["!=", ["get", "s"], "Offered"];
// the ISO date n months before today
const monthsAgo = n => {
  const d = new Date();
  d.setMonth(d.getMonth() - n);
  return d.toISOString().slice(0, 10);
};
// a period's start (ISO date) for the sales held: the latest sale's month, or the last 12 months
function periodStart(period, latest) {
  if (period === "month" && latest) return `${latest.slice(0, 7)}-01`;
  if (period === "year") return monthsAgo(12);
  return null;
}
// the map's filter for a period, and the same test on one feature's properties (the layer's count)
function landFilterOf(period, latest) {
  if (period === "next") return ["==", ["get", "s"], "Offered"];
  const start = periodStart(period, latest);
  if (!start) return null;
  return ["all", SOLD_OR_NOT, [">=", ["coalesce", ["get", "d"], ""], start]];
}
function inLandPeriod(p, period, latest) {
  if (period === "next") return p.s === "Offered";
  const start = periodStart(period, latest);
  if (!start) return true;
  return p.s !== "Offered" && (p.d || "") >= start;
}
// the Buyer filter: parcels whose buyer (SK: holder) contains the text, any case; joint bids match on either name
const buyerFilter = text => ["in", text.toLowerCase(), ["downcase", ["coalesce", ["get", "b"], ""]]];
const hasBuyer = (p, text) => (p.b || "").toLowerCase().includes(text.toLowerCase());
// every buyer name in the parcels (a joint bid's names one by one, their shares dropped), A to Z
function buyerNames(features) {
  const names = new Set();
  features.forEach(f => (f.properties.b || "").split("; ").forEach(n => {
    const name = n.replace(/\s*\([\d.]+%\)$/, "").trim();
    if (name) names.add(name);
  }));
  return [...names].sort((a, b) => a.localeCompare(b));
}

// The Map page's land sales layer: where sales are (asked once), each province's parcels (asked for while the layer
// is on) and the parcels shown under the period and Buyer filters; a failed request's message goes to setError
export default function useLandSales(on, mapProvince, landPeriod, landBuyer, setError) {
  const [landProvinces, setLandProvinces] = useState(null);         // { AB: parcels, SK: parcels }: where land sales are
  const [landData, setLandData] = useState({});                      // each province's parcels, asked for when shown
  useEffect(() => {
    let current = true;
    getLandSaleProvinces().then(d => { if (current) setLandProvinces(d); }).catch(() => { if (current) setLandProvinces({}); });
    return () => { current = false; };
  }, []);
  // the land sale provinces the map shows (one, or every one with sales while all provinces are on)
  const landShown = useMemo(() => Object.keys(landProvinces || {}).filter(p => !mapProvince || p === mapProvince),
                            [landProvinces, mapProvince]);
  useEffect(() => {
    if (!on) return;
    let current = true;
    landShown.filter(p => !landData[p]).forEach(p => getLandSales(p)
      .then(d => { if (current) setLandData(all => ({ ...all, [p]: d })); })
      .catch(e => { if (current) setError(e.message); }));
    return () => { current = false; };
  }, [on, landShown]);  // eslint-disable-line react-hooks/exhaustive-deps
  // the parcels shown, the periods they offer (Next only with parcels on offer) and the chosen one's filter and count
  const land = useMemo(() => {
    const parts = landShown.map(p => landData[p]).filter(Boolean);
    const latest = parts.map(d => d.sales?.[0]).filter(Boolean).sort().pop() || null;
    const periods = LAND_SALE_PERIODS.filter(([k]) => k !== "next" || parts.some(d => d.offered?.length));
    let period = landPeriod;
    if (!periods.some(([k]) => k === period)) period = "year";
    const features = parts.flatMap(d => d.features);
    const buyer = landBuyer.trim();
    let filter = landFilterOf(period, latest);
    if (buyer && filter) filter = ["all", filter, buyerFilter(buyer)];
    else if (buyer) filter = buyerFilter(buyer);
    const shown = f => inLandPeriod(f.properties, period, latest) && (!buyer || hasBuyer(f.properties, buyer));
    return { geojson: { type: "FeatureCollection", features }, periods, period, filter, buyers: buyerNames(features),
             count: features.filter(shown).length, loaded: parts.length > 0 };
  }, [landShown, landData, landPeriod, landBuyer]);
  return { land, landShown };
}
