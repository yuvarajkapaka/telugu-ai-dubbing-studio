import { useEffect, useRef, useState } from "react";
import Navbar from "./components/Navbar";
import WorkflowStepper from "./components/WorkflowStepper";
import UploadZone from "./components/UploadZone";
import ConfigPanel from "./components/ConfigPanel";
import PipelineTracker from "./components/PipelineTracker";
import ResultsPlayer from "./components/ResultsPlayer";
import SpeakerRegistry from "./components/SpeakerRegistry";
import DialogueViewer from "./components/DialogueViewer";
import JobHistory from "./components/JobHistory";
import SettingsModal from "./components/SettingsModal";
import { AlertCircle, Film, AudioWaveform } from "lucide-react";

const API = "http://localhost:8000";

export default function App() {
  const [activeTab, setActiveTab] = useState("studio"); // 'studio' | 'history'
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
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

  // Determine current workflow step (1 to 4)
  const currentStep = job?.status === "completed"
    ? 4
    : job
    ? 3
    : video
    ? 2
    : 1;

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
      setError("Please choose a valid MP4, MOV, MKV, or WebM video file.");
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

  const outputUrl = job?.download_url ? `${API}${job.download_url}` : "";
  const isRunning = job?.status === "running";
  const isCompleted = job?.status === "completed";

  return (
    <div className="min-h-screen bg-[#F6F7F9] text-[#182230] flex flex-col font-sans">
      {/* Navigation */}
      <Navbar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        onNewDub={resetWorkflow}
        jobActive={!!job}
        apiHealth={apiHealth}
        onOpenSettings={() => setIsSettingsOpen(true)}
      />

      {/* Main Studio Workspace */}
      <main className="flex-1 mx-auto max-w-7xl w-full px-4 sm:px-6 lg:px-8 py-6 sm:py-8">
        {activeTab === "history" ? (
          <JobHistory
            onSelectJob={loadJobFromHistory}
            currentJobId={job?.job_id}
          />
        ) : (
          <div className="space-y-6">
            {/* Compact Introduction */}
            <div className="space-y-1">
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-[#182230] font-display">
                Telugu AI Dubbing Studio
              </h1>
              <p className="text-xs sm:text-sm text-[#64748B] max-w-2xl leading-relaxed">
                Turn your videos into natural Telugu dialogue while preserving each speaker's voice and background audio.
              </p>
            </div>

            {/* Compact Workflow Indicator */}
            <WorkflowStepper currentStep={currentStep} />

            {/* Error Callout */}
            {error && (
              <div className="rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] p-3 text-xs text-[#991B1B] flex items-start gap-2.5 shadow-sm">
                <AlertCircle className="h-4 w-4 shrink-0 text-[#C24141] mt-0.5" />
                <div className="flex-1 leading-snug">{error}</div>
                <button
                  type="button"
                  onClick={() => setError("")}
                  className="text-[#991B1B] hover:text-[#7F1D1D] font-mono text-[11px]"
                >
                  Dismiss
                </button>
              </div>
            )}

            {/* 2-Column Production Workspace */}
            <div className="grid gap-6 lg:grid-cols-12 items-start">
              {/* Left Column: Upload & Configure */}
              <div className="lg:col-span-5 space-y-5">
                <UploadZone
                  video={video}
                  onFileSelect={handleFileSelect}
                  onClear={handleClearVideo}
                  disabled={isRunning}
                  sourcePreviewUrl={sourcePreviewUrl}
                />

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
                />
              </div>

              {/* Right Column: Processing, Results & Transcripts */}
              <div className="lg:col-span-7 space-y-5">
                {/* Empty State before job begins */}
                {!job && (
                  <div className="studio-card p-8 sm:p-10 text-center space-y-3.5">
                    <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-[#EEF2FF] text-[#3457D5]">
                      <Film size={22} />
                    </div>
                    <div className="space-y-1">
                      <h3 className="text-sm font-bold text-[#182230]">
                        Production Workspace
                      </h3>
                      <p className="text-xs text-[#64748B] max-w-md mx-auto leading-relaxed">
                        Select a video to preview it and configure background audio balance.
                        When you start dubbing, live transcription, speaker diarization, and Telugu synthesis will display here.
                      </p>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-2 text-left">
                      <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-3 space-y-0.5">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-[#3457D5]">
                          Speech Budget
                        </span>
                        <p className="text-[11px] text-[#64748B]">
                          Calibrated syllables prevent Telugu dialogue overflow
                        </p>
                      </div>

                      <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-3 space-y-0.5">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-[#3457D5]">
                          Demucs Stems
                        </span>
                        <p className="text-[11px] text-[#64748B]">
                          Retains music and ambient sound while isolating speech
                        </p>
                      </div>

                      <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-3 space-y-0.5">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-[#21845A]">
                          Boundary Fade
                        </span>
                        <p className="text-[11px] text-[#64748B]">
                          Prevents speech from overlapping consecutive turns
                        </p>
                      </div>
                    </div>
                  </div>
                )}

                {/* Pipeline Progress Indicator */}
                {job && (
                  <PipelineTracker
                    job={job}
                    error={error}
                    onRetry={() => startDubbing()}
                  />
                )}

                {/* Dubbed Video Player on Completion */}
                {isCompleted && outputUrl && (
                  <ResultsPlayer
                    job={job}
                    outputUrl={outputUrl}
                    sourcePreviewUrl={sourcePreviewUrl}
                    onNewDub={resetWorkflow}
                  />
                )}

                {/* Speaker Registry */}
                {job?.speaker_registry?.length > 0 && (
                  <SpeakerRegistry speakerRegistry={job.speaker_registry} />
                )}

                {/* Synchronized Telugu Dialogue Table */}
                {job?.segments?.length > 0 && (
                  <DialogueViewer
                    segments={job.segments}
                    sourceLanguage={job.source_language || sourceLanguage}
                  />
                )}
              </div>
            </div>
          </div>
        )}
      </main>

      {/* Settings Modal */}
      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        apiHealth={apiHealth}
        apiUrl={API}
      />

      {/* Clean Footer */}
      <footer className="border-t border-[#E2E8F0] bg-white py-4 text-center text-xs text-[#64748B] font-mono">
        <div className="mx-auto max-w-7xl px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <p>Telugu AI Dubbing Studio &middot; Production Pipeline</p>
          <div className="flex items-center gap-3 text-[#94A3B8]">
            <span>Faster-Whisper</span>
            <span>&middot;</span>
            <span>Pyannote</span>
            <span>&middot;</span>
            <span>IndicF5</span>
            <span>&middot;</span>
            <span>Demucs</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
