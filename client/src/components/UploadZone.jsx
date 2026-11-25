import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { UploadCloud, RefreshCw, X } from "lucide-react";
import { estimateDubSeconds, formatBytes, formatClock } from "../lib/pipeline";
import { FRAME_GLIDE, materialize } from "../pasupu/motion";

const ACCEPT = ".mp4,.mov,.mkv,.webm,video/*";

function roughMinutes(seconds) {
  if (seconds == null) return null;
  return seconds < 90 ? "about a minute" : `about ${Math.round(seconds / 60)} minutes`;
}

export default function UploadZone({ video, onFileSelect, onClear, disabled, sourcePreviewUrl, onMetadata, maxUploadBytes, lipsync = false }) {
  const [dragging, setDragging] = useState(false);
  const [metadata, setMetadata] = useState(null);
  const inputRef = useRef(null);

  useEffect(() => {
    if (!sourcePreviewUrl) {
      setMetadata(null);
      return;
    }
    const probe = document.createElement("video");
    probe.preload = "metadata";
    probe.src = sourcePreviewUrl;
    probe.onloadedmetadata = () => {
      const h = probe.videoHeight;
      const resolution = h >= 2160 ? "4K" : h >= 1080 ? "1080p" : h >= 720 ? "720p" : `${h}p`;
      const meta = { duration: probe.duration, resolution };
      setMetadata(meta);
      onMetadata?.(meta);
    };
  }, [sourcePreviewUrl]); // eslint-disable-line react-hooks/exhaustive-deps

  function handleDrop(event) {
    event.preventDefault();
    setDragging(false);
    if (disabled) return;
    const file = event.dataTransfer.files?.[0];
    if (file) onFileSelect(file);
  }

  const fileInput = (
    <input
      ref={inputRef}
      type="file"
      accept={ACCEPT}
      className="sr-only"
      onChange={(event) => {
        onFileSelect(event.target.files?.[0]);
        event.target.value = "";
      }}
      disabled={disabled}
    />
  );

  const sizeMb = video ? (video.size / (1024 * 1024)).toFixed(1) : "0";
  const estimate = metadata ? roughMinutes(estimateDubSeconds(metadata.duration, lipsync)) : null;
  return (
    <AnimatePresence mode="wait" initial={false}>
      {!video ? (
        <motion.label
          key="drop"
          {...materialize}
          onDragOver={(event) => {
            event.preventDefault();
            if (!disabled) setDragging(true);
          }}
          onDragLeave={(event) => {
            // Moving over the zone's own icon or text also fires dragleave; ignore those.
            if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
          }}
          onDrop={handleDrop}
          className={`group relative flex min-h-72 cursor-pointer flex-col items-center justify-center rounded-xl px-6 py-12 text-center transition-colors duration-200 ${
            dragging ? "bg-pasupu-soft" : "bg-sunken/60 hover:bg-sunken"
          }`}
        >
          {fileInput}
          {/* Dashed outline drawn in SVG so it can march while a file is dragged over. */}
          <svg className="pointer-events-none absolute inset-0 h-full w-full overflow-visible" aria-hidden="true">
            <rect
              x="1"
              y="1"
              rx="11"
              style={{ width: "calc(100% - 2px)", height: "calc(100% - 2px)" }}
              fill="none"
              strokeWidth="2"
              strokeDasharray="8 6"
              className={`transition-[stroke] duration-200 ${
                dragging ? "pp-march stroke-ink" : "stroke-line group-hover:stroke-ink-muted"
              }`}
            />
          </svg>
          <motion.span
            animate={{ y: dragging ? -4 : 0, scale: dragging ? 1.06 : 1 }}
            transition={{ type: "spring", duration: 0.35, bounce: 0 }}
            className="pp-screen relative mb-4 flex h-20 w-32 items-center justify-center rounded-xl text-pasupu"
          >
            {/* A film frame with perforations: the "video" the upload arrow carries. */}
            <span className="pp-perfs absolute inset-x-0 top-1" />
            <span className="pp-perfs absolute inset-x-0 bottom-1" />
            <span className="relative flex h-9 w-9 items-center justify-center rounded-full bg-pasupu text-on-pasupu">
              <UploadCloud size={18} strokeWidth={2.25} />
            </span>
          </motion.span>
          <span className="relative text-[15px] font-semibold">{dragging ? "Release to add it" : "Drop your video here"}</span>
          <span className="relative mt-1 text-sm text-ink-muted">
            or <span className="font-semibold text-ink underline decoration-pasupu decoration-2 underline-offset-4">browse files</span>
          </span>
          <span className="pp-hint relative mt-4">MP4, MOV, MKV or WebM · up to {formatBytes(maxUploadBytes || 500 * 1024 ** 2)}</span>
        </motion.label>
      ) : (
        <motion.div key="preview" {...materialize} className="space-y-3">
          {sourcePreviewUrl && (
            <motion.div layoutId="source-frame" transition={FRAME_GLIDE} className="pp-frame rounded-xl">
              <video src={sourcePreviewUrl} controls playsInline className="aspect-video max-h-60 w-full object-contain" />
            </motion.div>
          )}
          <div className="flex items-center gap-3">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold" title={video.name}>
                {video.name}
              </p>
              <p className="pp-hint pp-num">
                {sizeMb} MB
                {metadata && ` · ${formatClock(metadata.duration)} · ${metadata.resolution}`}
              </p>
              {estimate && <p className="pp-hint">Dubbing takes {estimate}.</p>}
            </div>
            {!disabled && (
              <div className="flex shrink-0 items-center gap-1.5">
                <label className="pp-btn pp-btn-secondary pp-btn-sm cursor-pointer">
                  {fileInput}
                  <RefreshCw size={13} />
                  Replace
                </label>
                <button type="button" onClick={onClear} className="pp-btn pp-btn-secondary pp-btn-sm px-2" aria-label="Remove video">
                  <X size={15} />
                </button>
              </div>
            )}
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
