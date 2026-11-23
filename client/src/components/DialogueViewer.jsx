import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeftRight, Check, Copy, LoaderCircle, Pencil, Play, RefreshCw, RotateCcw, Search, Volume2, X } from "lucide-react";
import { iconSwap, materialize } from "../pasupu/motion";
import { Spotlight } from "../pasupu/interactive";
import { mediaUrl } from "../lib/api";
import { formatClock, languageCode, speakerColor, speakerName, speakingRate } from "../lib/pipeline";
import LevelBars from "./LevelBars";
import useLinePlayer from "../hooks/useLinePlayer";
import LineFitHint from "./LineFitHint";
import ShortcutHint from "./ShortcutHint";

const EDIT_SHORTCUTS = [
  ["Ctrl", "Enter", "save and re-voice"],
  ["Alt", "P", "hear the current dub"],
  ["Esc", "", "cancel"],
];

const LANGUAGE_NAMES = { en: "English", hi: "Hindi", ta: "Tamil", te: "Telugu", es: "Spanish", fr: "French", ja: "Japanese" };

function TimingNotes({ segment }) {
  const notes = [];
  if (segment.needs_regeneration) notes.push("Not voiced yet");
  if (segment.edited) notes.push("Edited");
  if (!segment.edited && (segment.pre_shortened || segment.translation_retries > 0)) notes.push("Shortened to fit");
  if (segment.time_stretched) notes.push("Slightly sped up");
  if (segment.boundary_clamped) notes.push("Trimmed at next line");
  if (!notes.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {notes.map((note) => (
        <span key={note} className={`pp-chip ${note === "Not voiced yet" ? "bg-pasupu-soft" : ""}`}>
          {note}
        </span>
      ))}
    </div>
  );
}

function IconButton({ label, onClick, children, disabled }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="relative flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-ink-muted transition-colors duration-150 hover:bg-sunken hover:text-ink disabled:opacity-40"
      aria-label={label}
      title={label}
    >
      {children}
    </button>
  );
}

/**
 * The finished transcript. With `editable`, lines can be rewritten and re-voiced
 * one at a time without redoing the whole video.
 */
export default function DialogueViewer({
  segments = [],
  sourceLanguage = "en",
  targetLanguage = "Telugu",
  onSeekSegment,
  maxHeight = "max-h-[560px]",
  editable = false,
  jobId,
  version = 0,
  sourceUrl,
  onSaveLine,
  onRegenerate,
  busy = false,
}) {
  const [query, setQuery] = useState("");
  const [speaker, setSpeaker] = useState("all");
  const [copiedId, setCopiedId] = useState(null);
  const [activeId, setActiveId] = useState(null);
  const [editing, setEditing] = useState(null); // { id, text }
  const [saving, setSaving] = useState(false);
  const player = useLinePlayer();
  const rate = useMemo(() => speakingRate(segments), [segments]);

  const speakers = useMemo(() => [...new Set(segments.map((s) => s.speaker_id).filter(Boolean))], [segments]);
  const pending = segments.filter((s) => s.needs_regeneration);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return segments.filter((s) => {
      if (speaker !== "all" && s.speaker_id !== speaker) return false;
      if (!q) return true;
      return [s.original_text, s.translated_text].some((text) => text?.toLowerCase().includes(q));
    });
  }, [segments, speaker, query]);

  if (!segments.length) return null;
  const lang = languageCode(targetLanguage);

  function copy(id, text) {
    navigator.clipboard?.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  }

  function seek(segment) {
    setActiveId(segment.id);
    onSeekSegment?.(segment.start);
  }

  function sources(segment) {
    return { dub: mediaUrl(`/api/dubbing/jobs/${jobId}/segments/${segment.id}/audio?v=${version}`), original: sourceUrl };
  }

  function onEditKey(event, segment) {
    if (event.key === "Escape") setEditing(null);
    else if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      if (editing.text.trim() && !saving && !busy) saveEdit(!event.shiftKey);
    } else if (event.altKey && event.key.toLowerCase() === "p" && !segment.needs_regeneration) {
      event.preventDefault();
      player.toggle("dub", segment, sources(segment));
    }
  }

  async function saveEdit(revoice) {
    if (!editing) return;
    setSaving(true);
    const ok = await onSaveLine(editing.id, editing.text.trim());
    setSaving(false);
    if (!ok) return;
    const id = editing.id;
    setEditing(null);
    if (revoice) onRegenerate?.([id]);
  }

  const languageName = LANGUAGE_NAMES[sourceLanguage] || sourceLanguage?.toUpperCase();

  return (
    <Spotlight className="pp-card space-y-4 p-5 sm:p-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="text-base font-bold">Transcript</h3>
          <p className="pp-hint">
            {segments.length} lines · {languageName} → {targetLanguage} · click a time to jump there
            {editable && " · edit a line to re-voice just that line"}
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

      <AnimatePresence initial={false}>
      {editable && pending.length > 0 && (
        <motion.div key="pending" {...materialize} className="pp-callout pp-callout-note items-center justify-between">
          <p className="min-w-0 flex-1">
            {pending.length} {pending.length === 1 ? "line has" : "lines have"} changed since the video was made.
          </p>
          <button
            type="button"
            onClick={() => onRegenerate?.(pending.map((s) => s.id))}
            disabled={busy}
            className="pp-btn pp-btn-night pp-btn-sm shrink-0"
          >
            {busy ? <LoaderCircle size={14} className="animate-spin" /> : <RefreshCw size={14} />}
            Re-voice {pending.length === 1 ? "it" : `all ${pending.length}`}
          </button>
        </motion.div>
      )}
      </AnimatePresence>

      <ul className={`pp-scroll ${maxHeight} divide-y divide-line overflow-y-auto pr-1`}>
        {visible.length === 0 && <li className="py-8 text-center text-sm text-ink-muted">No lines match your search.</li>}
        {visible.map((segment, index) => {
          const id = segment.id ?? index;
          const active = activeId === segment.id;
          const isEditing = editing?.id === segment.id;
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
                {isEditing ? (
                  <motion.div initial={materialize.initial} animate={materialize.animate} className="space-y-2">
                    <textarea
                      lang={lang}
                      autoFocus
                      value={editing.text}
                      onChange={(event) => setEditing({ ...editing, text: event.target.value })}
                      onKeyDown={(event) => onEditKey(event, segment)}
                      rows={Math.min(4, Math.max(2, Math.ceil(editing.text.length / 55)))}
                      maxLength={2000}
                      className="pp-field resize-y text-[17px] font-medium leading-relaxed"
                      aria-label="Edit line"
                      aria-describedby={`edit-fit-${segment.id}`}
                    />
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
                      <LineFitHint id={`edit-fit-${segment.id}`} text={editing.text} segment={segment} rate={rate} />
                      {segment.machine_translated_text && segment.machine_translated_text !== editing.text.trim() && (
                        <button
                          type="button"
                          onClick={() => setEditing({ ...editing, text: segment.machine_translated_text })}
                          className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 font-medium transition-colors duration-150 hover:bg-sunken hover:text-ink"
                        >
                          <RotateCcw size={12} />
                          Use machine translation
                        </button>
                      )}
                    </div>
                    <ShortcutHint items={EDIT_SHORTCUTS} />
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => saveEdit(true)}
                        disabled={saving || busy || !editing.text.trim()}
                        className="pp-btn pp-btn-night pp-btn-sm"
                      >
                        {saving ? <LoaderCircle size={14} className="animate-spin" /> : <RefreshCw size={14} />}
                        Save and re-voice
                      </button>
                      <button
                        type="button"
                        onClick={() => saveEdit(false)}
                        disabled={saving || !editing.text.trim()}
                        className="pp-btn pp-btn-secondary pp-btn-sm"
                      >
                        Save only
                      </button>
                      <button type="button" onClick={() => setEditing(null)} className="pp-btn pp-btn-secondary pp-btn-sm px-2" aria-label="Cancel edit">
                        <X size={14} />
                      </button>
                    </div>
                  </motion.div>
                ) : (
                  <p lang={lang} className="text-[17px] font-medium leading-relaxed">
                    {segment.translated_text}
                  </p>
                )}
                <p className="text-[13px] leading-snug text-ink-muted">{segment.original_text}</p>
                <TimingNotes segment={segment} />
              </div>
              <div className="flex shrink-0 flex-col gap-1">
                {editable && !segment.needs_regeneration && (
                  <IconButton label="Hear this line" onClick={() => player.toggle("dub", segment, sources(segment))}>
                    {player.playing === `dub:${segment.id}` ? <LevelBars size={14} /> : <Volume2 size={14} />}
                  </IconButton>
                )}
                {editable && sourceUrl && !segment.needs_regeneration && (
                  <IconButton label="Hear the original, then the dub" onClick={() => player.toggle("compare", segment, sources(segment))}>
                    {player.playing === `compare:${segment.id}` ? <LevelBars size={14} /> : <ArrowLeftRight size={14} />}
                  </IconButton>
                )}
                {editable && !isEditing && (
                  <IconButton label="Edit line" disabled={busy} onClick={() => setEditing({ id: segment.id, text: segment.translated_text })}>
                    <Pencil size={14} />
                  </IconButton>
                )}
                <IconButton label="Copy line" onClick={() => copy(id, segment.translated_text)}>
                  <AnimatePresence mode="popLayout" initial={false}>
                    <motion.span key={copiedId === id ? "done" : "copy"} {...iconSwap} className="flex">
                      {copiedId === id ? <Check size={14} className="text-leaf" /> : <Copy size={14} />}
                    </motion.span>
                  </AnimatePresence>
                </IconButton>
              </div>
            </li>
          );
        })}
      </ul>
    </Spotlight>
  );
}
