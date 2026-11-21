import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, LoaderCircle } from "lucide-react";
import { iconSwap, slide } from "../pasupu/motion";

const LANGUAGES = [
  { value: "auto", label: "Detect automatically" },
  { value: "en", label: "English" },
  { value: "hi", label: "Hindi" },
  { value: "ta", label: "Tamil" },
  { value: "es", label: "Spanish" },
  { value: "fr", label: "French" },
  { value: "ja", label: "Japanese" },
];

const MUSIC_LEVELS = [
  { label: "Off", value: 0 },
  { label: "Low", value: 0.1 },
  { label: "Medium", value: 0.15 },
  { label: "High", value: 0.25 },
];

export default function ConfigPanel({
  sourceLanguage,
  setSourceLanguage,
  backgroundLevel,
  setBackgroundLevel,
  enableVisualLipsync,
  setEnableVisualLipsync,
  onSubmit,
  disabled,
  isRunning,
  hasVideo,
  apiOffline,
}) {
  const blocked = !hasVideo || disabled || isRunning || apiOffline;
  const blockedReason = apiOffline
    ? "The dubbing server is offline. Start the backend to continue."
    : !hasVideo
      ? "Add a video to get started."
      : null;

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <div className="space-y-1.5">
        <label htmlFor="source-language" className="pp-label">
          Spoken language in the video
        </label>
        <select
          id="source-language"
          value={sourceLanguage}
          onChange={(event) => setSourceLanguage(event.target.value)}
          disabled={disabled}
          className="pp-field cursor-pointer"
        >
          {LANGUAGES.map((language) => (
            <option key={language.value} value={language.value}>
              {language.label}
            </option>
          ))}
        </select>
      </div>

      <fieldset className="space-y-1.5">
        <legend className="pp-label mb-1.5">Background music and sound</legend>
        <div className="pp-segmented" role="radiogroup" aria-label="Background music level">
          {MUSIC_LEVELS.map((level) => {
            const selected = Math.abs(backgroundLevel - level.value) < 0.01;
            return (
              <button
                key={level.label}
                type="button"
                role="radio"
                aria-checked={selected}
                disabled={disabled}
                onClick={() => setBackgroundLevel(level.value)}
              >
                {selected && <motion.span layoutId="music-level" transition={slide} className="pp-segmented-pill" />}
                <span>{level.label}</span>
              </button>
            );
          })}
        </div>
        <p className="pp-hint">
          {backgroundLevel === 0
            ? "Only the Telugu voices will be heard."
            : "The original voices are removed and the music is kept underneath the Telugu dialogue."}
        </p>
      </fieldset>

      <div className="flex items-start justify-between gap-4 rounded-xl bg-sunken/70 p-3.5">
        <div className="space-y-0.5">
          <label htmlFor="lipsync" className="pp-label cursor-pointer">
            Match lip movements
          </label>
          <p className="pp-hint">Redraws mouths to fit the Telugu speech. Adds about 30 seconds.</p>
        </div>
        <button
          id="lipsync"
          type="button"
          role="switch"
          aria-checked={enableVisualLipsync}
          disabled={disabled}
          onClick={() => setEnableVisualLipsync(!enableVisualLipsync)}
          className="pp-switch"
        />
      </div>

      <div className="space-y-2">
        <button type="submit" disabled={blocked} className="pp-btn pp-btn-primary group w-full py-3 text-[15px]">
          <AnimatePresence mode="popLayout" initial={false}>
            {isRunning ? (
              <motion.span key="running" {...iconSwap} className="inline-flex items-center gap-2">
                <LoaderCircle size={17} className="animate-spin" />
                Dubbing…
              </motion.span>
            ) : (
              <motion.span key="idle" {...iconSwap} className="inline-flex items-center gap-2">
                Dub into Telugu
                <ArrowRight
                  size={17}
                  className="transition-transform duration-200 ease-pasupu-out group-enabled:group-hover:translate-x-1"
                />
              </motion.span>
            )}
          </AnimatePresence>
        </button>
        {blockedReason && !isRunning && <p className="pp-hint text-center">{blockedReason}</p>}
      </div>
    </form>
  );
}
