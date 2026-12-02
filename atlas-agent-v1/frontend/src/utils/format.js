// "produced_water_indicators" → "Produced Water Indicators"
export const toHeader = key => key.split("_").map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");

// A job's running time as m:ss
export const elapsed = (job, now) => {
  let end = now;  // still running
  if (job.finished_at) end = new Date(job.finished_at);
  const seconds = Math.max(0, Math.round((end - new Date(job.started_at)) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
};

// "2026-09-29T22:05:29" → "2026-09-29 22:05"
export const shortDateTime = iso => iso.replace("T", " ").slice(0, 16);
