// The Map page's base map and colours.
// Base map: OpenFreeMap's dark style (no key or account, no request limits, commercial use allowed: openfreemap.org/tos,
// read 2026-10-20). MapLibre shows its attribution (OpenFreeMap, OpenMapTiles, OpenStreetMap) in the corner.
export const BASEMAP_STYLE = "https://tiles.openfreemap.org/styles/dark";

// Terrain shading: Terrain Tiles on AWS (Mapzen / Linux Foundation; no key; elevation from USGS, NOAA and other agencies,
// credited per tilezen/joerd's attribution list; read 2026-10-20). Its docs say the S3 copy is "meant for efficient
// networking with EC2 resources": if that ever bites, point this at another Terrarium-format source.
export const TERRAIN_TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";
export const TERRAIN_ATTRIBUTION =
  '<a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md">Terrain: USGS (3DEP, SRTM, GMTED2010), NOAA ETOPO1 and others</a>';

// Satellite base map: EOX's Sentinel-2 cloudless 2025 mosaic (cloud-free Copernicus Sentinel-2 imagery, ~10 m per
// pixel, no key). Licence (cloudless.eox.at/documentation/license, read 2026-10-21): non-commercial use under CC BY-NC-SA
// 4.0 with attribution; commercial use needs EOX's paid licence. Atlas is internal and non-commercial.
export const SATELLITE_TILES = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/g/{z}/{y}/{x}.jpg";
export const SATELLITE_MAX_ZOOM = 14;  // Sentinel-2's detail; the map enlarges these tiles beyond it
export const SATELLITE_ATTRIBUTION =
  '<a href="https://cloudless.eox.at">Sentinel-2 cloudless</a> by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2025)';

// Township grid: every Dominion Land Survey township from the backend (/map/grid: Alberta's ATS v4.1 and Indigenous
// Services Canada's DLS grid). Zoomed in, Alberta's sections, quarters and legal subdivisions come straight from the
// Government of Alberta's ATS map service (Open Government Licence – Alberta; answers the page's CORS), drawn as images:
// its layers 1–6 and 15–20 (section, quarter and LSD outlines and labels; townships are drawn by Atlas).
export const GRID_COLOUR = "#c9d3df";
// Province and country borders (the base map's own are a dark dashed grey that barely shows): a light neutral line
export const BORDER_COLOUR = "#aebbcb";
export const ATS_DETAIL_TILES = "https://geospatial.alberta.ca/titan/rest/services/base/alberta_township_system/MapServer/export" +
  "?bbox={bbox-epsg-3857}&bboxSR=3857&imageSR=3857&size=256,256&format=png32&transparent=true&dpi=96" +
  "&layers=show:1,2,3,4,5,6,15,16,17,18,19,20&f=image";
export const ATS_DETAIL_FROM = 12;  // the service draws sections from about this zoom
export const ALBERTA_BOUNDS = [-120.1, 48.9, -109.9, 60.1];
export const GRID_ATTRIBUTION =
  'Township grid: <a href="https://open.alberta.ca/licence">Government of Alberta (ATS)</a>, Indigenous Services Canada (DLS)';

// What the map shows before the data says where it is: British Columbia, Alberta and Saskatchewan
export const WESTERN_CANADA = [[-139.1, 48.2], [-101.3, 60.1]];

// Well status: three categorical hues validated together on the dark base map (#0c0c0c, all pairs: CVD ΔE 9.4, normal
// 20.9) plus neutral greys for the states that matter less
export const STATUS = [
  ["producing", "Producing", "#3987e5"],
  ["injection", "Inj./disposal", "#199e70"],
  ["suspended", "Suspended", "#d95926"],
  ["abandoned", "Abandoned", "#6e6e6e"],
  ["other", "Other", "#a8a8a8"]
];

// Production (average boe/day over the last 12 months): one blue ramp, darker = less (validated ordinal on the dark map)
export const PRODUCTION = [
  [0, "None", "#4a4a4a"],
  [0.1, "<10", "#184f95"],
  [10, "10–50", "#3987e5"],
  [50, "50–200", "#86b6ef"],
  [200, "200+", "#cde2fb"]
];

// Colour by operator: the three operators with most wells shown get the validated hues, the rest are "Other"
export const OPERATOR_COLOURS = ["#3987e5", "#199e70", "#d95926"];
export const OTHER_COLOUR = "#a8a8a8";
// The marker of each operator picked: the first's wells are dots, the second's diamonds (MapView's "wells-alt"), so
// the two differ by shape as well as colour. markStyle: the same mark in a key, `size` px across.
export const OPERATOR_SHAPES = ["circle", "diamond"];
export const markStyle = (shape, colour, size) => {
  if (shape === "diamond") {
    // a smaller square turned 45°, so its corners reach about as far as the dot's edge
    return { width: size * 0.72, height: size * 0.72, margin: size * 0.14, transform: "rotate(45deg)",
             background: colour, flex: "none", display: "inline-block" };
  }
  return { width: size, height: size, borderRadius: "50%", background: colour, flex: "none", display: "inline-block" };
};

// Facility and pipeline statuses as the map's filters group them (backend/app/pages/map_data.py has the raw values)
export const FACILITY_STATUS = [
  ["active", "Active"],
  ["planned", "Planned/constr."],
  ["suspended", "Suspended/inactive"],
  ["closed", "Closed/abandoned"],
  ["unknown", "Not stated"]
];
export const PIPELINE_STATUS = [
  ["in_service", "In service"],
  ["planned", "Planned/constr."],
  ["discontinued", "Discontinued"],
  ["abandoned", "Abandoned/removed"],
  ["other", "Other"]
];

// Crown land sales (Home's "Land sales" layer; AB and SK): sold parcels filled by $/ha in one hue, light to dark (violet:
// no other layer uses it); offered parcels (the next sales) a dashed outline only; no bid / no result a faint grey.
export const LAND_SALE_BANDS = [[0, "< 100", "#efe3ff"], [100, "100–500", "#d4b8f5"], [500, "500–1k", "#b48be6"],
                                [1000, "1k–3k", "#9160d2"], [3000, "3k+", "#6d3bb3"]];
export const LAND_SALE_OFFERED = "#f2f2f2";
export const LAND_SALE_UNSOLD = "#8a94a0";
// which sales the layer shows: the next ones (offered), the latest sale month, the last 12 months, everything
export const LAND_SALE_PERIODS = [["next", "Next"], ["month", "Month"], ["year", "Year"], ["all", "All"]];

// Crown mineral rights held today (Home's "Rights" layer; AB, SK, BC): one earth hue, and pink for what expires within
// a year (AB's current expiry, BC's first term; SK gives none)
export const RIGHTS_COLOUR = "#b08d57";
export const RIGHTS_EXPIRING = "#f05fa0";
export const RIGHTS_EXPIRING_DAYS = 365;

export const FACILITY_COLOUR = "#FFD757";   // gold squares (a different shape from wells)
export const INCIDENT_COLOUR = "#e66767";
export const DORMANT_COLOUR = "#c98500";     // a ring around the well
export const MOVE_COLOUR = "#9BE39B";
export const SELECTION_COLOUR = "#FFD757";
export const RELATED_COLOUR = "#48b8c8";       // the picked facility's wells
// Pipelines: lines in a light neutral (no fourth hue passes next to the status colours on all pairs); the line shape and
// brightness tell them from the grey well dots. Pipelines in service or being built solid (each regulator's words: BC
// Active / New, Alberta Operating / Permitted, Saskatchewan Operating / To Be Constructed / Under Construction), the rest
// (abandoned, discontinued, removed...) dashed.
export const PIPELINE_COLOUR = "#e0e0e0";
export const PIPELINE_IN_SERVICE = ["Active", "New", "Operating", "Permitted", "To Be Constructed", "Under Construction - New",
                                    "Under Construction - Amendment"];

// The Water page's haul map (components/water/RouteMap.js)
export const WATER_BODY_COLOUR = "#4a9ad8";   // lakes and rivers
export const HAUL_COLOUR = "#e8a33d";         // the roads to the well's filed sources
export const NEAREST_HAUL_COLOUR = "#7ad19b"; // the road to the nearest known source
export const HAUL_WELL_RING = "#1d1d1d";      // around the well on the haul map
export const WATER_TAG_COLOUR = "#e3f1ff";    // a lake's or river's identifier (L1, R2), haloed in HAUL_WELL_RING
export const KNOWN_SOURCE_COLOUR = "#9fe3f0"; // other wells' disclosed sources and BC water permits around the haul
