import { useMemo } from "react";
import { namedRows } from "../../utils/rows";

// The Map page's picked point on the map: where each point in the view is (data: the view's layers), the wells at
// the same spot as a picked well, and where to put the highlight (a facility's wells are listed in More details,
// History; the map no longer rings them: user, 2026-12-31)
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
  // the picked point's place: from the map's layers, else from its details (a point outside the view)
  let focus = null;
  if (picked && picked.kind !== "land_sale" && picked.kind !== "right") {  // a parcel or right is outlined instead
    const place = places.get(`${picked.kind}:${picked.id}`);
    if (place) focus = place;
    else if (detail.data?.kind === picked.kind && detail.data.lat != null) {
      focus = { lat: detail.data.lat, lon: detail.data.lon };
    }
  }
  return { places, siblings, focus };
}
