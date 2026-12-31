import { saveBlob } from "../utils/saveFile";
import { track } from "../utils/loading";
import { anonymize, demoOn, learn, real } from "../demo/anonymize";

// Calls to the backend (backend/web/server.py). The built app (menu 1) is served by the backend itself, so it calls the
// address it was loaded from; the development server (menu 2, port 3000) calls the backend on port 8000.
let api = "http://localhost:8000";
if (process.env.NODE_ENV === "production") api = "";
export const API = api;

// What each call loads, as the progress bar names it; calls not listed (polls: status, warm-up, jobs) aren't shown
const LABELS = [
  ["/map/layers", "map"], ["/map/view", "map"], ["/map/pipelines", "pipelines"], ["/map/rights?", "mineral rights"], ["/map/detail", "details"],
  ["/map/selection/details", "more details"], ["/map/selection", "selection"], ["/map/export", "selection export"],
  ["/data/production", "production"], ["/data/breakdowns", "production splits"], ["/data/bc-benchmark", "benchmark"], ["/data/incidents", "incident log"],
  ["/data/acquisitions", "transfers"], ["/industry/snapshot", "snapshot"], ["/compare", "comparison"], ["/industry/areas", "areas"],
  ["/industry/area", "area"], ["/industry/facilities", "facilities"], ["/industry/facility", "facility"], ["/industry/land-sales", "land sales"], ["/industry/land-sale", "land sale"], ["/industry/well-rankings", "well rankings"], ["/industry/water", "water"], ["/exports", "exports"], ["/updates", "update history"], ["/export/", "export"]
];
const labelFor = path => LABELS.find(([prefix]) => path.startsWith(prefix))?.[1];

// The signed-in test account (mock sign-in, components/landing/SignInDialog.js): sent with every call; the backend limits a member's data.
// With the real sign-in (passwords) the session cookie goes with every call instead and the header is ignored
let accountId = null;
export const setAccount = id => { accountId = id; };
// passwords mode: a call refused for no session, or past the person's end date, signs the page out (App.js listens)
let passwords = false;
export const SIGNED_OUT = "atlas:signed-out";
function signedOut(status, detail) {
  if (!passwords) return false;
  if (status === 401) return true;
  return status === 403 && typeof detail === "string" && detail.startsWith("Your access has expired");
}
const withAccount = options => {
  if (!accountId) return options;
  return { ...options, headers: { ...(options?.headers || {}), "X-Atlas-Account": accountId } };
};

// While the guided demo runs, every answer has its company names and BA codes made up (demo/anonymize.js)
async function call(path, options) {
  const res = await fetch(`${API}${path}`, withAccount(options));
  const data = await res.json();
  if (!res.ok) {
    if (signedOut(res.status, data.detail)) window.dispatchEvent(new CustomEvent(SIGNED_OUT, { detail: data.detail }));
    throw backendError(data.detail, res.status);
  }
  return anonymize(data);
}
// A failed call's error: the backend's message (its detail, or detail.message when the detail carries more, e.g.
// Compare's unknown names), with the detail kept on the error as `detail`
function backendError(detail, status) {
  let message = `backend returned ${status}`;
  if (typeof detail === "string" && detail) message = detail;
  else if (detail?.message) message = detail.message;
  const error = new Error(message);
  error.detail = detail;
  return error;
}
// a POST body: the map's operators go back as their real names
const json = body => {
  if (body && body.target) return JSON.stringify({ ...body, target: real(body.target) });
  return JSON.stringify(body);
};
const NOT_IN_DEMO = "Not available in the demo";
const notInDemo = () => { if (demoOn()) throw new Error(NOT_IN_DEMO); };

// The demo's start: the map's operators, the target list and the demo well's operator, read as they are, so every later
// answer can be anonymized (the target list's and the demo well's companies are blacked out in free text too)
export async function prepareDemo(wellId, keep = []) {
  // a call that fails reads as {} (the checks below say what is missing)
  const read = path => fetch(`${API}${path}`).then(r => {
    if (!r.ok) return {};
    return r.json();
  });
  const [layers, status, well] = await Promise.all([read("/map/layers"), read("/status"),
                                                    read(`/map/detail?kind=well&id=${encodeURIComponent(wellId)}`)]);
  if (!layers.operators) throw new Error("the map's operators couldn't load");
  learn({ operators: layers.operators, targets: (status.target_operators || []).map(t => t.name),
          protectedNames: [well.operator_name, well.group], keep });
}

const request = (path, options) => track(labelFor(path), call(path, options));

// The mock sign-in's test accounts
export const getAccounts = () => call("/auth/accounts");
// { mode: "passwords" | "demo", account }: the sign-in in use, and who this browser is signed in as (passwords only)
export async function getSession() {
  const session = await call("/auth/session");
  passwords = session.mode === "passwords";
  return session;
}
// The real sign-in: the account (the session cookie set); the error says wrong / expired / too many tries
export const login = (email, password) => call("/auth/login", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password })
});
export const logout = () => call("/auth/logout", { method: "POST" });

// Data age, free requests left, target list, operator summary, latest job
export const getStatus = () => request("/status");
// The backend's start-up warm-up (the loading screen): { done, elapsed, steps: [{ key, label, state, seconds }] }
export const getWarmup = () => request("/warmup");

// Emails the last job's error report (codes and messages only) to ALERT_EMAIL from .env
export const sendErrorReport = () => {
  if (demoOn()) return Promise.reject(new Error(NOT_IN_DEMO));
  return request("/jobs/alert", { method: "POST" });
};

// The Map page: its layers (every operator, or a target's company group), one point's details, and a selection's
// combined numbers (`body` = {wells, facilities, shapes, target}) or its CSV zip
// Every Dominion Land Survey township's outline and label (Alberta's and Canada's official grids)
export const getMapGrid = () => request("/map/grid");
// Crown land sales: which provinces have them ({ AB: parcels, SK: parcels }), and one province's parcels as GeoJSON
export const getLandSaleProvinces = () => request("/map/land-sales/provinces");
export const getLandSales = province => request(`/map/land-sales?province=${encodeURIComponent(province)}`);
export const getRightProvinces = () => request("/map/rights/provinces");
export const getRights = province => request(`/map/rights?province=${encodeURIComponent(province)}`);
// The points in a view: { wells, facilities, incidents, dormant, moves } compact, or `grids` of counts when a layer has too
// many; bbox = [west, south, east, north]
// `target` (the map's operators: a name or a list) goes as repeated parameters (names may hold commas); other lists
// are joined with commas
function query(params) {
  // unset values and empty lists are left out
  return Object.entries(params).filter(([, v]) => v != null && v !== "" && !(Array.isArray(v) && !v.length))
    .flatMap(([k, v]) => {
      if (k === "target") return [].concat(real(v)).map(t => `target=${encodeURIComponent(t)}`);
      let value = v;
      if (Array.isArray(v)) value = v.join(",");
      return [`${k}=${encodeURIComponent(value)}`];
    }).join("&");
}
// "?target=<name>" for one target's data, or "" for every operator's
const targetQuery = target => {
  if (!target) return "";
  return `?target=${encodeURIComponent(target)}`;
};
// The satellite imagery's source when the server has a MapTiler key, else null (utils/satellite.js)
export const getSatellite = () => call("/map/satellite");
export const getMapLayers = (target, province, formation, field, rate, top, has) =>
  request(`/map/layers?${query({ target, province, formation, field, rate, top, has })}`);
// `signal` (an AbortController's) cancels a request the map no longer needs (it has moved on)
export const getMapView = ({ bbox, target, statuses, layers, province, formation, field, rate, top, has, facility_statuses, signal }) =>
  request(`/map/view?${query({ bbox, target, statuses, layers, province, formation, field, rate, top, has, facility_statuses })}`, { signal });
// The wells and facilities the map's filters keep, one at a time (`index` wraps; none = the counts only)
export const getMapStep = ({ index, target, statuses, layers, province, formation, field, rate, top, has, facility_statuses, signal }) =>
  request(`/map/step?${query({ index, target, statuses, layers, province, formation, field, rate, top, has, facility_statuses })}`, { signal });
export const getMapSearch = (q, target, province, operator) =>
  track(null, call(`/map/search?${query({ q, target, province, operator })}`));
export const getMapPipelines = ({ target, bbox, limit, province, zoom, pipeline_statuses, signal }) =>
  request(`/map/pipelines?${query({ target, bbox, limit, province, zoom, pipeline_statuses })}`, { signal });
export const getMapDetail = (kind, id) => request(`/map/detail?kind=${kind}&id=${encodeURIComponent(id)}`);
// PROTOTYPE: wells with client data (data/well_data/): which have a 3D view, and one well's view data
export const getWells3d = () => call("/wells/3d");

// The signed-in account's Benchmarks dashboard (backend/app/pages/dashboards.py): tiles, or null = the built-in default
export const getBenchDashboard = () => call("/data/bench-dashboard");
export const saveBenchDashboard = tiles => call("/data/bench-dashboard", {
  method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tiles }) });
export const resetBenchDashboard = () => call("/data/bench-dashboard", { method: "DELETE" });

// MOCK data sharing (backend/app/routes/sharing.py): the showcase, an organization's uploads, Chirality's review queue
export const getSharedFiles = scope => call(`/sharing/files?scope=${encodeURIComponent(scope)}`);
export const getShareCategories = () => call("/sharing/categories");
// one page of an operator's assets (wells / facilities / pipelines, filtered on the server), and one asset's files
export const getSharingAssets = params => call(`/sharing/assets?${query(params)}`);
export const getAssetShared = (kind, id) => call(`/sharing/asset/${encodeURIComponent(kind)}/${encodeURIComponent(id)}`);
// a well's shared files the account may see (the map's Details panel), and a file as a table (a CSV, or one sheet)
export const getWellShared = wellId => call(`/sharing/well/${encodeURIComponent(wellId)}`);
export const getSharedPreview = (id, sheet) => {
  let path = `/sharing/${id}/preview`;
  if (sheet) path += `?sheet=${encodeURIComponent(sheet)}`;
  return call(path);
};
// a file tied to an asset: a multipart form (file, asset_kind, asset_id, category, access, title, description, formation)
export async function uploadShared(form) {
  notInDemo();
  const res = await fetch(`${API}/sharing/upload`, withAccount({ method: "POST", body: form }));
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `backend returned ${res.status}`);
  return data;
}
export const reviewShared = (id, approve, note = "") => call(`/sharing/${id}/review`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approve, note })
});
export const removeShared = id => call(`/sharing/${id}`, { method: "DELETE" });
// the file itself (it needs the account header, so it is fetched and handed to the viewer to save)
export async function downloadShared(id, name) {
  notInDemo();
  const res = await fetch(`${API}/sharing/${id}/download`, withAccount({}));
  if (!res.ok) throw new Error((await res.json()).detail || `backend returned ${res.status}`);
  saveBlob(name, await res.blob());
}
// the data contracts a shared table can follow (backend/sharing/contracts.py), and one as a CSV to fill in
export const getContracts = () => call("/sharing/contracts");
export const downloadContractTemplate = name => download(`/sharing/contracts/${encodeURIComponent(name)}/template.csv`,
  () => `${name}_template.csv`);
// the contract itself, as its Open Data Contract Standard YAML file
export const downloadContractFile = name => download(`/sharing/contracts/${encodeURIComponent(name)}/contract.yaml`,
  () => `${name}.odcs.yaml`);
// a fixed file for one of the organization's records: version + 1, checked and reviewed again
export async function uploadSharedVersion(id, file) {
  notInDemo();
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API}/sharing/${id}/version`, withAccount({ method: "POST", body: form }));
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `backend returned ${res.status}`);
  return data;
}
// the dead-letter queue (backend/app/routes/dead_letters.py): one page of the letters the account may see, filtered
// ({origin, key, status, check, page}), and a reviewer's decision on one (dismissed / sent_back, with a note)
export const getDeadLetters = params => call(`/dead-letters?${query(params)}`);
export const decideDeadLetter = (id, status, note = "") => call(`/dead-letters/${encodeURIComponent(id)}/decision`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status, note })
});
export const getWell3d = id =>track("3D well view", call(`/wells/3d/${encodeURIComponent(id)}`));
export const getWellLogs = id => track("well log", call(`/wells/3d/${encodeURIComponent(id)}/logs`));
export const getWellSheet = (id, name) => track("well data", call(`/wells/3d/${encodeURIComponent(id)}/sheet/${encodeURIComponent(name)}`));
export const postMapSelection = body => request("/map/selection", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: json(body)
});
// A selection's "More details": volumes per product by month, operators, formations, wells, facilities, incidents, moves
export const postMapSelectionDetails = body => request("/map/selection/details", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: json(body)
});
// Home's Compare panel: each operator's wells as the map shows them, and their production per month
export const postMapCompare = body => request("/map/compare", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: json(body)
});
// Compare's Area pick: the two operators' wells inside the shapes drawn ({ wells: [ids] })
export const postMapCompareArea = body => request("/map/compare/area", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: json(body)
});
export const downloadMapSelection = body => track(labelFor("/map/export"), saveSelection(body));
async function saveSelection(body) {
  notInDemo();
  const res = await fetch(`${API}/map/export`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: json(body)
  });
  if (!res.ok) throw new Error(`backend returned ${res.status}`);
  const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "map_selection.zip";
  saveBlob(name, await res.blob());
}

// A target operator's monthly production for the Data page (its company group, per month and province)
export const getProduction = target => request(`/data/production?target=${encodeURIComponent(real(target))}`);

// The same target's production by area (field, pool or township-range) per month, compact: { areas, rows }
// The Benchmarks page: an operator's BC horizontal wells against a peer group
export const getBcBenchmark = ({ target, formation, field, first_year, last_year, names, well }) => {
  let namesFlag = null;  // names=1 asks for the peers' real names; left out, they stay anonymous
  if (names) namesFlag = 1;
  const params = query({ target, formation, field, first_year, last_year, names: namesFlag, well });
  return request(`/data/bc-benchmark?${params}`);
};
// Every split at once (the Summary and Areas views): { area, facility (+ types, wells), asset_type, location }
export const getBreakdowns = target => request(`/data/breakdowns?target=${encodeURIComponent(real(target))}`);
// The same target's frac jobs (on the wells it holds, each with its map well) and the products pumped per month:
// { jobs: { fields, rows }, products: { fields, rows } }
export const getFracs = target => request(`/data/fracs?target=${encodeURIComponent(real(target))}`);
export const getDrilling = target => request(`/data/drilling?target=${encodeURIComponent(real(target))}`);
export const getOutlook = target => request(`/data/outlook?target=${encodeURIComponent(real(target))}`);

// AER releases for the Incidents page: every operator, or one target's company group (target = its name). The summary:
// { fields, kinds (each column's filter choices), figures, retrieved_at, detailed, group_name }; the rows come a page
// at a time for the table's query (DataTable's server mode): { fields, rows, page, matched, total }
export const getIncidents = target => request(`/data/incidents${targetQuery(real(target))}`);
// the table's query as the backend reads it: in the demo, company names typed or picked go back as the real ones
const realQuery = query => ({
  ...query, target: real(query.target) || null, search: real(query.search || ""),
  filters: (query.filters || []).map(f => ({ ...f, values: real(f.values), text: real(f.text) }))
});
export const postIncidentRows = query => request("/data/incidents/rows", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(realQuery(query))
});
// Every row the query keeps (all pages) as a CSV file named `name`; export: [{ key, label, digits }]
export const downloadIncidents = (query, export_, name) => track(labelFor("/export/"), saveIncidents(query, export_, name));
async function saveIncidents(query, export_, name) {
  const res = await fetch(`${API}/data/incidents/csv`, withAccount({
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...realQuery(query), export: export_ })
  }));
  if (!res.ok) throw new Error(`backend returned ${res.status}`);
  saveBlob(name, await res.blob());
}

// Tables page: the silver, conformed and gold tables ({ tables: [{ name, layer, purpose, rows, updated }] }); one table's
// columns and filter choices ({ ..., fields, kinds }); a page of its rows for the table's query (DataTable's server
// mode); every row the query keeps as CSV or Parquet (format), the columns shown
const tablePath = name => `/tables/${encodeURIComponent(name)}`;
export const getTables = () => request("/tables");
export const getTable = name => request(tablePath(name));
export const postTableRows = (name, query) => request(`${tablePath(name)}/rows`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(realQuery(query))
});
export const downloadTable = (name, query, format, file) => track(labelFor("/export/"), saveTable(name, query, format, file));
async function saveTable(name, query, format, file) {
  const res = await fetch(`${API}${tablePath(name)}/export?format=${format}`, withAccount({
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(realQuery(query))
  }));
  if (!res.ok) throw new Error(`backend returned ${res.status}`);
  saveBlob(file, await res.blob());
}

// Acquisitions page: every operator move (or one target's company group's), with production before / after vs typical.
// { moves, buyers (each { fields, rows }), summary, range, group_name }
export const getAcquisitions = target => request(`/data/acquisitions${targetQuery(real(target))}`);
// One move's wells, pipelines and facilities with their licences and today's licensees (Transfers' Assets window)
export const getMoveAssets = ({ month, from_ba, to_ba }) =>
  request(`/data/acquisitions/assets?${query({ month, from_ba, to_ba })}`);
// Every move's wells (or a target's moves'): licence, surface location, pipelines at the site; each move's counts
export const getTransferWells = target => request(`/data/acquisitions/wells${targetQuery(real(target))}`);
export const downloadTransferWells = target =>
  download(`/data/acquisitions/wells.csv${targetQuery(real(target))}`, () => `transferred_wells_${target || "all_operators"}.csv`);
// Transfers by asset type: every move's facilities or pipelines (kind), and the same as CSV (every row)
export const getTransferAssets = (kind, target) =>
  request(`/data/acquisitions/by-asset/${kind}${targetQuery(real(target))}`);
export const downloadTransferAssets = (kind, target) =>
  download(`/data/acquisitions/by-asset/${kind}.csv${targetQuery(real(target))}`,
           () => `transferred_${kind}_${target || "all_operators"}.csv`);
// The same as a zip of CSVs (wells, pipelines, facilities; every row)
export const downloadMoveAssets = ({ month, from_ba, to_ba }) =>
  download(`/data/acquisitions/assets.zip?${query({ month, from_ba, to_ba })}`, () => `transfer_${month}_${from_ba}_${to_ba}.zip`);

// The running or last job (null if none since the backend started)
export const getCurrentJob = () => request("/jobs/current");

// Starts a menu action; the backend refuses a second one while one runs (409)
// `sources` (an update only): the update log's names of the sources to update; none = every source
export const startJob = ({ kind, sources }) => {
  if (demoOn()) return Promise.reject(new Error(NOT_IN_DEMO));
  return request("/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind, sources: sources || null })
  });
};

// A file from the backend, handed to the viewer to save; `name(response)` picks its file name
const download = (path, name) => track(labelFor(path), save(path, name));
async function save(path, name) {
  notInDemo();
  const res = await fetch(`${API}${path}`);
  if (!res.ok) throw new Error((await res.json()).detail || `backend returned ${res.status}`);
  saveBlob(name(res), await res.blob());
}

// Home's table: one page (100 rows) of the wells or facilities the map's filters keep, or every filtered row as a CSV
export const getMapTable = ({ kind, page, sort, desc, target, statuses, province, formation, field, rate, top, has, bbox, facility_statuses, signal }) =>
  request(`/map/table?${query({ kind, page, sort, desc, target, statuses, province, formation, field, rate, top, has, bbox, facility_statuses })}`, { signal });
// The same for a selection (the points picked and those inside the drawn areas): POST, since shapes don't fit a URL
export const postMapTable = (body, signal) => request("/map/table", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: json(body), signal
});
export const downloadMapTableSelection = body => track(labelFor("/map/table.csv"), saveTableSelection(body));
async function saveTableSelection(body) {
  notInDemo();
  const res = await fetch(`${API}/map/table.csv`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: json(body)
  });
  if (!res.ok) throw new Error((await res.json()).detail || `backend returned ${res.status}`);
  const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "map_selection.csv";
  saveBlob(name, await res.blob());
}
export const downloadMapTable = ({ kind, sort, desc, target, statuses, province, formation, field, rate, top, has, bbox, facility_statuses }) =>
  download(`/map/table.csv?${query({ kind, sort, desc, target, statuses, province, formation, field, rate, top, has, bbox, facility_statuses })}`,
           res => /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || `map_${kind}.csv`);

// Downloads a summary CSV as the last update built it (the backend never rebuilds it here).
// kind: "operator" (one row per BA code) or "company" (one row per company group)
export const downloadSummary = (kind, builtAt) => download(`/export/${kind}_summary`,
  () => `${kind}_summary_${builtAt.slice(0, 10).replaceAll("-", "")}.csv`);

// The update log: the latest updates' "what's new" and each source's freshness
export const getUpdates = () => request("/updates");

// The Exports page: the exports built at the last update (rows, size, columns), and each one's download address (the
// stored file, streamed: a link, so the browser saves it as it arrives)
export const getExports = () => request("/exports");
// no address in the demo: downloads are off there
export const exportUrl = key => {
  if (demoOn()) return undefined;
  return `${API}/exports/${encodeURIComponent(key)}`;
};

// Downloads every operator's monthly series as one CSV (one row per BA code × month)
export const downloadOperatorMonthly = () => download("/export/operator_monthly",
  res => /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "operators_monthly.csv");

// Downloads the target list's monthly series: one target's CSV, or (target null) a zip with every target's.
// The file name comes from the backend.
export const downloadMonthly = target => download(`/export/target_monthly${targetQuery(target)}`,
  res => /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "target_monthly.zip");

// The cross-operator pages (Snapshot, Areas, Facilities: backend routes/snapshot_page.py, areas_page.py,
// facilities_page.py); each takes an object of query parameters (unset ones left out)
export const getSnapshot = (params = {}) => request(`/industry/snapshot?${query(params)}`);
// Compare (backend/app/pages/compare.py): every company group for the picker, the starter pairs, and 2-4 groups side by
// side (names go as repeated `op` parameters: a name may hold any character)
export const getCompareOperators = () => request("/compare/operators");
export const getCompareStarters = () => request("/compare/starters");
export const getCompare = names => request(`/compare?${real(names).map(n => `op=${encodeURIComponent(n)}`).join("&")}`);
// The confirmed listed companies, { group name: { ticker, exchange, listed_name } } (reference/public_companies.csv)
export const getPublicCompanies = () => request("/companies/public");
export const getIndustryAreas = (params = {}) => request(`/industry/areas?${query(params)}`);
export const getIndustryArea = (params = {}) => request(`/industry/area?${query(params)}`);
export const getIndustryFacilities = (params = {}) => request(`/industry/facilities?${query(params)}`);
export const getIndustryFacility = (params = {}) => request(`/industry/facility?${query(params)}`);
// The Land Sales page (backend routes/land_sales_page.py)
export const getIndustryLandSales = (params = {}) => request(`/industry/land-sales?${query(params)}`);
export const getIndustryLandSale = (params = {}) => request(`/industry/land-sale?${query(params)}`);
// Operator logos (backend routes/logos.py): {matching key: address}
export const getLogos = () => call("/logos");
// The Well Rankings page (backend routes/well_rankings.py)
export const getWellRankings = (params = {}) => request(`/industry/well-rankings?${query(params)}`);
export const getIndustryWater = (params = {}) => request(`/industry/water?${query(params)}`);
// One frac well's jobs and water sources as disclosed to the regulator: { jobs: [{ start, end, stages, water_m3,
// proppant_t }], sources: [{ date, kind, source_type, supplier, permit_id, permit_type, water_m3, haul_km }] }
export const getWaterDisclosure = ({ province, licence }) =>
  request(`/industry/water/disclosure?${query({ province, licence })}`);
export const getWaterRoute = (params = {}) => request(`/industry/water/route?${query(params)}`);
