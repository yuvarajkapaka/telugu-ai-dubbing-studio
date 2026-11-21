import { motion } from "motion/react";
import { BookOpen, Clapperboard, History, ScrollText, Info, Plus } from "lucide-react";
import { slide } from "../pasupu/motion";

const NAV_ITEMS = [
  { id: "studio", label: "Studio", icon: Clapperboard },
  { id: "history", label: "History", icon: History },
  { id: "editor", label: "Transcript", icon: ScrollText },
  { id: "library", label: "Library", icon: BookOpen },
];

const STATUS = {
  healthy: { text: "Online", dot: "bg-leaf" },
  error: { text: "Server offline", dot: "bg-kumkum" },
  connecting: { text: "Connecting", dot: "bg-on-night-muted" },
};

function StatusPill({ apiHealth }) {
  const state = STATUS[apiHealth] || STATUS.connecting;
  return (
    <span
      className="inline-flex items-center gap-2 rounded-full bg-white/5 px-2.5 py-1 text-xs text-on-night-muted ring-1 ring-white/10"
      title={`Backend: ${state.text}`}
      role="status"
    >
      <span className={`h-2 w-2 rounded-full transition-colors duration-200 ${state.dot}`} />
      <span className="hidden sm:inline">{state.text}</span>
    </span>
  );
}

export default function Navbar({ activeTab, setActiveTab, onNewDub, jobActive, apiHealth, onOpenAbout }) {
  return (
    <header className="sticky top-0 z-40 bg-night text-on-night">
      <div className="mx-auto flex h-14 max-w-6xl items-center gap-3 px-4 sm:px-6">
        <button
          type="button"
          onClick={() => setActiveTab("studio")}
          className="flex min-w-0 items-center gap-2.5"
          aria-label="Telugu Dub Studio home"
        >
          <span
            lang="te"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-pasupu pt-0.5 text-xl font-bold leading-none text-on-pasupu"
          >
            తె
          </span>
          <span className="truncate font-display text-base font-bold tracking-tight">
            Telugu Dub<span className="hidden min-[420px]:inline"> Studio</span>
          </span>
        </button>

        <nav className="ml-auto flex items-center gap-1 md:mr-auto md:ml-8" aria-label="Main">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTab(id)}
                aria-current={active ? "page" : undefined}
                aria-label={label}
                className={`relative flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm font-medium transition-colors duration-150 ${
                  active ? "text-on-night" : "text-on-night-muted hover:text-on-night"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="nav-active"
                    transition={slide}
                    className="absolute inset-0 rounded-lg bg-white/10"
                    aria-hidden="true"
                  />
                )}
                <Icon size={16} className={`relative transition-colors duration-150 ${active ? "text-pasupu" : ""}`} />
                <span className="relative hidden md:inline">{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          <StatusPill apiHealth={apiHealth} />
          <button
            type="button"
            onClick={onOpenAbout}
            className="rounded-lg p-1.5 text-on-night-muted transition-colors duration-150 hover:text-on-night"
            aria-label="How it works"
            title="How it works"
          >
            <Info size={18} />
          </button>
          {jobActive && (
            <button type="button" onClick={onNewDub} className="pp-btn pp-btn-primary pp-btn-sm hidden sm:inline-flex">
              <Plus size={15} strokeWidth={2.5} />
              New video
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
