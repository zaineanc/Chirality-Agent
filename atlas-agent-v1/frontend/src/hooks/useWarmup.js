import { useEffect, useState } from "react";
import { getWarmup } from "../api/client";

// The backend's start-up warm-up, polled until it's done: { phase, warmup, waited }. phase = "checking" (no answer yet
// on the first try), "starting" (the backend isn't answering yet), "warming" or "ready". A backend that is already warm
// on the first answer goes straight to "ready", so a page refresh shows no loading screen.
const EVERY = 500;  // ms

export default function useWarmup() {
  const [state, setState] = useState({ phase: "checking", warmup: null, waited: 0 });
  useEffect(() => {
    let stop = false, timer = null;
    const started = Date.now();
    const poll = () => {
      getWarmup()
        .then(w => {
          if (stop) return;
          setState(prev => ({ phase: w.done ? "ready" : "warming", warmup: w, waited: Date.now() - started,
                              first: prev.phase === "checking" }));
          if (!w.done) timer = setTimeout(poll, EVERY);
        })
        .catch(() => {
          if (stop) return;
          setState(prev => ({ ...prev, phase: "starting", waited: Date.now() - started }));
          timer = setTimeout(poll, EVERY);
        });
    };
    poll();
    return () => { stop = true; clearTimeout(timer); };
  }, []);
  return state;
}
