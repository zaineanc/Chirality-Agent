// Helpers for the update log (GET /updates): relative times, a source's usual rhythm in words, and its state.

export function ago(iso, now = new Date()) {
  if (!iso) return "never";
  const days = Math.floor((now - new Date(iso)) / 86400000);
  if (days <= 0) {
    const hours = Math.floor((now - new Date(iso)) / 3600000);
    if (hours <= 0) return "just now";
    return `${hours} h ago`;
  }
  if (days === 1) return "yesterday";
  if (days < 45) return `${days} d ago`;
  if (days < 365) return `${Math.round(days / 30)} mo ago`;
  return `${(days / 365).toFixed(1)} yr ago`;
}

export function when(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function rhythm(days) {
  if (days <= 7) return "weekly or more";
  if (days <= 16) return "every two weeks";
  if (days <= 45) return "monthly";
  if (days <= 130) return "quarterly";
  if (days <= 200) return "twice a year";
  return "yearly";
}

// A source's state for its badge: failed in the last update that ran it, never checked by an update, overdue (no change
// for 1.5 × its rhythm), changed in the last update that ran it, or unchanged
export function sourceState(s) {
  if (s.last_result === "failed") return { label: "Failed", variant: "destructive" };
  if (!s.last_checked) return { label: "Unchecked", variant: "accent" };
  if (s.overdue) return { label: "Overdue", variant: "warning" };
  if (s.last_result === "changed") return { label: "Updated", variant: "success" };
  return { label: "Unchanged", variant: "secondary" };
}

// The "what's new" line's kind, for its icon and colour
export function lineKind(line) {
  if (/ failed \[/.test(line)) return "failed";
  if (/^No new data/.test(line)) return "none";
  if (/ volumes added: /.test(line)) return "months";
  return "updated";
}
