import { useMemo } from "react";
import { namedRows } from "../../utils/rows";

const LINK_MIN_M = 25;  // a facility's wells closer than this get no link line (most sit at the facility's own point)
const metresApart = (a, b) => Math.hypot((a.lat - b.lat) * 111320, (a.lon - b.lon) * 111320 * Math.cos((a.lat * Math.PI) / 180));

// The Map page's picked point on the map: where each point in the view is (data: the view's layers), the wells at
// the same spot as a picked well, a picked facility's wells and the lines to them, and where to put the highlight
export default function usePickedPlaces(data, picked, detail) {
  // where a well, facility or incident is (from the layers), for the camera and the picked point's highlight
  const places = useMemo(() => {
    const at = (table, kind) => namedRows(table).map(r => [`${kind}:${r.get("id")}`, { lat: r.get("lat"), lon: r.get("lon") }]);
    return new Map([...at(data?.wells, "well"), ...at(data?.facilities, "facility"), ...at(data?.incidents, "incident")]);
  }, [data]);
  // wells on exactly the same point, for a picked well's "Other wells at this point"
  const sameSpot = useMemo(() => {
    const at = new Map();
    namedRows(data?.wells || { fields: [], rows: [] }).forEach(r => {
      const key = `${r.get("lat")},${r.get("lon")}`;
      at.set(key, [...(at.get(key) || []), { id: r.get("id"), name: r.get("name"), label: r.get("label") }]);
    });
    return at;
  }, [data]);
  let siblings = [];
  const wellPlace = picked?.kind === "well" && places.get(`well:${picked.id}`);
  if (wellPlace) siblings = (sameSpot.get(`${wellPlace.lat},${wellPlace.lon}`) || []).filter(w => w.id !== picked.id);
  // the picked facility's listed wells, ringed on the map
  const related = useMemo(() => {
    if (picked?.kind === "facility" && detail.data?.kind === "facility") return detail.data.wells.map(w => w.id);
    return [];
  }, [picked, detail.data]);
  // a picked facility's links to its listed wells: a line to each well drawn elsewhere, and its "N wells" tag
  const links = useMemo(() => {
    const at = picked?.kind === "facility" && places.get(`facility:${picked.id}`);
    if (!at || !related.length) return null;
    const from = [at.lon, at.lat];
    const lines = related.map(id => places.get(`well:${id}`)).filter(Boolean)
      .filter(w => metresApart(w, at) >= LINK_MIN_M)  // wells beside the facility need no line
      .map(w => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [from, [w.lon, w.lat]] } }));
    let noun = "well";
    if (related.length > 1) noun = "wells";
    const label = { type: "Feature", properties: { label: `${related.length} ${noun}` },
                    geometry: { type: "Point", coordinates: from } };
    return { type: "FeatureCollection", features: [...lines, label] };
  }, [picked, related, places]);
  // the picked point's place: from the map's layers, else from its details (a point outside the view)
  let focus = null;
  if (picked && picked.kind !== "land_sale" && picked.kind !== "right") {  // a parcel or right is outlined instead
    const place = places.get(`${picked.kind}:${picked.id}`);
    if (place) focus = place;
    else if (detail.data?.kind === picked.kind && detail.data.lat != null) {
      focus = { lat: detail.data.lat, lon: detail.data.lon };
    }
  }
  return { places, siblings, related, links, focus };
}
