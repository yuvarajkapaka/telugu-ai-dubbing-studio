import { useCallback, useEffect, useRef, useState } from "react";
import { jobTitle } from "../lib/pipeline";

const DONE_MESSAGES = {
  completed: (job) => [`Your ${job.target_language || "Telugu"} video is ready`, job.video_name || "Open the studio to watch it."],
  awaiting_review: () => ["The script is ready to check", "Review the lines, then generate the voices."],
  failed: (job) => ["Dubbing failed", job.error || "Open the studio to see what went wrong."],
};

function notificationsSupported() {
  return typeof window !== "undefined" && "Notification" in window;
}

/**
 * Keeps the tab title in step with the job ("42% · Translating…"), and shows a
 * desktop notification when it settles while the tab is in the background,
 * if the person turned notifications on.
 */
export default function useJobTitle(job) {
  const [permission, setPermission] = useState(() => (notificationsSupported() ? Notification.permission : "unsupported"));
  const lastStatus = useRef(job?.status);

  useEffect(() => {
    document.title = jobTitle(job);
  }, [job]);

  useEffect(() => {
    const status = job?.status;
    const previous = lastStatus.current;
    lastStatus.current = status;
    // Only a change seen live counts; opening an old finished job must not notify.
    if (!job || !previous || previous === status || !DONE_MESSAGES[status]) return;
    if (permission !== "granted" || !document.hidden) return;
    const [title, body] = DONE_MESSAGES[status](job);
    try {
      const note = new Notification(title, { body, tag: `dub-${job.job_id}` });
      note.onclick = () => {
        window.focus();
        note.close();
      };
    } catch {
      // Some browsers only allow notifications from a service worker.
    }
  }, [job, permission]);

  const enable = useCallback(async () => {
    if (!notificationsSupported()) return;
    setPermission(await Notification.requestPermission());
  }, []);

  return { permission, enableNotifications: enable };
}
