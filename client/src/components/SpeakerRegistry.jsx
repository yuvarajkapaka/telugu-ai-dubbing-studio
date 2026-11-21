import { speakerColor, speakerName } from "../lib/pipeline";

export default function SpeakerRegistry({ speakerRegistry = [] }) {
  if (!speakerRegistry.length) return null;

  return (
    <div className="pp-card space-y-3 p-5 sm:p-6">
      <div>
        <h3 className="text-base font-bold">Voices</h3>
        <p className="pp-hint">Each speaker is re-voiced in Telugu using a sample of their own voice.</p>
      </div>
      <ul className="space-y-2">
        {speakerRegistry.map((entry, index) => {
          const lowQuality = /low|insufficient|brief/i.test(entry.reference_quality || "");
          return (
            <li key={entry.speaker_id || index} className="flex items-center gap-3 rounded-xl bg-sunken px-3 py-2.5">
              <span
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full font-display text-sm font-bold text-on-pasupu"
                style={{ background: speakerColor(entry.speaker_id) }}
              >
                {speakerName(entry.speaker_id).replace(/\D/g, "") || index + 1}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold">{speakerName(entry.speaker_id)}</p>
                <p className="pp-hint">
                  {(() => {
                    const count = entry.segment_count ?? entry.turn_count ?? 0;
                    return `${count} ${count === 1 ? "line" : "lines"}`;
                  })()}
                  {lowQuality && " · quiet voice sample, similarity may vary"}
                </p>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
