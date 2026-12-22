import { useEffect, useState } from "react";
import { getMapStep } from "../../api/client";
import { aborted } from "./mapDefaults";

// The Filters panel's ‹ › stepper: how many wells and facilities the filters keep (asked again whenever `stepKey`
// changes) and a step to the next or previous one, best producers first; onItem gets the point stepped to
export default function useStepThrough(stepQuery, stepKey, onItem, setError) {
  const [stepping, setStepping] = useState({ key: null, total: 0, at: null, busy: false });
  useEffect(() => {
    const control = new AbortController();
    setStepping({ key: stepKey, total: 0, at: null, busy: true });
    getMapStep({ ...stepQuery, signal: control.signal })
      .then(d => setStepping({ key: stepKey, total: d.total, at: null, busy: false }))
      .catch(e => { if (!aborted(e)) setStepping(v => ({ ...v, busy: false })); });
    return () => control.abort();
  }, [stepKey]);  // eslint-disable-line react-hooks/exhaustive-deps
  const stepBy = delta => {
    // from the current point; the first step goes to the first point (›) or the last (‹, index -1)
    let next;
    if (stepping.at != null) next = stepping.at + delta;
    else if (delta > 0) next = 0;
    else next = -1;
    setStepping(v => ({ ...v, busy: true }));
    getMapStep({ ...stepQuery, index: next }).then(d => {
      setStepping({ key: stepKey, total: d.total, at: d.index, busy: false });
      if (!d.item) return;
      onItem(d.item);
    }).catch(e => { setStepping(v => ({ ...v, busy: false })); setError(e.message); });
  };
  // the stepper's count and place, once they belong to the current filters
  const stepCurrent = stepping.key === stepKey;
  let stepTotal = 0;
  let stepAt = null;
  if (stepCurrent) {
    stepTotal = stepping.total;
    stepAt = stepping.at;
  }
  return { stepping, stepBy, stepCurrent, stepTotal, stepAt };
}
