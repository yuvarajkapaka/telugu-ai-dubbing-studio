import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";

/** "connecting" | "healthy" | "error", re-checked every 15 s. */
export default function useApiHealth() {
  const [health, setHealth] = useState("connecting");
  useEffect(() => {
    let alive = true;
    async function check() {
      try {
        await apiFetch("/api/health");
        if (alive) setHealth("healthy");
      } catch {
        if (alive) setHealth("error");
      }
    }
    check();
    const timer = setInterval(check, 15000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  return health;
}
