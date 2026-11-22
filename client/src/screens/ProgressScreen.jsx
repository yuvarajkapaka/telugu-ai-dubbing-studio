import { motion } from "motion/react";
import { Bell, BellRing } from "lucide-react";
import WorkflowStepper from "../components/WorkflowStepper";
import PipelineTracker from "../components/PipelineTracker";
import { materialize } from "../pasupu/motion";

function NotifyToggle({ permission, onEnable }) {
  if (permission === "unsupported" || permission === "denied") return null;
  if (permission === "granted") {
    return (
      <p className="pp-hint flex items-center gap-1.5">
        <BellRing size={13} aria-hidden="true" />
        You'll get a notification when it's done.
      </p>
    );
  }
  return (
    <button type="button" onClick={onEnable} className="pp-btn pp-btn-secondary pp-btn-sm w-full">
      <Bell size={14} />
      Notify me when it's done
    </button>
  );
}

export default function ProgressScreen({ job, stepper, errorBanner, error, sourceUrl, videoName, language, onRetry, onCancel, cancelling, onReset, notify }) {
  const isRunning = job.status === "running" || job.status === "queued";
  return (
    <motion.div {...materialize} className="space-y-6">
      <WorkflowStepper currentStep={stepper.current} steps={stepper.steps} />
      {errorBanner}
      <div className="grid items-start gap-6 lg:grid-cols-12">
        <aside className="pp-card order-2 min-w-0 space-y-3 p-4 lg:order-1 lg:col-span-5">
          {sourceUrl ? (
            <div className="pp-frame rounded-xl">
              <video src={sourceUrl} controls playsInline className="aspect-video w-full object-contain" />
            </div>
          ) : null}
          <div>
            <p className="truncate text-sm font-semibold">{job.video_name || videoName || "Video from history"}</p>
            <p className="pp-hint">
              {job.source_language ? `Detected: ${job.source_language.toUpperCase()} → ${language}` : `Into ${language}`}
              {job.enable_visual_lipsync ? " · lip-sync on" : ""}
              {job.require_review ? " · review first" : ""}
            </p>
          </div>
          {isRunning && <NotifyToggle permission={notify.permission} onEnable={notify.enableNotifications} />}
          {(job.status === "failed" || job.status === "cancelled") && (
            <button type="button" onClick={onReset} className="pp-btn pp-btn-secondary w-full">
              Choose another video
            </button>
          )}
        </aside>
        <div className="order-1 min-w-0 lg:order-2 lg:col-span-7">
          <PipelineTracker job={job} error={error} onRetry={onRetry} onCancel={isRunning ? onCancel : null} cancelling={cancelling} />
        </div>
      </div>
    </motion.div>
  );
}
