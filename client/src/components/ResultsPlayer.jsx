import { useState, useRef } from "react";
import { Download, CheckCircle2, RefreshCw, Users, Layers, Sparkles, Volume2 } from "lucide-react";

export default function ResultsPlayer({
  job,
  outputUrl,
  sourcePreviewUrl,
  onNewDub,
}) {
  const [viewMode, setViewMode] = useState("dubbed"); // 'dubbed' | 'split' | 'source'
  const dubbedVideoRef = useRef(null);
  const sourceVideoRef = useRef(null);

  if (!job || !outputUrl) return null;

  const totalSegments = job.segments?.length || 0;
  const speakerCount = job.speaker_registry?.length || 0;

  return (
    <div className="studio-card p-5 sm:p-6 space-y-5">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#E2E8F0] pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#EBF7F0] text-[#21845A] border border-[#A7E0C4]">
            <CheckCircle2 size={20} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-bold text-[#182230]">
                Dubbed Video Master Ready
              </h3>
              <span className="rounded bg-[#EBF7F0] text-[#21845A] border border-[#A7E0C4] px-2 py-0.5 text-[10px] font-bold">
                COMPLETE
              </span>
            </div>
            <p className="text-xs text-[#64748B] mt-0.5">
              Dialogue translated into natural Telugu with cloned voices and preserved accompaniment.
            </p>
          </div>
        </div>

        {/* Action Buttons: Download & New Dub */}
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={outputUrl}
            download="telugu-dubbed.mp4"
            className="flex items-center gap-2 rounded-lg bg-[#3457D5] hover:bg-[#2845B2] px-4 py-2 text-xs font-semibold text-white shadow-sm transition active:scale-95 cursor-pointer"
          >
            <Download size={14} />
            <span>Download MP4</span>
          </a>

          <button
            type="button"
            onClick={onNewDub}
            className="flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] px-3.5 py-2 text-xs font-medium text-[#182230] transition active:scale-95 shadow-sm"
          >
            <RefreshCw size={12} className="text-[#64748B]" />
            <span>Dub Another Video</span>
          </button>
        </div>
      </div>

      {/* View Switcher: Dubbed vs Comparison */}
      {sourcePreviewUrl && (
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold text-[#182230]">
            Video Preview
          </span>
          <div className="flex items-center rounded-lg bg-[#F1F5F9] p-0.5 border border-[#E2E8F0] text-xs font-medium">
            <button
              type="button"
              onClick={() => setViewMode("dubbed")}
              className={`rounded-md px-3 py-1 text-xs transition ${
                viewMode === "dubbed"
                  ? "bg-white text-[#3457D5] font-semibold shadow-sm"
                  : "text-[#64748B] hover:text-[#182230]"
              }`}
            >
              Telugu Dub (Master)
            </button>
            <button
              type="button"
              onClick={() => setViewMode("split")}
              className={`rounded-md px-3 py-1 text-xs transition ${
                viewMode === "split"
                  ? "bg-white text-[#3457D5] font-semibold shadow-sm"
                  : "text-[#64748B] hover:text-[#182230]"
              }`}
            >
              Side-by-Side
            </button>
            <button
              type="button"
              onClick={() => setViewMode("source")}
              className={`rounded-md px-3 py-1 text-xs transition ${
                viewMode === "source"
                  ? "bg-white text-[#3457D5] font-semibold shadow-sm"
                  : "text-[#64748B] hover:text-[#182230]"
              }`}
            >
              Original Source
            </button>
          </div>
        </div>
      )}

      {/* Main Video Player Container (Clean, Focused) */}
      <div className="space-y-4">
        {viewMode === "dubbed" && (
          <div className="relative rounded-xl overflow-hidden border border-[#CBD5E1] bg-[#0E1420] aspect-video max-h-[460px] flex items-center justify-center shadow-sm">
            <video
              ref={dubbedVideoRef}
              src={outputUrl}
              controls
              playsInline
              className="w-full h-full object-contain"
            />
          </div>
        )}

        {viewMode === "source" && sourcePreviewUrl && (
          <div className="relative rounded-xl overflow-hidden border border-[#CBD5E1] bg-[#0E1420] aspect-video max-h-[460px] flex items-center justify-center shadow-sm">
            <video
              ref={sourceVideoRef}
              src={sourcePreviewUrl}
              controls
              playsInline
              className="w-full h-full object-contain"
            />
          </div>
        )}

        {viewMode === "split" && sourcePreviewUrl && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            <div className="space-y-1.5">
              <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#94A3B8]" /> Original Source
              </span>
              <div className="rounded-lg overflow-hidden border border-[#E2E8F0] bg-[#0E1420] aspect-video flex items-center justify-center">
                <video src={sourcePreviewUrl} controls playsInline className="w-full h-full object-contain" />
              </div>
            </div>

            <div className="space-y-1.5">
              <span className="text-xs font-semibold text-[#3457D5] flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#3457D5]" /> Telugu Dub Master
              </span>
              <div className="rounded-lg overflow-hidden border border-[#3457D5] bg-[#0E1420] aspect-video flex items-center justify-center">
                <video src={outputUrl} controls playsInline className="w-full h-full object-contain" />
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Concise Production Stats Bar */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-1 font-mono text-center">
        <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2.5">
          <div className="flex items-center justify-center gap-1 text-[10px] uppercase text-[#64748B] mb-0.5">
            <Users size={11} className="text-[#3457D5]" /> Speakers
          </div>
          <div className="text-sm font-bold text-[#182230]">
            {speakerCount > 0 ? speakerCount : "Dynamic"}
          </div>
        </div>

        <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2.5">
          <div className="flex items-center justify-center gap-1 text-[10px] uppercase text-[#64748B] mb-0.5">
            <Layers size={11} className="text-[#3457D5]" /> Dialogue Turns
          </div>
          <div className="text-sm font-bold text-[#182230]">
            {totalSegments}
          </div>
        </div>

        <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2.5">
          <div className="flex items-center justify-center gap-1 text-[10px] uppercase text-[#64748B] mb-0.5">
            <Sparkles size={11} className="text-[#3457D5]" /> TTS Model
          </div>
          <div className="text-sm font-bold text-[#182230]">
            IndicF5
          </div>
        </div>

        <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2.5">
          <div className="flex items-center justify-center gap-1 text-[10px] uppercase text-[#64748B] mb-0.5">
            <Volume2 size={11} className="text-[#3457D5]" /> Background
          </div>
          <div className="text-sm font-bold text-[#182230]">
            Demucs Stems
          </div>
        </div>
      </div>
    </div>
  );
}
