import { useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, ArrowRight, Ear, LoaderCircle, Pause, Play, RotateCcw, X } from "lucide-react";
import { mediaUrl } from "../lib/api";
import { changedLines, formatClock, languageCode, lineFit, speakerColor, speakerName, speakingRate } from "../lib/pipeline";
import { materialize, materializeAfter } from "../pasupu/motion";
import { Magnetic, Spotlight } from "../pasupu/interactive";
import LevelBars from "./LevelBars";
import useLinePlayer from "../hooks/useLinePlayer";
import LineFitHint from "./LineFitHint";
import ShortcutHint from "./ShortcutHint";

function VoiceRow({ job, entry, voices, value, onChange, missing, player }) {
  const saved = value ? voices.find((voice) => voice.voice_id === value) : null;
  const sample = { id: `ref-${entry.speaker_id}` };
  const sampleSrc = saved
    ? mediaUrl(`/api/voices/${saved.voice_id}/audio`)
    : mediaUrl(`/api/dubbing/jobs/${job.job_id}/speakers/${entry.speaker_id}/reference`);
  const canPlay = Boolean(saved) || !missing;
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-xl bg-sunken px-3 py-2.5">
      <span
        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full font-display text-sm font-bold text-on-pasupu"
        style={{ background: speakerColor(entry.speaker_id) }}
      >
        {speakerName(entry.speaker_id).replace(/\D/g, "") || "?"}
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">{speakerName(entry.speaker_id)}</p>
        {missing && !saved ? (
          <p className="pp-hint text-kumkum">No clean sample in the video: choose a saved voice.</p>
        ) : (
          <p className="pp-hint">{saved ? `Saved voice: ${saved.name}` : "Voice taken from the video"}</p>
        )}
      </div>
      <button
        type="button"
        disabled={!canPlay}
        onClick={() => player.toggle("dub", sample, { dub: sampleSrc })}
        className="pp-btn pp-btn-secondary pp-btn-sm"
        aria-label={`Play ${speakerName(entry.speaker_id)} voice sample`}
      >
        {player.playing === `dub:${sample.id}` ? <Pause size={13} /> : <Play size={13} />}
        Sample
      </button>
      <select
        value={value || ""}
        onChange={(event) => onChange(entry.speaker_id, event.target.value || null)}
        className="pp-field min-h-9 w-full py-1.5 sm:w-48"
        aria-label={`Voice for ${speakerName(entry.speaker_id)}`}
      >
        <option value="" disabled={missing}>
          {missing ? "Choose a saved voice" : "Voice from this video"}
        </option>
        {voices.map((voice) => (
          <option key={voice.voice_id} value={voice.voice_id}>
            {voice.name}
          </option>
        ))}
      </select>
    </li>
  );
}

const SHORTCUTS = [
  ["Alt", "↑/↓", "previous / next line"],
  ["Alt", "P", "hear the original"],
  ["Ctrl", "Enter", "generate voices"],
];

export default function ScriptReview({ job, voices = [], sourceUrl, onSaveLines, onSetVoices, onApprove, onCancel, onSeek, busy }) {
  const [drafts, setDrafts] = useState(() =>
    Object.fromEntries(job.segments.map((s) => [s.id, { translated_text: s.translated_text, speaker_id: s.speaker_id }])),
  );
  const fieldRefs = useRef({});
  const speakers = useMemo(() => job.speaker_registry || [], [job.speaker_registry]);
  const speakerIds = speakers.map((entry) => entry.speaker_id);
  const overrides = useMemo(() => job.voice_overrides || {}, [job.voice_overrides]);
  const lang = languageCode(job.target_language);
  const rate = useMemo(() => speakingRate(job.segments), [job.segments]);
  const player = useLinePlayer();

  const missingSpeakers = useMemo(() => {
    const used = new Set(Object.values(drafts).map((d) => d.speaker_id));
    return speakers
      .filter((entry) => used.has(entry.speaker_id) && !entry.reference_transcript && !overrides[entry.speaker_id])
      .map((entry) => entry.speaker_id);
  }, [drafts, speakers, overrides]);

  const edits = changedLines(job.segments, drafts);
  const emptyLine = Object.values(drafts).some((d) => !d.translated_text.trim());
  const tooLong = job.segments.filter((s) => lineFit(drafts[s.id].translated_text, s, rate).tooLong).length;
  const canApprove = !busy && !emptyLine && missingSpeakers.length === 0;

  function update(id, patch) {
    setDrafts((current) => ({ ...current, [id]: { ...current[id], ...patch } }));
  }

  async function approve() {
    if (!canApprove) return;
    if (edits.length) {
      const saved = await onSaveLines(edits);
      if (!saved) return;
    }
    onApprove();
  }

  function playOriginal(segment) {
    if (sourceUrl) player.toggle("original", segment, { original: sourceUrl });
  }

  function onLineKey(event, index) {
    const segment = job.segments[index];
    if (event.altKey && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      const next = job.segments[index + (event.key === "ArrowDown" ? 1 : -1)];
      if (next) fieldRefs.current[next.id]?.focus();
    } else if (event.altKey && event.key.toLowerCase() === "p") {
      event.preventDefault();
      playOriginal(segment);
    } else if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      approve();
    }
  }

  return (
    <motion.div {...materialize} className="space-y-6">
      <div className="pp-card flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
        <div>
          <h2 className="text-lg font-bold">Check the {job.target_language} script</h2>
          <p className="text-sm text-ink-muted">
            Nothing has been voiced yet. Fix any line or speaker, then generate the voices. Lines you edit are spoken
            exactly as written.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          <button type="button" onClick={onCancel} disabled={busy} className="pp-btn pp-btn-secondary flex-1 sm:flex-none">
            <X size={15} />
            Cancel job
          </button>
          <Magnetic className="flex-1 sm:flex-none" disabled={!canApprove}>
            <button type="button" onClick={approve} disabled={!canApprove} className="pp-btn pp-btn-primary w-full">
              {busy ? <LoaderCircle size={16} className="animate-spin" /> : null}
              Generate voices
              {!busy && <ArrowRight size={16} />}
            </button>
          </Magnetic>
        </div>
      </div>

      <AnimatePresence initial={false}>
      {(missingSpeakers.length > 0 || emptyLine) && (
        <motion.div key="invalid" {...materialize} role="alert" className="pp-callout pp-callout-danger">
          <AlertTriangle size={18} className="mt-0.5 shrink-0" />
          <p>
            {emptyLine
              ? "Every line needs some text before voices can be generated."
              : `Choose a saved voice for ${missingSpeakers.map(speakerName).join(", ")}, or move their lines to another speaker.`}
          </p>
        </motion.div>
      )}
      </AnimatePresence>

      <motion.div {...materializeAfter(0.08)} className="grid items-start gap-6 lg:grid-cols-12">
        <Spotlight as="section" className="pp-card min-w-0 space-y-3 p-5 sm:p-6 lg:col-span-8" aria-labelledby="review-lines">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <h3 id="review-lines" className="text-base font-bold">
              Lines
            </h3>
            <p className="pp-hint pp-num">
              {job.segments.length} lines{edits.length ? ` · ${edits.length} changed` : ""}
              {tooLong ? <span className="font-semibold text-kumkum"> · {tooLong} probably too long</span> : null}
            </p>
          </div>
          <ShortcutHint items={SHORTCUTS} />
          <ul className="divide-y divide-line">
            {job.segments.map((segment, index) => {
              const draft = drafts[segment.id];
              const changed = edits.some((edit) => edit.id === segment.id);
              const machine = segment.machine_translated_text;
              const canRestoreMachine = machine && machine !== draft.translated_text.trim();
              const hintId = `fit-${segment.id}`;
              return (
                <li key={segment.id} className="flex gap-3 py-3">
                  <div className="flex shrink-0 flex-col items-start gap-1">
                    <button
                      type="button"
                      onClick={() => onSeek?.(segment.start)}
                      className="pp-timecode-btn group h-fit"
                      title="Play the video from here"
                    >
                      <Play size={10} className="fill-current opacity-60 group-hover:opacity-100" />
                      {formatClock(segment.start)}
                    </button>
                    {sourceUrl && (
                      <button
                        type="button"
                        onClick={() => playOriginal(segment)}
                        className="flex h-7 w-7 items-center justify-center rounded-md text-ink-muted transition-colors duration-150 hover:bg-sunken hover:text-ink"
                        aria-label={`Hear the original line at ${formatClock(segment.start)}`}
                        title="Hear the original line (Alt+P)"
                      >
                        {player.playing === `original:${segment.id}` ? <LevelBars size={14} /> : <Ear size={14} />}
                      </button>
                    )}
                  </div>
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2 text-xs font-medium text-ink-muted">
                      <span className="h-2 w-2 rounded-full" style={{ background: speakerColor(draft.speaker_id) }} />
                      {speakerIds.length > 1 ? (
                        <select
                          value={draft.speaker_id || ""}
                          onChange={(event) => update(segment.id, { speaker_id: event.target.value })}
                          className="rounded-md bg-transparent py-0.5 pr-1 text-xs font-medium text-ink-muted hover:text-ink"
                          aria-label={`Speaker for line at ${formatClock(segment.start)}`}
                        >
                          {speakerIds.map((id) => (
                            <option key={id} value={id}>
                              {speakerName(id)}
                            </option>
                          ))}
                        </select>
                      ) : (
                        speakerName(draft.speaker_id)
                      )}
                      <span aria-hidden="true">·</span>
                      <LineFitHint id={hintId} text={draft.translated_text} segment={segment} rate={rate} />
                      {changed && <span className="pp-chip">Edited</span>}
                    </div>
                    <textarea
                      ref={(element) => {
                        fieldRefs.current[segment.id] = element;
                      }}
                      lang={lang}
                      value={draft.translated_text}
                      onChange={(event) => update(segment.id, { translated_text: event.target.value })}
                      onKeyDown={(event) => onLineKey(event, index)}
                      rows={Math.min(4, Math.max(1, Math.ceil(draft.translated_text.length / 60)))}
                      maxLength={2000}
                      className="pp-field resize-y text-[17px] font-medium leading-relaxed"
                      aria-label={`${job.target_language} line at ${formatClock(segment.start)}`}
                      aria-describedby={hintId}
                    />
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <p className="min-w-0 flex-1 text-[13px] leading-snug text-ink-muted">{segment.original_text}</p>
                      {(changed || canRestoreMachine) && (
                        <button
                          type="button"
                          onClick={() =>
                            update(segment.id, changed
                              ? { translated_text: segment.translated_text, speaker_id: segment.speaker_id }
                              : { translated_text: machine })
                          }
                          className="inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium text-ink-muted transition-colors duration-150 hover:bg-sunken hover:text-ink"
                        >
                          <RotateCcw size={12} />
                          {changed ? "Undo changes" : "Use machine translation"}
                        </button>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </Spotlight>

        <Spotlight as="aside" className="pp-card min-w-0 space-y-3 p-5 sm:p-6 lg:col-span-4" aria-labelledby="review-voices">
          <div>
            <h3 id="review-voices" className="text-base font-bold">
              Voices
            </h3>
            <p className="pp-hint">Keep each speaker's own voice, or use one you saved earlier.</p>
          </div>
          <ul className="space-y-2">
            {speakers.map((entry) => (
              <VoiceRow
                key={entry.speaker_id}
                job={job}
                entry={entry}
                voices={voices}
                value={overrides[entry.speaker_id]}
                missing={!entry.reference_transcript}
                onChange={(speaker, voiceId) => onSetVoices({ [speaker]: voiceId })}
                player={player}
              />
            ))}
          </ul>
          {voices.length === 0 && <p className="pp-hint">Save a voice from a finished video to reuse it here.</p>}
        </Spotlight>
      </motion.div>
    </motion.div>
  );
}
