import { Check } from "lucide-react";

const DEFAULT_STEPS = ["Add video", "Dubbing", "Ready"];

/** currentStep is 1-based into `steps` (default: add video, dubbing, ready). */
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
              className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                done ? "bg-night text-pasupu" : active ? "bg-pasupu text-on-pasupu" : "bg-line text-ink-muted"
              }`}
              aria-current={active ? "step" : undefined}
            >
              {done ? <Check size={13} strokeWidth={3} /> : step}
            </span>
            <span className={`hidden sm:inline ${active ? "font-semibold" : "text-ink-muted"}`}>{label}</span>
            {step < STEPS.length && <span className="h-px w-6 bg-line sm:w-10" aria-hidden="true" />}
          </li>
        );
      })}
    </ol>
  );
}
