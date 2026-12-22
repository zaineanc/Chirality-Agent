import { useEffect, useMemo, useState } from "react";
import useRemembered from "./useRemembered";

// A page that shows every operator or one target (Incidents, Acquisitions): the target list, the operator picked
// ("" = every operator; remembered under `storageKey`, back to "" when it has left the list) and its data from
// `load(target)`, reloaded on each pick and on a new data version (after an update); a reply for an earlier pick is
// ignored.
export default function useTargetPage(status, storageKey, load, dataVersion) {
  const targets = useMemo(() => status?.target_operators || [], [status]);
  const [target, setTarget] = useRemembered(storageKey, "");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (target && targets.length && !targets.some(t => t.name === target)) setTarget("");
  }, [targets, target]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    load(target)
      .then(d => { if (current) setData(d); })
      .catch(err => { if (current) setError(err.message); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [target, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps

  return { targets, target, setTarget, data, loading, error };
}
