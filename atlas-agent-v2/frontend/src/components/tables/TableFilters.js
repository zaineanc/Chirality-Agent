import React, { useEffect, useRef, useState } from "react";
import Button from "../common/Button";
import { C, ui } from "../../styles/theme";
import { Check, ChevronLeft, Trash2, X } from "lucide-react";
import Icon from "../common/Icon";
import PickList from "./PickList";
import ColumnList from "./ColumnList";
import MonthPicker from "./MonthPicker";

// The filter menu of the tables: a search box, Filter (pick a column from a searchable A–Z list, then a condition that
// suits its values: numbers at least / at most / between / equal to, months or dates from–to, text "is one of" its own
// values (a searchable A–Z list with row counts) or "contains" typed text), and each filter as a chip (click to edit, × to
// remove). Filters work on the raw values (the CSV's), so "at least 5" on a share column means 5%.
//   filter: { id, key, op: gte | lte | between | eq | months | dates | in | contains, a, b, values, text }
const MONTH = /^\d{4}-\d{2}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const SHOWN_VALUES = 3;  // values named in a chip before "+N more"
const NUMBER_OPS = [["gte", "at least"], ["lte", "at most"], ["between", "between"], ["eq", "equal to"]];
const SYMBOL = { gte: "≥", lte: "≤", eq: "=" };
// a value list shows this many matches (it never scrolls: search narrows the rest)
const VALUES_SHOWN = 10;

// A number rounded to two significant figures, for an example ("12,345.6" → 12000, 0.0347 → 0.035)
function roundExample(v) {
  if (!v) return 0;
  const step = 10 ** (Math.floor(Math.log10(Math.abs(v))) - 1);
  return Number((Math.round(v / step) * step).toPrecision(2));
}
// The value at fraction q of a sorted list (q 0.5 = the median)
const quantile = (sorted, q) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
// A word from a text value to show as a "contains" example: its first word of 3+ letters, else the start of it
function exampleWord(text) {
  const word = String(text).split(/[\s,.;:()/-]+/).find(w => w.length >= 3);
  return word || String(text).slice(0, 12);
}

// The kind of filter each column gets, from its values: number (with examples: the median, the 25th and 75th
// percentiles), month (options = the months), date (min and max), or values (options = each value with how many rows
// have it, and the most common one as an example; any text column; a server table sends options null for a column
// with too many values to list, which then filters by "contains" only)
export function columnKinds(columns, rows) {
  return Object.fromEntries(columns.map(c => {
    const values = rows.map(r => c.value(r)).filter(v => v != null && v !== "");
    if (values.some(v => typeof v === "number")) {
      const sorted = values.filter(v => typeof v === "number").sort((x, y) => x - y);
      return [c.key, { kind: "number", example: { mid: roundExample(quantile(sorted, 0.5)),
                                                    low: roundExample(quantile(sorted, 0.25)),
                                                    high: roundExample(quantile(sorted, 0.75)) } }];
    }
    const distinct = [...new Set(values.map(String))];
    if (distinct.length && distinct.every(v => MONTH.test(v))) return [c.key, { kind: "month", options: distinct.sort() }];
    if (distinct.length && distinct.every(v => DATE.test(v))) {
      distinct.sort();
      return [c.key, { kind: "date", min: distinct[0], max: distinct[distinct.length - 1] }];
    }
    const counts = new Map();
    for (const v of values) counts.set(String(v), (counts.get(String(v)) || 0) + 1);
    let example = null;  // the most common value
    counts.forEach((n, v) => { if (!example || n > counts.get(example)) example = v; });
    return [c.key, { kind: "values", example, options: [...counts].map(([value, count]) => ({ value, label: value, count })) }];
  }));
}

// Typed numbers may have commas, spaces, "%" or a "−" sign; null when empty or not a number
const parseNumber = text => {
  const t = String(text ?? "").replace(/[,\s%]/g, "").replace(/−/g, "-");
  const n = Number(t);
  if (t === "" || Number.isNaN(n)) return null;
  return n;
};
const decimals = n => (String(n).split(".")[1] || "").length;

// A row test for one filter; display(column, value) is the table's text for a value
export function filterTest(f, column, display) {
  const v = r => column.value(r);
  const num = test => r => { const x = v(r); return typeof x === "number" && test(x); };
  switch (f.op) {
    case "gte": return num(x => x >= f.a);
    case "lte": return num(x => x <= f.a);
    case "between": return num(x => x >= Math.min(f.a, f.b) && x <= Math.max(f.a, f.b));
    case "eq": return num(x => Number(x.toFixed(decimals(f.a))) === f.a);  // equal at the precision typed
    case "months": return r => v(r) >= f.a && v(r) <= f.b;
    case "dates": return r => !!v(r) && (!f.a || v(r) >= f.a) && (!f.b || v(r) <= f.b);  // an empty end is open
    case "in": return r => f.values.includes(String(v(r)));
    default: {
      const needle = f.text.trim().toLowerCase();
      return r => String(display(column, v(r))).toLowerCase().includes(needle) || String(v(r) ?? "").toLowerCase().includes(needle);
    }
  }
}

// A filter as chip text, in the column's own format: "Share of production ≥ 5.0%", "Month: Jan 2025 – Dec 2025"
export function describe(f, column) {
  const fmt = v => {
    if (column.format) return column.format(v);
    return v;
  };
  switch (f.op) {
    case "between": return `${column.label} ${fmt(Math.min(f.a, f.b))} – ${fmt(Math.max(f.a, f.b))}`;
    case "months": return `${column.label}: ${fmt(f.a)} – ${fmt(f.b)}`;
    case "dates":
      // Either end can be left open
      if (!f.b) return `${column.label} from ${fmt(f.a)}`;
      if (!f.a) return `${column.label} until ${fmt(f.b)}`;
      return `${column.label}: ${fmt(f.a)} – ${fmt(f.b)}`;
    case "in": {
      let more = "";
      if (f.values.length > SHOWN_VALUES) more = ` +${f.values.length - SHOWN_VALUES} more`;
      return `${column.label}: ${f.values.slice(0, SHOWN_VALUES).join(", ")}${more}`;
    }
    case "contains": return `${column.label} contains “${f.text.trim()}”`;
    default: return `${column.label} ${SYMBOL[f.op]} ${fmt(f.a)}`;
  }
}

// A new filter's starting state for a column
function fresh(column, kind) {
  if (kind.kind === "number") return { key: column.key, op: "gte", a: "", b: "" };
  if (kind.kind === "month") return { key: column.key, op: "months", a: kind.options[0], b: kind.options[kind.options.length - 1] };
  if (kind.kind === "date") return { key: column.key, op: "dates", a: "", b: "" };
  if (!kind.options) return { key: column.key, op: "contains", values: [], text: "" };  // too many values to list
  return { key: column.key, op: "in", values: [], text: "" };
}

// Whether a draft can be applied: a number typed (both ends for between), a value ticked or text typed, a date at
// either end; a month range always can
function isReady(kind, draft, a, b) {
  if (kind.kind === "number") return a != null && (draft.op !== "between" || b != null);
  if (kind.kind === "values") {
    if (draft.op === "in") return draft.values.length > 0;
    return (draft.text || "").trim() !== "";
  }
  if (kind.kind === "date") return draft.a !== "" || draft.b !== "";
  return true;
}

const END_LABEL = { a: "From", b: "To" };
// Today on the computer's clock ("2026-11-25", local time, not UTC), and its month
const today = () => new Date().toLocaleDateString("en-CA");
// The month list's latest month up to this month (a table's months stop at its data); the first one if all are later
function monthUpToNow(options) {
  const now = today().slice(0, 7);
  const past = options.filter(m => m <= now);
  if (past.length) return past[past.length - 1];
  return options[0];
}

// a value as its column shows it ("2026-06" → "Jun 2026" for a month column), else as it is
const asShown = (column, v) => {
  if (column.format) return column.format(v);
  return v;
};
// "e.g. 1,200": an example value as a placeholder (raw numbers, as the filter compares them)
const eg = v => `e.g. ${Number(v).toLocaleString()}`;

// An end's label, with "Today" / "This month" beside the To end (sets it to now)
function EndLabel({ end, nowLabel, onNow }) {
  return (
    <span style={s.endLabel}>
      <span style={ui.label}>{END_LABEL[end]}</span>
      {end === "b" && <button type="button" style={s.now} onClick={onNow}>{nowLabel}</button>}
    </span>
  );
}

// "Search buyer, e.g. Tourmaline": the values list's search, with a word from the column's most common value
function valuesExample(column, kind) {
  const search = `Search ${column.label.toLowerCase()}`;
  if (!kind.example) return search;
  return `${search}, e.g. ${exampleWord(kind.example)}`;
}
// "e.g. Tourmaline": a "contains" example, a word from the most common value
function containsExample(kind) {
  if (!kind.example) return "Text";
  return `e.g. ${exampleWord(kind.example)}`;
}

// A number filter's example: the median for "at least / at most / equal to"; for "between" the 25th percentile (From)
// and the 75th (To)
function numberExample(kind, op, end) {
  const ex = kind.example;
  if (!ex) return "";
  if (op !== "between") return eg(ex.mid);
  if (end === "a") return eg(ex.low);
  return eg(ex.high);
}

// The panel that adds or edits one filter, in two steps: the column (the table's columns in order, under their groups,
// searchable), then its condition, with a link back to the columns. Enter applies, Esc or a click outside cancels.
export function FilterEditor({ columns, kinds, initial, onApply, onRemove, onCancel }) {
  // Editing starts from the filter (an empty end as ""); a new filter from the first column
  const [draft, setDraft] = useState(() => {
    if (initial) return { ...initial, a: initial.a ?? "", b: initial.b ?? "" };
    return fresh(columns[0], kinds[columns[0].key]);
  });
  const ref = useRef(null);
  const first = useRef(null);
  const [picking, setPicking] = useState(!initial);  // a new filter starts by choosing its column
  const column = columns.find(c => c.key === draft.key);
  const kind = kinds[draft.key];

  useEffect(() => { first.current?.focus(); }, []);
  useEffect(() => {
    // The buttons that open the panel ("+ Filter", a chip) toggle it themselves, so they don't count as outside
    const away = e => {
      if (ref.current && !ref.current.contains(e.target) && !e.target.closest("[data-filter-trigger]")) onCancel();
    };
    const esc = e => { if (e.key === "Escape") onCancel(); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [onCancel]);

  const set = change => setDraft(d => ({ ...d, ...change }));
  const pickColumn = key => {
    const c = columns.find(x => x.key === key);
    setDraft({ ...fresh(c, kinds[key]), id: draft.id });
    setPicking(false);
  };
  const a = parseNumber(draft.a), b = parseNumber(draft.b);
  const ready = isReady(kind, draft, a, b);
  // Numbers are applied parsed (only between keeps a second one); month and date ends go in order, whichever was
  // picked first
  const apply = e => {
    e.preventDefault();
    if (!ready) return;
    if (kind.kind === "number") {
      let upper = null;
      if (draft.op === "between") upper = b;
      onApply({ ...draft, a, b: upper });
    } else if (kind.kind === "date" && draft.a && draft.b && draft.a > draft.b) {
      onApply({ ...draft, a: draft.b, b: draft.a });
    } else if (kind.kind === "month" && draft.a > draft.b) {
      onApply({ ...draft, a: draft.b, b: draft.a });
    } else {
      onApply(draft);
    }
  };
  // Ticks or unticks one value of "is one of"
  const toggle = value => {
    if (draft.values.includes(value)) set({ values: draft.values.filter(v => v !== value) });
    else set({ values: [...draft.values, value] });
  };
  const setMany = (values, on) => {
    if (on) set({ values: [...new Set([...draft.values, ...values])] });
    else set({ values: draft.values.filter(v => !values.includes(v)) });
  };
  let title = "Add a filter", applyLabel = "Apply";
  if (initial) {
    title = "Edit filter";
    applyLabel = "Update";
  }
  let valueLabel = "Value";
  if (draft.op === "between") valueLabel = "From";

  return (
    <form ref={ref} style={s.panel} onSubmit={apply} role="dialog" aria-label={title}>
      {picking && (
        <>
          <span style={s.step}>Filter on</span>
          <ColumnList mode="pick" columns={columns} onPick={pickColumn} height={300} />
        </>
      )}
      {!picking && (
        <div style={s.head}>
          <button ref={first} type="button" style={ui.linkBtn} onClick={() => setPicking(true)}>
            <Icon as={ChevronLeft} />Columns
          </button>
          <span style={s.columnName} title={column.label}>
            {column.group && <span style={s.groupName}>{column.group} · </span>}{column.label}
          </span>
        </div>
      )}
      <div style={s.fields}>

        {!picking && kind.kind === "number" && (
          <>
            <label style={s.field}>
              <span style={ui.label}>Condition</span>
              <select style={s.input} aria-label="Condition" value={draft.op} onChange={e => set({ op: e.target.value })}>
                {NUMBER_OPS.map(([op, label]) => <option key={op} value={op}>{label}</option>)}
              </select>
            </label>
            <label style={s.field}>
              <span style={ui.label}>{valueLabel}</span>
              <input style={{ ...s.input, ...s.number }} inputMode="decimal" aria-label={valueLabel} value={draft.a}
                placeholder={numberExample(kind, draft.op, "a")}
                onChange={e => set({ a: e.target.value })} />
            </label>
            {draft.op === "between" && (
              <label style={s.field}>
                <span style={ui.label}>To</span>
                <input style={{ ...s.input, ...s.number }} inputMode="decimal" aria-label="To" value={draft.b}
                  placeholder={numberExample(kind, draft.op, "b")} onChange={e => set({ b: e.target.value })} />
              </label>
            )}
          </>
        )}

        {!picking && kind.kind === "month" && ["a", "b"].map(end => (
          <div key={end} style={s.field}>
            <EndLabel end={end} nowLabel="This month" onNow={() => set({ b: monthUpToNow(kind.options) })} />
            <MonthPicker label={END_LABEL[end]} value={draft[end]} options={kind.options}
              rangeFrom={draft.a} rangeTo={draft.b} onChange={m => set({ [end]: m })} />
          </div>
        ))}

        {!picking && kind.kind === "date" && ["a", "b"].map(end => (
          <div key={end} style={s.field}>
            <EndLabel end={end} nowLabel="Today" onNow={() => set({ b: today() })} />
            {/* no upper limit: the data's latest date can be before today */}
            <input type="date" style={s.input} aria-label={END_LABEL[end]}
              min={kind.min} value={draft[end]} onChange={e => set({ [end]: e.target.value })} />
          </div>
        ))}

        {!picking && kind.kind === "date" && kind.min && (
          <span style={s.example}>e.g. {kind.min} to Today · data {kind.min} – {kind.max}</span>
        )}
        {!picking && kind.kind === "month" && kind.options.length > 0 && (
          <span style={s.example}>
            e.g. {asShown(column, kind.options[0])} to This month · data {asShown(column, kind.options[0])} – {asShown(column, kind.options[kind.options.length - 1])}
          </span>
        )}

        {!picking && kind.kind === "values" && (
          <div style={s.values}>
            {kind.options && <div style={s.modes} role="group" aria-label="Match">
              {[["in", "Is one of"], ["contains", "Contains"]].map(([op, label]) => (
                <button key={op} type="button" aria-pressed={draft.op === op} onClick={() => set({ op })}
                  style={{ ...ui.chip, padding: "4px 11px", ...(draft.op === op && ui.chipOn) }}>{label}</button>
              ))}
            </div>}
            {draft.op === "in" && (
              <PickList options={kind.options} multi selected={draft.values} onToggle={toggle} onSetMany={setMany} autoFocus
                limit={VALUES_SHOWN} height={VALUES_SHOWN * 34}
                placeholder={valuesExample(column, kind)} label={`${column.label} values`} />
            )}
            {draft.op !== "in" && (
              <input style={s.input} aria-label="Contains" value={draft.text || ""} autoFocus
                placeholder={containsExample(kind)}
                onChange={e => set({ text: e.target.value })} />
            )}
          </div>
        )}
      </div>

      {!picking && (
        <div style={s.buttons}>
          {initial && <button type="button" style={{ ...ui.linkBtn, marginRight: "auto" }} onClick={onRemove}><Icon as={Trash2} />Remove</button>}
          <button type="button" style={ui.linkBtn} onClick={onCancel}><Icon as={X} />Cancel</button>
          <Button type="submit" style={s.apply} disabled={!ready}><Icon as={Check} />{applyLabel}</Button>
        </div>
      )}
    </form>
  );
}

const s = {
  // inside the table's floating popup (DataTable s.pop): no frame of its own
  panel: { display: "flex", flexDirection: "column", gap: 12 },
  step: { fontSize: 12, fontWeight: 600, color: C.muted },
  example: { flex: "1 1 100%", fontSize: 12, color: C.muted },
  endLabel: { display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 10 },
  now: { ...ui.linkBtn, fontSize: 12 },
  head: { display: "flex", alignItems: "center", gap: 12, minWidth: 0 },
  groupName: { color: C.muted, fontWeight: 500 },
  fields: { display: "flex", flexWrap: "wrap", gap: 12, alignItems: "flex-end" },
  field: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0, flex: "0 1 auto" },
  input: { ...ui.input, minWidth: 0, maxWidth: "100%", fontSize: 13, padding: "5px 8px" },
  number: { width: 120, textAlign: "right" },
  columnName: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: 14,
                fontWeight: 600, color: C.text },
  values: { flex: "1 1 100%", minWidth: 0, maxWidth: 560, display: "flex", flexDirection: "column", gap: 8 },
  modes: { display: "flex", gap: 6, flexWrap: "wrap" },
  buttons: { display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 16, flexWrap: "wrap" },
  apply: { padding: "6px 14px" }
};
