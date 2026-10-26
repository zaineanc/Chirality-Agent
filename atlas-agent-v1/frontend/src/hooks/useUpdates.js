import { useCallback, useEffect, useState } from "react";
import { getUpdates } from "../api/client";

const POLL_MS = 120000;  // an update run from the terminal shows up within two minutes

// The update log (GET /updates): {runs (newest first), sources (freshness)}, refreshed every two minutes and on reload()
export default function useUpdates() {
  const [data, setData] = useState(null);
  const reload = useCallback(() => getUpdates().then(setData).catch(() => {}), []);
  useEffect(() => {
    reload();
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [reload]);
  return { runs: data?.runs || [], sources: data?.sources || [], loaded: !!data, reload };
}
