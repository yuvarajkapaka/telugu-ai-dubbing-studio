import { Languages, Volume2, Sparkles, LoaderCircle, Music, ShieldCheck, Video } from "lucide-react";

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
}) {
  const PRESETS = [
    { label: "Mute Original", value: 0.0 },
    { label: "Subtle (10%)", value: 0.10 },
    { label: "Balanced (15%)", value: 0.15 },
    { label: "Prominent (25%)", value: 0.25 },
  ];

  return (
    <form onSubmit={onSubmit} className="studio-card p-5 space-y-4">
      <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-3">
        <div className="flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#EEF2FF] text-[#3457D5]">
            <Languages size={14} />
          </span>
          <span className="text-xs font-bold uppercase tracking-wider text-[#182230]">
            Dubbing Configuration
          </span>
        </div>
        <span className="text-xs font-semibold text-[#3457D5] bg-[#EEF2FF] px-2 py-0.5 rounded-md border border-[#C7D2FE]">
          Target: Telugu (తెలుగు)
        </span>
      </div>

      {/* Source Language */}
      <div className="space-y-1.5">
        <label className="block text-xs font-semibold text-[#182230]">
          Source Spoken Language
        </label>
        <select
          value={sourceLanguage}
          onChange={(e) => setSourceLanguage(e.target.value)}
          disabled={disabled}
          className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#182230] focus:border-[#3457D5] focus:outline-none focus:ring-1 focus:ring-[#3457D5] transition shadow-sm font-sans"
        >
          <option value="auto">Auto-detect dialogue (Faster-Whisper)</option>
          <option value="en">English (en)</option>
          <option value="hi">Hindi (hi)</option>
          <option value="ta">Tamil (ta)</option>
          <option value="te">Telugu (te)</option>
          <option value="es">Spanish (es)</option>
          <option value="fr">French (fr)</option>
          <option value="ja">Japanese (ja)</option>
        </select>
        <p className="text-[11px] text-[#64748B]">
          Whisper identifies dialogue timing and timestamps for each speaker turn.
        </p>
      </div>

      {/* Background Audio Level with Slider & Presets */}
      <div className="space-y-2 pt-1">
        <div className="flex items-center justify-between">
          <label className="text-xs font-semibold text-[#182230] flex items-center gap-1.5">
            <Volume2 size={13} className="text-[#3457D5]" />
            <span>Background Accompaniment Level</span>
          </label>
          <span className="font-mono text-xs font-bold text-[#3457D5] rounded bg-[#EEF2FF] border border-[#C7D2FE] px-2 py-0.5">
            {Math.round(backgroundLevel * 100)}%
          </span>
        </div>

        <input
          type="range"
          min="0"
          max="0.5"
          step="0.05"
          value={backgroundLevel}
          onChange={(e) => setBackgroundLevel(Number(e.target.value))}
          disabled={disabled}
          className="w-full accent-[#3457D5] cursor-pointer h-1.5 bg-[#E2E8F0] rounded-lg"
        />

        {/* Preset Chips */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 pt-0.5">
          {PRESETS.map((p) => {
            const isSelected = Math.abs(backgroundLevel - p.value) < 0.01;
            return (
              <button
                key={p.label}
                type="button"
                onClick={() => setBackgroundLevel(p.value)}
                disabled={disabled}
                className={`rounded-md border px-2 py-1.5 text-center text-[11px] font-medium transition ${
                  isSelected
                    ? "border-[#3457D5] bg-[#EEF2FF] text-[#3457D5] font-semibold"
                    : "border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B] hover:text-[#182230] hover:bg-white"
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Visual Lip Sync Toggle (Mode A vs Mode B) */}
      <div className={`rounded-lg border p-3.5 space-y-2 transition ${
        enableVisualLipsync
          ? "border-[#3457D5] bg-[#EEF2FF]/50"
          : "border-[#E2E8F0] bg-[#F8FAFC]"
      }`}>
        <div className="flex items-center justify-between">
          <label className="text-xs font-semibold text-[#182230] flex items-center gap-1.5 cursor-pointer" onClick={() => !disabled && setEnableVisualLipsync(!enableVisualLipsync)}>
            <Video size={13} className={enableVisualLipsync ? "text-[#3457D5]" : "text-[#64748B]"} />
            <span>Visual Lip-Sync (Mouth Movement)</span>
          </label>
          <button
            type="button"
            role="switch"
            aria-checked={enableVisualLipsync}
            onClick={() => !disabled && setEnableVisualLipsync(!enableVisualLipsync)}
            disabled={disabled}
            className={`relative inline-flex h-5 w-9 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none ${
              enableVisualLipsync ? "bg-[#3457D5]" : "bg-[#CBD5E1]"
            }`}
          >
            <span
              className={`pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow-lg ring-0 transition duration-200 ease-in-out ${
                enableVisualLipsync ? "translate-x-4" : "translate-x-0"
              }`}
            />
          </button>
        </div>
        <p className="text-[11px] text-[#64748B] leading-relaxed">
          {enableVisualLipsync
            ? "Mode B active: Modifies visible mouth movements matching Telugu speech with GPU-accelerated Wav2Lip synthesis. Automatically preserves non-face scenes (e.g. screen recordings)."
            : "Mode A active: High-speed audio-timeline synchronization with original mouth movements preserved."}
        </p>
      </div>

      {/* Demucs Vocal Separation & Gating Info */}
      <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-3 space-y-1.5 text-xs">
        <div className="flex items-center gap-1.5 text-[#182230] font-semibold text-xs">
          <Music size={13} className="text-[#3457D5]" />
          <span>Demucs 2-Stem Accompaniment Preservation</span>
        </div>
        <p className="text-[11px] text-[#64748B] leading-relaxed">
          Original voice tracks are separated from music and ambient sound. Non-speech audio (laughter, crowd sounds, background effects) is preserved in the final mix.
        </p>
      </div>

      {/* Primary Action Button */}
      <button
        type="submit"
        disabled={!hasVideo || disabled || isRunning}
        className={`w-full flex items-center justify-center gap-2 rounded-lg py-2.5 font-semibold text-sm transition shadow-sm ${
          !hasVideo || disabled || isRunning
            ? "bg-[#F1F5F9] text-[#94A3B8] border border-[#E2E8F0] cursor-not-allowed shadow-none"
            : "bg-[#3457D5] hover:bg-[#2845B2] text-white active:scale-[0.99] cursor-pointer"
        }`}
      >
        {isRunning ? (
          <>
            <LoaderCircle className="animate-spin" size={16} />
            <span>Processing Pipeline...</span>
          </>
        ) : (
          <>
            <Sparkles size={16} />
            <span>Dub into Telugu</span>
          </>
        )}
      </button>
    </form>
  );
}
