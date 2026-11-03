import { Users, Mic, CheckCircle2 } from "lucide-react";

export const SPEAKER_THEMES = [
  {
    id: "blue",
    badge: "border-[#C7D2FE] bg-[#EEF2FF] text-[#3457D5]",
    dot: "bg-[#3457D5]",
    border: "border-[#E2E8F0]",
  },
  {
    id: "green",
    badge: "border-[#A7E0C4] bg-[#EBF7F0] text-[#21845A]",
    dot: "bg-[#21845A]",
    border: "border-[#E2E8F0]",
  },
  {
    id: "orange",
    badge: "border-[#FED7AA] bg-[#FFF7ED] text-[#D97745]",
    dot: "bg-[#D97745]",
    border: "border-[#E2E8F0]",
  },
  {
    id: "purple",
    badge: "border-[#DDD6FE] bg-[#F5F3FF] text-[#6D28D9]",
    dot: "bg-[#6D28D9]",
    border: "border-[#E2E8F0]",
  },
  {
    id: "slate",
    badge: "border-[#CBD5E1] bg-[#F1F5F9] text-[#475569]",
    dot: "bg-[#475569]",
    border: "border-[#E2E8F0]",
  },
];

export function getSpeakerTheme(index) {
  return SPEAKER_THEMES[index % SPEAKER_THEMES.length];
}

export default function SpeakerRegistry({ speakerRegistry = [] }) {
  if (!speakerRegistry || speakerRegistry.length === 0) return null;

  return (
    <div className="studio-card p-5 space-y-3.5">
      <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-2.5">
        <div className="flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#EEF2FF] text-[#3457D5]">
            <Users size={14} />
          </span>
          <h4 className="text-xs font-bold uppercase tracking-wider text-[#182230]">
            Diarized Speaker Registry ({speakerRegistry.length})
          </h4>
        </div>
        <span className="text-[11px] text-[#64748B] font-mono">
          Pyannote AI Community-1
        </span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {speakerRegistry.map((spk, idx) => {
          const theme = getSpeakerTheme(idx);
          return (
            <div
              key={spk.speaker_id || idx}
              className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs space-y-2"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className={`h-2 w-2 rounded-full ${theme.dot}`} />
                  <span className="font-semibold text-[#182230]">
                    {spk.speaker_id || `Speaker ${idx + 1}`}
                  </span>
                </div>
                <span className={`rounded px-2 py-0.5 text-[10px] font-mono font-medium border ${theme.badge}`}>
                  {spk.turn_count || 1} {spk.turn_count === 1 ? "turn" : "turns"}
                </span>
              </div>

              <p className="text-[11px] text-[#64748B] leading-tight">
                {spk.reference_quality || "Voice reference harvested from clean speech turn"}
              </p>

              <div className="flex items-center justify-between border-t border-[#E2E8F0] pt-2 text-[10px] text-[#64748B]">
                <span>IndicF5 Neural Clone</span>
                <span className="font-medium text-[#21845A] flex items-center gap-1">
                  <CheckCircle2 size={11} /> Ready
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
