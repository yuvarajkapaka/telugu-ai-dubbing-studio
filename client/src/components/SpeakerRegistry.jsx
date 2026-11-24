import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { materialize } from "../pasupu/motion";
import { Bookmark, Check, LoaderCircle, Pause, Play } from "lucide-react";
import { mediaUrl } from "../lib/api";
import { speakerColor, speakerName } from "../lib/pipeline";

function SaveVoiceForm({ defaultName, onSave, onDone }) {
  const [name, setName] = useState(defaultName);
  const [saving, setSaving] = useState(false);
  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    const ok = await onSave(name.trim());
    setSaving(false);
    if (ok) onDone(true);
  }
  return (
    <form onSubmit={submit} className="mt-2 flex w-full gap-2">
      <input
        value={name}
        onChange={(event) => setName(event.target.value)}
        maxLength={60}
        autoFocus
        className="pp-field min-h-9 flex-1 py-1.5"
        aria-label="Name for the saved voice"
      />
      <button type="submit" disabled={saving || !name.trim()} className="pp-btn pp-btn-night pp-btn-sm">
        {saving ? <LoaderCircle size={14} className="animate-spin" /> : null}
        Save
      </button>
      <button type="button" onClick={() => onDone(false)} className="pp-btn pp-btn-secondary pp-btn-sm">
        Cancel
      </button>
    </form>
  );
}

const BASE_VOICES = [
  { value: "auto", label: "Auto" },
  { value: "male", label: "Male" },
  { value: "female", label: "Female" },
];

export default function SpeakerRegistry({ job, speakerRegistry = [], voices = [], onSaveVoice, onSetBaseVoice }) {
  const [saving, setSaving] = useState(null);
  const [saved, setSaved] = useState({});
  const [playing, setPlaying] = useState(null);
  const [audio] = useState(() => (typeof Audio === "undefined" ? null : new Audio()));
  if (!speakerRegistry.length) return null;

  function toggle(entry) {
    if (!audio || !job) return;
    if (playing === entry.speaker_id) {
      audio.pause();
      setPlaying(null);
      return;
    }
    const override = job.voice_overrides?.[entry.speaker_id];
    audio.src = override
      ? mediaUrl(`/api/voices/${override}/audio`)
      : mediaUrl(`/api/dubbing/jobs/${job.job_id}/speakers/${entry.speaker_id}/reference`);
    audio.onended = () => setPlaying(null);
    audio.play().then(() => setPlaying(entry.speaker_id)).catch(() => setPlaying(null));
  }

  return (
    <div className="pp-card space-y-3 p-5 sm:p-6">
      <div>
        <h3 className="text-base font-bold">Voices</h3>
        <p className="pp-hint">Each speaker is re-voiced using a sample of their own voice. Save one to reuse it in later videos.</p>
      </div>
      <ul className="space-y-2">
        {speakerRegistry.map((entry, index) => {
          const lowQuality = /low|insufficient|brief|short/i.test(entry.reference_quality || "");
          const override = voices.find((voice) => voice.voice_id === job?.voice_overrides?.[entry.speaker_id]);
          const hasSample = Boolean(entry.reference_transcript) || Boolean(override);
          const count = entry.segment_count ?? entry.turn_count ?? 0;
          return (
            <li key={entry.speaker_id || index} className="flex flex-wrap items-center gap-3 rounded-xl bg-sunken px-3 py-2.5">
              <span
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full font-display text-sm font-bold text-on-pasupu"
                style={{ background: speakerColor(entry.speaker_id) }}
              >
                {speakerName(entry.speaker_id).replace(/\D/g, "") || index + 1}
              </span>
              {/* min width: in the narrow side column the voice picker wraps below instead of squeezing this */}
              <div className="min-w-[10rem] flex-1">
                <p className="text-sm font-semibold">{speakerName(entry.speaker_id)}</p>
                <p className="pp-hint">
                  {count} {count === 1 ? "line" : "lines"}
                  {override ? ` · saved voice: ${override.name}` : lowQuality ? " · short voice sample, similarity may vary" : ""}
                </p>
              </div>
              {job?.voice_engine === "native" && (
                <label className="flex items-center gap-1.5 text-xs text-ink-muted">
                  <span className="sr-only">Base voice for {speakerName(entry.speaker_id)}</span>
                  <select
                    value={entry.base_voice || "auto"}
                    disabled={!onSetBaseVoice}
                    onChange={(event) => onSetBaseVoice?.(entry.speaker_id, event.target.value)}
                    className="pp-field min-h-8 cursor-pointer py-1 text-xs"
                    title="Which native voice this speaker's lines start from"
                  >
                    {BASE_VOICES.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.value === "auto" && entry.base_voice_used
                          ? `Auto (${entry.base_voice_used})`
                          : option.label}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {job && hasSample && (
                <button type="button" onClick={() => toggle(entry)} className="rounded-md p-1.5 text-ink-muted hover:bg-line hover:text-ink" aria-label={`Play ${speakerName(entry.speaker_id)} voice sample`}>
                  {playing === entry.speaker_id ? <Pause size={15} /> : <Play size={15} />}
                </button>
              )}
              {onSaveVoice && entry.reference_transcript && !override && (
                saved[entry.speaker_id] ? (
                  <span className="flex items-center gap-1 text-xs font-medium text-leaf">
                    <Check size={14} /> Saved
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => setSaving(entry.speaker_id)}
                    className="rounded-md p-1.5 text-ink-muted hover:bg-line hover:text-ink"
                    aria-label={`Save ${speakerName(entry.speaker_id)} voice for later`}
                    title="Save this voice"
                  >
                    <Bookmark size={15} />
                  </button>
                )
              )}
              <AnimatePresence initial={false}>
              {saving === entry.speaker_id && (
                <motion.div key="save" {...materialize} className="w-full">
                <SaveVoiceForm
                  defaultName={`${job?.video_name ? job.video_name.replace(/\.[^.]+$/, "") + " · " : ""}${speakerName(entry.speaker_id)}`.slice(0, 60)}
                  onSave={(name) => onSaveVoice(entry.speaker_id, name)}
                  onDone={(ok) => {
                    setSaving(null);
                    if (ok) setSaved((current) => ({ ...current, [entry.speaker_id]: true }));
                  }}
                />
                </motion.div>
              )}
              </AnimatePresence>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
