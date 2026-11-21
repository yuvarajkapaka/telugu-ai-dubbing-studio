import { useCallback, useEffect, useState } from "react";
import Navbar from "./components/Navbar";
import WorkflowStepper from "./components/WorkflowStepper";
import UploadZone from "./components/UploadZone";
import ConfigPanel from "./components/ConfigPanel";
import PipelineTracker, { Notes } from "./components/PipelineTracker";
import ResultsPlayer from "./components/ResultsPlayer";
import SpeakerRegistry from "./components/SpeakerRegistry";
import DialogueViewer from "./components/DialogueViewer";
import JobHistory from "./components/JobHistory";
import LibraryPanel from "./components/LibraryPanel";
import ScriptReview from "./components/ScriptReview";
import SettingsModal from "./components/SettingsModal";
import VoiceField from "./components/VoiceField";
import Hero from "./components/Hero";
import { AlertTriangle, Music, ScrollText, Users, X } from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { crossfade, materialize } from "./pasupu/motion";
import { currentStepIndex, pipelineSteps } from "./lib/pipeline";
import { API, apiFetch, mediaUrl, uploadWithProgress, watchJob } from "./lib/api";

const SETTLED = new Set(["completed", "failed", "cancelled", "awaiting_review"]);
const CURRENT_JOB_KEY = "pasupu_current_job";
const REVIEW_KEY = "pasupu_review_first";

function readStored(key, fallback) {
  try {
    const value = localStorage.getItem(key);
    return value == null ? fallback : value;
  } catch {
    return fallback;
  }
}

function writeStored(key, value) {
  try {
    if (value == null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // Storage blocked; the preference lasts for this visit only.
  }
}

export default function App() {
  const [activeTab, setActiveTab] = useState("studio"); // studio | history | editor | library
  const [isAboutOpen, setIsAboutOpen] = useState(false);
  const [ambientOn, setAmbientOn] = useState(() => readStored("pasupu_ambient", "on") !== "off");
  const [apiHealth, setApiHealth] = useState("connecting");

  // Upload form
  const [video, setVideo] = useState(null);
  const [sourcePreviewUrl, setSourcePreviewUrl] = useState(null);
  const [previewJobId, setPreviewJobId] = useState(null); // which job the local preview belongs to
  const [sourceLanguage, setSourceLanguage] = useState("auto");
  const [targetLanguage, setTargetLanguage] = useState("Telugu");
  const [targetLanguages, setTargetLanguages] = useState(["Telugu"]);
  const [backgroundLevel, setBackgroundLevel] = useState(0.15);
  const [enableVisualLipsync, setEnableVisualLipsync] = useState(false);
  const [reviewFirst, setReviewFirst] = useState(() => readStored(REVIEW_KEY, "off") === "on");
  const [uploadProgress, setUploadProgress] = useState(null);

  // Current job
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [voices, setVoices] = useState([]);

  function toggleAmbient() {
    setAmbientOn((on) => {
      writeStored("pasupu_ambient", on ? "off" : "on");
      return !on;
    });
  }

  function chooseReviewFirst(value) {
    setReviewFirst(value);
    writeStored(REVIEW_KEY, value ? "on" : "off");
  }

  // Backend health
  useEffect(() => {
    let alive = true;
    async function checkHealth() {
      try {
        await apiFetch("/api/health");
        if (alive) setApiHealth("healthy");
      } catch {
        if (alive) setApiHealth("error");
      }
    }
    checkHealth();
    const timer = setInterval(checkHealth, 15000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  const loadVoices = useCallback(() => {
    apiFetch("/api/voices")
      .then(setVoices)
      .catch(() => {});
  }, []);

  // Languages, saved voices, and the job that was open before a page reload.
  useEffect(() => {
    apiFetch("/api/languages")
      .then((data) => setTargetLanguages(data.target_languages))
      .catch(() => {});
    loadVoices();
    const saved = readStored(CURRENT_JOB_KEY, null);
    if (saved) {
      apiFetch(`/api/dubbing/jobs/${saved}`)
        .then(setJob)
        .catch(() => writeStored(CURRENT_JOB_KEY, null));
    }
  }, [loadVoices]);

  useEffect(() => {
    writeStored(CURRENT_JOB_KEY, job?.job_id ?? null);
  }, [job?.job_id]);

  // Follow the job live while it is queued or running (SSE, polling fallback).
  const following = Boolean(job && !SETTLED.has(job.status));
  useEffect(() => {
    if (!following || !job?.job_id) return undefined;
    return watchJob(job.job_id, setJob, (err) => setError(err.message));
  }, [following, job?.job_id]);

  useEffect(() => {
    if (job?.status !== "running" && job?.status !== "queued") setCancelling(false);
  }, [job?.status]);

  // Revoke the local preview when it is replaced or the app unmounts.
  useEffect(() => {
    return () => {
      if (sourcePreviewUrl) URL.revokeObjectURL(sourcePreviewUrl);
    };
  }, [sourcePreviewUrl]);

  function handleFileSelect(file) {
    if (!file) return;
    const allowed = [".mp4", ".mov", ".mkv", ".webm"];
    if (!allowed.some((ext) => file.name.toLowerCase().endsWith(ext))) {
      setError("Please select a valid MP4, MOV, MKV, or WebM video file.");
      return;
    }
    setError("");
    setVideo(file);
    setSourcePreviewUrl(URL.createObjectURL(file));
    setPreviewJobId(null);
  }

  function handleClearVideo() {
    setVideo(null);
    setSourcePreviewUrl(null);
    setPreviewJobId(null);
    setError("");
  }

  async function startDubbing(event) {
    event?.preventDefault?.();
    setError("");
    if (!video) {
      setError("Please select a video file before starting the dubbing process.");
      return;
    }
    const form = new FormData();
    form.append("video", video);
    form.append("source_language", sourceLanguage);
    form.append("target_language", targetLanguage);
    form.append("original_audio_level", String(backgroundLevel));
    form.append("enable_visual_lipsync", String(enableVisualLipsync));
    form.append("review_before_voicing", String(reviewFirst));
    setUploadProgress(0);
    try {
      const created = await uploadWithProgress("/api/dubbing/jobs", form, setUploadProgress);
      setPreviewJobId(created.job_id);
      setJob(created);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploadProgress(null);
    }
  }

  /** Run a job action; the response is the updated job. Returns false on failure. */
  async function jobAction(path, options = {}) {
    setError("");
    setBusy(true);
    try {
      const updated = await apiFetch(`/api/dubbing/jobs/${job.job_id}${path}`, options);
      setJob(updated);
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  const saveLines = (edits) => jobAction("/segments", { method: "PATCH", json: { segments: edits } });
  const setJobVoices = (map) => jobAction("/voices", { method: "PUT", json: { voices: map } });
  const approve = () => jobAction("/approve", { method: "POST" });
  const regenerate = (ids) => jobAction("/regenerate", { method: "POST", json: { segment_ids: ids } });

  async function cancelJob() {
    setCancelling(true);
    const ok = await jobAction("/cancel", { method: "POST" });
    if (!ok) setCancelling(false);
  }

  async function saveVoice(speakerId, name) {
    try {
      await apiFetch("/api/voices", { method: "POST", json: { job_id: job.job_id, speaker_id: speakerId, name } });
      loadVoices();
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  async function loadJobFromHistory(jobId) {
    setError("");
    try {
      setJob(await apiFetch(`/api/dubbing/jobs/${jobId}`));
      setActiveTab("studio");
    } catch (err) {
      setError(err.message);
    }
  }

  function resetWorkflow() {
    setJob(null);
    setError("");
    setVideo(null);
    setSourcePreviewUrl(null);
    setPreviewJobId(null);
  }

  function handleSeekToTime(seconds) {
    document.querySelectorAll("video").forEach((element) => {
      try {
        element.currentTime = seconds;
        element.play().catch(() => {});
      } catch {
        // Video not loaded yet
      }
    });
  }

  const outputUrl = job?.download_url ? mediaUrl(job.download_url) : "";
  // The local file plays instantly; jobs from history stream the stored original.
  const sourceUrl = job && previewJobId === job.job_id && sourcePreviewUrl ? sourcePreviewUrl : job ? mediaUrl(`/api/dubbing/jobs/${job.job_id}/source`) : null;
  const isRunning = job?.status === "running" || job?.status === "queued";
  const isCompleted = job?.status === "completed";
  const apiOffline = apiHealth === "error";
  const language = job?.target_language || targetLanguage;

  const stepper = job?.require_review
    ? { steps: ["Add video", "Script", "Voices", "Ready"], current: isCompleted ? 4 : job.status === "awaiting_review" || (job.progress < 50 && !/regenerat/i.test(job.stage)) ? 2 : 3 }
    : { steps: undefined, current: isCompleted ? 3 : job ? 2 : 1 };

  const errorBanner = (
    <AnimatePresence initial={false}>
      {error && (
        <motion.div key="error" {...materialize} role="alert" className="pp-callout pp-callout-danger">
          <AlertTriangle size={18} className="mt-0.5 shrink-0" />
          <p className="min-w-0 flex-1 break-words">{error}</p>
          <button
            type="button"
            onClick={() => setError("")}
            className="shrink-0 rounded p-0.5 transition-colors duration-150 hover:bg-kumkum/10"
            aria-label="Dismiss"
          >
            <X size={16} />
          </button>
        </motion.div>
      )}
    </AnimatePresence>
  );

  const studioScreen = !job ? "upload" : isCompleted ? "result" : job.status === "awaiting_review" ? "review" : "progress";

  // Background voice waves follow the job: calm while choosing, busy while
  // voices are generated (yellow lead wave), settled when done, quiet on failure.
  const speaking = job?.status === "running" && pipelineSteps(job)[currentStepIndex(job)]?.id === "speak";
  const waveEnergy = !job ? 0.42 : job.status === "failed" || job.status === "cancelled" ? 0.08 : isCompleted ? 0.22 : job.status === "awaiting_review" ? 0.3 : speaking ? 1 : 0.6;

  return (
    <MotionConfig reducedMotion="user">
      <div className="flex min-h-screen flex-col">
        <Navbar
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          onNewDub={resetWorkflow}
          jobActive={!!job}
          apiHealth={apiHealth}
          onOpenAbout={() => setIsAboutOpen(true)}
        />

        <div className="relative isolate flex-1">
          <VoiceField energy={waveEnergy} accent={speaking || isCompleted} paused={!ambientOn} />
          <main className="relative mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-10">
            <AnimatePresence mode="wait" initial={false}>
              {activeTab === "history" && (
                <motion.div key="history" {...crossfade}>
                  <JobHistory
                    onSelectJob={loadJobFromHistory}
                    currentJobId={job?.job_id}
                    onStartNew={() => {
                      resetWorkflow();
                      setActiveTab("studio");
                    }}
                  />
                </motion.div>
              )}

              {activeTab === "library" && (
                <motion.div key="library" {...crossfade}>
                  <LibraryPanel
                    languages={targetLanguages}
                    voices={voices}
                    onVoicesChanged={loadVoices}
                    onAccessChanged={loadVoices}
                  />
                </motion.div>
              )}

              {activeTab === "editor" && (
                <motion.div key="editor" {...crossfade}>
                  {job?.segments?.length > 0 ? (
                    <div className="mx-auto max-w-3xl space-y-4">
                      {errorBanner}
                      <DialogueViewer
                        segments={job.segments}
                        sourceLanguage={job.source_language || sourceLanguage}
                        targetLanguage={language}
                        onSeekSegment={handleSeekToTime}
                        maxHeight="max-h-none"
                        editable={isCompleted}
                        jobId={job.job_id}
                        version={job.version}
                        onSaveLine={(id, text) => saveLines([{ id, translated_text: text }])}
                        onRegenerate={(ids) => regenerate(ids).then((ok) => ok && setActiveTab("studio"))}
                        busy={busy}
                      />
                    </div>
                  ) : (
                    <div className="pp-card mx-auto flex max-w-3xl flex-col items-center gap-3 px-6 py-14 text-center">
                      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-sunken text-ink-muted">
                        <ScrollText size={22} />
                      </span>
                      <div>
                        <p className="font-semibold">No transcript yet</p>
                        <p className="text-sm text-ink-muted">Dub a video, or open one from History, to read and edit its transcript here.</p>
                      </div>
                      <button type="button" onClick={() => setActiveTab("studio")} className="pp-btn pp-btn-primary mt-1">
                        Go to Studio
                      </button>
                    </div>
                  )}
                </motion.div>
              )}

              {activeTab === "studio" && (
                <motion.div key="studio" {...crossfade}>
                  <AnimatePresence mode="wait" initial={false}>
                    {studioScreen === "upload" && (
                      <motion.div key="upload" {...materialize} className="space-y-6">
                        <Hero />
                        {errorBanner}
                        <section className="pp-card grid gap-6 p-5 sm:p-6 lg:grid-cols-2 lg:gap-8">
                          <div className="min-w-0 space-y-3">
                            <h2 className="text-base font-bold">1. Your video</h2>
                            <UploadZone
                              video={video}
                              onFileSelect={handleFileSelect}
                              onClear={handleClearVideo}
                              disabled={uploadProgress != null}
                              sourcePreviewUrl={sourcePreviewUrl}
                            />
                          </div>
                          <div className="min-w-0 space-y-3">
                            <h2 className="text-base font-bold">2. Options</h2>
                            <ConfigPanel
                              sourceLanguage={sourceLanguage}
                              setSourceLanguage={setSourceLanguage}
                              targetLanguage={targetLanguage}
                              setTargetLanguage={setTargetLanguage}
                              targetLanguages={targetLanguages}
                              reviewFirst={reviewFirst}
                              setReviewFirst={chooseReviewFirst}
                              uploadProgress={uploadProgress}
                              backgroundLevel={backgroundLevel}
                              setBackgroundLevel={setBackgroundLevel}
                              enableVisualLipsync={enableVisualLipsync}
                              setEnableVisualLipsync={setEnableVisualLipsync}
                              onSubmit={startDubbing}
                              disabled={uploadProgress != null}
                              isRunning={false}
                              hasVideo={!!video}
                              apiOffline={apiOffline}
                            />
                          </div>
                        </section>

                        <section className="grid gap-3 sm:grid-cols-3">
                          {[
                            { icon: Users, title: "Keeps each voice", body: "Every speaker sounds like themselves, in the new language." },
                            { icon: Music, title: "Keeps the music", body: "Only the dialogue is replaced; the soundtrack stays." },
                            { icon: ScrollText, title: "Fits the timing", body: "Lines are written to match each speaker's pauses." },
                          ].map(({ icon: Icon, title, body }) => (
                            <div key={title} className="flex gap-3 px-1 py-2">
                              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-surface shadow-card">
                                <Icon size={17} />
                              </span>
                              <div>
                                <p className="text-sm font-semibold">{title}</p>
                                <p className="text-sm text-ink-muted">{body}</p>
                              </div>
                            </div>
                          ))}
                        </section>
                      </motion.div>
                    )}

                    {studioScreen === "review" && (
                      <motion.div key={`review-${job.job_id}`} {...materialize} className="space-y-6">
                        <WorkflowStepper currentStep={stepper.current} steps={stepper.steps} />
                        {errorBanner}
                        {sourceUrl && (
                          <div className="pp-frame mx-auto max-w-xl rounded-xl">
                            <video src={sourceUrl} controls playsInline className="aspect-video max-h-72 w-full object-contain" />
                          </div>
                        )}
                        <ScriptReview
                          job={job}
                          voices={voices}
                          onSaveLines={saveLines}
                          onSetVoices={setJobVoices}
                          onApprove={approve}
                          onCancel={cancelJob}
                          onSeek={handleSeekToTime}
                          busy={busy}
                        />
                        <Notes warnings={job.warnings} />
                      </motion.div>
                    )}

                    {studioScreen === "progress" && (
                      <motion.div key="progress" {...materialize} className="space-y-6">
                        <WorkflowStepper currentStep={stepper.current} steps={stepper.steps} />
                        {errorBanner}
                        <div className="grid items-start gap-6 lg:grid-cols-12">
                          <aside className="pp-card order-2 min-w-0 space-y-3 p-4 lg:order-1 lg:col-span-5">
                            {sourceUrl ? (
                              <div className="pp-frame rounded-xl">
                                <video src={sourceUrl} controls playsInline className="aspect-video w-full object-contain" />
                              </div>
                            ) : null}
                            <div>
                              <p className="truncate text-sm font-semibold">{job.video_name || video?.name || "Video from history"}</p>
                              <p className="pp-hint">
                                {job.source_language ? `Detected: ${job.source_language.toUpperCase()} → ${language}` : `Into ${language}`}
                                {job.enable_visual_lipsync ? " · lip-sync on" : ""}
                                {job.require_review ? " · review first" : ""}
                              </p>
                            </div>
                            {(job.status === "failed" || job.status === "cancelled") && (
                              <button type="button" onClick={resetWorkflow} className="pp-btn pp-btn-secondary w-full">
                                Choose another video
                              </button>
                            )}
                          </aside>
                          <div className="order-1 min-w-0 lg:order-2 lg:col-span-7">
                            <PipelineTracker
                              job={job}
                              error={error}
                              onRetry={video ? () => startDubbing() : null}
                              onCancel={isRunning ? cancelJob : null}
                              cancelling={cancelling}
                            />
                          </div>
                        </div>
                      </motion.div>
                    )}

                    {studioScreen === "result" && (
                      <motion.div key="result" {...materialize} className="space-y-6">
                        <WorkflowStepper currentStep={stepper.current} steps={stepper.steps} />
                        {errorBanner}
                        {outputUrl && (
                          <ResultsPlayer job={job} outputUrl={outputUrl} sourceUrl={sourceUrl} onNewDub={resetWorkflow} onSeek={handleSeekToTime} />
                        )}
                        <div className="grid items-start gap-6 lg:grid-cols-12">
                          <div className="min-w-0 lg:col-span-8">
                            <DialogueViewer
                              segments={job.segments}
                              sourceLanguage={job.source_language || sourceLanguage}
                              targetLanguage={language}
                              onSeekSegment={handleSeekToTime}
                              editable
                              jobId={job.job_id}
                              version={job.version}
                              onSaveLine={(id, text) => saveLines([{ id, translated_text: text }])}
                              onRegenerate={regenerate}
                              busy={busy}
                            />
                          </div>
                          <div className="min-w-0 space-y-6 lg:col-span-4">
                            <SpeakerRegistry job={job} speakerRegistry={job.speaker_registry} voices={voices} onSaveVoice={saveVoice} />
                            <Notes warnings={job.warnings} />
                          </div>
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </motion.div>
              )}
            </AnimatePresence>
          </main>
        </div>

        <SettingsModal isOpen={isAboutOpen} onClose={() => setIsAboutOpen(false)} apiHealth={apiHealth} apiUrl={API} />

        <footer className="border-t border-line py-5 text-xs text-ink-muted">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 sm:px-6">
            <span>
              Telugu Dub Studio · AI video dubbing into <span lang="te">తెలుగు</span> and 10 more Indian languages
            </span>
            <button
              type="button"
              onClick={toggleAmbient}
              aria-pressed={ambientOn}
              className="rounded-md px-2 py-1 transition-colors duration-150 hover:bg-sunken hover:text-ink"
            >
              Background motion: {ambientOn ? "on" : "off"}
            </button>
          </div>
        </footer>
      </div>
    </MotionConfig>
  );
}
