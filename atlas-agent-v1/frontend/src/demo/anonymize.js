// The demo's anonymizer: while the guided demo runs, every answer from the backend passes through `anonymize`, which
// gives each company a made-up name and each BA code a made-up code (the same company always gets the same ones), and
// `real` turns a made-up target name back into the real one for the requests the page sends. Company names are known from
// the map's operator list ({code: [name, group]}) and the target list, both read once when the demo starts
// (`learn`), and from name fields met later. Free text (facility names, comments) has the target list's and the demo
// well's companies blacked out by their distinctive first word. The demo account's own company (`keep`: the operator it
// signs in as) keeps its real name and codes, as a member sees it. Off outside the demo: answers pass unchanged.

const FIRST = ["Ashgrove", "Bramblecrest", "Cobalt Ridge", "Driftwood", "Elkhorn Bend", "Fernhollow", "Glacier Lake",
  "Halberd", "Ironbark", "Juniper Flats", "Kingfisher", "Larchmont", "Marrow Creek", "Northcote", "Oxbow", "Pinecliff",
  "Quillwater", "Redstem", "Silverthorn", "Tamarind", "Umberline", "Vantage Hill", "Willowmere", "Yellowcliff",
  "Zephyr Point", "Amberly", "Bluestem", "Coldspring", "Dunmore", "Eastgate"];
const SECOND = ["Energy", "Resources", "Petroleum", "Oil & Gas", "Exploration", "Hydrocarbons"];
const LEGAL = /\b(LTD|LIMITED|INC|INCORPORATED|CORP|CORPORATION|ULC|LP|PARTNERSHIP|CO|COMPANY|LLC)\b\.?/g;
const HAS_LEGAL = /\b(LTD|LIMITED|INC|INCORPORATED|CORP|CORPORATION|ULC|LP|PARTNERSHIP|CO|COMPANY|LLC)\b/;
// generic first words that never identify a company on their own (kept in free text)
const GENERIC = new Set(["THE", "CANADIAN", "CANADA", "ENERGY", "OIL", "GAS", "NORTH", "SOUTH", "EAST", "WEST", "NORTHERN",
  "SOUTHERN", "WESTERN", "EASTERN", "PETROLEUM", "RESOURCES", "ALBERTA", "PRAIRIE", "NATURAL", "IMPERIAL", "PACIFIC",
  "GREAT", "NEW", "FIRST", "ROYAL", "CENTRAL", "OPERATING", "EXPLORATION"]);
// where a 4-character or numeric string is a BA code (a string with a letter that is a known code counts anywhere)
const CODE_KEYS = /^(operator|operator_ba|operators|ba|ba_code|ba_codes|codes|member_ba_codes|licensee_ba|from_ba|to_ba|buyer_ba|seller_ba|holder|top_operators|group_ba)$/;
// fields whose text is a company name (learned when not known yet)
const NAME_KEYS = /^(operator_name|group|group_name|licensee|licensee_name|holder|holder_name|holders|from_name|to_name|from_group|to_group|buyer|seller|company|target_name|target_names|report_operators|owner|owners)$/;
const CODE_LIKE = /^([A-Z0-9]{4}|\d{5}|BC\d{5})$/;
// values in a name field that are never a company: Benchmarks' metric groups (its metrics' `group`)
const NOT_NAMES = new Set(["Drilling", "Completions", "Results"]);

let on = false;
let names = new Map();   // normalized real name → fake base
let fakes = new Map();   // exact real string → its fake
let reals = new Map();   // fake → exact real string
let codes = new Map();   // real code → fake code
let words = new Map();   // distinctive word (upper case) → the fake's first word
let whole = null;        // the protected companies' full names in free text: [pattern, { NAME (upper case): fake }]
let guarded = new Map();  // a protected company's full name (upper case) → fake
let kept = new Set();     // the kept company's distinctive words (upper case): any name carrying one stays real
let next = 0;

export const demoOn = () => on;
export function setDemo(value) {
  on = value;
  if (!value) {
    names = new Map(); fakes = new Map(); reals = new Map(); codes = new Map(); words = new Map(); next = 0;
    whole = null; guarded = new Map(); kept = new Set();
  }
}

const normal = name => name.toUpperCase().replace(LEGAL, " ").replace(/[^A-Z0-9& ]/g, " ").replace(/\s+/g, " ").trim();
const distinctive = name => normal(name).split(" ").find(w => w.length >= 3 && !GENERIC.has(w));
const isKept = name => kept.size > 0 && normal(name).split(" ").some(w => kept.has(w));
function base(key) {
  if (!names.has(key)) {
    const i = next++;
    names.set(key, i < FIRST.length * SECOND.length ? `${FIRST[i % FIRST.length]} ${SECOND[Math.floor(i / FIRST.length) % SECOND.length]}`
      : `Operator ${i + 1}`);
  }
  return names.get(key);
}
// A real company name → its fake (with "Ltd." when the real one has a legal ending), remembered both ways
function fakeName(real) {
  if (fakes.has(real)) return fakes.get(real);
  if (isKept(real)) return real;
  const key = normal(real);
  if (!key) return real;
  const fake = base(key) + (HAS_LEGAL.test(real.toUpperCase()) ? " Ltd." : "");
  fakes.set(real, fake);
  if (!reals.has(fake)) reals.set(fake, real);
  return fake;
}
function fakeCode(real) {
  if (!codes.has(real)) codes.set(real, `Z${(codes.size + 1).toString(36).toUpperCase().padStart(3, "0")}`);
  return codes.get(real);
}
// a protected company (the target list's, the demo well's): its full name, and its distinctive first word, are blacked
// out in free text
function protect(real) {
  if (isKept(real)) return;
  const fake = fakeName(real);
  [real, real.replace(LEGAL, "").replace(/[\s,]+$/, "")].filter(n => n.length >= 4).forEach(n => guarded.set(n.toUpperCase(), fake));
  const word = distinctive(real);
  if (word) words.set(word, fake.split(" ")[0]);
}

// Reads what the demo needs before it starts: the map's operators ({code: [name, group]}), the target list's names and
// the company to keep real (`keep`: names)
export function learn({ operators = {}, targets = [], protectedNames = [], keep = [] }) {
  keep.filter(Boolean).forEach(name => { const w = distinctive(name); if (w) kept.add(w); });
  targets.forEach(t => protect(t));
  protectedNames.filter(Boolean).forEach(protect);
  const escape = t => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const list = [...guarded.keys()].sort((a, b) => b.length - a.length);
  whole = list.length ? new RegExp(list.map(escape).join("|"), "gi") : null;
  Object.entries(operators).forEach(([code, [name, group] = []]) => {
    if ((name && isKept(name)) || (group && isKept(group))) { codes.set(code, code); return; }  // the kept company's codes
    fakeCode(code);
    if (name) fakeName(name);
    if (group) fakeName(group);
  });
}

// the real name behind a made-up one (the requests carry real target names)
export const real = value => (on && typeof value === "string" ? reals.get(value) || value
  : on && Array.isArray(value) ? value.map(v => reals.get(v) || v) : value);

function scrub(text) {
  if (text.length < 3) return text;
  if (whole) text = text.replace(whole, m => guarded.get(m.toUpperCase()) || m);
  return !words.size ? text : text.replace(/[A-Za-z][A-Za-z&'-]*/g, w => (words.has(w.toUpperCase()) ? words.get(w.toUpperCase()) : w));
}
function str(value, key) {
  if (fakes.has(value)) return fakes.get(value);
  if (codes.has(value) && (CODE_KEYS.test(key) || /[A-Z]/.test(value))) return codes.get(value);
  if (CODE_KEYS.test(key) && CODE_LIKE.test(value)) return fakeCode(value);
  if (NAME_KEYS.test(key) && !CODE_LIKE.test(value) && !NOT_NAMES.has(value) && /[A-Za-z]{2}/.test(value)) return fakeName(value);
  if (/\.(xlsx|xls|csv)$/i.test(value)) return "client_workbook.xlsx";  // file names carry the client's initials
  return scrub(value);
}
function walk(value, key) {
  if (typeof value === "string") return str(value, key);
  if (Array.isArray(value)) return value.map(v => walk(v, key));
  if (!value || typeof value !== "object") return value;
  // a compact table: {fields, rows}, each column read with its field's name
  if (Array.isArray(value.fields) && Array.isArray(value.rows)) {
    const fields = value.fields;
    return { ...value, rows: value.rows.map(r => (Array.isArray(r) ? r.map((v, i) => walk(v, fields[i])) : walk(r, key))) };
  }
  const out = {};
  for (const [k, v] of Object.entries(value)) {
    // the map's operator list is keyed by code
    const name = key === "operators" && codes.has(k) ? codes.get(k) : k;
    out[name] = walk(v, key === "operators" && name !== k ? "operators" : k);
  }
  return out;
}

export const anonymize = data => (on ? walk(data, "") : data);
