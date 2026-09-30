import { useState, useEffect, useCallback } from "react";
import { getStatus } from "../api/client";

// The backend's /status, loaded on start; `reload` fetches it again (e.g. after a job finishes)
export default function useStatus() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);

  const reload = useCallback(async () => {
    try {
      setStatus(await getStatus());
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => { reload(); }, [reload]);

  return { status, error, reload };
}
