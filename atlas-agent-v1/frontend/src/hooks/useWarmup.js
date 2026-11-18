import { useEffect, useState } from "react";
import { getWarmup } from "../api/client";

// The backend's warm-up, polled: { phase, warmup, waited, first, version }. phase = "checking" (no answer yet on the
// first try), "starting" (the backend isn't answering yet), "warming" (the start-up), "ready", or "refreshing" (the
// data changed after an update and the backend prepares the pages again; the app stays usable). A backend that is
// already warm on the first answer goes straight to "ready", so a page refresh shows no loading screen.
// `version` = the data version of the last finished warm-up: pages reload their data when it changes.
const STARTING = 500;    // ms between polls while the backend starts
const REFRESHING = 1000;  // while it prepares the pages again
const IDLE = 15_000;      // otherwise: how soon an update (here or in the terminal) is noticed

export default function useWarmup() {
  const [state, setState] = useState({ phase: "checking", warmup: null, waited: 0, version: null });
  useEffect(() => {
    let stop = false, timer = null, booted = false;
    const started = Date.now();
    const poll = () => {
      getWarmup()
        .then(w => {
          if (stop) return;
          // not done: the first start-up, or (once it has been ready) preparing the pages again after an update
          let phase = "warming";
          if (w.done) phase = "ready";
          else if (booted) phase = "refreshing";
          setState(prev => {
            let version = prev.version;  // the last finished warm-up's until this one finishes
            if (w.done) version = w.version;
            return { phase, warmup: w, waited: Date.now() - started, first: prev.first ?? prev.phase === "checking",
                     version };
          });
          if (w.done) booted = true;
          let wait = STARTING;
          if (w.done) wait = IDLE;
          else if (booted) wait = REFRESHING;
          timer = setTimeout(poll, wait);
        })
        .catch(() => {
          if (stop) return;
          if (!booted) setState(prev => ({ ...prev, phase: "starting", waited: Date.now() - started }));
          // no answer: a backend that was up retries every few seconds, one still starting keeps polling fast
          let wait = STARTING;
          if (booted) wait = IDLE / 3;
          timer = setTimeout(poll, wait);
        });
    };
    poll();
    return () => { stop = true; clearTimeout(timer); };
  }, []);
  return state;
}
