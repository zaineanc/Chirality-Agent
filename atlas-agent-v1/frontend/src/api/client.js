  // Calls to the backend (backend/server.py), which menu option 2 starts on port 8000
export const API = "http://localhost:8000";

async function request(path, options) {
  const res = await fetch(`${API}${path}`, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `backend returned ${res.status}`);
  return data;
}

// Data age, free requests left, target list, operator summary, latest job
export const getStatus = () => request("/status");

// Emails the last job's error report (codes and messages only) to ALERT_EMAIL from .env
export const sendErrorReport = () => request("/jobs/alert", { method: "POST" });

// A target operator's monthly production for the Data page (its company group, per month and province)
export const getProduction = target => request(`/data/production?target=${encodeURIComponent(target)}`);

// The same target's production by area (field, pool or township-range) per month, compact: { areas, rows }
export const getAreas = target => request(`/data/areas?target=${encodeURIComponent(target)}`);

// AER releases for the Incidents page: every operator, or one target's company group (target = its name).
// { fields, rows (arrays in the order of fields, oldest first), retrieved_at, detailed, group_name }
export const getIncidents = target => request(`/data/incidents${target ? `?target=${encodeURIComponent(target)}` : ""}`);

// The running or last job (null if none since the backend started)
export const getCurrentJob = () => request("/jobs/current");

// Starts a menu action; the backend refuses a second one while one runs (409)
export const startJob = ({ kind, email, operators, recipients }) => request("/jobs", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ kind, email, operators, recipients })
});

// Downloads a summary CSV as the last update built it (the backend never rebuilds it here).
// kind: "operator" (one row per BA code) or "company" (one row per company group)
export async function downloadSummary(kind, builtAt) {
  const res = await fetch(`${API}/export/${kind}_summary`);
  if (!res.ok) throw new Error((await res.json()).detail || `backend returned ${res.status}`);
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = `${kind}_summary_${builtAt.slice(0, 10).replaceAll("-", "")}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

// Downloads the target list's monthly series: one target's CSV, or (target null) a zip with every target's.
// The file name comes from the backend.
export async function downloadMonthly(target) {
  const query = target ? `?target=${encodeURIComponent(target)}` : "";
  const res = await fetch(`${API}/export/target_monthly${query}`);
  if (!res.ok) throw new Error((await res.json()).detail || `backend returned ${res.status}`);
  const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "target_monthly.zip";
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
