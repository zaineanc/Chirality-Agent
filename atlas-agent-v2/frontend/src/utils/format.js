// A job's running time as m:ss
export const elapsed = (job, now) => {
  let end = now;  // still running
  if (job.finished_at) end = new Date(job.finished_at);
  const seconds = Math.max(0, Math.round((end - new Date(job.started_at)) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
};

