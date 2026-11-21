import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Check, Copy, Play, Search } from "lucide-react";
import { iconSwap } from "../pasupu/motion";
import { formatClock, speakerColor, speakerName } from "../lib/pipeline";

const LANGUAGE_NAMES = { en: "English", hi: "Hindi", ta: "Tamil", te: "Telugu", es: "Spanish", fr: "French", ja: "Japanese" };

function TimingNotes({ segment }) {
  const notes = [];
  if (segment.pre_shortened || segment.translation_retries > 0) notes.push("Shortened to fit");
  if (segment.time_stretched) notes.push("Slightly sped up");
  if (segment.boundary_clamped) notes.push("Trimmed at next line");
  if (!notes.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {notes.map((note) => (
        <span key={note} className="pp-chip">
          {note}
        </span>
      ))}
    </div>
  );
}

export default function DialogueViewer({ segments = [], sourceLanguage = "en", onSeekSegment, maxHeight = "max-h-[560px]" }) {
  const [query, setQuery] = useState("");
  const [speaker, setSpeaker] = useState("all");
  const [copiedId, setCopiedId] = useState(null);
  const [activeId, setActiveId] = useState(null);

  const speakers = useMemo(() => [...new Set(segments.map((s) => s.speaker_id).filter(Boolean))], [segments]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return segments.filter((s) => {
      if (speaker !== "all" && s.speaker_id !== speaker) return false;
      if (!q) return true;
      return [s.original_text, s.translated_text].some((text) => text?.toLowerCase().includes(q));
    });
  }, [segments, speaker, query]);

  if (!segments.length) return null;

  function copy(id, text) {
    navigator.clipboard?.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  }

  function seek(segment) {
    setActiveId(segment.id);
    onSeekSegment?.(segment.start);
  }

  const languageName = LANGUAGE_NAMES[sourceLanguage] || sourceLanguage?.toUpperCase();

  return (
    <div className="pp-card space-y-4 p-5 sm:p-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="text-base font-bold">Transcript</h3>
          <p className="pp-hint">
            {segments.length} lines · {languageName} → తెలుగు · click a time to jump there
          </p>
        </div>
        <div className="flex gap-2">
          {speakers.length > 1 && (
            <select
              value={speaker}
              onChange={(event) => setSpeaker(event.target.value)}
              className="pp-field w-auto min-h-9 py-1.5"
              aria-label="Filter by speaker"
            >
              <option value="all">All speakers</option>
              {speakers.map((id) => (
                <option key={id} value={id}>
                  {speakerName(id)}
                </option>
              ))}
            </select>
          )}
          <div className="relative min-w-0 flex-1 sm:flex-none">
            <Search size={15} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-muted" />
            <input
              type="search"
              placeholder="Search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              className="pp-field min-h-9 py-1.5 pl-8 sm:w-44"
              aria-label="Search transcript"
            />
          </div>
        </div>
      </div>

      <ul className={`pp-scroll ${maxHeight} divide-y divide-line overflow-y-auto pr-1`}>
        {visible.length === 0 && <li className="py-8 text-center text-sm text-ink-muted">No lines match your search.</li>}
        {visible.map((segment, index) => {
          const id = segment.id ?? index;
          const active = activeId === segment.id;
          return (
            <li key={id} className={`-mx-2 flex gap-3 rounded-lg px-2 py-3 transition-colors duration-300 ease-pasupu-out ${active ? "bg-pasupu-soft" : ""}`}>
              <button
                type="button"
                onClick={() => seek(segment)}
                className="pp-timecode-btn group h-fit shrink-0"
                title="Play from here"
              >
                <Play size={10} className="fill-current opacity-60 group-hover:opacity-100" />
                {formatClock(segment.start)}
              </button>
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-center gap-1.5 text-xs font-medium text-ink-muted">
                  <span className="h-2 w-2 rounded-full" style={{ background: speakerColor(segment.speaker_id) }} />
                  {speakerName(segment.speaker_id)}
                </div>
                <p lang="te" className="text-[17px] font-medium leading-relaxed">
                  {segment.translated_text}
                </p>
                <p className="text-[13px] leading-snug text-ink-muted">{segment.original_text}</p>
                <TimingNotes segment={segment} />
              </div>
              <button
                type="button"
                onClick={() => copy(id, segment.translated_text)}
                className="relative flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-ink-muted transition-colors duration-150 hover:bg-sunken hover:text-ink"
                aria-label="Copy Telugu line"
              >
                <AnimatePresence mode="popLayout" initial={false}>
                  <motion.span key={copiedId === id ? "done" : "copy"} {...iconSwap} className="flex">
                    {copiedId === id ? <Check size={14} className="text-leaf" /> : <Copy size={14} />}
                  </motion.span>
                </AnimatePresence>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
