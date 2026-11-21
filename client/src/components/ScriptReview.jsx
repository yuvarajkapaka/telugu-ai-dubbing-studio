import { useMemo, useState } from "react";
import { motion } from "motion/react";
import { AlertTriangle, ArrowRight, LoaderCircle, Pause, Play, X } from "lucide-react";
import { mediaUrl } from "../lib/api";
import { changedLines, formatClock, languageCode, speakerColor, speakerName } from "../lib/pipeline";
import { materialize } from "../pasupu/motion";

/** One shared <audio> so starting a sample stops the previous one. */
function useSamplePlayer() {
  const [playing, setPlaying] = useState(null);
  const [audio] = useState(() => (typeof Audio === "undefined" ? null : new Audio()));
  function toggle(id, src) {
    if (!audio) return;
    if (playing === id) {
      audio.pause();
      setPlaying(null);
      return;
    }
    audio.src = src;
    audio.onended = () => setPlaying(null);
    audio.play().then(() => setPlaying(id)).catch(() => setPlaying(null));
  }
  return { playing, toggle };
}

function VoiceRow({ job, entry, voices, value, onChange, missing, player }) {
  const sampleId = `ref-${entry.speaker_id}`;
  const saved = value ? voices.find((voice) => voice.voice_id === value) : null;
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
        onClick={() => player.toggle(sampleId, sampleSrc)}
        className="pp-btn pp-btn-secondary pp-btn-sm"
        aria-label={`Play ${speakerName(entry.speaker_id)} voice sample`}
      >
        {player.playing === sampleId ? <Pause size={13} /> : <Play size={13} />}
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

export default function ScriptReview({ job, voices = [], onSaveLines, onSetVoices, onApprove, onCancel, onSeek, busy }) {
  const [drafts, setDrafts] = useState(() =>
    Object.fromEntries(job.segments.map((s) => [s.id, { translated_text: s.translated_text, speaker_id: s.speaker_id }])),
  );
  const speakers = useMemo(() => job.speaker_registry || [], [job.speaker_registry]);
  const speakerIds = speakers.map((entry) => entry.speaker_id);
  const overrides = useMemo(() => job.voice_overrides || {}, [job.voice_overrides]);
  const lang = languageCode(job.target_language);
  const player = useSamplePlayer();

  const missingSpeakers = useMemo(() => {
    const used = new Set(Object.values(drafts).map((d) => d.speaker_id));
    return speakers
      .filter((entry) => used.has(entry.speaker_id) && !entry.reference_transcript && !overrides[entry.speaker_id])
      .map((entry) => entry.speaker_id);
  }, [drafts, speakers, overrides]);

  const edits = changedLines(job.segments, drafts);
  const emptyLine = Object.values(drafts).some((d) => !d.translated_text.trim());

  function update(id, patch) {
    setDrafts((current) => ({ ...current, [id]: { ...current[id], ...patch } }));
  }

  async function approve() {
    if (edits.length) {
      const saved = await onSaveLines(edits);
      if (!saved) return;
    }
    onApprove();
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
          <button
            type="button"
            onClick={approve}
            disabled={busy || emptyLine || missingSpeakers.length > 0}
            className="pp-btn pp-btn-primary flex-1 sm:flex-none"
          >
            {busy ? <LoaderCircle size={16} className="animate-spin" /> : null}
            Generate voices
            {!busy && <ArrowRight size={16} />}
          </button>
        </div>
      </div>

      {(missingSpeakers.length > 0 || emptyLine) && (
        <div role="alert" className="pp-callout pp-callout-danger">
          <AlertTriangle size={18} className="mt-0.5 shrink-0" />
          <p>
            {emptyLine
              ? "Every line needs some text before voices can be generated."
              : `Choose a saved voice for ${missingSpeakers.map(speakerName).join(", ")}, or move their lines to another speaker.`}
          </p>
        </div>
      )}

      <div className="grid items-start gap-6 lg:grid-cols-12">
        <section className="pp-card min-w-0 space-y-3 p-5 sm:p-6 lg:col-span-8" aria-labelledby="review-lines">
          <div className="flex items-baseline justify-between gap-3">
            <h3 id="review-lines" className="text-base font-bold">
              Lines
            </h3>
            <p className="pp-hint pp-num">
              {job.segments.length} lines{edits.length ? ` · ${edits.length} changed` : ""}
            </p>
          </div>
          <ul className="divide-y divide-line">
            {job.segments.map((segment) => {
              const draft = drafts[segment.id];
              const changed = edits.some((edit) => edit.id === segment.id);
              return (
                <li key={segment.id} className="flex gap-3 py-3">
                  <button
                    type="button"
                    onClick={() => onSeek?.(segment.start)}
                    className="pp-timecode-btn group h-fit shrink-0"
                    title="Play the original from here"
                  >
                    <Play size={10} className="fill-current opacity-60 group-hover:opacity-100" />
                    {formatClock(segment.start)}
                  </button>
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
                      <span className="pp-num">· {Number(segment.slot_duration || segment.end - segment.start).toFixed(1)}s slot</span>
                      {changed && <span className="pp-chip">Edited</span>}
                    </div>
                    <textarea
                      lang={lang}
                      value={draft.translated_text}
                      onChange={(event) => update(segment.id, { translated_text: event.target.value })}
                      rows={Math.min(4, Math.max(1, Math.ceil(draft.translated_text.length / 60)))}
                      maxLength={2000}
                      className="pp-field resize-y text-[17px] font-medium leading-relaxed"
                      aria-label={`${job.target_language} line at ${formatClock(segment.start)}`}
                    />
                    <p className="text-[13px] leading-snug text-ink-muted">{segment.original_text}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>

        <aside className="pp-card min-w-0 space-y-3 p-5 sm:p-6 lg:col-span-4" aria-labelledby="review-voices">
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
          {voices.length === 0 && (
            <p className="pp-hint">Save a voice from a finished video to reuse it here.</p>
          )}
        </aside>
      </div>
    </motion.div>
  );
}
