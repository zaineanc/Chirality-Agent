// The backend's compact tables ({ fields, rows: one array per row, in the order of fields }) as rows whose values are
// read by name: row.get("month"); a field the table doesn't have reads as null
// true when any value is there and not zero (a chart or trend with nothing to draw is left out)
export const anyValue = values => (values || []).some(v => v != null && Number(v) !== 0);

export function namedRows(table) {
  if (!table) return [];
  const at = Object.fromEntries(table.fields.map((f, i) => [f, i]));
  return table.rows.map(a => ({
    get: field => {
      if (field in at) return a[at[field]];
      return null;
    }
  }));
}
