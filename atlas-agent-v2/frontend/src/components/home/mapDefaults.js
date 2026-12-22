import { STATUS, FACILITY_STATUS, PIPELINE_STATUS } from "../../constants/map";

// The Map page's (HomePage.js) layers, statuses and filters as it opens, and small helpers for its requests
export const SHOWN_LAYERS = ["wells", "facilities", "incidents", "dormant", "moves", "pipelines", "borders", "grid", "land_sales", "rights"];
// a parcel's outline rings as selection shapes ([lon, lat] corners, the closing corner dropped)
export const ringShapes = rings => rings.filter(r => r.length > 3).map(r => r.slice(0, -1));
export const POINT_LAYERS = ["wells", "facilities", "incidents", "dormant", "moves"];  // asked for per view
export const VIEW_WAIT = 200;  // ms after the map stops before asking for the points in its view
// The map's provinces: one at a time (each regulator's data in one view, and fewer points to draw), BC first on opening
export const MAP_PROVINCES = [["BC", "British Columbia"], ["AB", "Alberta"], ["SK", "Saskatchewan"], [null, "All"]];
export const FIRST_PROVINCE = "BC";
export const MAP_TARGETS = 2;  // operators shown on the map at once
export const aborted = e => e?.name === "AbortError";
export const ALL_STATUSES = new Set(STATUS.map(([k]) => k));
// the statuses the map opens with (and Clear filters goes back to): suspended and abandoned wells left out
export const FIRST_STATUSES = new Set(STATUS.map(([k]) => k).filter(k => k !== "suspended" && k !== "abandoned"));
export const sameStatuses = (a, b) => a.size === b.size && [...a].every(k => b.has(k));
// facility and pipeline status groups: every one shown at first (the map as before the filters existed)
export const ALL_FACILITY_STATUSES = new Set(FACILITY_STATUS.map(([k]) => k));
export const ALL_PIPELINE_STATUSES = new Set(PIPELINE_STATUS.map(([k]) => k));
// a picked point's layer and the status ticks it sits under (Show on map turns both on so the point is visible)
export const PICK_LAYER = { well: "wells", facility: "facilities", pipeline: "pipelines" };
export const PICK_STATUSES = { well: ALL_STATUSES, facility: ALL_FACILITY_STATUSES, pipeline: ALL_PIPELINE_STATUSES };
// a status filter as a request sends it: the chosen keys, sorted and joined, or null when every one is chosen (= all)
export const groupParam = (chosen, all) => {
  if (chosen.size === all.size) return null;
  return [...chosen].sort().join(",");
};
export const NO_SELECTION = { wells: [], facilities: [] };
const FIRST_TYPE = "wells";  // the map opens on wells (and Clear filters goes back to them)
export const FIRST_BASEMAP = "satellite";  // the base map the map opens on (Reset to defaults in Layers goes back to it)
export const FIRST_NAMES = { wells: true, facilities: true, pipelines: true };  // operator name labels: all on at first
export const TABLE_HEIGHT = 300;  // px: the table drawer when first opened (dragged taller or shorter, remembered)

const DEMO_BOX = { lat: 0.018, lon: 0.029 };  // the demo's selected area: about 4 km square around the demo well
// the demo's Ruler step: two legs from the demo well, east then north (about 2 km each in the WCSB)
export const demoLegs = ({ lat, lon }) => [[lon, lat], [lon + 0.036, lat], [lon + 0.036, lat + 0.02]];
export const demoBox = ({ lat, lon }) => [[lon - DEMO_BOX.lon, lat - DEMO_BOX.lat], [lon + DEMO_BOX.lon, lat - DEMO_BOX.lat],
                                          [lon + DEMO_BOX.lon, lat + DEMO_BOX.lat], [lon - DEMO_BOX.lon, lat + DEMO_BOX.lat]];
export const FIRST_SHOW = { wells: true, facilities: FIRST_TYPE !== "wells", incidents: false, dormant: false, moves: false,
                            pipelines: false, borders: true, grid: false, land_sales: false, rights: false };
