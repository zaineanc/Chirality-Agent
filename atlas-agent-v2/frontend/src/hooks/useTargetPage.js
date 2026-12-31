import { useEffect, useMemo, useState } from "react";
import useSiteOperator, { targetFor, groupFor } from "./useSiteOperator";

// A page that shows every operator or one target (Incidents, Acquisitions): the target list, the operator picked
// ("" = every operator; the site's operator, hooks/useSiteOperator.js, when it is on the list) and its data from
// `load(target)`, reloaded on each pick and on a new data version (after an update); a reply for an earlier pick is
// ignored.
export default function useTargetPage(status, load, dataVersion) {
  const targets = useMemo(() => status?.target_operators || [], [status]);
  // the site's operator when it is on the target list, else "" (every operator), without clearing it
  const [siteOperator, setSiteOperator] = useSiteOperator();
  const target = targetFor(targets, siteOperator);
  const setTarget = name => setSiteOperator(groupFor(targets, name));
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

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
