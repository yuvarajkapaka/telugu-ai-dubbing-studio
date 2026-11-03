import { useState, useEffect } from "react";
import {
  CheckCircle2,
  LoaderCircle,
  AlertCircle,
  Clock,
  Layers,
  Sparkles,
  RefreshCw,
  AudioWaveform,
  Users,
  Languages,
  Mic,
  Cpu,
  Film
} from "lucide-react";

export const PIPELINE_STAGES = [
  { id: "extract", label: "Extract Audio", percent: 10, icon: AudioWaveform },
  { id: "separate", label: "Demucs Stem Separation", percent: 15, icon: Layers },
  { id: "transcribe", label: "Faster-Whisper Transcription", percent: 20, icon: Languages },
  { id: "diarize", label: "Pyannote Speaker Diarization", percent: 28, icon: Users },
  { id: "translate", label: "Telugu Dialogue Translation", percent: 35, icon: Sparkles },
  { id: "synthesize", label: "IndicF5 Telugu Voice Synthesis", percent: 50, icon: Mic },
  { id: "sync", label: "Dialogue Synchronization & Fade", percent: 82, icon: Cpu },
  { id: "render", label: "Master MP4 Rendering", percent: 90, icon: Film },
];

export default function PipelineTracker({ job, error, onRetry }) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed") return;
    const start = Date.now();
    const interval = setInterval(() => {
      setElapsed(Math.floor((Date.now() - start) / 1000));
    }, 1000);
    return () => clearInterval(interval);
  }, [job?.status]);

  if (!job) return null;

  const isRunning = job.status === "running";
  const isCompleted = job.status === "completed";
  const isFailed = job.status === "failed";

  function formatTime(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${m}m ${s < 10 ? "0" : ""}${s}s`;
  }

  return (
    <div className="studio-card p-5 space-y-4">
      {/* Header with Stage Name & Progress */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[#E2E8F0] pb-3.5">
        <div>
          <div className="flex items-center gap-2">
            {isRunning && <LoaderCircle size={16} className="animate-spin text-[#3457D5]" />}
            {isCompleted && <CheckCircle2 className="text-[#21845A]" size={16} />}
            {isFailed && <AlertCircle className="text-[#C24141]" size={16} />}

            <h3 className="text-sm font-bold text-[#182230]">
              {job.stage || (isRunning ? "Processing Pipeline..." : "Pipeline Initialized")}
            </h3>
          </div>
          <p className="text-xs text-[#64748B] mt-0.5 font-mono">
            Job ID: {job.job_id.slice(0, 10)}... &middot; Target: Telugu
          </p>
        </div>

        <div className="flex items-center gap-3 font-mono text-xs">
          {isRunning && (
            <div className="flex items-center gap-1.5 text-[#64748B] bg-[#F8FAFC] border border-[#E2E8F0] rounded-md px-2.5 py-1">
              <Clock size={12} className="text-[#3457D5]" />
              <span>{formatTime(elapsed)}</span>
            </div>
          )}
          <span className="text-xl font-bold text-[#3457D5] font-display">
            {job.progress}%
          </span>
        </div>
      </div>

      {/* Progress Bar */}
      <div className="h-2 w-full overflow-hidden rounded-full bg-[#E2E8F0]">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            isFailed
              ? "bg-[#C24141]"
              : isCompleted
              ? "bg-[#21845A]"
              : "bg-[#3457D5]"
          }`}
          style={{ width: `${Math.max(4, job.progress)}%` }}
        />
      </div>

      {/* Refined Vertical Pipeline Stages */}
      <div className="space-y-1.5 pt-1">
        {(job?.enable_visual_lipsync
          ? [
              ...PIPELINE_STAGES,
              { id: "lipsync", label: "Visual Lip Sync (Mouth Movement)", percent: 93, icon: Sparkles },
            ]
          : PIPELINE_STAGES
        ).map((stage, idx) => {
          const isDone = job.progress >= stage.percent + 5 || isCompleted;
          const isCurrent =
            isRunning &&
            job.progress >= stage.percent - 5 &&
            (job.progress < stage.percent + 15 || stage.id === "render");
          const isPending = !isDone && !isCurrent;
          const Icon = stage.icon;

          return (
            <div
              key={stage.id}
              className={`flex items-center justify-between rounded-lg px-3 py-2 text-xs transition-colors ${
                isDone
                  ? "bg-[#F8FAFC] text-[#182230]"
                  : isCurrent
                  ? "bg-[#EEF2FF] text-[#3457D5] font-semibold border border-[#C7D2FE]"
                  : "bg-transparent text-[#94A3B8]"
              }`}
            >
              <div className="flex items-center gap-2.5">
                <span className="font-mono text-[11px] text-[#94A3B8] w-4">{idx + 1}.</span>
                <Icon
                  size={14}
                  className={
                    isDone
                      ? "text-[#21845A]"
                      : isCurrent
                      ? "text-[#3457D5]"
                      : "text-[#94A3B8]"
                  }
                />
                <span className={isDone ? "text-[#182230]" : isCurrent ? "text-[#3457D5]" : "text-[#64748B]"}>
                  {stage.label}
                </span>
              </div>

              <div className="font-mono text-[11px]">
                {isDone ? (
                  <span className="text-[#21845A] font-medium flex items-center gap-1">
                    <CheckCircle2 size={12} /> Complete
                  </span>
                ) : isCurrent ? (
                  <span className="text-[#3457D5] font-medium flex items-center gap-1">
                    <LoaderCircle size={11} className="animate-spin" /> In Progress
                  </span>
                ) : (
                  <span className="text-[#94A3B8]">{stage.percent}%</span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Error Callout with Actionable Recovery */}
      {isFailed && (
        <div className="rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] p-3.5 text-xs text-[#991B1B] space-y-2">
          <div className="flex items-start gap-2">
            <AlertCircle size={16} className="text-[#C24141] shrink-0 mt-0.5" />
            <div className="space-y-0.5">
              <p className="font-semibold text-[#991B1B]">Dubbing pipeline encountered an issue</p>
              <p className="text-[11px] text-[#7F1D1D] font-mono leading-relaxed">
                {job.error || error || "An unexpected error occurred during execution."}
              </p>
            </div>
          </div>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#FCA5A5] bg-white px-3 py-1.5 text-xs font-semibold text-[#991B1B] hover:bg-[#FEE2E2] transition"
            >
              <RefreshCw size={12} />
              <span>Retry Job</span>
            </button>
          )}
        </div>
      )}

      {/* Warnings & Safeguards */}
      {job.warnings?.length > 0 && (
        <div className="rounded-lg border border-[#FCD34D] bg-[#FFFBEB] p-3 text-xs text-[#92400E] space-y-1">
          <span className="font-semibold flex items-center gap-1 text-[11px] uppercase tracking-wider">
            <AlertCircle size={12} /> Pipeline Safeguards
          </span>
          <ul className="text-[11px] space-y-0.5 list-disc list-inside">
            {job.warnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
