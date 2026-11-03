import { useState, useRef, useEffect } from "react";
import { UploadCloud, CheckCircle2, RefreshCw, FileVideo, Clock, Maximize2, Trash2 } from "lucide-react";

export default function UploadZone({
  video,
  onFileSelect,
  onClear,
  disabled,
  sourcePreviewUrl,
}) {
  const [dragging, setDragging] = useState(false);
  const [metadata, setMetadata] = useState(null);
  const fileInputRef = useRef(null);

  // Extract video duration and dimensions when preview URL is available
  useEffect(() => {
    if (!sourcePreviewUrl) {
      setMetadata(null);
      return;
    }
    const tempVideo = document.createElement("video");
    tempVideo.preload = "metadata";
    tempVideo.src = sourcePreviewUrl;
    tempVideo.onloadedmetadata = () => {
      const dur = tempVideo.duration;
      const w = tempVideo.videoWidth;
      const h = tempVideo.videoHeight;
      let resolution = "SD";
      if (w >= 3840 || h >= 2160) resolution = "4K UHD";
      else if (w >= 1920 || h >= 1080) resolution = "1080p FHD";
      else if (w >= 1280 || h >= 720) resolution = "720p HD";

      setMetadata({
        duration: dur,
        width: w,
        height: h,
        resolution,
      });
    };
  }, [sourcePreviewUrl]);

  function handleDrop(e) {
    e.preventDefault();
    setDragging(false);
    if (disabled) return;
    const file = e.dataTransfer.files?.[0];
    if (file) onFileSelect(file);
  }

  function formatDuration(sec) {
    if (!sec || isNaN(sec)) return "0:00";
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${s < 10 ? "0" : ""}${s}`;
  }

  return (
    <div className="space-y-4">
      {/* Upload Dropzone */}
      {!video ? (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (!disabled) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={() => !disabled && fileInputRef.current?.click()}
          className={`group flex flex-col items-center justify-center rounded-xl border border-dashed p-8 text-center transition-colors cursor-pointer ${
            dragging
              ? "border-[#3457D5] bg-[#EEF2FF]"
              : "border-[#CBD5E1] bg-white hover:bg-[#F8FAFC] hover:border-[#94A3B8]"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".mp4,.mov,.mkv,.webm,video/*"
            className="sr-only"
            onChange={(e) => onFileSelect(e.target.files?.[0])}
            disabled={disabled}
          />

          <div className="mb-3.5 flex h-12 w-12 items-center justify-center rounded-xl bg-[#EEF2FF] text-[#3457D5]">
            <UploadCloud size={24} />
          </div>

          <h3 className="text-sm font-semibold text-[#182230] tracking-tight">
            Upload your video
          </h3>
          <p className="mt-1 text-xs text-[#64748B] max-w-xs leading-relaxed">
            Drag and drop your video here, or browse your files.
          </p>

          <button
            type="button"
            className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-[#3457D5] hover:bg-[#2845B2] px-4 py-2 text-xs font-semibold text-white shadow-sm transition active:scale-95 cursor-pointer"
          >
            Browse Files
          </button>

          <p className="mt-3.5 text-[11px] text-[#94A3B8]">
            MP4, MOV, MKV, or WebM &middot; Up to 500 MB
          </p>
        </div>
      ) : (
        /* Video Selected State with Preview & Metadata */
        <div className="studio-card p-4 space-y-3.5">
          <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#EBF7F0] text-[#21845A] border border-[#A7E0C4]">
                <CheckCircle2 size={16} />
              </div>
              <div className="min-w-0">
                <p className="text-xs font-semibold text-[#182230] truncate">
                  {video.name}
                </p>
                <p className="text-[11px] text-[#64748B]">
                  {(video.size / (1024 * 1024)).toFixed(1)} MB &middot; Ready for configuration
                </p>
              </div>
            </div>

            {!disabled && (
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="flex items-center gap-1 rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1 text-xs font-medium text-[#182230] hover:bg-[#F8FAFC] hover:border-[#CBD5E1] transition"
                  title="Choose a different video file"
                >
                  <RefreshCw size={11} className="text-[#64748B]" />
                  <span>Replace</span>
                </button>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".mp4,.mov,.mkv,.webm,video/*"
                  className="sr-only"
                  onChange={(e) => onFileSelect(e.target.files?.[0])}
                  disabled={disabled}
                />
                <button
                  type="button"
                  onClick={onClear}
                  className="p-1 rounded-md text-[#64748B] hover:text-[#C24141] hover:bg-[#FEF2F2] transition"
                  title="Remove selected video"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            )}
          </div>

          {/* Embedded Video Preview Player */}
          {sourcePreviewUrl && (
            <div className="relative rounded-lg overflow-hidden border border-[#E2E8F0] bg-[#0E1420] aspect-video max-h-56 flex items-center justify-center">
              <video
                src={sourcePreviewUrl}
                controls
                className="w-full h-full object-contain"
                playsInline
              />
            </div>
          )}

          {/* Metadata Grid */}
          {metadata && (
            <div className="grid grid-cols-3 gap-2 pt-0.5 text-center font-mono">
              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2">
                <div className="flex items-center justify-center gap-1 text-[10px] uppercase text-[#64748B] mb-0.5">
                  <Clock size={10} className="text-[#3457D5]" /> Duration
                </div>
                <div className="text-xs font-semibold text-[#182230]">
                  {formatDuration(metadata.duration)}
                </div>
              </div>

              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2">
                <div className="flex items-center justify-center gap-1 text-[10px] uppercase text-[#64748B] mb-0.5">
                  <Maximize2 size={10} className="text-[#3457D5]" /> Resolution
                </div>
                <div className="text-xs font-semibold text-[#182230]">
                  {metadata.resolution}
                </div>
              </div>

              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2">
                <div className="flex items-center justify-center gap-1 text-[10px] uppercase text-[#64748B] mb-0.5">
                  <FileVideo size={10} className="text-[#3457D5]" /> Dimensions
                </div>
                <div className="text-xs font-semibold text-[#182230]">
                  {metadata.width}&times;{metadata.height}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
