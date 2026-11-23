import { AnimatePresence, motion } from "motion/react";
import { Check } from "lucide-react";
import { ease, iconSwap } from "../pasupu/motion";

const DEFAULT_STEPS = ["Add video", "Dubbing", "Ready"];

/**
 * currentStep is 1-based into `steps` (default: add video, dubbing, ready).
 * When a step completes its number turns into a check and the connector after
 * it fills left to right: a small cue that the job moved forward.
 */
export default function WorkflowStepper({ currentStep, steps: STEPS = DEFAULT_STEPS }) {
  return (
    <ol className="flex items-center gap-2 text-sm" aria-label="Progress">
      {STEPS.map((label, index) => {
        const step = index + 1;
        const done = step < currentStep;
        const active = step === currentStep;
        return (
          <li key={label} className="flex items-center gap-2">
            <span
              className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold transition-colors duration-300 ease-pasupu-out ${
                done ? "bg-night text-pasupu" : active ? "bg-pasupu text-on-pasupu" : "bg-line text-ink-muted"
              }`}
              aria-current={active ? "step" : undefined}
            >
              <AnimatePresence mode="popLayout" initial={false}>
                <motion.span key={done ? "done" : "number"} {...iconSwap} className="flex">
                  {done ? <Check size={13} strokeWidth={3} aria-label="done" /> : step}
                </motion.span>
              </AnimatePresence>
            </span>
            <span className={`hidden transition-colors duration-200 sm:inline ${active ? "font-semibold" : "text-ink-muted"}`}>{label}</span>
            {step < STEPS.length && (
              <span className="relative h-px w-6 overflow-hidden bg-line sm:w-10" aria-hidden="true">
                <motion.span
                  className="absolute inset-0 origin-left bg-ink"
                  initial={false}
                  animate={{ scaleX: done ? 1 : 0 }}
                  transition={{ duration: 0.5, ease: ease.out }}
                />
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
