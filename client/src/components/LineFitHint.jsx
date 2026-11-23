import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle } from "lucide-react";
import { iconSwap } from "../pasupu/motion";
import { lineFit } from "../lib/pipeline";

/**
 * "2.1s / 2.4s slot", turning into a warning when the text will not fit.
 * aria-live so a screen reader hears the warning appear while typing.
 */
export default function LineFitHint({ text, segment, rate, id }) {
  const { seconds, slot, tooLong } = lineFit(text, segment, rate);
  if (!slot) return null;
  return (
    <span
      id={id}
      aria-live="polite"
      className={`pp-num inline-flex items-center gap-1 transition-colors duration-200 ${tooLong ? "font-semibold text-kumkum" : ""}`}
      title={tooLong ? "Shorten this line, or it will be rushed or cut to fit" : "Estimated speaking time"}
    >
      <AnimatePresence initial={false}>
        {tooLong && (
          <motion.span key="warn" {...iconSwap} className="flex" aria-hidden="true">
            <AlertTriangle size={12} />
          </motion.span>
        )}
      </AnimatePresence>
      ~{seconds.toFixed(1)}s / {slot.toFixed(1)}s slot
      {tooLong && <span className="sr-only">: probably too long for its slot</span>}
    </span>
  );
}
