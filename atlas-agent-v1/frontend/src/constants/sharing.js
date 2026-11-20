import { Activity, FileText, Gauge, Layers, Mountain } from "lucide-react";
import Derrick from "../components/common/Derrick";

// The shared files' types (backend/app/pages/sharing.py CATEGORIES): an icon each, and what that kind of data is for
// (the map's Details panel says it under a file's title). Change them with CATEGORIES.
export const TYPE_ICON = {
  Logs: Activity, Drilling: Derrick, Completion: Layers, Production: Gauge, Geology: Mountain, Other: FileText
};

export const TYPE_PURPOSE = {
  Logs: "Well logs by depth: formation tops, rock properties and the landing zone.",
  Drilling: "Day-by-day drilling: depth, time and events, for drilling performance.",
  Completion: "Frac stages: proppant, fluid, rate and pressure, for completion design and benchmarking.",
  Production: "Tests and flowback: early rates and pressures, for well performance.",
  Geology: "Core and rock properties, for reservoir quality.",
  Other: "Operator data shared on this well."
};

// A type's icon and purpose, with Other's for a type this list doesn't know
export function typeIcon(type) {
  return TYPE_ICON[type] || FileText;
}
export function typePurpose(type) {
  return TYPE_PURPOSE[type] || TYPE_PURPOSE.Other;
}
