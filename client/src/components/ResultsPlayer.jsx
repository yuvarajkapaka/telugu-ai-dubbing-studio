import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Download, Plus } from "lucide-react";
import { formatDuration } from "../lib/pipeline";
import { crossfade, ease, materialize, slide } from "../pasupu/motion";

const VIEWS = [
  { id: "dubbed", label: "Telugu" },
  { id: "source", label: "Original" },
  { id: "split", label: "Side by side" },
];

/** A tick that draws itself once when the dub is ready. */
function DrawnCheck() {
  return (
    <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mt-0.5 shrink-0 text-leaf" aria-hidden="true">
      <motion.circle cx="12" cy="12" r="10" initial={{ pathLength: 0, opacity: 0 }} animate={{ pathLength: 1, opacity: 1 }} transition={{ duration: 0.55, ease: ease.out }} />
      <motion.path d="m8.5 12.5 2.5 2.5 4.5-5" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ delay: 0.4, duration: 0.3, ease: ease.out }} />
    </svg>
  );
}

function Player({ src, label, highlight }) {
  return (
    <figure className="space-y-1.5">
      {label && (
        <figcaption className="flex items-center gap-1.5 text-xs font-medium text-ink-muted">
          <span className={`h-2 w-2 rounded-full ${highlight ? "bg-pasupu" : "bg-ink-muted"}`} />
          {label}
        </figcaption>
      )}
      <div className="pp-frame">
        <video src={src} controls playsInline className="aspect-video max-h-[520px] w-full object-contain" />
      </div>
    </figure>
  );
}

export default function ResultsPlayer({ job, outputUrl, sourcePreviewUrl, onNewDub }) {
  const [view, setView] = useState("dubbed");
  if (!job || !outputUrl) return null;

  const lines = job.segments?.length || 0;
  const speakers = job.speaker_registry?.length || 0;
  const seconds = job.metrics?.total_processing_time_seconds;
  const lipsynced = job.enable_visual_lipsync && job.metrics?.stages?.visual_lipsync?.ok;
  const summary = [
    `${lines} ${lines === 1 ? "line" : "lines"}`,
    `${speakers} ${speakers === 1 ? "speaker" : "speakers"}`,
    lipsynced ? "lip-synced" : null,
    seconds ? `made in ${formatDuration(seconds)}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const activeView = view === "split" || view === "source" ? (sourcePreviewUrl ? view : "dubbed") : view;

  return (
    <motion.div {...materialize} className="pp-card space-y-5 p-5 sm:p-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <DrawnCheck />
          <div>
            <h2 className="text-lg font-bold">Your Telugu video is ready</h2>
            <p className="text-sm text-ink-muted">{summary}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <a href={outputUrl} download="telugu-dubbed.mp4" className="pp-btn pp-btn-primary flex-1 sm:flex-none">
            <Download size={16} />
            Download MP4
          </a>
          <button type="button" onClick={onNewDub} className="pp-btn pp-btn-secondary flex-1 sm:flex-none">
            <Plus size={16} />
            New video
          </button>
        </div>
      </div>

      {sourcePreviewUrl && (
        <div className="pp-segmented w-fit" role="tablist" aria-label="Video view">
          {VIEWS.map((option) => (
            <button
              key={option.id}
              type="button"
              role="tab"
              aria-selected={activeView === option.id}
              onClick={() => setView(option.id)}
              className={`px-4 ${option.id === "split" ? "hidden md:block" : ""}`}
            >
              {activeView === option.id && <motion.span layoutId="result-view" transition={slide} className="pp-segmented-pill" />}
              <span>{option.label}</span>
            </button>
          ))}
        </div>
      )}

      <AnimatePresence mode="wait" initial={false}>
        <motion.div key={activeView} {...crossfade}>
          {activeView === "split" ? (
            <div className="grid gap-4 md:grid-cols-2">
              <Player src={sourcePreviewUrl} label="Original" />
              <Player src={outputUrl} label="Telugu" highlight />
            </div>
          ) : activeView === "source" ? (
            <Player src={sourcePreviewUrl} />
          ) : (
            <Player src={outputUrl} />
          )}
        </motion.div>
      </AnimatePresence>
    </motion.div>
  );
}
