import { useEffect, useState } from "react";
import { getMapPipelines } from "../../api/client";
import { VIEW_WAIT, aborted } from "./mapDefaults";

// The Map page's pipelines layer: the routes in the view, asked for while the layer is on (`on`)

// pipelines sent for a view: zoomed out (a province or more) the longest few thousand, the trunk lines, else up to 10,000
const pipeLimit = zoom => {
  if (zoom < 7) return 3000;
  return 10000;
};
// The pipelines asked for cover the view snapped outward to a grid (a quarter of a map tile at that zoom), so small
// pans keep the same request and the lines already loaded; routes come thinned for the zoom (whole levels)
function pipeView(bbox, zoom) {
  const z = Math.floor(zoom), step = 360 / 2 ** z / 4;
  const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
  const [w, s, e, n] = bbox;
  return { zoom: z, bbox: [clamp(Math.floor(w / step) * step, -180, 180), clamp(Math.floor(s / step) * step, -90, 90),
                           clamp(Math.ceil(e / step) * step, -180, 180), clamp(Math.ceil(n / step) * step, -90, 90)]
    .map(v => +v.toFixed(4)) };
}

export default function usePipelines({ on, view, target, targetKey, mapProvince, shownPipelineStatuses, dataVersion }) {
  const [pipes, setPipes] = useState({ key: null, data: null });    // the view's pipelines, asked for when the layer is on
  const [pipeError, setPipeError] = useState(null);
  // the pipelines of the view: one request at a time (a newer view cancels the older one), retried once when the
  // connection drops (e.g. while the backend restarts); a failure shows its own note and clears on the next success
  // (none before the map has reported its view)
  let pv = null;
  let pipeKey = null;
  if (view) {
    pv = pipeView(view.bbox, view.zoom);
    pipeKey = `${targetKey}|${mapProvince}|${pv.bbox.join(",")}|${pv.zoom}|${pipeLimit(pv.zoom)}`
      + `|${shownPipelineStatuses || ""}|${dataVersion}`;
  }
  useEffect(() => {
    if (!on || !pipeKey || pipes.key === pipeKey) return;
    const control = new AbortController();
    const ask = () => getMapPipelines({ target, bbox: pv.bbox, limit: pipeLimit(pv.zoom), province: mapProvince,
                                        zoom: pv.zoom, pipeline_statuses: shownPipelineStatuses, signal: control.signal });
    const timer = setTimeout(() => {
      ask().catch(e => {
        if (aborted(e) || !(e instanceof TypeError)) throw e;  // TypeError = no answer at all ("Failed to fetch")
        return new Promise(resolve => setTimeout(resolve, 1500)).then(() => {
          if (control.signal.aborted) return null;
          return ask();
        });
      })
        .then(d => { if (d) { setPipes({ key: pipeKey, data: d }); setPipeError(null); } })
        .catch(e => { if (!aborted(e)) setPipeError(e.message); });
    }, VIEW_WAIT);
    return () => { control.abort(); clearTimeout(timer); };
  }, [on, pipeKey]);  // eslint-disable-line react-hooks/exhaustive-deps
  return { pipes, pipeError };
}
