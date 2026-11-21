import { useState } from "react";
import { motion } from "motion/react";
import { list, listItem } from "../pasupu/motion";
import { AlertTriangle, CheckCircle2, ChevronRight, Clock, Film, Trash2 } from "lucide-react";

const STORAGE_KEY = "dubbing_jobs_history";

function readHistory() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
  } catch {
    return [];
  }
}

function writeHistory(list) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
  } catch {
    // Storage blocked (private mode); history just won't persist.
  }
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
  } catch {
    return "";
  }
}

const STATUS = {
  completed: { icon: CheckCircle2, className: "text-leaf", label: "Ready" },
  failed: { icon: AlertTriangle, className: "text-kumkum", label: "Failed" },
};

export default function JobHistory({ onSelectJob, currentJobId, onStartNew }) {
  const [history, setHistory] = useState(readHistory);

  function remove(jobId, event) {
    event.stopPropagation();
    const next = history.filter((item) => item.jobId !== jobId);
    writeHistory(next);
    setHistory(next);
  }

  function clearAll() {
    writeHistory([]);
    setHistory([]);
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="flex items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">History</h1>
          <p className="text-sm text-ink-muted">Videos you've dubbed on this device.</p>
        </div>
        {history.length > 0 && (
          <button type="button" onClick={clearAll} className="pp-btn pp-btn-secondary px-3 py-1.5 text-xs">
            <Trash2 size={14} />
            Clear all
          </button>
        )}
      </div>

      {history.length === 0 ? (
        <div className="pp-card flex flex-col items-center gap-3 px-6 py-14 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-sunken text-ink-muted">
            <Film size={22} />
          </span>
          <div>
            <p className="font-semibold">No videos yet</p>
            <p className="text-sm text-ink-muted">Dubbed videos will show up here so you can watch or download them again.</p>
          </div>
          <button type="button" onClick={onStartNew} className="pp-btn pp-btn-primary mt-1">
            Dub your first video
          </button>
        </div>
      ) : (
        <motion.ul variants={list} initial="initial" animate="animate" className="pp-card divide-y divide-line overflow-hidden">
          {history.map((item) => {
            const status = STATUS[item.status] || { icon: Clock, className: "text-ink-muted", label: "In progress" };
            const Icon = status.icon;
            const current = item.jobId === currentJobId;
            return (
              <motion.li key={item.jobId} variants={listItem}>
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => onSelectJob(item.jobId)}
                  onKeyDown={(event) => event.key === "Enter" && onSelectJob(item.jobId)}
                  className={`flex cursor-pointer items-center gap-3 px-4 py-3.5 transition-colors duration-150 hover:bg-sunken sm:px-5 ${
                    current ? "bg-pasupu-soft/50" : ""
                  }`}
                >
                  <Icon size={20} className={`shrink-0 ${status.className}`} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold">{item.videoName || "Untitled video"}</p>
                    <p className="pp-hint">
                      {status.label} · {item.segmentsCount || 0} lines · {item.speakersCount || 0} speakers
                      {item.date && ` · ${formatDate(item.date)}`}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={(event) => remove(item.jobId, event)}
                    className="rounded-md p-1.5 text-ink-muted hover:bg-line hover:text-ink"
                    aria-label={`Remove ${item.videoName || "video"} from history`}
                  >
                    <Trash2 size={15} />
                  </button>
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
