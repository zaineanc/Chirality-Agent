// One well's or facility's monthly volumes (/map/detail's `production`) as Operator Data's monthly rows, so the page's
// views (Summary, Production, Water, Flaring and venting) draw them like an operator's. Every month from the first to
// the last reported is a row (a month without a report is zero), so "vs last month" compares neighbouring months.
// Wells: month, oil_m3, cond_m3, gas_e3m3, water_m3. Facilities: "<activity>_<product>" (Petrinex / BCER IDs, lower
// case): prod_oil, prod_gas, prod_cond, prod_water, prod_fshwtr, prod_brkwtr, inj_water, inj_steam, flare_gas,
// vent_gas, fuel_gas. Activity counts (spuds, deals, releases) don't exist for one point: null.
const daysIn = month => new Date(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0).getDate();
const nextMonth = month => {
  const y = Number(month.slice(0, 4)), m = Number(month.slice(5, 7));
  if (m === 12) return `${y + 1}-01`;
  return `${y}-${String(m + 1).padStart(2, "0")}`;
};

export function itemRows(detail) {
  const p = detail?.production;
  const months = p?.months || [];
  if (!months.length) return [];
  const facility = detail.kind === "facility";
  const pick = (...keys) => i => keys.reduce((t, k) => t + ((p[k] && p[k][i]) || 0), 0);
  // A well reports only what it produces; a facility also its injection, flaring, venting and fuel
  let fields = {
    oil_m3: pick("oil_m3"), condensate_m3: pick("cond_m3"), gas_e3m3: pick("gas_e3m3"), water_produced_m3: pick("water_m3"),
    source_water_m3: () => 0, water_injected_m3: () => 0, steam_injected_m3: () => 0, flared_e3m3: () => 0,
    vented_e3m3: () => 0, fuel_e3m3: () => 0
  };
  if (facility) {
    fields = {
      oil_m3: pick("prod_oil"), condensate_m3: pick("prod_cond"), gas_e3m3: pick("prod_gas"),
      water_produced_m3: pick("prod_water"), source_water_m3: pick("prod_fshwtr", "prod_brkwtr"),
      water_injected_m3: pick("inj_water"), steam_injected_m3: pick("inj_steam"), flared_e3m3: pick("flare_gas"),
      vented_e3m3: pick("vent_gas"), fuel_e3m3: pick("fuel_gas")
    };
  }
  const at = new Map(months.map((m, i) => [m.slice(0, 7), i]));
  const first = months[0].slice(0, 7), last = months[months.length - 1].slice(0, 7);
  const rows = [];
  for (let month = first; month <= last; month = nextMonth(month)) {
    const i = at.get(month);
    const row = { month, province: "All", days: daysIn(month), wells_spudded: null, facilities_acquired: null,
                  facilities_divested: null, releases: null };
    for (const [key, of] of Object.entries(fields)) {
      if (i == null) row[key] = 0;  // a month without a report
      else row[key] = of(i);
    }
    rows.push(row);
  }
  return rows;
}
