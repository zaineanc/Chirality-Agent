// Pages in the top bar, grouped by what the user is doing (TopNav draws a thin divider between groups):
//   explore   — the map, then one operator's data;
//   analyze   — the operator against its peers (Benchmarks), operator transfers (Transfers), incidents;
//   share     — the data operators share with each other (Shared);
//   produce   — something to take away (the report, exports);
//   reference — where the data comes from (Sources).
// `path` is the part after "#/" in the address ("" = Home, the page the app opens on); `icon` the small glyph before
// the label in the top bar (lucide-react; left out on narrow screens, global.css .topnav-icon).
import { ArrowLeftRight, Building2, ChartColumn, Database, Download, FileText, Map, Share2, TriangleAlert } from "lucide-react";

export const PAGES = [
  { key: "home", label: "Home", path: "", group: "explore", icon: Map },
  { key: "data", label: "Operators", path: "data", group: "explore", icon: Building2 },
  { key: "benchmarks", label: "Benchmarks", path: "benchmarks", group: "analyze", icon: ChartColumn },
  { key: "acquisitions", label: "Transfers", path: "acquisitions", group: "analyze", icon: ArrowLeftRight },
  { key: "incidents", label: "Incidents", path: "incidents", group: "analyze", icon: TriangleAlert },
  { key: "shared", label: "Shared", path: "shared", group: "share", icon: Share2 },
  { key: "report", label: "Report", path: "report", group: "produce", icon: FileText },
  { key: "exports", label: "Exports", path: "exports", group: "produce", icon: Download },
  { key: "source-info", label: "Sources", path: "sources", group: "reference", icon: Database }
];
