// The backend's compact tables ({ fields, rows: one array per row, in the order of fields }) as rows whose values are
// read by name: row.get("month"); a field the table doesn't have reads as null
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
