import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useSpring, useTransform } from "motion/react";
import { formatClock, languageCode, speakerColor, speakerName } from "../lib/pipeline";
import { ease } from "../pasupu/motion";

const TOOLTIP_DELAY_MS = 350;

/**
 * Every dubbed line as a block on one track, coloured by speaker; click to jump there.
 *
 * - The playhead glides on a spring between the video's ~4 Hz time updates
 *   (transform only); seeking backwards jumps instead of sliding back.
 * - Hover or focus a block for its line. The first tooltip waits a beat and
 *   fades in; moving along the track then swaps instantly (tooltip pattern).
 */
export default function Timeline({ segments = [], onSeek, activeTime, language }) {
  const [hovered, setHovered] = useState(null); // { id, warm }
  const delay = useRef(0);
  const progress = useSpring(0, { stiffness: 120, damping: 24, mass: 0.6 });
  const last = useRef(null);
  const playheadX = useTransform(progress, (v) => `${v}%`);

  const duration = segments.length
    ? Math.max(...segments.map((s) => Math.max(Number(s.end) || 0, (Number(s.start) || 0) + (Number(s.output_duration) || 0))), 1)
    : 1;
  const percent = activeTime != null ? Math.min(100, (activeTime / duration) * 100) : null;

  useEffect(() => {
    if (percent == null) return;
    if (last.current == null || percent < last.current || percent - last.current > 15) progress.jump(percent);
    else progress.set(percent);
    last.current = percent;
  }, [percent, progress]);

  useEffect(() => () => clearTimeout(delay.current), []);
  if (!segments.length) return null;

  function show(id) {
    clearTimeout(delay.current);
    if (hovered) setHovered({ id, warm: true }); // already showing: switch instantly
    else delay.current = setTimeout(() => setHovered({ id, warm: false }), TOOLTIP_DELAY_MS);
  }
  function hide() {
    clearTimeout(delay.current);
    setHovered(null);
  }

  const tip = hovered ? segments.find((s) => s.id === hovered.id) : null;
  const tipCenter = tip
    ? Math.min(88, Math.max(12, (((Number(tip.start) || 0) + (Number(tip.output_duration) || (Number(tip.end) || 0) - (Number(tip.start) || 0)) / 2) / duration) * 100))
    : 0;

  return (
    <div className="relative space-y-1.5" onPointerLeave={hide}>
      <AnimatePresence>
        {tip && (
          <motion.div
            key="tip"
            role="tooltip"
            initial={hovered.warm ? false : { opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0, transition: { duration: 0.16, ease: ease.out } }}
            exit={{ opacity: 0, transition: { duration: 0.1, ease: ease.exit } }}
            className="pointer-events-none absolute bottom-full z-10 mb-2 w-max max-w-[min(22rem,80vw)] -translate-x-1/2 rounded-lg bg-night px-3 py-2 text-on-night shadow-pop"
            style={{ left: `${tipCenter}%` }}
          >
            <p className="pp-num text-[11px] text-on-night-muted">
              {formatClock(tip.start)} · {speakerName(tip.speaker_id)}
            </p>
            <p lang={languageCode(language)} className="text-sm leading-snug font-medium">
              {tip.translated_text}
            </p>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="pp-track relative h-10 overflow-hidden rounded-md bg-sunken" role="group" aria-label="Dialogue timeline">
        {segments.map((segment) => {
          const start = Number(segment.start) || 0;
          const length = Number(segment.output_duration) || Math.max(0.2, (Number(segment.end) || start) - start);
          return (
            <button
              key={segment.id}
              type="button"
              onClick={() => onSeek?.(start)}
              onPointerEnter={() => show(segment.id)}
              onFocus={() => setHovered({ id: segment.id, warm: true })}
              onBlur={hide}
              aria-label={`Jump to ${formatClock(start)}, ${speakerName(segment.speaker_id)}: ${segment.translated_text}`}
              className="pp-clip absolute top-1.5 bottom-1.5 min-w-[3px] rounded-sm opacity-85 transition-[opacity,transform] duration-150 hover:scale-y-110 hover:opacity-100 focus-visible:opacity-100"
              style={{
                left: `${(start / duration) * 100}%`,
                width: `${(length / duration) * 100}%`,
                background: speakerColor(segment.speaker_id),
                outline: segment.needs_regeneration ? "2px dashed var(--pp-ink)" : undefined,
              }}
            />
          );
        })}
        {percent != null && (
          // Full-width layer translated by the playhead percentage: transform only.
          <motion.span className="pointer-events-none absolute inset-0" style={{ x: playheadX }} aria-hidden="true">
            <span className="absolute top-0 bottom-0 left-0 w-0.5 bg-ink" />
          </motion.span>
        )}
      </div>
      {/* Ruler: a tick every second, taller every five, like an edit timeline. */}
      <div className="pp-ruler" style={{ "--pp-tick": `${100 / duration}%` }} aria-hidden="true" />
      <div className="pp-num flex justify-between text-[11px] text-ink-muted">
        <span>0:00</span>
        <span>{formatClock(duration)}</span>
      </div>
    </div>
  );
}
