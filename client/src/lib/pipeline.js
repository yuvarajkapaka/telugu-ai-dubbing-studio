import { AudioLines, Layers, Ear, Languages, Mic, Film, ScanFace } from "lucide-react";

// Measured on an RTX 4050 with bf16 TTS: ~3.5 s per dialogue line, ~25 s for lip-sync.
const SECONDS_PER_LINE = 3.5;
const RENDER_SECONDS = 2;
const LIPSYNC_SECONDS = 25;

const BASE_STEPS = [
  { id: "prepare", label: "Preparing audio", icon: AudioLines, match: /queued|extracting/i },
  { id: "separate", label: "Separating voices from music", icon: Layers, match: /separat/i },
  { id: "listen", label: "Transcribing and finding speakers", icon: Ear, match: /transcrib|speaker|reference/i },
  { id: "translate", label: "Translating into Telugu", icon: Languages, match: /translat|tightening/i },
  { id: "speak", label: "Speaking in Telugu", icon: Mic, match: /generating .*speech|regenerating speech|voice generation/i },
  { id: "finish", label: "Mixing the final video", icon: Film, match: /render|synchroniz/i },
];

const LIPSYNC_STEP = { id: "lipsync", label: "Matching lip movements", icon: ScanFace, match: /lip/i };

const REGENERATE_STEPS = [
  { id: "speak", label: "Re-voicing edited lines", icon: Mic, match: /queued to regenerate|regenerating speech/i },
  BASE_STEPS[5],
];

/** Steps for this job, with labels in its target language. A regeneration only
 *  re-voices lines and mixes again, so it shows a shorter list. */
export function pipelineSteps(job) {
  const language = job?.target_language || "Telugu";
  const regenerating = /regenerat/i.test(job?.stage || "");
  const base = regenerating ? REGENERATE_STEPS : BASE_STEPS;
  const steps = base.map((step) =>
    step.id === "translate"
      ? { ...step, label: `Translating into ${language}` }
      : step.id === "speak" && !regenerating
        ? { ...step, label: `Speaking in ${language}` }
        : step,
  );
  return job?.enable_visual_lipsync ? [...steps, LIPSYNC_STEP] : steps;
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

export function formatBytes(bytes) {
  if (!bytes) return "0 MB";
  return bytes >= 1024 ** 3 ? `${(bytes / 1024 ** 3).toFixed(1)} GB` : `${Math.round(bytes / 1024 ** 2)} MB`;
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

const LANGUAGE_CODES = {
  telugu: "te", hindi: "hi", tamil: "ta", kannada: "kn", malayalam: "ml", marathi: "mr",
  bengali: "bn", gujarati: "gu", odia: "or", punjabi: "pa", assamese: "as",
};

/** "Telugu" -> "te", for lang attributes on dubbed text. */
export function languageCode(name) {
  return LANGUAGE_CODES[(name || "telugu").toLowerCase()] || undefined;
}

// Median of real Telugu dubs (characters per second of generated speech).
export const DEFAULT_CHARS_PER_SECOND = 18;
// The pipeline can speed a line up a little to fit, so only warn past this.
const FIT_TOLERANCE = 1.15;

/** This job's speaking rate from lines already voiced, or the default. */
export function speakingRate(segments = []) {
  const rates = segments
    .filter((s) => s.output_duration > 0.8 && s.translated_text && !s.needs_regeneration)
    .map((s) => s.translated_text.length / s.output_duration)
    .sort((a, b) => a - b);
  if (rates.length < 3) return DEFAULT_CHARS_PER_SECOND;
  return rates[Math.floor(rates.length / 2)];
}

/** Whether a line will fit its time slot: { seconds, slot, tooLong }. */
export function lineFit(text, segment, rate = DEFAULT_CHARS_PER_SECOND) {
  const slot = Number(segment.slot_duration || segment.end - segment.start) || 0;
  const seconds = (text || "").trim().length / rate;
  return { seconds, slot, tooLong: slot > 0 && seconds > slot * FIT_TOLERANCE };
}

/** Rough dubbing time for a video of this length, in seconds (RTX 4050, bf16). */
export function estimateDubSeconds(videoSeconds, lipsync = false) {
  if (!videoSeconds || Number.isNaN(videoSeconds)) return null;
  // ~60 s of fixed model work plus ~1.5 s per second of video, measured on real clips.
  return 60 + videoSeconds * 1.5 + (lipsync ? LIPSYNC_SECONDS + videoSeconds * 0.5 : 0);
}

/** Browser tab title for a job, so progress is visible from other tabs. */
export function jobTitle(job, appName = "Telugu Dub Studio") {
  if (!job) return appName;
  const language = job.target_language || "Telugu";
  if (job.status === "running" || job.status === "queued") {
    return `${Math.round(job.progress || 0)}% · ${job.status === "queued" ? "Queued" : job.stage || "Dubbing"} · ${appName}`;
  }
  if (job.status === "awaiting_review") return `Script ready to check · ${appName}`;
  if (job.status === "completed") return `✓ ${language} video ready · ${appName}`;
  if (job.status === "failed") return `Dub failed · ${appName}`;
  if (job.status === "cancelled") return `Dub cancelled · ${appName}`;
  return appName;
}

/** Lines whose text or speaker differs from what the server has. */
export function changedLines(segments, drafts) {
  return segments
    .filter((segment) => {
      const draft = drafts[segment.id];
      if (!draft) return false;
      return draft.translated_text.trim() !== segment.translated_text || draft.speaker_id !== segment.speaker_id;
    })
    .map((segment) => {
      const draft = drafts[segment.id];
      const edit = { id: segment.id };
      if (draft.translated_text.trim() !== segment.translated_text) edit.translated_text = draft.translated_text.trim();
      if (draft.speaker_id !== segment.speaker_id) edit.speaker_id = draft.speaker_id;
      return edit;
    });
}
