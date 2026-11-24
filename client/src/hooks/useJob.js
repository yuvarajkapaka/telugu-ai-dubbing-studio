import { useCallback, useEffect, useState } from "react";
import { apiFetch, watchJob } from "../lib/api";

export const SETTLED = new Set(["completed", "failed", "cancelled", "awaiting_review"]);

/**
 * The job open in the studio: live updates while it runs (SSE, polling
 * fallback) and the actions that change it. Every action resolves to true on
 * success; failures land in `error` for the banner.
 */
export default function useJob() {
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [cancelling, setCancelling] = useState(false);

  const following = Boolean(job && !SETTLED.has(job.status));
  useEffect(() => {
    if (!following || !job?.job_id) return undefined;
    return watchJob(job.job_id, setJob, (err) => setError(err.message));
  }, [following, job?.job_id]);

  useEffect(() => {
    if (job?.status !== "running" && job?.status !== "queued") setCancelling(false);
  }, [job?.status]);

  const open = useCallback(async (jobId) => {
    setError("");
    try {
      setJob(await apiFetch(`/api/dubbing/jobs/${jobId}`));
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }, []);

  const close = useCallback(() => {
    setJob(null);
    setError("");
  }, []);

  const jobId = job?.job_id;
  const action = useCallback(
    async (path, options = {}) => {
      if (!jobId) return false;
      setError("");
      setBusy(true);
      try {
        setJob(await apiFetch(`/api/dubbing/jobs/${jobId}${path}`, options));
        return true;
      } catch (err) {
        setError(err.message);
        return false;
      } finally {
        setBusy(false);
      }
    },
    [jobId],
  );

  const actions = {
    saveLines: (edits) => action("/segments", { method: "PATCH", json: { segments: edits } }),
    setVoices: (map) => action("/voices", { method: "PUT", json: { voices: map } }),
    setBaseVoices: (map) => action("/base-voices", { method: "PUT", json: { voices: map } }),
    approve: () => action("/approve", { method: "POST" }),
    regenerate: (ids) => action("/regenerate", { method: "POST", json: { segment_ids: ids } }),
    cancel: async () => {
      setCancelling(true);
      const ok = await action("/cancel", { method: "POST" });
      if (!ok) setCancelling(false);
      return ok;
    },
  };

  return { job, setJob, error, setError, busy, cancelling, open, close, actions };
}
