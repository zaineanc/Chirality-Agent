import React, { useEffect, useRef, useState } from "react";
import Button from "../common/Button";
import { C, ui } from "../../styles/theme";
import { Check, Trash2, X } from "lucide-react";
import Icon from "../common/Icon";

// The filter menu of the Data overview's tables: a search box, "+ Filter" (pick a column, then a condition that suits
// its values: numbers at least / at most / between / equal to, months or dates from–to, a short list as checkboxes, other text
// "contains"), and each filter as a chip (click to edit, × to remove). Filters work on the raw values (the CSV's), so
// "at least 5" on a share column means 5%.
//   filter: { id, key, op: gte | lte | between | eq | months | dates | in | contains, a, b, values, text }
const MONTH = /^\d{4}-\d{2}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const MAX_CHOICES = 12;  // a text column with this many different values or fewer gets checkboxes
const NUMBER_OPS = [["gte", "at least"], ["lte", "at most"], ["between", "between"], ["eq", "equal to"]];
const SYMBOL = { gte: "≥", lte: "≤", eq: "=" };

// The kind of filter each column gets, from its values: number, month (options = the months), date (min and max),
// choice (options = the values), or text
export function columnKinds(columns, rows) {
  return Object.fromEntries(columns.map(c => {
    const values = rows.map(r => c.value(r)).filter(v => v != null && v !== "");
    if (values.some(v => typeof v === "number")) return [c.key, { kind: "number" }];
    const distinct = [...new Set(values.map(String))];
    if (distinct.length && distinct.every(v => MONTH.test(v))) return [c.key, { kind: "month", options: distinct.sort() }];
    if (distinct.length && distinct.every(v => DATE.test(v))) {
      distinct.sort();
      return [c.key, { kind: "date", min: distinct[0], max: distinct[distinct.length - 1] }];
    }
    if (distinct.length <= MAX_CHOICES) return [c.key, { kind: "choice", options: distinct.sort((a, b) => a.localeCompare(b)) }];
    return [c.key, { kind: "text" }];
  }));
}

// Typed numbers may have commas, spaces, "%" or a "−" sign; null when empty or not a number
const parseNumber = text => {
  const t = String(text ?? "").replace(/[,\s%]/g, "").replace(/−/g, "-");
  const n = Number(t);
  return t === "" || Number.isNaN(n) ? null : n;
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
  const fmt = v => (column.format ? column.format(v) : v);
  switch (f.op) {
    case "between": return `${column.label} ${fmt(Math.min(f.a, f.b))} – ${fmt(Math.max(f.a, f.b))}`;
    case "months": return `${column.label}: ${fmt(f.a)} – ${fmt(f.b)}`;
    case "dates": return !f.b ? `${column.label} from ${fmt(f.a)}` : !f.a ? `${column.label} until ${fmt(f.b)}`
      : `${column.label}: ${fmt(f.a)} – ${fmt(f.b)}`;
    case "in": return `${column.label}: ${f.values.join(", ")}`;
    case "contains": return `${column.label} contains “${f.text.trim()}”`;
    default: return `${column.label} ${SYMBOL[f.op]} ${fmt(f.a)}`;
  }
}

// A new filter's starting state for a column
function fresh(column, kind) {
  if (kind.kind === "number") return { key: column.key, op: "gte", a: "", b: "" };
  if (kind.kind === "month") return { key: column.key, op: "months", a: kind.options[0], b: kind.options[kind.options.length - 1] };
  if (kind.kind === "date") return { key: column.key, op: "dates", a: "", b: "" };
  if (kind.kind === "choice") return { key: column.key, op: "in", values: [] };
  return { key: column.key, op: "contains", text: "" };
}

// The panel that adds or edits one filter. Enter applies, Esc or a click outside cancels.
export function FilterEditor({ columns, kinds, initial, onApply, onRemove, onCancel }) {
  const [draft, setDraft] = useState(() => (initial
    ? { ...initial, a: initial.a ?? "", b: initial.b ?? "" }
    : fresh(columns[0], kinds[columns[0].key])));
  const ref = useRef(null);
  const first = useRef(null);
  const column = columns.find(c => c.key === draft.key);
  const kind = kinds[draft.key];
  const fmt = v => (column.format ? column.format(v) : v);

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
  const pickColumn = key => { const c = columns.find(x => x.key === key); setDraft({ ...fresh(c, kinds[key]), id: draft.id }); };
  const a = parseNumber(draft.a), b = parseNumber(draft.b);
  const ready = kind.kind === "number" ? a != null && (draft.op !== "between" || b != null)
    : kind.kind === "choice" ? draft.values.length > 0
      : kind.kind === "text" ? draft.text.trim() !== ""
        : kind.kind === "date" ? draft.a !== "" || draft.b !== "" : true;
  const apply = e => {
    e.preventDefault();
    if (!ready) return;
    if (kind.kind === "number") onApply({ ...draft, a, b: draft.op === "between" ? b : null });
    else if (kind.kind === "date" && draft.a && draft.b && draft.a > draft.b) onApply({ ...draft, a: draft.b, b: draft.a });
    else if (kind.kind === "month") onApply({ ...draft, a: draft.a <= draft.b ? draft.a : draft.b, b: draft.a <= draft.b ? draft.b : draft.a });
    else onApply(draft);
  };
  const toggle = value => set({ values: draft.values.includes(value) ? draft.values.filter(v => v !== value) : [...draft.values, value] });

  return (
    <form ref={ref} style={s.panel} onSubmit={apply} role="dialog" aria-label={initial ? "Edit filter" : "Add a filter"}>
      <div style={s.fields}>
        <label style={s.field}>
          <span style={ui.label}>Column</span>
          <select ref={first} style={s.input} aria-label="Column" value={draft.key} onChange={e => pickColumn(e.target.value)}>
            {columns.some(c => c.group)
              ? [...new Set(columns.map(c => c.group || ""))].map(g => (  // the table's column groups, in its order
                <optgroup key={g} label={g || "Other"}>
                  {columns.filter(c => (c.group || "") === g).map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
                </optgroup>))
              : columns.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
        </label>

        {kind.kind === "number" && (
          <>
            <label style={s.field}>
              <span style={ui.label}>Condition</span>
              <select style={s.input} aria-label="Condition" value={draft.op} onChange={e => set({ op: e.target.value })}>
                {NUMBER_OPS.map(([op, label]) => <option key={op} value={op}>{label}</option>)}
              </select>
            </label>
            <label style={s.field}>
              <span style={ui.label}>{draft.op === "between" ? "From" : "Value"}</span>
              <input style={{ ...s.input, ...s.number }} inputMode="decimal" aria-label={draft.op === "between" ? "From" : "Value"} value={draft.a} onChange={e => set({ a: e.target.value })} />
            </label>
            {draft.op === "between" && (
              <label style={s.field}>
                <span style={ui.label}>To</span>
                <input style={{ ...s.input, ...s.number }} inputMode="decimal" aria-label="To" value={draft.b} onChange={e => set({ b: e.target.value })} />
              </label>
            )}
          </>
        )}

        {kind.kind === "month" && ["a", "b"].map(end => (
          <label key={end} style={s.field}>
            <span style={ui.label}>{end === "a" ? "From" : "To"}</span>
            <select style={s.input} aria-label={end === "a" ? "From" : "To"} value={draft[end]} onChange={e => set({ [end]: e.target.value })}>
              {kind.options.map(m => <option key={m} value={m}>{fmt(m)}</option>)}
            </select>
          </label>
        ))}

        {kind.kind === "date" && ["a", "b"].map(end => (
          <label key={end} style={s.field}>
            <span style={ui.label}>{end === "a" ? "From" : "To"}</span>
            <input type="date" style={{ ...s.input, colorScheme: "dark" }} aria-label={end === "a" ? "From" : "To"}
              min={kind.min} max={kind.max} value={draft[end]} onChange={e => set({ [end]: e.target.value })} />
          </label>
        ))}

        {kind.kind === "choice" && (
          <fieldset style={s.choices}>
            <legend style={{ ...ui.label, padding: 0 }}>Show only</legend>
            {kind.options.map(o => (
              <label key={o} style={s.choice}>
                <input type="checkbox" checked={draft.values.includes(o)} onChange={() => toggle(o)} />{o}
              </label>
            ))}
          </fieldset>
        )}

        {kind.kind === "text" && (
          <label style={{ ...s.field, flex: "1 1 200px" }}>
            <span style={ui.label}>Contains</span>
            <input style={s.input} aria-label="Contains" value={draft.text} onChange={e => set({ text: e.target.value })} />
          </label>
        )}
      </div>

      <div style={s.buttons}>
        {initial && <button type="button" style={{ ...ui.linkBtn, marginRight: "auto" }} onClick={onRemove}><Icon as={Trash2} />Remove filter</button>}
        <button type="button" style={ui.linkBtn} onClick={onCancel}><Icon as={X} />Cancel</button>
        <Button type="submit" style={s.apply} disabled={!ready}><Icon as={Check} />{initial ? "Update" : "Apply"}</Button>
      </div>
    </form>
  );
}

const s = {
  panel: { marginTop: 8, padding: 12, background: C.header, border: `1px solid ${C.border}`, display: "flex",
           flexDirection: "column", gap: 12 },
  fields: { display: "flex", flexWrap: "wrap", gap: 12, alignItems: "flex-end" },
  field: { display: "flex", flexDirection: "column", gap: 4, minWidth: 0, flex: "0 1 auto" },
  input: { ...ui.input, minWidth: 0, maxWidth: "100%", fontSize: 13, padding: "5px 8px" },
  number: { width: 120, textAlign: "right" },
  choices: { border: "none", margin: 0, padding: 0, display: "flex", flexWrap: "wrap", gap: "6px 16px", alignItems: "center" },
  choice: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: C.textSoft, cursor: "pointer" },
  buttons: { display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 16, flexWrap: "wrap" },
  apply: { padding: "6px 14px" }
};
