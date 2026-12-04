// Pages in the sidebar (components/layout/SideBar.js), grouped by what the user is doing, each group under its heading:
//   explore   — the map, then one operator's data;
//   peers     — the operator against its peers (Benchmarks) and the data operators share for it (Shared);
//   analyze   — operator transfers (Transfers), incidents;
//   produce   — something to take away (exports);
//   reference — where the data comes from (Sources).
// `path` is the part after "#/" in the address ("" = Home, labelled Map, the page the app opens on); `icon` the small
// glyph before the label in the top bar (lucide-react; left out on narrow screens, global.css .topnav-icon).
import { ArrowLeftRight, Building2, ChartColumn, Database, Download, Map, Share2, TriangleAlert } from "lucide-react";

export const PAGES = [
  { key: "home", label: "Map", path: "", group: "explore", icon: Map },
  { key: "data", label: "Operators", path: "data", group: "explore", icon: Building2 },
  { key: "benchmarks", label: "Benchmarks", path: "benchmarks", group: "peers", icon: ChartColumn },
  { key: "shared", label: "Shared", path: "shared", group: "peers", icon: Share2 },
  { key: "acquisitions", label: "Transfers", path: "acquisitions", group: "analyze", icon: ArrowLeftRight },
  { key: "incidents", label: "Incidents", path: "incidents", group: "analyze", icon: TriangleAlert },
  { key: "exports", label: "Exports", path: "exports", group: "produce", icon: Download },
  { key: "source-info", label: "Sources", path: "sources", group: "reference", icon: Database }
];

// The sidebar's groups, in order, with their one-word headings
export const GROUPS = [
  { key: "explore", label: "Explore" },
  { key: "peers", label: "Peers" },
  { key: "analyze", label: "Analysis" },
  { key: "produce", label: "Output" },
  { key: "reference", label: "Reference" }
];
