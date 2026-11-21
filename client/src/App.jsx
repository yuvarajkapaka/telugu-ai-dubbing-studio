import { useEffect, useRef, useState } from "react";
import Navbar from "./components/Navbar";
import WorkflowStepper from "./components/WorkflowStepper";
import UploadZone from "./components/UploadZone";
import ConfigPanel from "./components/ConfigPanel";
import PipelineTracker, { Notes } from "./components/PipelineTracker";
import ResultsPlayer from "./components/ResultsPlayer";
import SpeakerRegistry from "./components/SpeakerRegistry";
import DialogueViewer from "./components/DialogueViewer";
import JobHistory from "./components/JobHistory";
import SettingsModal from "./components/SettingsModal";
import VoiceField from "./components/VoiceField";
import Hero from "./components/Hero";
import { AlertTriangle, Music, ScrollText, Users, X } from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { crossfade, materialize } from "./pasupu/motion";
import { currentStepIndex, pipelineSteps } from "./lib/pipeline";

// Set VITE_API_URL at build time when the backend is deployed elsewhere.
const API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

export default function App() {
  const [activeTab, setActiveTab] = useState("studio"); // 'studio' | 'history' | 'editor'
  const [isAboutOpen, setIsAboutOpen] = useState(false);
  const [ambientOn, setAmbientOn] = useState(() => {
    try {
      return localStorage.getItem("pasupu_ambient") !== "off";
    } catch {
      return true;
    }
  });

  function toggleAmbient() {
    setAmbientOn((on) => {
      try {
        localStorage.setItem("pasupu_ambient", on ? "off" : "on");
      } catch {
        // Storage blocked; the choice lasts for this visit only.
      }
      return !on;
    });
  }
  const [apiHealth, setApiHealth] = useState("connecting");

  // Workflow states
  const [video, setVideo] = useState(null);
  const [sourcePreviewUrl, setSourcePreviewUrl] = useState(null);
  const [sourceLanguage, setSourceLanguage] = useState("auto");
  const [backgroundLevel, setBackgroundLevel] = useState(0.15);
  const [enableVisualLipsync, setEnableVisualLipsync] = useState(false);
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const poller = useRef(null);

  // 1 = choosing a video, 2 = dubbing (or failed), 3 = done
  const currentStep = job?.status === "completed" ? 3 : job ? 2 : 1;

  // Check backend health periodically
  useEffect(() => {
    async function checkHealth() {
      try {
        const res = await fetch(`${API}/api/health`, { method: "GET" });
        if (res.ok) setApiHealth("healthy");
        else setApiHealth("error");
      } catch {
        setApiHealth("error");
      }
    }
    checkHealth();
    const timer = setInterval(checkHealth, 15000);
    return () => clearInterval(timer);
  }, []);

  // Clean up blob URLs and poller on unmount
  useEffect(() => {
    return () => {
      if (poller.current) clearInterval(poller.current);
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
    if (sourcePreviewUrl) URL.revokeObjectURL(sourcePreviewUrl);
    setSourcePreviewUrl(URL.createObjectURL(file));
  }

  function handleClearVideo() {
    setVideo(null);
    if (sourcePreviewUrl) URL.revokeObjectURL(sourcePreviewUrl);
    setSourcePreviewUrl(null);
    setError("");
  }

  function saveJobToHistory(newJob, videoName) {
    try {
      const saved = localStorage.getItem("dubbing_jobs_history");
      const list = saved ? JSON.parse(saved) : [];
      const existingIdx = list.findIndex((j) => j.jobId === newJob.job_id);
      const entry = {
        jobId: newJob.job_id,
        videoName: videoName || "Video Creative",
        date: new Date().toISOString(),
        status: newJob.status,
        speakersCount: newJob.speaker_registry?.length || 0,
        segmentsCount: newJob.segments?.length || 0,
      };
      if (existingIdx >= 0) {
        list[existingIdx] = { ...list[existingIdx], ...entry };
      } else {
        list.unshift(entry);
      }
      localStorage.setItem("dubbing_jobs_history", JSON.stringify(list.slice(0, 30)));
    } catch {
      // LocalStorage quota or access error ignore
    }
  }

  async function refreshJob(jobId, currentVideoName) {
    try {
      const response = await fetch(`${API}/api/dubbing/jobs/${jobId}`);
      const nextJob = await response.json();
      if (!response.ok) throw new Error(nextJob.detail || "Could not read dubbing status.");
      setJob(nextJob);

      if (nextJob.status === "completed" || nextJob.status === "failed") {
        clearInterval(poller.current);
        poller.current = null;
        saveJobToHistory(nextJob, currentVideoName || video?.name);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function startDubbing(e) {
    if (e && e.preventDefault) e.preventDefault();
    setError("");
    if (!video) {
      setError("Please select a video file before starting the dubbing process.");
      return;
    }

    const form = new FormData();
    form.append("video", video);
    form.append("source_language", sourceLanguage);
    form.append("original_audio_level", String(backgroundLevel));
    form.append("enable_visual_lipsync", String(enableVisualLipsync));

    try {
      const response = await fetch(`${API}/api/dubbing/jobs`, {
        method: "POST",
        body: form,
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Could not start dubbing job.");

      setJob(payload);
      saveJobToHistory(payload, video.name);

      poller.current = setInterval(() => refreshJob(payload.job_id, video.name), 1500);
    } catch (err) {
      setError(err.message);
    }
  }

  async function loadJobFromHistory(jobId) {
    setError("");
    try {
      const response = await fetch(`${API}/api/dubbing/jobs/${jobId}`);
      const loadedJob = await response.json();
      if (!response.ok) throw new Error(loadedJob.detail || "Job not found on server.");
      setJob(loadedJob);
      setActiveTab("studio");
      if (loadedJob.status === "running") {
        if (poller.current) clearInterval(poller.current);
        poller.current = setInterval(() => refreshJob(loadedJob.job_id), 1500);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  function resetWorkflow() {
    if (poller.current) clearInterval(poller.current);
    poller.current = null;
    setJob(null);
    setError("");
    setVideo(null);
    if (sourcePreviewUrl) URL.revokeObjectURL(sourcePreviewUrl);
    setSourcePreviewUrl(null);
  }

  function handleSeekToTime(seconds) {
    const videoElements = document.querySelectorAll("video");
    videoElements.forEach((vid) => {
      try {
        vid.currentTime = seconds;
        vid.play().catch(() => {});
      } catch {
        // Ignore playback error if video not loaded
      }
    });
  }


  const outputUrl = job?.download_url ? `${API}${job.download_url}` : "";
  const isRunning = job?.status === "running" || job?.status === "queued";
  const isCompleted = job?.status === "completed";
  const apiOffline = apiHealth === "error";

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

  // Which studio screen is showing: drives the screen-to-screen transition.
  const studioScreen = !job ? "upload" : isCompleted ? "result" : "progress";

  // Background voice waves follow the job: calm while choosing, busy while
  // voices are generated (yellow lead wave), settled when done, quiet on failure.
  const speaking = job?.status === "running" && pipelineSteps(job)[currentStepIndex(job)]?.id === "speak";
  const waveEnergy = !job ? 0.42 : job.status === "failed" ? 0.08 : isCompleted ? 0.22 : speaking ? 1 : 0.6;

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

            {activeTab === "editor" && (
              <motion.div key="editor" {...crossfade}>
                {job?.segments?.length > 0 ? (
                  <div className="mx-auto max-w-3xl">
                    <DialogueViewer
                      segments={job.segments}
                      sourceLanguage={job.source_language || sourceLanguage}
                      onSeekSegment={handleSeekToTime}
                      maxHeight="max-h-none"
                    />
                  </div>
                ) : (
                  <div className="pp-card mx-auto flex max-w-3xl flex-col items-center gap-3 px-6 py-14 text-center">
                    <span className="flex h-12 w-12 items-center justify-center rounded-full bg-sunken text-ink-muted">
                      <ScrollText size={22} />
                    </span>
                    <div>
                      <p className="font-semibold">No transcript yet</p>
                      <p className="text-sm text-ink-muted">Dub a video, or open one from History, to read its Telugu transcript here.</p>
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
                  {/* Screen 1: choose a video */}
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
                            disabled={isRunning}
                            sourcePreviewUrl={sourcePreviewUrl}
                          />
                        </div>
                        <div className="min-w-0 space-y-3">
                          <h2 className="text-base font-bold">2. Options</h2>
                          <ConfigPanel
                            sourceLanguage={sourceLanguage}
                            setSourceLanguage={setSourceLanguage}
                            backgroundLevel={backgroundLevel}
                            setBackgroundLevel={setBackgroundLevel}
                            enableVisualLipsync={enableVisualLipsync}
                            setEnableVisualLipsync={setEnableVisualLipsync}
                            onSubmit={startDubbing}
                            disabled={isRunning}
                            isRunning={isRunning}
                            hasVideo={!!video}
                            apiOffline={apiOffline}
                          />
                        </div>
                      </section>

                      <section className="grid gap-3 sm:grid-cols-3">
                        {[
                          { icon: Users, title: "Keeps each voice", body: "Every speaker sounds like themselves, in Telugu." },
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

                  {/* Screen 2: dubbing in progress, or failed */}
                  {studioScreen === "progress" && (
                    <motion.div key="progress" {...materialize} className="space-y-6">
                      <WorkflowStepper currentStep={currentStep} />
                      {errorBanner}
                      <div className="grid items-start gap-6 lg:grid-cols-12">
                        <aside className="pp-card order-2 min-w-0 space-y-3 p-4 lg:order-1 lg:col-span-5">
                          {sourcePreviewUrl ? (
                            <div className="pp-frame rounded-xl">
                              <video src={sourcePreviewUrl} controls playsInline className="aspect-video w-full object-contain" />
                            </div>
                          ) : null}
                          <div>
                            <p className="truncate text-sm font-semibold">{video?.name || "Video from history"}</p>
                            <p className="pp-hint">
                              {job.source_language ? `Detected: ${job.source_language.toUpperCase()} → Telugu` : "Into Telugu"}
                              {job.enable_visual_lipsync ? " · lip-sync on" : ""}
                            </p>
                          </div>
                          {job.status === "failed" && (
                            <button type="button" onClick={resetWorkflow} className="pp-btn pp-btn-secondary w-full">
                              Choose another video
                            </button>
                          )}
                        </aside>
                        <div className="order-1 min-w-0 lg:order-2 lg:col-span-7">
                          <PipelineTracker job={job} error={error} onRetry={video ? () => startDubbing() : null} />
                        </div>
                      </div>
                    </motion.div>
                  )}

                  {/* Screen 3: results */}
                  {studioScreen === "result" && (
                    <motion.div key="result" {...materialize} className="space-y-6">
                      <WorkflowStepper currentStep={currentStep} />
                      {errorBanner}
                      {outputUrl && (
                        <ResultsPlayer job={job} outputUrl={outputUrl} sourcePreviewUrl={sourcePreviewUrl} onNewDub={resetWorkflow} />
                      )}
                      <div className="grid items-start gap-6 lg:grid-cols-12">
                        <div className="min-w-0 lg:col-span-8">
                          <DialogueViewer
                            segments={job.segments}
                            sourceLanguage={job.source_language || sourceLanguage}
                            onSeekSegment={handleSeekToTime}
                          />
                        </div>
                        <div className="min-w-0 space-y-6 lg:col-span-4">
                          <SpeakerRegistry speakerRegistry={job.speaker_registry} />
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
              Telugu Dub Studio · AI video dubbing into <span lang="te">తెలుగు</span>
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
