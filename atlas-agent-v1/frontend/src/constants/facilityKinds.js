import { ArrowDownToLine, CircleDot, Container, Cylinder, Droplet, Factory, Fan, Flame, Gauge, Recycle, Square, Waves,
         Waypoints } from "lucide-react";

// The map's facility kinds: the regulators' ~80 facility type names (Petrinex for Alberta and Saskatchewan, BCER for
// BC) grouped into kinds with an icon each, drawn inside the facility's gold marker. `match` is tried in this order, on
// the type name in lower case; the first that matches wins (so "Compressor Dehydrator" is a compressor, "Gas Sales
// Meter" a meter station and "Water Source Battery" a water source, not a battery).
export const FACILITY_KINDS = [
  { key: "waste", label: "Waste facilities", icon: Recycle, match: /waste/ },
  { key: "water", label: "Water sources", icon: Waves, match: /water source|water hub|brine/ },
  { key: "injection", label: "Injection and disposal", icon: ArrowDownToLine,
    match: /disposal|injection|enhanced recovery|pressure maintenance/ },
  { key: "compressor", label: "Compressors and pumps", icon: Fan, match: /compressor|pump station/ },
  { key: "plant", label: "Gas plants and processing", icon: Factory,
    match: /gas plant|processing plant|refinery|fractionation|lng|hydrogen|custom treating|dehydrator/ },
  { key: "meter", label: "Meter stations", icon: Gauge, match: /meter/ },
  { key: "gathering", label: "Gathering and pipeline points", icon: Waypoints, match: /gathering|pipeline|interconnect/ },
  { key: "terminal", label: "Tanks and terminals", icon: Cylinder, match: /tank|terminal/ },
  { key: "oil", label: "Oil and bitumen batteries", icon: Droplet, match: /crude|bitumen|heavy oil|thermal|oil/ },
  { key: "gas", label: "Gas batteries", icon: Flame, match: /gas/ },
  { key: "battery", label: "Batteries (BC: oil or gas)", icon: Container, match: /battery/ },
  { key: "well", label: "Well sites", icon: CircleDot, match: /well facility|drilling/ },
  { key: "other", label: "Other facilities", icon: Square, match: null }
];

export function facilityKind(type) {
  const name = String(type || "").toLowerCase();
  return (FACILITY_KINDS.find(k => k.match && k.match.test(name)) || FACILITY_KINDS[FACILITY_KINDS.length - 1]).key;
}
