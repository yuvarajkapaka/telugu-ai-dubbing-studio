import { useEffect, useRef } from "react";
import { useReducedMotion } from "motion/react";
import { Pause } from "lucide-react";
import { subscribeVoiceLevel } from "../lib/voiceLevel";

const SHAPE = [0.55, 1, 0.75]; // middle bar leads, like a voice meter

/**
 * Shown on the button of the line that is playing: three bars that follow the
 * actual loudness of the audio (not a canned loop), so you can see what's
 * sounding. Writes transforms directly, no re-renders. Reduced motion, or a
 * load without metering, gets the plain pause icon.
 */
export default function LevelBars({ size = 14 }) {
  const reduce = useReducedMotion();
  const bars = useRef([]);
  useEffect(() => {
    if (reduce) return undefined;
    return subscribeVoiceLevel((level) => {
      bars.current.forEach((bar, i) => {
        if (bar) bar.style.transform = `scaleY(${0.18 + 0.82 * Math.min(1, level * SHAPE[i] * 1.6)})`;
      });
    });
  }, [reduce]);
  if (reduce) return <Pause size={size} />;
  return (
    <span className="flex items-center justify-center gap-[2px]" style={{ width: size, height: size }} aria-hidden="true">
      {SHAPE.map((_, i) => (
        <span
          key={i}
          ref={(el) => {
            bars.current[i] = el;
          }}
          className="block w-[3px] rounded-full bg-current transition-transform duration-75 ease-linear"
          style={{ height: "100%", transform: "scaleY(0.18)", transformOrigin: "center" }}
        />
      ))}
    </span>
  );
}
