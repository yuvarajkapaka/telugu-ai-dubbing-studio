import { useState, useMemo } from "react";
import { AudioWaveform, Search, Copy, Check, Clock, Sparkles, Info } from "lucide-react";
import { getSpeakerTheme } from "./SpeakerRegistry";

export default function DialogueViewer({
  segments = [],
  sourceLanguage = "en",
  onSeekSegment,
}) {
  const [search, setSearch] = useState("");
  const [selectedSpeaker, setSelectedSpeaker] = useState("all");
  const [copiedId, setCopiedId] = useState(null);

  // Extract unique speaker IDs
  const speakers = useMemo(() => {
    const set = new Set();
    segments.forEach((s) => {
      if (s.speaker_id) set.add(s.speaker_id);
    });
    return Array.from(set);
  }, [segments]);

  // Filtered segments
  const filteredSegments = useMemo(() => {
    return segments.filter((s) => {
      const matchSpeaker = selectedSpeaker === "all" || s.speaker_id === selectedSpeaker;
      const q = search.toLowerCase();
      const matchSearch =
        !q ||
        (s.original_text && s.original_text.toLowerCase().includes(q)) ||
        (s.translated_text && s.translated_text.toLowerCase().includes(q)) ||
        (s.speaker_id && s.speaker_id.toLowerCase().includes(q));
      return matchSpeaker && matchSearch;
    });
  }, [segments, selectedSpeaker, search]);

  function copyText(id, text) {
    navigator.clipboard?.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  }

  if (!segments || segments.length === 0) return null;

  return (
    <div className="studio-card p-5 space-y-4">
      {/* Header with Search and Speaker Filter */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#E2E8F0] pb-3.5">
        <div className="flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#EEF2FF] text-[#3457D5]">
            <AudioWaveform size={14} />
          </span>
          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-[#182230]">
              Synchronized Telugu Dialogue ({segments.length} Segments)
            </h4>
            <p className="text-[11px] text-[#64748B]">
              Calibrated syllable limits preserving timing boundaries
            </p>
          </div>
        </div>

        {/* Search & Filter Controls */}
        <div className="flex flex-wrap items-center gap-2">
          {speakers.length > 1 && (
            <select
              value={selectedSpeaker}
              onChange={(e) => setSelectedSpeaker(e.target.value)}
              className="rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs text-[#182230] focus:border-[#3457D5] focus:outline-none font-mono"
            >
              <option value="all">All Speakers ({speakers.length})</option>
              {speakers.map((spk) => (
                <option key={spk} value={spk}>
                  {spk}
                </option>
              ))}
            </select>
          )}

          <div className="relative">
            <Search size={13} className="absolute left-2.5 top-2.5 text-[#94A3B8]" />
            <input
              type="text"
              placeholder="Search dialogue..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-36 sm:w-44 rounded-md border border-[#E2E8F0] bg-white pl-7 pr-3 py-1.5 text-xs text-[#182230] placeholder-[#94A3B8] focus:border-[#3457D5] focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Segments List */}
      <div className="max-h-96 space-y-2.5 overflow-y-auto pr-1">
        {filteredSegments.length === 0 ? (
          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-6 text-center text-xs text-[#64748B]">
            No dialogue segments match your filter criteria.
          </div>
        ) : (
          filteredSegments.map((seg, idx) => {
            const speakerIndex = speakers.indexOf(seg.speaker_id);
            const theme = getSpeakerTheme(speakerIndex >= 0 ? speakerIndex : idx);
            const slot = seg.slot_duration || (seg.end - seg.start);

            return (
              <div
                key={seg.id ?? idx}
                className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-3.5 text-xs space-y-2 hover:border-[#CBD5E1] transition-colors shadow-[0_1px_2px_rgba(0,0,0,0.02)]"
              >
                {/* Segment Meta Row */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#F1F5F9] pb-2 text-[11px] font-mono">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-[#64748B]">#{seg.id ?? idx + 1}</span>
                    <span className={`rounded px-1.5 py-0.5 font-medium border ${theme.badge}`}>
                      {seg.speaker_id || "Speaker"}
                    </span>
                    <span className="text-[#94A3B8]">&middot;</span>
                    <span className="text-[#64748B] flex items-center gap-1">
                      <Clock size={11} className="text-[#94A3B8]" />
                      {seg.start.toFixed(1)}s &ndash; {seg.end.toFixed(1)}s
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    <span className="rounded bg-[#F8FAFC] border border-[#E2E8F0] px-1.5 py-0.5 text-[#64748B] text-[10px]">
                      Slot: {slot.toFixed(1)}s
                    </span>

                    {onSeekSegment && (
                      <button
                        type="button"
                        onClick={() => onSeekSegment(seg.start)}
                        className="rounded border border-[#E2E8F0] bg-white px-2 py-0.5 text-[10px] text-[#3457D5] hover:bg-[#EEF2FF] transition"
                        title="Jump video to this timestamp"
                      >
                        Play from {seg.start.toFixed(1)}s
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => copyText(seg.id ?? idx, seg.translated_text)}
                      className="rounded p-1 text-[#94A3B8] hover:text-[#182230] transition"
                      title="Copy Telugu translation"
                    >
                      {copiedId === (seg.id ?? idx) ? (
                        <Check size={12} className="text-[#21845A]" />
                      ) : (
                        <Copy size={12} />
                      )}
                    </button>
                  </div>
                </div>

                {/* Original Source Dialogue */}
                <div className="space-y-0.5">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-[#94A3B8]">
                    Original ({sourceLanguage.toUpperCase()})
                  </span>
                  <p className="text-[#64748B] leading-relaxed font-sans text-xs">
                    {seg.original_text}
                  </p>
                </div>

                {/* Translated Telugu Dialogue */}
                <div className="rounded-md bg-[#F8FAFC] border border-[#E2E8F0] p-2.5 space-y-0.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-mono uppercase tracking-wider text-[#3457D5] font-semibold flex items-center gap-1">
                      <Sparkles size={10} /> Telugu (తెలుగు)
                    </span>
                    {seg.output_duration != null && (
                      <span className="text-[10px] font-mono text-[#64748B]">
                        Speech: {seg.output_duration.toFixed(2)}s
                      </span>
                    )}
                  </div>
                  <p className="text-[#182230] font-medium leading-relaxed font-sans text-sm">
                    {seg.translated_text}
                  </p>
                </div>

                {/* Timing Safeguards Badges */}
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-[10px] font-mono">
                  {seg.time_stretched && (
                    <span className="rounded bg-[#EEF2FF] border border-[#C7D2FE] text-[#3457D5] px-1.5 py-0.5">
                      atempo fitted (&le;1.35x)
                    </span>
                  )}
                  {seg.boundary_clamped && (
                    <span className="rounded bg-[#FFF7ED] border border-[#FED7AA] text-[#D97745] px-1.5 py-0.5">
                      40ms boundary aligned
                    </span>
                  )}
                  {seg.translation_retries > 0 && (
                    <span className="rounded bg-[#F8FAFC] border border-[#E2E8F0] text-[#64748B] px-1.5 py-0.5">
                      1 shorter retry applied
                    </span>
                  )}
                  {!seg.time_stretched && !seg.boundary_clamped && (
                    <span className="text-[#21845A] flex items-center gap-1">
                      <Check size={10} /> Exact slot fit
                    </span>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>

      <div className="flex items-center gap-1.5 border-t border-[#E2E8F0] pt-2.5 text-[11px] text-[#64748B]">
        <Info size={12} />
        <span>
          Telugu translations are calibrated to target word and syllable budgets before synthesis.
        </span>
      </div>
    </div>
  );
}
