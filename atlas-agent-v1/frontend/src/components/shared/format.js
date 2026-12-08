import { toast } from "sonner";
import { downloadShared } from "../../api/client";

// Small helpers the Shared page's views share.

// "1.4 MB", "320 KB"
export function fileSize(bytes) {
  if (bytes == null) return "";
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1e3))} KB`;
}

// "Nov 19, 2026"
export function day(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

// an operator's name in title case, its legal abbreviations kept in capitals ("OVINTIV CANADA ULC" → "Ovintiv Canada ULC")
const KEEP_CAPS = new Set(["ULC", "LP", "LLC", "II", "III"]);
export function titleCase(text) {
  return String(text || "").split(" ").map(word => {
    if (KEEP_CAPS.has(word.toUpperCase().replace(/[.,]/g, ""))) return word.toUpperCase();
    return word.toLowerCase().replace(/\b\w/g, c => c.toUpperCase());
  }).join(" ");
}

// the asset a file is tied to (older records name only their well; an operator's file: its wells)
export function assetOf(file) {
  if (file.asset?.kind === "operator") return { ...file.asset, wells: file.wells || [] };   // its rows' wells
  return file.asset || { ...(file.well || {}), kind: "well" };
}

// an asset's short name in a table: a well's licence label, a facility's id, a pipeline's licence
export function assetName(asset) {
  if (asset.kind === "operator") return count((asset.wells || []).length, "well");
  return asset.label || asset.licence || asset.id || "";
}

// "Well", "Facility", "Pipeline"; an operator's file covering several wells is "Wells"
export const KIND_WORD = { well: "Well", facility: "Facility", pipeline: "Pipeline", operator: "Wells" };

// a file's status and access in words
export const STATUS_WORD = { pending: "Pending", approved: "Approved", rejected: "Rejected" };
export const ACCESS_WORD = { public: "Public", private: "Private" };
// a file's check against its contract (backend/sharing/validate.py); "none" = a document or an older file, not checked
export const CHECK_WORD = { passed: "Passed", partial: "Partial", failed: "Failed", none: "Unchecked" };
// a dead letter's origin and status
export const ORIGIN_WORD = { pipeline: "Pipeline", submission: "Shared file" };
export const LETTER_WORD = { open: "Open", dismissed: "Dismissed", sent_back: "Sent back" };

// a file handed to the viewer to save, any failure shown as a toast
export function download(file) {
  return downloadShared(file.id, file.file_name).catch(e => toast.error(e.message));
}

// "1 file", "3 files"
export function count(n, word) {
  if (n === 1) return `1 ${word}`;
  return `${Number(n || 0).toLocaleString()} ${word}s`;
}

// a Show on map request that lands on the asset with the map's filters opened up so it is visible (Home's reveal)
export function mapRequestFor(asset, row = {}) {
  return { targets: [], province: asset.province || row.province || null,
           pick: { kind: asset.kind, id: asset.id, lat: asset.lat ?? row.lat, lon: asset.lon ?? row.lon,
                   group: row.group || null } };
}
