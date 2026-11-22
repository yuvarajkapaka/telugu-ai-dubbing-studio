import { useCallback, useEffect, useState } from "react";
import { formatRoute, parseRoute } from "../lib/route";

/**
 * The current tab and job, mirrored in the address bar. `navigate` adds a
 * history entry (so Back returns here); `replace` corrects the URL in place.
 */
export default function useHashRoute() {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash));

  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const navigate = useCallback((next) => {
    const hash = formatRoute(next);
    // Update now, not on the later hashchange, so state set in the same event
    // (e.g. a job that was just created) never sees a stale route.
    setRoute(parseRoute(hash));
    if (hash !== window.location.hash) window.location.hash = hash;
  }, []);

  const replace = useCallback((next) => {
    const hash = formatRoute(next);
    if (hash !== window.location.hash) window.history.replaceState(null, "", hash);
    setRoute(parseRoute(hash));
  }, []);

  return { route, navigate, replace };
}
