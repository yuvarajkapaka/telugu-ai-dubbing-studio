import { Film, Sliders, History, Sparkles } from "lucide-react";

export default function Navbar({
  activeTab,
  setActiveTab,
  onNewDub,
  jobActive,
  apiHealth,
  onOpenSettings,
}) {
  return (
    <header className="sticky top-0 z-50 bg-white border-b border-[#E2E8F0] shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8 py-3">
        {/* Brand identity */}
        <div
          className="flex items-center gap-2.5 cursor-pointer select-none"
          onClick={() => setActiveTab("studio")}
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#EEF2FF] text-[#3457D5] border border-[#C7D2FE]">
            <Film className="h-4 w-4" />
          </div>
          <div>
            <span className="text-base font-bold tracking-tight text-[#182230] font-display">
              Telugu AI Dubbing Studio
            </span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="flex items-center gap-1 rounded-lg bg-[#F1F5F9] p-1 border border-[#E2E8F0]">
          <button
            type="button"
            onClick={() => setActiveTab("studio")}
            className={`flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-semibold transition-all ${
              activeTab === "studio"
                ? "bg-white text-[#3457D5] shadow-sm font-bold"
                : "text-[#64748B] hover:text-[#182230] hover:bg-white/60"
            }`}
          >
            <Sparkles size={13} className={activeTab === "studio" ? "text-[#3457D5]" : "text-[#64748B]"} />
            <span>Studio</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("history")}
            className={`flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-semibold transition-all ${
              activeTab === "history"
                ? "bg-white text-[#3457D5] shadow-sm font-bold"
                : "text-[#64748B] hover:text-[#182230] hover:bg-white/60"
            }`}
          >
            <History size={13} className={activeTab === "history" ? "text-[#3457D5]" : "text-[#64748B]"} />
            <span>History</span>
          </button>

          <button
            type="button"
            onClick={onOpenSettings}
            className="flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-semibold text-[#64748B] hover:text-[#182230] hover:bg-white/60 transition-all"
          >
            <Sliders size={13} />
            <span className="hidden sm:inline">Engines</span>
          </button>
        </nav>

        {/* Right Section: Server Status Indicator & New Dub */}
        <div className="flex items-center gap-3">
          {/* Status Indicator */}
          <div
            onClick={onOpenSettings}
            title="AI Subsystem Connection Status"
            className="flex items-center gap-2 rounded-md bg-[#F8FAFC] border border-[#E2E8F0] px-2.5 py-1 text-xs cursor-pointer hover:border-[#CBD5E1] transition"
          >
            <span
              className={`h-2 w-2 rounded-full ${
                apiHealth === "healthy" ? "bg-[#21845A]" : "bg-[#C24141]"
              }`}
            />
            <span className="text-[11px] font-medium text-[#64748B] hidden sm:inline">
              {apiHealth === "healthy" ? "Server Connected" : "Connecting..."}
            </span>
          </div>

          {/* New Dub Button */}
          {jobActive && (
            <button
              type="button"
              onClick={onNewDub}
              className="flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#182230] hover:bg-[#F8FAFC] hover:border-[#CBD5E1] transition active:scale-95 shadow-sm"
            >
              <Sparkles size={12} className="text-[#3457D5]" />
              <span>New Dub</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
