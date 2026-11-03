import { useState } from "react";
import { History, CheckCircle2, AlertCircle, Clock, Trash2, ArrowRight, Film } from "lucide-react";

export default function JobHistory({ onSelectJob, currentJobId }) {
  const [history, setHistory] = useState(() => {
    try {
      const saved = localStorage.getItem("dubbing_jobs_history");
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  function clearHistory() {
    localStorage.removeItem("dubbing_jobs_history");
    setHistory([]);
  }

  function removeJob(jobId, e) {
    e.stopPropagation();
    const updated = history.filter((j) => j.jobId !== jobId);
    localStorage.setItem("dubbing_jobs_history", JSON.stringify(updated));
    setHistory(updated);
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-4">
        <div>
          <h2 className="text-xl font-bold text-[#182230] font-display flex items-center gap-2">
            <History className="text-[#3457D5]" size={20} />
            Dubbing Production History
          </h2>
          <p className="text-xs text-[#64748B] mt-0.5">
            Past dubbing sessions, synchronized dialogue, and download links
          </p>
        </div>

        {history.length > 0 && (
          <button
            type="button"
            onClick={clearHistory}
            className="flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs text-[#64748B] hover:text-[#C24141] hover:border-[#FCA5A5] transition shadow-sm"
          >
            <Trash2 size={13} />
            <span>Clear History</span>
          </button>
        )}
      </div>

      {history.length === 0 ? (
        <div className="studio-card p-10 text-center space-y-2.5">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-[#F1F5F9] text-[#94A3B8]">
            <Film size={22} />
          </div>
          <h3 className="text-sm font-semibold text-[#182230]">No Past Dubbing Jobs</h3>
          <p className="text-xs text-[#64748B] max-w-sm mx-auto">
            Videos dubbed in the studio will automatically appear here with their transcripts and output downloads.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {history.map((item) => {
            const isCurrent = currentJobId === item.jobId;
            return (
              <div
                key={item.jobId}
                onClick={() => onSelectJob(item.jobId)}
                className={`group flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border p-4 transition-all cursor-pointer ${
                  isCurrent
                    ? "border-[#3457D5] bg-[#EEF2FF] shadow-sm"
                    : "border-[#E2E8F0] bg-white hover:border-[#CBD5E1] shadow-[0_1px_2px_rgba(0,0,0,0.02)]"
                }`}
              >
                <div className="flex items-start gap-3 min-w-0">
                  <div
                    className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${
                      item.status === "completed"
                        ? "border-[#A7E0C4] bg-[#EBF7F0] text-[#21845A]"
                        : item.status === "failed"
                        ? "border-[#FCA5A5] bg-[#FEF2F2] text-[#C24141]"
                        : "border-[#C7D2FE] bg-[#EEF2FF] text-[#3457D5]"
                    }`}
                  >
                    {item.status === "completed" ? (
                      <CheckCircle2 size={16} />
                    ) : item.status === "failed" ? (
                      <AlertCircle size={16} />
                    ) : (
                      <Clock size={16} />
                    )}
                  </div>

                  <div className="min-w-0 space-y-0.5">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-[#182230] text-sm truncate">
                        {item.videoName || "Untitled Video"}
                      </span>
                      {isCurrent && (
                        <span className="rounded bg-[#EEF2FF] text-[#3457D5] border border-[#C7D2FE] px-1.5 py-0.2 text-[9px] font-bold">
                          ACTIVE
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#64748B] font-mono">
                      <span>ID: {item.jobId.slice(0, 10)}...</span>
                      <span>&middot;</span>
                      <span>{item.date ? new Date(item.date).toLocaleDateString() : "Recent"}</span>
                      {item.segmentsCount != null && (
                        <>
                          <span>&middot;</span>
                          <span>{item.segmentsCount} segments</span>
                        </>
                      )}
                      {item.speakersCount != null && (
                        <>
                          <span>&middot;</span>
                          <span>{item.speakersCount} speakers</span>
                        </>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
                  <span className="text-xs font-semibold text-[#3457D5] group-hover:translate-x-0.5 transition-transform flex items-center gap-1">
                    Open in Studio <ArrowRight size={13} />
                  </span>
                  <button
                    type="button"
                    onClick={(e) => removeJob(item.jobId, e)}
                    className="p-1.5 text-[#94A3B8] hover:text-[#C24141] transition"
                    title="Remove from history"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
