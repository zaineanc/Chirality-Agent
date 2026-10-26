import { useEffect, useState } from "react";
import { subscribe } from "../utils/loading";

// The backend calls in progress (utils/loading.js): [{ id, label, started }], oldest first
export default function useLoading() {
  const [tasks, setTasks] = useState([]);
  useEffect(() => subscribe(setTasks), []);
  return tasks;
}
