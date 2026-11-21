import { AudioLines, Layers, Ear, Languages, Mic, Film, ScanFace } from "lucide-react";

// Measured on an RTX 4050: ~6.5 s of TTS per dialogue line, ~25 s for lip-sync.
const SECONDS_PER_LINE = 6.5;
const RENDER_SECONDS = 2;
const LIPSYNC_SECONDS = 25;

const BASE_STEPS = [
  { id: "prepare", label: "Preparing audio", icon: AudioLines, match: /queued|extracting/i },
  { id: "separate", label: "Separating voices from music", icon: Layers, match: /separat/i },
  { id: "listen", label: "Transcribing and finding speakers", icon: Ear, match: /transcrib|speaker|reference/i },
  { id: "translate", label: "Translating into Telugu", icon: Languages, match: /translat|tightening/i },
  { id: "speak", label: "Speaking in Telugu", icon: Mic, match: /generating telugu speech/i },
  { id: "finish", label: "Mixing the final video", icon: Film, match: /render|synchroniz/i },
];

const LIPSYNC_STEP = { id: "lipsync", label: "Matching lip movements", icon: ScanFace, match: /lip/i };

export function pipelineSteps(job) {
  return job?.enable_visual_lipsync ? [...BASE_STEPS, LIPSYNC_STEP] : BASE_STEPS;
}

/** Index of the step currently running, or steps.length when the job is done. */
export function currentStepIndex(job, steps = pipelineSteps(job)) {
  if (!job) return 0;
  if (job.status === "completed") return steps.length;
  const stage = job.stage || "";
  // Lip-sync stage text also contains "synchroniz", so check it first.
  const ordered = [...steps].reverse();
  const hit = ordered.find((step) => step.match.test(stage));
  return hit ? steps.indexOf(hit) : 0;
}

/** "Generating Telugu speech (3/8)" -> { done: 2, total: 8 } */
export function speechProgress(stage = "") {
  const m = /\((\d+)\/(\d+)\)/.exec(stage);
  if (!m) return null;
  return { current: Number(m[1]), total: Number(m[2]) };
}

/** Rough seconds remaining, or null when there is not enough information yet. */
export function estimateRemaining(job) {
  if (!job || job.status !== "running") return null;
  const steps = pipelineSteps(job);
  const step = steps[currentStepIndex(job, steps)]?.id;
  const lipsync = job.enable_visual_lipsync ? LIPSYNC_SECONDS : 0;
  if (step === "speak") {
    const sp = speechProgress(job.stage);
    if (!sp) return null;
    return (sp.total - sp.current + 1) * SECONDS_PER_LINE + RENDER_SECONDS + lipsync;
  }
  if (step === "finish") return RENDER_SECONDS + lipsync;
  if (step === "lipsync") return LIPSYNC_SECONDS;
  return null;
}

export function formatDuration(totalSeconds) {
  if (totalSeconds == null || Number.isNaN(totalSeconds)) return "–";
  const s = Math.max(0, Math.round(totalSeconds));
  const m = Math.floor(s / 60);
  const r = s % 60;
  if (m === 0) return `${r}s`;
  return `${m}m ${String(r).padStart(2, "0")}s`;
}

export function formatClock(seconds) {
  if (seconds == null || Number.isNaN(seconds)) return "0:00";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

/** "speaker-1" -> "Speaker 1" */
export function speakerName(id) {
  if (!id) return "Speaker";
  const m = /(\d+)$/.exec(id);
  return m ? `Speaker ${m[1]}` : id;
}

const SPEAKER_COLORS = ["#FFD600", "#7DD3FC", "#FCA5A5", "#A7F3D0", "#C4B5FD", "#FDBA74"];

export function speakerColor(id) {
  const m = /(\d+)$/.exec(id || "");
  const index = m ? Number(m[1]) - 1 : 0;
  return SPEAKER_COLORS[((index % SPEAKER_COLORS.length) + SPEAKER_COLORS.length) % SPEAKER_COLORS.length];
}
