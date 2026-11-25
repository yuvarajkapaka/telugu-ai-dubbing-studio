import { useCallback, useEffect, useState } from "react";
import { motion } from "motion/react";
import { list, listItem } from "../pasupu/motion";
import { AlertTriangle, Ban, CheckCircle2, ChevronRight, Clock, LoaderCircle, PenLine, RefreshCw, Trash2 } from "lucide-react";
import { apiFetch } from "../lib/api";
import { nativeName } from "../lib/languages";
import { languageCode } from "../lib/pipeline";
import { ArtFilm, EmptyState, PageHeader } from "../pasupu/graphics";

function formatDate(seconds) {
  if (!seconds) return "";
  try {
    return new Date(seconds * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
  } catch {
    return "";
  }
}

const STATUS = {
  completed: { icon: CheckCircle2, className: "text-leaf", label: "Ready" },
  failed: { icon: AlertTriangle, className: "text-kumkum", label: "Failed" },
  cancelled: { icon: Ban, className: "text-ink-muted", label: "Cancelled" },
  awaiting_review: { icon: PenLine, className: "text-ink", label: "Waiting for your review" },
};
const ACTIVE = new Set(["queued", "running"]);

export default function JobHistory({ onSelectJob, currentJobId, onStartNew }) {
  const [jobs, setJobs] = useState(null);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(null);

  const load = useCallback(async () => {
    try {
      setError("");
      setJobs(await apiFetch("/api/dubbing/jobs?limit=100"));
    } catch (err) {
      setError(err.message);
      setJobs((current) => current ?? []);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Refresh while something is still running so its status updates in place.
  useEffect(() => {
    if (!jobs?.some((job) => ACTIVE.has(job.status))) return undefined;
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [jobs, load]);

  async function remove(job, event) {
    event.stopPropagation();
    if (!window.confirm(`Delete "${job.video_name || "this video"}" and its files from the server? This can't be undone.`)) return;
    setDeleting(job.job_id);
    try {
      await apiFetch(`/api/dubbing/jobs/${job.job_id}`, { method: "DELETE" });
      setJobs((current) => current.filter((item) => item.job_id !== job.job_id));
    } catch (err) {
      setError(err.message);
    } finally {
      setDeleting(null);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        eyebrow="Your dubs"
        title="History"
        description="Every video dubbed on this server, newest first. Open one to watch, edit or download it again."
        glyph="చ"
        action={
          <button type="button" onClick={load} className="pp-btn pp-btn-secondary pp-btn-sm" aria-label="Refresh history">
            <RefreshCw size={14} />
            Refresh
          </button>
        }
      />

      {error && (
        <div role="alert" className="pp-callout pp-callout-danger">
          <AlertTriangle size={18} className="mt-0.5 shrink-0" />
          <p>{error}</p>
        </div>
      )}

      {jobs === null ? (
        <div className="pp-card flex items-center justify-center gap-2 px-6 py-14 text-sm text-ink-muted">
          <LoaderCircle size={16} className="animate-spin" />
          Loading history
        </div>
      ) : jobs.length === 0 ? (
        <EmptyState
          className="pp-card"
          art={<ArtFilm />}
          title="No videos yet"
          body="Dubbed videos will show up here so you can watch, edit or download them again."
          action={
            <button type="button" onClick={onStartNew} className="pp-btn pp-btn-primary">
              Dub your first video
            </button>
          }
        />
      ) : (
        <motion.ul variants={list} initial="initial" animate="animate" className="pp-card divide-y divide-line overflow-hidden">
          {jobs.map((item) => {
            const status = STATUS[item.status] || { icon: Clock, className: "text-ink-muted", label: item.status === "queued" ? "Queued" : "In progress" };
            const Icon = status.icon;
            const current = item.job_id === currentJobId;
            const active = ACTIVE.has(item.status);
            return (
              <motion.li key={item.job_id} variants={listItem}>
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => onSelectJob(item.job_id)}
                  onKeyDown={(event) => event.key === "Enter" && onSelectJob(item.job_id)}
                  className={`flex cursor-pointer items-center gap-3 px-4 py-3.5 transition-colors duration-150 hover:bg-sunken sm:px-5 ${
                    current ? "bg-pasupu-soft/50" : ""
                  }`}
                >
                  {/* Poster: a little screen showing the language it was dubbed into. */}
                  <span className="pp-screen flex h-12 w-20 shrink-0 items-center justify-center rounded-lg shadow-none">
                    <span className="pp-perfs absolute inset-x-0 top-0.5 h-1.5" />
                    <span className="pp-perfs absolute inset-x-0 bottom-0.5 h-1.5" />
                    <span lang={languageCode(item.target_language) || "te"} className="pp-script-word relative text-[13px] font-extrabold text-pasupu">
                      {nativeName(item.target_language)}
                    </span>
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[15px] font-semibold">{item.video_name || "Untitled video"}</p>
                    <p className="pp-hint mt-0.5">
                      into {item.target_language}
                      {item.segments_count ? ` · ${item.segments_count} lines` : ""}
                      {item.speakers_count ? ` · ${item.speakers_count} ${item.speakers_count === 1 ? "speaker" : "speakers"}` : ""}
                      {item.created_at && ` · ${formatDate(item.created_at)}`}
                    </p>
                  </div>
                  <span className={`hidden shrink-0 items-center gap-1.5 rounded-full bg-sunken px-2.5 py-1 text-xs font-medium sm:inline-flex ${status.className}`}>
                    {active ? <LoaderCircle size={13} className="animate-spin" /> : <Icon size={13} />}
                    {active ? `${item.progress}%` : status.label}
                  </span>
                  {!active && (
                    <button
                      type="button"
                      onClick={(event) => remove(item, event)}
                      disabled={deleting === item.job_id}
                      className="rounded-md p-1.5 text-ink-muted hover:bg-line hover:text-kumkum"
                      aria-label={`Delete ${item.video_name || "video"}`}
                      title="Delete from server"
                    >
                      {deleting === item.job_id ? <LoaderCircle size={15} className="animate-spin" /> : <Trash2 size={15} />}
                    </button>
                  )}
                  <ChevronRight size={18} className="shrink-0 text-ink-muted" />
                </div>
              </motion.li>
            );
          })}
        </motion.ul>
      )}
    </div>
  );
}
