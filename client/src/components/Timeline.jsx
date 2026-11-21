import { formatClock, speakerColor, speakerName } from "../lib/pipeline";

/** Every dubbed line as a block on one track, coloured by speaker; click to jump there. */
export default function Timeline({ segments = [], onSeek, activeTime }) {
  if (!segments.length) return null;
  const duration = Math.max(
    ...segments.map((s) => Math.max(Number(s.end) || 0, (Number(s.start) || 0) + (Number(s.output_duration) || 0))),
    1,
  );
  const playhead = activeTime != null ? Math.min(100, (activeTime / duration) * 100) : null;
  return (
    <div className="space-y-1.5">
      <div className="relative h-8 overflow-hidden rounded-md bg-sunken" role="group" aria-label="Dialogue timeline">
        {segments.map((segment) => {
          const start = Number(segment.start) || 0;
          const length = Number(segment.output_duration) || Math.max(0.2, (Number(segment.end) || start) - start);
          return (
            <button
              key={segment.id}
              type="button"
              onClick={() => onSeek?.(start)}
              title={`${formatClock(start)} · ${speakerName(segment.speaker_id)}: ${segment.translated_text}`}
              aria-label={`Jump to ${formatClock(start)}, ${speakerName(segment.speaker_id)}`}
              className="absolute top-1 bottom-1 min-w-[3px] rounded-sm opacity-85 transition-[opacity,transform] duration-150 hover:scale-y-110 hover:opacity-100 focus-visible:opacity-100"
              style={{
                left: `${(start / duration) * 100}%`,
                width: `${(length / duration) * 100}%`,
                background: speakerColor(segment.speaker_id),
                outline: segment.needs_regeneration ? "2px dashed var(--pp-ink)" : undefined,
              }}
            />
          );
        })}
        {playhead != null && (
          <span className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-ink" style={{ left: `${playhead}%` }} aria-hidden="true" />
        )}
      </div>
      <div className="pp-num flex justify-between text-[11px] text-ink-muted">
        <span>0:00</span>
        <span>{formatClock(duration)}</span>
      </div>
    </div>
  );
}
