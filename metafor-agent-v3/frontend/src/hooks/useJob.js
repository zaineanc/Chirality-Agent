import { useState, useEffect } from "react";
import { getCurrentJob } from "../api/client";

// The current or last job. While one runs it is polled every 2 s; `onFinished` is called when it ends.
export default function useJob(onFinished) {
  const [job, setJob] = useState(null);
  const running = job?.status === "running";

  useEffect(() => {
    if (!running) return;
    const poll = setInterval(async () => {
      try {
        const data = await getCurrentJob();
        setJob(data);
        if (data && data.status !== "running") onFinished();
      } catch (err) { /* backend busy or restarting: try again on the next tick */ }
    }, 2000);
    return () => clearInterval(poll);
  }, [running, onFinished]);

  return { job, setJob, running };
}
