// Pages in the top bar, grouped by what the user is doing (TopNav draws a thin divider between groups):
//   explore   — the map, then one operator's data;
//   analyze   — the operator against its peers (Benchmarks), operator transfers (Transfers), incidents;
//   share     — the data operators share with each other (Shared);
//   produce   — something to take away (the report, exports);
//   reference — where the data comes from (Sources).
// `path` is the part after "#/" in the address ("" = Home, the page the app opens on).
export const PAGES = [
  { key: "home", label: "Home", path: "", group: "explore" },
  { key: "data", label: "Operators", path: "data", group: "explore" },
  { key: "benchmarks", label: "Benchmarks", path: "benchmarks", group: "analyze" },
  { key: "acquisitions", label: "Transfers", path: "acquisitions", group: "analyze" },
  { key: "incidents", label: "Incidents", path: "incidents", group: "analyze" },
  { key: "shared", label: "Shared", path: "shared", group: "share" },
  { key: "report", label: "Report", path: "report", group: "produce" },
  { key: "exports", label: "Exports", path: "exports", group: "produce" },
  { key: "source-info", label: "Sources", path: "sources", group: "reference" }
];
