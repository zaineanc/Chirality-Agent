import { useEffect, useState } from "react";
import { getPublicCompanies } from "../api/client";

// The confirmed listed companies, { group name: { ticker, exchange, listed_name } } (GET /companies/public), loaded once
// per page load and shared by every PublicTag and Type filter. {} until it arrives, or when the call fails.
let loaded = null;
let pending = null;

export default function usePublicCompanies() {
  const [listed, setListed] = useState(loaded || {});
  useEffect(() => {
    if (loaded) return undefined;
    let live = true;
    if (!pending) {
      pending = getPublicCompanies().then(d => { loaded = d || {}; return loaded; })
        .catch(() => { pending = null; return {}; });
    }
    pending.then(d => { if (live) setListed(d); });
    return () => { live = false; };
  }, []);
  return listed;
}
