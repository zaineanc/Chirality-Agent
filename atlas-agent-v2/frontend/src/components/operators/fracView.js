import React from "react";
import ColumnChart from "../charts/ColumnChart";
import BarList from "../charts/BarList";
import { monthLabel } from "../charts/TimeSeriesChart";
import { BLUE, whole } from "../../utils/units";
import { ui } from "../../styles/theme";

// The Operators page's Fracs view: the frac jobs on the wells the operator holds (AER and BCER disclosures,
// /data/fracs), in the months shown and the province picked. Show: Jobs, Water or Proppant per month (columns), or
// Chemicals (the additives pumped: no base fluid, proppant or energizer; largest estimated mass first). The table lists
// the jobs (each opens its well on this page) or the products.
// ctx.fracs = { jobs: { fields, rows }, products: { fields, rows } }, ctx.fracsLoading, ctx.openWell(id, name).

const MAX_BARS = 12;
const objects = block => {
  if (!block) return [];
  return block.rows.map(r => Object.fromEntries(block.fields.map((f, k) => [f, r[k]])));
};
const inProvince = (list, province) => {
  if (province === "All") return list;
  return list.filter(x => x.province === province);
};
// a mass in kg, or tonnes from 10 t up
const mass = kg => {
  if (!kg) return null;
  if (kg >= 10000) return `${whole(kg / 1000)} t`;
  return `${whole(kg)} kg`;
};
const share = v => {
  if (v == null) return "";
  return String(Number(Number(v).toPrecision(3)));
};
const sum = (list, key) => list.reduce((t, x) => t + (x[key] || 0), 0);
const SHOW_TITLE = { jobs: "Frac jobs", water: "Frac water (m³)", proppant: "Proppant (t)" };

export function fracs(ctx) {
  const { rows, shown, province, opts } = ctx;
  const months = shown.map(r => r.month);
  const allMonths = new Set(rows.map(r => r.month));
  const first = months[0];
  const last = months[months.length - 1];
  const jobsAll = inProvince(objects(ctx.fracs?.jobs), province).filter(j => allMonths.has(j.month));
  const productsAll = inProvince(objects(ctx.fracs?.products), province).filter(p => allMonths.has(p.month));
  const jobs = jobsAll.filter(j => j.month >= first && j.month <= last);
  const products = productsAll.filter(p => p.month >= first && p.month <= last);

  // Show: only what the operator has in some month (decided on every month, so chips don't come and go with the range)
  const options = [["jobs", "Jobs"]];
  if (jobsAll.some(j => j.water_m3)) options.push(["water", "Water"]);
  if (jobsAll.some(j => j.proppant_t)) options.push(["proppant", "Proppant"]);
  if (productsAll.length) options.push(["chemicals", "Chemicals"]);
  let show = "jobs";
  if (options.some(([key]) => key === opts.fracs)) show = opts.fracs;
  const purposes = [...new Set(productsAll.map(p => p.purpose))].sort();
  let purpose = "all";
  if (purposes.includes(opts.fracPurpose)) purpose = opts.fracPurpose;

  // per month shown: the jobs counted (no key) or one of their amounts added up
  const amountOf = (j, key) => {
    if (!key) return 1;
    return j[key] || 0;
  };
  const perMonth = key => months.map(m => jobs.filter(j => j.month === m).reduce((t, j) => t + amountOf(j, key), 0));
  const wells = new Set(jobs.map(j => j.id)).size;
  const biocide = sum(jobs, "biocide_kg");
  const kpis = [
    { key: "jobs", label: "Jobs", value: whole(jobs.length), sub: `${whole(wells)} wells` },
    { key: "water", label: "Water (m³)", value: whole(sum(jobs, "water_m3")) },
    { key: "proppant", label: "Proppant (t)", value: whole(sum(jobs, "proppant_t")) },
    { key: "biocide", label: "Biocide (est.)", value: mass(biocide) }
  ].filter(k => k.value != null);

  let controls = [];
  if (options.length > 1) controls.push({ key: "fracs", label: "Show", value: show, options });
  if (show === "chemicals" && purposes.length > 1) {
    controls.push({ key: "fracPurpose", label: "Purpose", value: purpose,
                    options: [["all", "All"], ...purposes.map(p => [p, p])] });
  }

  // the products in range (and purpose), summed over months: largest estimated mass first
  const picked = products.filter(p => purpose === "all" || p.purpose === purpose);
  const byProduct = new Map();
  picked.forEach(p => {
    const key = `${p.purpose}|${p.trade}|${p.supplier}`;
    const got = byProduct.get(key) || { purpose: p.purpose, trade: p.trade, supplier: p.supplier, jobs: 0, kg: 0 };
    got.jobs += p.jobs;
    got.kg += p.kg || 0;
    byProduct.set(key, got);
  });
  const productRows = [...byProduct.values()].sort((a, b) => b.kg - a.kg || b.jobs - a.jobs);

  let empty = null;
  if (ctx.fracsLoading) empty = "Loading fracs…";
  else if (!jobs.length) empty = "No frac jobs in range.";

  const renderChemicals = () => {
    const total = sum(productRows, "kg") || 1;
    const items = productRows.slice(0, MAX_BARS).map(p => ({
      key: `${p.purpose}|${p.trade}|${p.supplier}`, label: `${p.trade} · ${p.purpose}`, value: p.kg,
      share: p.kg / total, detail: [p.supplier || "Supplier not named", `${whole(p.jobs)} jobs`] }));
    const rest = productRows.slice(MAX_BARS);
    if (rest.length) {
      const kg = sum(rest, "kg");
      items.push({ key: "other", label: `Other (${rest.length} products)`, value: kg, share: kg / total, muted: true });
    }
    return <BarList items={items} color={BLUE} formatValue={whole} unit="kg" />;
  };

  // a job's well opens on this page (the table's cell gets the well's map id)
  const nameOf = new Map(jobs.map(j => [j.id, j.name]));
  const openWell = id => {
    if (!ctx.openWell) return null;
    return (
      <button type="button" style={ui.linkBtn} onClick={() => ctx.openWell(id, nameOf.get(id))}>Open</button>
    );
  };
  const estimated = v => {
    if (v) return "Yes";
    return "";
  };
  const jobColumns = [
    { key: "open", label: "Well", tableOnly: true, value: j => j.id, format: openWell },
    { key: "name", label: "Name", value: j => j.name },
    { key: "province", label: "Prov.", value: j => j.province },
    { key: "licence", label: "Licence", value: j => j.licence },
    { key: "uwi", label: "UWI", value: j => j.uwi },
    { key: "date", label: "Start", value: j => j.date },
    { key: "end", label: "End", value: j => j.end },
    { key: "days", label: "Days", value: j => j.days, format: whole, digits: 0 },
    { key: "stages", label: "Stages", value: j => j.stages, format: whole, digits: 0 },
    { key: "water", label: "Water (m³)", value: j => j.water_m3, format: whole },
    { key: "proppant", label: "Proppant (t)", value: j => j.proppant_t, format: whole },
    { key: "estimated", label: "Proppant est.", value: j => j.estimated, format: estimated, digits: 0 },
    { key: "additive_pct", label: "Additives (% fluid)", value: j => j.additive_pct, format: share, digits: 4 },
    { key: "additive_kg", label: "Additives (est. kg)", value: j => j.additive_kg, format: whole },
    { key: "biocide_kg", label: "Biocide (est. kg)", value: j => j.biocide_kg, format: whole },
    { key: "biocides", label: "Biocides", value: j => j.biocides }
  ];
  // a job done before the well moved to today's holder: who held it then (only when some job has one)
  if (jobs.some(j => j.held_by)) {
    jobColumns.splice(2, 0, { key: "held_by", label: "Prev. op.", value: j => j.held_by });
  }
  const productColumns = [
    { key: "purpose", label: "Purpose", value: p => p.purpose },
    { key: "trade", label: "Product", value: p => p.trade },
    { key: "supplier", label: "Supplier", value: p => p.supplier },
    { key: "jobs", label: "Jobs", value: p => p.jobs, format: whole, digits: 0 },
    { key: "kg", label: "Est. kg", value: p => p.kg, format: whole }
  ];
  let table = { file: ctx.fileFor("frac_jobs", false), rows: jobs, newestFirst: true, columns: jobColumns };
  if (show === "chemicals") {
    table = { file: ctx.fileFor("frac_products", false), rows: productRows, columns: productColumns };
  }

  const AMOUNT = { jobs: null, water: "water_m3", proppant: "proppant_t" };  // what each Show adds up per month
  let render = height => (
    <ColumnChart months={months} height={height} yTitle={SHOW_TITLE[show]}
      series={[{ key: show, label: SHOW_TITLE[show], color: BLUE, values: perMonth(AMOUNT[show]) }]} />
  );
  if (show === "chemicals") render = renderChemicals;
  let rangeSub = "";
  if (first) rangeSub = `${monthLabel(first)} – ${monthLabel(last)}`;
  return {
    key: "fracs", label: "Fracs", has: ctx.fracsLoading || jobsAll.length > 0,
    rail: { value: whole(jobs.length), sub: "frac jobs", trend: perMonth(null) },
    kpis: kpis.map(k => ({ ...k, sub: k.sub || rangeSub })),
    controls,
    empty,
    flow: show === "chemicals",
    render,
    table
  };
}
