import { useEffect } from "react";
import { AnimatePresence, motion } from "motion/react";
import { X } from "lucide-react";
import { dialog, overlay } from "../pasupu/motion";

const STEPS = [
  { title: "Separate", body: "Voices are split from the music and background sound.", model: "Demucs" },
  { title: "Listen", body: "Speech is transcribed with timestamps, and each speaker is identified.", model: "Faster-Whisper · pyannote" },
  { title: "Translate", body: "Every line is translated into natural spoken Telugu, sized to fit its time slot.", model: "Groq LLM" },
  { title: "Speak", body: "Each line is voiced in Telugu, cloned from that speaker's own voice.", model: "IndicF5" },
  { title: "Lip-sync", body: "Optionally, mouths are redrawn to match the new speech.", model: "Wav2Lip + GPEN" },
];

export default function SettingsModal({ isOpen, onClose, apiHealth, apiUrl }) {
  useEffect(() => {
    if (!isOpen) return undefined;
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  const online = apiHealth === "healthy";
  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          key="about"
          {...overlay}
          className="fixed inset-0 z-50 flex items-end justify-center bg-night/70 p-0 sm:items-center sm:p-4"
          onClick={onClose}
          role="presentation"
        >
          <motion.div
            {...dialog}
            role="dialog"
            aria-modal="true"
            aria-labelledby="about-title"
            onClick={(event) => event.stopPropagation()}
            className="pp-scroll max-h-[90vh] w-full max-w-lg origin-bottom overflow-y-auto rounded-t-2xl bg-surface p-6 shadow-pop sm:origin-center sm:rounded-2xl"
          >
            <div className="mb-5 flex items-start justify-between gap-4">
              <div>
                <h2 id="about-title" className="text-xl font-bold">
                  How it works
                </h2>
                <p className="text-sm text-ink-muted">Five AI models run one after another on the GPU.</p>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="rounded-md p-1.5 text-ink-muted transition-colors duration-150 hover:bg-sunken hover:text-ink"
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <ol className="space-y-4">
              {STEPS.map((step, index) => (
                <li key={step.title} className="flex gap-3">
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-pasupu text-sm font-bold text-on-pasupu">
                    {index + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm font-semibold">
                      {step.title} <span className="font-normal text-ink-muted">· {step.model}</span>
                    </p>
                    <p className="text-sm text-ink-muted">{step.body}</p>
                  </div>
                </li>
              ))}
            </ol>

            <div className="mt-6 flex items-center justify-between gap-3 rounded-xl bg-sunken px-4 py-3 text-sm">
              <span className="pp-num min-w-0 truncate text-xs text-ink-muted" title={apiUrl}>
                {apiUrl}
              </span>
              <span className={`pp-status ${online ? "pp-status-ok" : "pp-status-bad"}`}>
                {online ? "Server online" : "Server offline"}
              </span>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
