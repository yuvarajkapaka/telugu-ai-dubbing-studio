import { X, CheckCircle2, Cpu, Layers, Mic, Languages, Sparkles, Radio } from "lucide-react";

export default function SettingsModal({ isOpen, onClose, apiHealth, apiUrl }) {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-sm animate-fadeIn">
      <div className="relative w-full max-w-lg rounded-xl border border-[#E2E8F0] bg-white p-6 shadow-xl space-y-4 text-[#182230]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#EEF2FF] text-[#3457D5]">
              <Cpu size={18} />
            </div>
            <div>
              <h3 className="text-sm font-bold text-[#182230] font-display">
                AI Engine Specifications
              </h3>
              <p className="text-xs text-[#64748B]">
                Active neural models and processing subsystem configuration
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-[#64748B] hover:text-[#182230] hover:bg-[#F1F5F9] transition"
          >
            <X size={18} />
          </button>
        </div>

        {/* Server Health Status */}
        <div className="flex items-center justify-between rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs font-mono">
          <div className="flex items-center gap-2">
            <Radio size={13} className={apiHealth === "healthy" ? "text-[#21845A]" : "text-[#C24141]"} />
            <span className="text-[#182230]">FastAPI Gateway: {apiUrl}</span>
          </div>
          <span
            className={`rounded px-2 py-0.5 text-[10px] font-bold ${
              apiHealth === "healthy"
                ? "bg-[#EBF7F0] text-[#21845A] border border-[#A7E0C4]"
                : "bg-[#FEF2F2] text-[#C24141] border border-[#FCA5A5]"
            }`}
          >
            {apiHealth === "healthy" ? "CONNECTED" : "OFFLINE"}
          </span>
        </div>

        {/* Subsystems List */}
        <div className="space-y-2 text-xs">
          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Languages size={15} className="text-[#3457D5]" />
              <div>
                <p className="font-semibold text-[#182230]">Faster-Whisper</p>
                <p className="text-[11px] text-[#64748B]">Multilingual automatic speech recognition</p>
              </div>
            </div>
            <span className="rounded bg-white border border-[#E2E8F0] px-2 py-0.5 font-mono text-[11px] text-[#64748B]">
              small &middot; CTranslate2
            </span>
          </div>

          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Cpu size={15} className="text-[#3457D5]" />
              <div>
                <p className="font-semibold text-[#182230]">Pyannote Diarization</p>
                <p className="text-[11px] text-[#64748B]">Dynamic speaker segmentation & voice reference selection</p>
              </div>
            </div>
            <span className="rounded bg-white border border-[#E2E8F0] px-2 py-0.5 font-mono text-[11px] text-[#64748B]">
              community-1 &middot; Tensor
            </span>
          </div>

          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Mic size={15} className="text-[#3457D5]" />
              <div>
                <p className="font-semibold text-[#182230]">IndicF5 Telugu TTS</p>
                <p className="text-[11px] text-[#64748B]">Cross-lingual voice cloning with calibrated speed</p>
              </div>
            </div>
            <span className="rounded bg-white border border-[#E2E8F0] px-2 py-0.5 font-mono text-[11px] text-[#64748B]">
              24kHz Vocos Mel
            </span>
          </div>

          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Layers size={15} className="text-[#3457D5]" />
              <div>
                <p className="font-semibold text-[#182230]">Demucs HTDemucs</p>
                <p className="text-[11px] text-[#64748B]">Stem separation with gated non-speech preservation</p>
              </div>
            </div>
            <span className="rounded bg-white border border-[#E2E8F0] px-2 py-0.5 font-mono text-[11px] text-[#64748B]">
              2-Stem GPU
            </span>
          </div>

          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Sparkles size={15} className="text-[#D97745]" />
              <div>
                <p className="font-semibold text-[#182230]">Telugu Dialogue Adaptation</p>
                <p className="text-[11px] text-[#64748B]">Syllable budgeting with acoustic error correction</p>
              </div>
            </div>
            <span className="rounded bg-white border border-[#E2E8F0] px-2 py-0.5 font-mono text-[11px] text-[#64748B]">
              Groq GPT-OSS / Gemini
            </span>
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end border-t border-[#E2E8F0] pt-3">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#182230] hover:bg-[#F8FAFC] transition shadow-sm"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
