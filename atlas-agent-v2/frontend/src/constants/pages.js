// Pages in the sidebar (components/layout/SideBar.js), grouped by what the user is doing, each group under its heading
// (user, 2026-12-04, after BarrelTrace's sidebar):
//   research — the map, one operator, then the whole industry (Snapshot), the areas and facilities across operators
//              (user: Map first, then Operators, then the rest);
//   activity — what the industry is doing across operators (Land Sales, Water; Drilling, Flaring... planned);
//   analysis — transfers, Compare (2-4 operators side by side), incidents;
//   peers    — the operator against its peers (Benchmarks), the data operators share for it (Shared) and the JIP's
//              Montney playbook, how far public data goes per use case (Playbook);
//   foot     — at the sidebar's foot: Exports, Tables (the stored tables to filter and export) and About the data.
// `path` is the part after "#/" in the address ("" = Home, labelled Map, the page the app opens on); `icon` the glyph
// before the label (lucide-react).
import { ArrowLeftRight, Building2, ChartColumn, ClipboardList, Database, Download, Factory, GitCompareArrows, Landmark, LayoutDashboard, Map,
         MapPinned, Share2, Table2,
         TriangleAlert, Trophy, Droplets } from "lucide-react";

export const PAGES = [
  { key: "home", label: "Map", path: "", group: "research", icon: Map },
  { key: "data", label: "Operators", path: "data", group: "research", icon: Building2 },
  { key: "snapshot", label: "Snapshot", path: "snapshot", group: "research", icon: LayoutDashboard },
  { key: "areas", label: "Areas", path: "areas", group: "research", icon: MapPinned },
  { key: "facilities", label: "Facilities", path: "facilities", group: "research", icon: Factory },
  { key: "well-rankings", label: "Well Rankings", path: "well-rankings", group: "research", icon: Trophy },
  { key: "land-sales", label: "Land Sales", path: "land-sales", group: "activity", icon: Landmark },
  { key: "water", label: "Water", path: "water", group: "activity", icon: Droplets },
  { key: "acquisitions", label: "Transfers", path: "acquisitions", group: "analysis", icon: ArrowLeftRight },
  { key: "compare", label: "Compare", path: "compare", group: "analysis", icon: GitCompareArrows },
  { key: "incidents", label: "Incidents", path: "incidents", group: "analysis", icon: TriangleAlert },
  { key: "benchmarks", label: "Benchmarks", path: "benchmarks", group: "peers", icon: ChartColumn },
  { key: "shared", label: "Shared", path: "shared", group: "peers", icon: Share2 },
  { key: "playbook", label: "Playbook", path: "playbook", group: "peers", icon: ClipboardList },
  { key: "exports", label: "Exports", path: "exports", group: "foot", icon: Download },
  { key: "tables", label: "Tables", path: "tables", group: "foot", icon: Table2 },
  { key: "source-info", label: "About the data", path: "sources", group: "foot", icon: Database }
];

// The sidebar's groups, in order, with their headings; "foot" is drawn at the sidebar's foot, without a heading
export const GROUPS = [
  { key: "research", label: "Research" },
  { key: "activity", label: "Activity" },
  { key: "analysis", label: "Analysis" },
  { key: "peers", label: "Peers" },
  { key: "foot", label: "" }
];
