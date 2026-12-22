import { useEffect, useMemo, useState } from "react";
import { getRightProvinces, getRights } from "../../api/client";
import { RIGHTS_EXPIRING_DAYS } from "../../constants/map";

// The Map page's mineral rights layer: where rights are (asked once), each province's rights (asked for while the
// layer is on); a failed request's message goes to setError
export default function useRights(on, mapProvince, setError) {
  const [rightProvinces, setRightProvinces] = useState(null);       // { AB: rights, ... }: where mineral rights are
  const [rightData, setRightData] = useState({});                    // each province's rights, asked for when shown
  useEffect(() => {
    let current = true;
    getRightProvinces().then(d => { if (current) setRightProvinces(d); }).catch(() => { if (current) setRightProvinces({}); });
    return () => { current = false; };
  }, []);
  // the mineral rights provinces the map shows, loaded when the layer is on
  const rightShown = useMemo(() => Object.keys(rightProvinces || {}).filter(p => !mapProvince || p === mapProvince),
                             [rightProvinces, mapProvince]);
  useEffect(() => {
    if (!on) return;
    let current = true;
    rightShown.filter(p => !rightData[p]).forEach(p => getRights(p)
      .then(d => { if (current) setRightData(all => ({ ...all, [p]: d })); })
      .catch(e => { if (current) setError(e.message); }));
    return () => { current = false; };
  }, [on, rightShown]);  // eslint-disable-line react-hooks/exhaustive-deps
  // the rights shown and the expiry window (today to a year out) the map marks
  const rights = useMemo(() => {
    const parts = rightShown.map(p => rightData[p]).filter(Boolean);
    const features = parts.flatMap(d => d.features);
    const day = offset => new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);
    const soon = [day(0), day(RIGHTS_EXPIRING_DAYS)];
    const expiring = features.filter(f => f.properties.x && f.properties.x >= soon[0] && f.properties.x <= soon[1]).length;
    let count = null;
    if (parts.length) count = features.length;
    return { geojson: { type: "FeatureCollection", features }, soon, expiring, count };
  }, [rightShown, rightData]);
  return { rights, rightShown };
}
