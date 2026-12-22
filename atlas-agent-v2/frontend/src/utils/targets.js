// The target list as the app shows it: A–Z by name, ignoring case and accents. The target list file keeps its own order
// (the report's default operators are its first rows), so only the display is sorted.
const collator = new Intl.Collator(undefined, { sensitivity: "base", numeric: true });

const byName = (a, b) => collator.compare(a.name, b.name);
export const sortedTargets = targets => [...(targets || [])].sort(byName);
