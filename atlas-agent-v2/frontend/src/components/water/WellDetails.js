import React, { useEffect, useState } from "react";
import { toast } from "sonner";
import MoreDetails from "../map/MoreDetails";
import { getMapDetail } from "../../api/client";

// The map's "More details" window for one well, opened from another page (the Water page's Wells): the well's
// /map/detail, then the same window as on the map (production, completion and frac, chemicals, stages, files...). A
// well or facility listed in it opens in its place. id: the map's well id ("AB-<licence>", BC WA number).
export default function WellDetails({ id, onClose }) {
  const [point, setPoint] = useState({ kind: "well", id });
  const [detail, setDetail] = useState(null);
  useEffect(() => {
    let live = true;
    setDetail(null);
    getMapDetail(point.kind, point.id)
      .then(d => { if (live) setDetail(d); })
      .catch(e => {
        if (!live) return;
        toast.error(`Details failed: ${e.message}`);
        onClose();
      });
    return () => { live = false; };
  }, [point.kind, point.id]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!detail) return null;
  return <MoreDetails kind={detail.kind} detail={detail} onClose={onClose} onOpen={(kind, next) => setPoint({ kind, id: next })} />;
}
