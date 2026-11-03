import { Check, UploadCloud, Sliders, Cpu, CheckCircle } from "lucide-react";

export default function WorkflowStepper({ currentStep, onStepClick }) {
  const steps = [
    { id: 1, label: "Upload", desc: "Select video file", icon: UploadCloud },
    { id: 2, label: "Configure", desc: "Language & background audio", icon: Sliders },
    { id: 3, label: "Generate", desc: "AI speech synthesis", icon: Cpu },
    { id: 4, label: "Review & Export", desc: "Dialogue & dubbed MP4", icon: CheckCircle },
  ];

  return (
    <div className="w-full">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
        {steps.map((step) => {
          const isCompleted = currentStep > step.id;
          const isCurrent = currentStep === step.id;
          const isPending = currentStep < step.id;
          const Icon = step.icon;

          return (
            <div
              key={step.id}
              onClick={() => isCompleted && onStepClick && onStepClick(step.id)}
              className={`relative flex items-center gap-3 rounded-xl border p-2.5 sm:p-3 transition-all ${
                isCurrent
                  ? "border-[#3457D5] bg-[#EEF2FF] shadow-sm"
                  : isCompleted
                  ? "border-[#E2E8F0] bg-white text-[#182230] hover:border-[#CBD5E1] cursor-pointer shadow-sm"
                  : "border-[#E2E8F0] bg-[#F8FAFC] text-[#94A3B8]"
              }`}
            >
              <div
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-xs font-bold transition-all ${
                  isCurrent
                    ? "bg-[#3457D5] text-white"
                    : isCompleted
                    ? "bg-[#EBF7F0] text-[#21845A] border border-[#A7E0C4]"
                    : "bg-[#F1F5F9] text-[#94A3B8] border border-[#E2E8F0]"
                }`}
              >
                {isCompleted ? <Check size={13} strokeWidth={2.5} /> : <Icon size={13} />}
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span
                    className={`text-xs font-semibold tracking-tight truncate ${
                      isCurrent
                        ? "text-[#3457D5]"
                        : isCompleted
                        ? "text-[#182230]"
                        : "text-[#64748B]"
                    }`}
                  >
                    {step.id}. {step.label}
                  </span>
                </div>
                <p className="text-[11px] text-[#64748B] truncate leading-tight">
                  {step.desc}
                </p>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
