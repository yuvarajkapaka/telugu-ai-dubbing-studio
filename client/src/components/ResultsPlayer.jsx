import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Captions, ChevronDown, Download, Plus } from "lucide-react";
import { mediaUrl } from "../lib/api";
import { formatDuration } from "../lib/pipeline";
import { crossfade, ease, materialize, slide } from "../pasupu/motion";
import { CircleReveal, Magnetic } from "../pasupu/interactive";
import { CropMarks } from "../pasupu/graphics";
import Timeline from "./Timeline";

const VIEWS = [
  { id: "dubbed", label: "Dubbed" },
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

function Player({ src, label, highlight, onTime }) {
  return (
    <figure className="space-y-1.5">
      {label && (
        <figcaption className="flex items-center gap-1.5 text-xs font-medium text-ink-muted">
          <span className={`h-2 w-2 rounded-full ${highlight ? "bg-pasupu" : "bg-ink-muted"}`} />
          {label}
        </figcaption>
      )}
      <div className="relative">
        <CropMarks gap={8} size={14} />
        <div className="pp-frame">
          <video
            src={src}
            controls
            playsInline
            onTimeUpdate={(event) => onTime?.(event.currentTarget.currentTime)}
            className="aspect-video max-h-[520px] w-full object-contain"
          />
        </div>
      </div>
    </figure>
  );
}

function SubtitleMenu({ job }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => !ref.current?.contains(event.target) && setOpen(false);
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);
  if (!job.subtitles_url) return null;
  const options = [
    { label: `${job.target_language} · SRT`, query: "format=srt&track=dubbed" },
    { label: `${job.target_language} · WebVTT`, query: "format=vtt&track=dubbed" },
    { label: "Original language · SRT", query: "format=srt&track=source" },
  ];
  return (
    <div ref={ref} className="relative flex-1 sm:flex-none">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="pp-btn pp-btn-secondary w-full"
      >
        <Captions size={16} />
        Subtitles
        <ChevronDown size={14} className={`transition-transform duration-200 ${open ? "rotate-180" : ""}`} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.ul
            // Grows out of its button (top right), quick: a utility menu, not a moment.
            initial={{ opacity: 0, scale: 0.97, y: -4 }}
            animate={{ opacity: 1, scale: 1, y: 0, transition: { duration: 0.16, ease: ease.out } }}
            exit={{ opacity: 0, scale: 0.98, transition: { duration: 0.1, ease: ease.exit } }}
            style={{ transformOrigin: "top right" }}
            role="menu"
            className="absolute right-0 z-20 mt-1.5 w-56 overflow-hidden rounded-xl bg-surface p-1 shadow-pop"
          >
            {options.map((option) => (
              <li key={option.query} role="none">
                <a
                  role="menuitem"
                  href={mediaUrl(`${job.subtitles_url}?${option.query}`)}
                  onClick={() => setOpen(false)}
                  className="block rounded-lg px-3 py-2 text-sm transition-colors duration-150 hover:bg-sunken"
                >
                  {option.label}
                </a>
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  );
}

export default function ResultsPlayer({ job, outputUrl, sourceUrl, onNewDub, onSeek }) {
  const [view, setView] = useState("dubbed");
  const [time, setTime] = useState(null);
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
  const activeView = view === "split" || view === "source" ? (sourceUrl ? view : "dubbed") : view;
  const language = job.target_language || "Telugu";

  return (
    <motion.div {...materialize} className="pp-card space-y-5 p-5 sm:p-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <DrawnCheck />
          <div>
            <h2 className="text-lg font-bold">Your {language} video is ready</h2>
            <p className="text-sm text-ink-muted">{summary}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Magnetic className="flex-1 sm:flex-none">
            <a href={outputUrl} download={`${language.toLowerCase()}-dubbed.mp4`} className="pp-btn pp-btn-primary w-full">
              <Download size={16} />
              Download MP4
            </a>
          </Magnetic>
          <SubtitleMenu job={job} />
          <button type="button" onClick={onNewDub} className="pp-btn pp-btn-secondary flex-1 sm:flex-none">
            <Plus size={16} />
            New video
          </button>
        </div>
      </div>

      {sourceUrl && (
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
              <span>{option.id === "dubbed" ? language : option.label}</span>
            </button>
          ))}
        </div>
      )}

      {/* The finished video unveils from the check's corner: once per result, keyed by version. */}
      <CircleReveal key={outputUrl} origin="0px 0px">
      <AnimatePresence mode="wait" initial={false}>
        <motion.div key={`${activeView}-${outputUrl}`} {...crossfade}>
          {activeView === "split" ? (
            <div className="grid gap-4 md:grid-cols-2">
              <Player src={sourceUrl} label="Original" />
              <Player src={outputUrl} label={language} highlight onTime={setTime} />
            </div>
          ) : activeView === "source" ? (
            <Player src={sourceUrl} onTime={setTime} />
          ) : (
            <Player src={outputUrl} onTime={setTime} />
          )}
        </motion.div>
      </AnimatePresence>
      </CircleReveal>

      <Timeline segments={job.segments} onSeek={onSeek} activeTime={time} language={language} />
    </motion.div>
  );
}
