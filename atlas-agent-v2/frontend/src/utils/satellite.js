import { getSatellite } from "../api/client";
import { SATELLITE_ATTRIBUTION, SATELLITE_MAX_ZOOM, SATELLITE_TILES } from "../constants/map";

// The satellite imagery both maps draw (the Map page, the Water page's haul map): MapTiler's sharper imagery when the
// server has a key (ATLAS_MAPTILER_KEY, GET /map/satellite), else EOX's Sentinel-2 (constants/map.js). Asked once per
// page load; a failed ask falls back to EOX. Resolves to a MapLibre raster source.
const EOX = { type: "raster", tiles: [SATELLITE_TILES], tileSize: 256, maxzoom: SATELLITE_MAX_ZOOM,
              attribution: SATELLITE_ATTRIBUTION };
let pending = null;

export default function satelliteSource() {
  if (!pending) {
    pending = getSatellite().then(source => {
      if (source && source.tiles) return { type: "raster", ...source };
      return EOX;
    }).catch(() => EOX);
  }
  return pending;
}
