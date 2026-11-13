// Pages in the top bar, in the order of the work: explore (the map, then one operator's data), look into a topic
// (acquisitions, incidents), make something (the report, exports), and last the reference page (where the data comes
// from). `path` is the part after "#/" in the address ("" = Home, the page the app opens on).
export const PAGES = [
  { key: "home", label: "Home", path: "" },
  { key: "data", label: "Operator Data", path: "data" },
  { key: "benchmarks", label: "Benchmarks", path: "benchmarks" },
  { key: "acquisitions", label: "Acquisitions", path: "acquisitions" },
  { key: "incidents", label: "Incidents", path: "incidents" },
  { key: "report", label: "Report", path: "report" },
  { key: "exports", label: "Exports", path: "exports" },
  { key: "source-info", label: "Sources", path: "sources" }
];
