import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, Ban, Check, ChevronDown, LoaderCircle, RefreshCw, X } from "lucide-react";
import {
  currentStepIndex,
  estimateRemaining,
  formatDuration,
  pipelineSteps,
  speakerColor,
  speakerName,
  speechProgress,
} from "../lib/pipeline";
import { iconSwap, listItem, materialize } from "../pasupu/motion";
import { SpringNumber } from "../pasupu/interactive";

function useElapsed(running) {
  const startRef = useRef(null);
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!running) return undefined;
    if (startRef.current == null) startRef.current = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - startRef.current) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [running]);
  return elapsed;
}

function StepIcon({ step, state }) {
  const Icon = step.icon;
  return (
    <span
      className={`relative flex h-7 w-7 shrink-0 items-center justify-center rounded-full transition-colors duration-200 ${
        state === "done" ? "bg-night text-pasupu" : state === "active" ? "bg-pasupu text-on-pasupu" : "bg-sunken text-ink-muted"
      }`}
    >
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span key={state} {...iconSwap} className="flex">
          {state === "done" ? (
            <Check size={14} strokeWidth={3} />
          ) : state === "active" ? (
            <LoaderCircle size={14} className="animate-spin" />
          ) : (
            <Icon size={14} />
          )}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}

function StepRow({ step, state, detail }) {
  return (
    <li className="flex items-center gap-3 py-1.5">
      <StepIcon step={step} state={state} />
      <span
        className={`text-sm transition-colors duration-200 ${
          state === "pending" ? "text-ink-muted" : state === "active" ? "font-semibold" : ""
        }`}
      >
        {step.label}
      </span>
      {detail && <span className="pp-num ml-auto text-xs text-ink-muted">{detail}</span>}
    </li>
  );
}

function LiveLines({ segments, voicedCount }) {
  if (!segments?.length) return null;
  return (
    <motion.div {...materialize} className="space-y-2">
      <p className="pp-eyebrow">Translated lines</p>
      <ul className="pp-scroll max-h-64 space-y-1.5 overflow-y-auto pr-1">
        {segments.map((segment, index) => {
          const voiced = index < voicedCount;
          return (
            <motion.li
              key={segment.id ?? index}
              initial={listItem.initial}
              animate={listItem.animate}
              transition={{ delay: Math.min(index, 10) * 0.04 }}
              className={`flex gap-3 rounded-lg px-3 py-2 transition-colors duration-300 ${voiced ? "bg-sunken" : "bg-surface"}`}
            >
              <span
                className="mt-2 h-2 w-2 shrink-0 rounded-full"
                style={{ background: speakerColor(segment.speaker_id) }}
                title={speakerName(segment.speaker_id)}
              />
              <div className="min-w-0">
                <p lang="te" className={`text-base font-medium leading-relaxed transition-colors duration-300 ${voiced ? "" : "text-ink-muted"}`}>
                  {segment.translated_text}
                </p>
                <p className="truncate text-xs text-ink-muted">{segment.original_text}</p>
              </div>
              <AnimatePresence initial={false}>
                {voiced && (
                  <motion.span {...iconSwap} className="ml-auto mt-1.5 shrink-0 text-leaf">
                    <Check size={14} strokeWidth={3} />
                  </motion.span>
                )}
              </AnimatePresence>
            </motion.li>
          );
        })}
      </ul>
    </motion.div>
  );
}

export default function PipelineTracker({ job, error, onRetry, onCancel, cancelling }) {
  const isRunning = job?.status === "running" || job?.status === "queued";
  const elapsed = useElapsed(isRunning);
  if (!job) return null;

  const isFailed = job.status === "failed";
  const steps = pipelineSteps(job);
  const activeIndex = currentStepIndex(job, steps);
  const speech = speechProgress(job.stage);
  const remaining = estimateRemaining(job);
  const speakIndex = steps.findIndex((s) => s.id === "speak");
  const stopping = cancelling || /^cancelling/i.test(job.stage || "");
  const voicedCount = speech ? speech.current - 1 : activeIndex > speakIndex ? job.segments?.length ?? 0 : 0;

  if (job.status === "cancelled") {
    return (
      <motion.div {...materialize} className="pp-card space-y-4 p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-sunken text-ink-muted">
            <Ban size={18} />
          </span>
          <div className="min-w-0 space-y-1">
            <h2 className="text-lg font-bold">Dubbing cancelled</h2>
            <p className="text-sm text-ink-muted">The job was stopped. Nothing else will be generated for it.</p>
          </div>
        </div>
        {onRetry && (
          <button type="button" onClick={onRetry} className="pp-btn pp-btn-night">
            <RefreshCw size={15} />
            Start again
          </button>
        )}
      </motion.div>
    );
  }

  if (isFailed) {
    return (
      <motion.div {...materialize} className="pp-card space-y-4 p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-kumkum-soft text-kumkum">
            <AlertTriangle size={18} />
          </span>
          <div className="min-w-0 space-y-1">
            <h2 className="text-lg font-bold">Dubbing stopped</h2>
            <p className="text-sm text-ink-muted">
              {/^failed:/i.test(job.stage || "")
                ? `Stopped at: ${steps[activeIndex]?.label.toLowerCase()}.`
                : "The server stopped this job."}
            </p>
            <p className="pp-num rounded-lg bg-sunken p-3 text-xs leading-relaxed break-words">
              {job.error || error || "An unexpected error occurred."}
            </p>
          </div>
        </div>
        {onRetry && (
          <button type="button" onClick={onRetry} className="pp-btn pp-btn-night">
            <RefreshCw size={15} />
            Try again
          </button>
        )}
      </motion.div>
    );
  }

  return (
    <div className="pp-card space-y-5 p-5 sm:p-6">
      <div className="space-y-3">
        <div className="flex items-end justify-between gap-4">
          <div className="min-w-0 space-y-0.5">
            <h2 className="text-lg font-bold">
              {/regenerat/i.test(job.stage || "") ? "Re-voicing your edits" : "Dubbing your video"}
            </h2>
            <p className="pp-num text-sm text-ink-muted">
              {job.status === "queued" && job.queue_position > 1
                ? `Waiting · ${job.queue_position - 1} ${job.queue_position === 2 ? "video" : "videos"} ahead`
                : `${formatDuration(elapsed)} elapsed`}
              {remaining != null && <span className="text-ink"> · ~{formatDuration(remaining)} left</span>}
            </p>
          </div>
          {/* Glides between updates instead of jumping; the progressbar below carries the value for AT. */}
          <span aria-hidden="true" className="font-display text-4xl leading-none font-extrabold tracking-tight">
            <SpringNumber value={Math.round(job.progress || 0)} />
            <span className="text-xl text-ink-muted">%</span>
          </span>
        </div>
        <div
          className="pp-progress"
          role="progressbar"
          aria-valuenow={job.progress}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Dubbing progress"
          data-active={isRunning}
        >
          <span style={{ "--pp-value": Math.max(0.03, job.progress / 100) }} />
        </div>
        {remaining == null && <p className="pp-hint">Usually about a minute for a 30-second clip.</p>}
      </div>

      <ol>
        {steps.map((step, index) => (
          <StepRow
            key={step.id}
            step={step}
            state={index < activeIndex ? "done" : index === activeIndex ? "active" : "pending"}
            detail={step.id === "speak" && speech ? `${speech.current} of ${speech.total}` : null}
          />
        ))}
      </ol>

      <LiveLines segments={job.segments} voicedCount={voicedCount} />

      <Notes warnings={job.warnings} />

      {onCancel && (
        <button type="button" onClick={onCancel} disabled={stopping} className="pp-btn pp-btn-secondary pp-btn-sm">
          {stopping ? <LoaderCircle size={14} className="animate-spin" /> : <X size={14} />}
          {stopping ? "Stopping after this step" : "Cancel"}
        </button>
      )}
    </div>
  );
}

export function Notes({ warnings }) {
  if (!warnings?.length) return null;
  return (
    <details className="group rounded-xl bg-pasupu-soft px-4 py-3 text-sm">
      <summary className="flex cursor-pointer list-none items-center justify-between font-medium">
        {warnings.length} {warnings.length === 1 ? "note" : "notes"} about this video
        <ChevronDown size={16} className="transition-transform duration-200 ease-pasupu-out group-open:rotate-180" />
      </summary>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-relaxed text-ink-muted">
        {warnings.map((warning, index) => (
          <li key={index}>{warning}</li>
        ))}
      </ul>
    </details>
  );
}
