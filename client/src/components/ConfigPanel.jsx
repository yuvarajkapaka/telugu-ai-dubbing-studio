import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, LoaderCircle } from "lucide-react";
import { crossfade, iconSwap, slide } from "../pasupu/motion";
import { Magnetic } from "../pasupu/interactive";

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

const VOICE_ENGINES = [
  { label: "Clear voice", value: "native" },
  { label: "Direct clone", value: "indicf5" },
];

// Target languages with a native voice; the rest always use the direct clone.
const NATIVE_LANGUAGES = ["Telugu", "Hindi", "Tamil", "Kannada", "Malayalam", "Marathi", "Bengali", "Gujarati"];

export default function ConfigPanel({
  voiceEngine = "native",
  setVoiceEngine = () => {},
  sourceLanguage,
  setSourceLanguage,
  targetLanguage,
  setTargetLanguage,
  targetLanguages = ["Telugu"],
  reviewFirst,
  setReviewFirst,
  uploadProgress,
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

      <div className="space-y-1.5">
        <label htmlFor="target-language" className="pp-label">
          Dub into
        </label>
        <select
          id="target-language"
          value={targetLanguage}
          onChange={(event) => setTargetLanguage(event.target.value)}
          disabled={disabled}
          className="pp-field cursor-pointer"
        >
          {targetLanguages.map((language) => (
            <option key={language} value={language}>
              {language}
            </option>
          ))}
        </select>
      </div>

      <fieldset className="space-y-1.5">
        <legend className="pp-label mb-1.5">Voice</legend>
        <div className="pp-segmented" role="radiogroup" aria-label="Voice engine">
          {VOICE_ENGINES.map((engine) => {
            const selected = voiceEngine === engine.value;
            return (
              <button
                key={engine.value}
                type="button"
                role="radio"
                aria-checked={selected}
                disabled={disabled}
                onClick={() => setVoiceEngine(engine.value)}
              >
                {selected && <motion.span layoutId="voice-engine" transition={slide} className="pp-segmented-pill" />}
                <span>{engine.label}</span>
              </button>
            );
          })}
        </div>
        <p className="pp-hint">
          {!NATIVE_LANGUAGES.includes(targetLanguage)
            ? `${targetLanguage} has no native voice yet, so the direct clone is used.`
            : voiceEngine === "native"
              ? `A native ${targetLanguage} voice speaks each line, then it is shifted toward the original speaker's voice. Clearest words; needs internet.`
              : "Copies the original speaker's voice directly. Closest match, but long lines can come out garbled."}
        </p>
      </fieldset>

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
            ? `Only the ${targetLanguage} voices will be heard.`
            : `The original voices are removed and the music is kept underneath the ${targetLanguage} dialogue.`}
        </p>
      </fieldset>

      <div className="flex items-start justify-between gap-4 rounded-xl bg-sunken/70 p-3.5">
        <div className="space-y-0.5">
          <label htmlFor="lipsync" className="pp-label cursor-pointer">
            Match lip movements
          </label>
          <p className="pp-hint">
            Experimental: redraws mouths to fit the {targetLanguage} speech, but they can look blurry or
            distorted. Adds about 30 seconds.
          </p>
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

      <div className="flex items-start justify-between gap-4 rounded-xl bg-sunken/70 p-3.5">
        <div className="space-y-0.5">
          <label htmlFor="review-first" className="pp-label cursor-pointer">
            Review the script first
          </label>
          <p className="pp-hint">Pause after translation so you can fix lines and pick voices before anything is voiced.</p>
        </div>
        <button
          id="review-first"
          type="button"
          role="switch"
          aria-checked={reviewFirst}
          disabled={disabled}
          onClick={() => setReviewFirst(!reviewFirst)}
          className="pp-switch"
        />
      </div>

      <div className="space-y-2">
        <Magnetic className="w-full" strength={4} disabled={blocked}>
        <button type="submit" disabled={blocked} className="pp-btn pp-btn-primary group w-full py-3 text-[15px]">
          <AnimatePresence mode="popLayout" initial={false}>
            {uploadProgress != null ? (
              <motion.span key="uploading" {...iconSwap} className="pp-num inline-flex items-center gap-2">
                <LoaderCircle size={17} className="animate-spin" />
                Uploading {Math.round(uploadProgress * 100)}%
              </motion.span>
            ) : isRunning ? (
              <motion.span key="running" {...iconSwap} className="inline-flex items-center gap-2">
                <LoaderCircle size={17} className="animate-spin" />
                Dubbing…
              </motion.span>
            ) : (
              <motion.span key="idle" {...iconSwap} className="inline-flex items-center gap-2">
                Dub into {targetLanguage}
                <ArrowRight
                  size={17}
                  className="transition-transform duration-200 ease-pasupu-out group-enabled:group-hover:translate-x-1"
                />
              </motion.span>
            )}
          </AnimatePresence>
        </button>
        </Magnetic>
        <AnimatePresence initial={false}>
        {uploadProgress != null && (
          <motion.div
            key="upload"
            {...crossfade}
            className="pp-progress"
            role="progressbar"
            aria-valuenow={Math.round(uploadProgress * 100)}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Upload progress"
            data-active="true"
          >
            <span style={{ "--pp-value": Math.max(0.02, uploadProgress) }} />
          </motion.div>
        )}
        </AnimatePresence>
        {blockedReason && !isRunning && uploadProgress == null && <p className="pp-hint text-center">{blockedReason}</p>}
      </div>
    </form>
  );
}
