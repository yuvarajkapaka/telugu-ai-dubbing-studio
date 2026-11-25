import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { AlertTriangle, X } from "lucide-react";
import Navbar from "./components/Navbar";
import SettingsModal from "./components/SettingsModal";
import VoiceField from "./components/VoiceField";
import WorkflowStepper from "./components/WorkflowStepper";
import UploadScreen from "./screens/UploadScreen";
import ProgressScreen from "./screens/ProgressScreen";
import useApiHealth from "./hooks/useApiHealth";
import useHashRoute from "./hooks/useHashRoute";
import useJob from "./hooks/useJob";
import useJobTitle from "./hooks/useJobTitle";
import useUploadForm from "./hooks/useUploadForm";
import { crossfade, materialize } from "./pasupu/motion";
import { ScriptRibbon } from "./pasupu/graphics";
import { NATIVE_NAMES } from "./lib/languages";
import { currentStepIndex, pipelineSteps } from "./lib/pipeline";
import { API, apiFetch, mediaUrl } from "./lib/api";
import { formatRoute } from "./lib/route";
import { readStored, writeStored } from "./lib/storage";

// Screens most visits never open load on demand.
const ReviewScreen = lazy(() => import("./screens/ReviewScreen"));
const ResultScreen = lazy(() => import("./screens/ResultScreen"));
const TranscriptTab = lazy(() => import("./screens/TranscriptTab"));
const JobHistory = lazy(() => import("./components/JobHistory"));
const LibraryPanel = lazy(() => import("./components/LibraryPanel"));

const CURRENT_JOB_KEY = "pasupu_current_job";

/** Shown for the instant a lazy screen loads: same footprint as a card, no motion. */
function ScreenFallback() {
  return <div className="pp-card h-64 opacity-60" aria-busy="true" aria-label="Loading" />;
}

export default function App() {
  const { route, navigate, replace } = useHashRoute();
  const apiHealth = useApiHealth();
  const { job, setJob, error, setError, busy, cancelling, open, close, actions } = useJob();
  const notify = useJobTitle(job);

  const [isAboutOpen, setIsAboutOpen] = useState(false);
  const [ambientOn, setAmbientOn] = useState(() => readStored("pasupu_ambient", "on") !== "off");
  const [targetLanguages, setTargetLanguages] = useState(["Telugu"]);
  const [maxUploadBytes, setMaxUploadBytes] = useState(null);
  const [voices, setVoices] = useState([]);
  const [previewJobId, setPreviewJobId] = useState(null); // the job the local file preview belongs to
  const form = useUploadForm({ maxUploadBytes, onError: setError });

  const loadVoices = useCallback(() => {
    apiFetch("/api/voices").then(setVoices).catch(() => {});
  }, []);

  // Languages, upload limit, saved voices; reopen the last job on a bare visit.
  useEffect(() => {
    apiFetch("/api/languages")
      .then((data) => {
        setTargetLanguages(data.target_languages);
        setMaxUploadBytes(data.max_upload_bytes ?? null);
      })
      .catch(() => {});
    loadVoices();
    const saved = readStored(CURRENT_JOB_KEY, null);
    if (saved && !window.location.hash) replace({ tab: "studio", jobId: saved });
  }, [loadVoices, replace]);

  useEffect(() => {
    writeStored(CURRENT_JOB_KEY, job?.job_id ?? null);
  }, [job?.job_id]);

  // The address bar decides which job the studio shows.
  const opening = useRef(null);
  useEffect(() => {
    if (route.jobId && route.jobId !== job?.job_id) {
      if (opening.current === route.jobId) return; // already being fetched
      opening.current = route.jobId;
      open(route.jobId).then((ok) => {
        opening.current = null;
        if (!ok) replace({ tab: "studio" });
      });
    } else if (route.tab === "studio" && !route.jobId && job) {
      close();
    }
  }, [route.jobId, route.tab, job, open, close, replace]);

  // Fetch the job screens in the background once a job exists, so the first
  // switch to review/result never flashes the loading placeholder mid-glide.
  const hasJob = Boolean(job);
  useEffect(() => {
    if (!hasJob) return;
    import("./screens/ReviewScreen");
    import("./screens/ResultScreen");
  }, [hasJob]);

  const hrefFor = useCallback((tab) => formatRoute({ tab, jobId: tab === "studio" ? job?.job_id : null }), [job?.job_id]);

  function toggleAmbient() {
    setAmbientOn((on) => {
      writeStored("pasupu_ambient", on ? "off" : "on");
      return !on;
    });
  }

  async function startDubbing(event) {
    const created = await form.submit(event);
    if (!created) return;
    setPreviewJobId(created.job_id);
    setJob(created);
    navigate({ tab: "studio", jobId: created.job_id });
  }

  function newVideo() {
    form.clear();
    setPreviewJobId(null);
    navigate({ tab: "studio" });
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

  function seekVideos(seconds) {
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
  const sourceUrl = job && previewJobId === job.job_id && form.previewUrl ? form.previewUrl : job ? mediaUrl(`/api/dubbing/jobs/${job.job_id}/source`) : null;
  const isCompleted = job?.status === "completed";
  const language = job?.target_language || form.options.targetLanguage;
  const studioScreen = !job ? "upload" : isCompleted ? "result" : job.status === "awaiting_review" ? "review" : "progress";

  const stepper = job?.require_review
    ? { steps: ["Add video", "Script", "Voices", "Ready"], current: isCompleted ? 4 : job.status === "awaiting_review" || (job.progress < 50 && !/regenerat/i.test(job.stage)) ? 2 : 3 }
    : { steps: undefined, current: isCompleted ? 3 : job ? 2 : 1 };

  // Background voice waves follow the job: calm while choosing, busy while
  // voices are generated (yellow lead wave), settled when done, quiet on failure.
  const speaking = job?.status === "running" && pipelineSteps(job)[currentStepIndex(job)]?.id === "speak";
  const waveEnergy = !job ? 0.42 : job.status === "failed" || job.status === "cancelled" ? 0.08 : isCompleted ? 0.22 : job.status === "awaiting_review" ? 0.3 : speaking ? 1 : 0.6;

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

  const shared = { job, errorBanner, sourceUrl, language, voices, actions, busy, onSeek: seekVideos };

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative isolate flex min-h-screen flex-col">
        <div className="pp-ambient" aria-hidden="true" />
        <Navbar
          activeTab={route.tab}
          hrefFor={hrefFor}
          onNewDub={newVideo}
          jobActive={!!job}
          apiHealth={apiHealth}
          onOpenAbout={() => setIsAboutOpen(true)}
        />

        <div className="relative isolate flex-1">
          <VoiceField energy={waveEnergy} accent={speaking || isCompleted} paused={!ambientOn} />
          <main className="relative mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-10">
            <Suspense fallback={<ScreenFallback />}>
              {/* Tabs overlap instead of queueing (popLayout lifts the old one out of flow):
                  switching is frequent, so it must feel instant. */}
              <AnimatePresence mode="popLayout" initial={false}>
                {route.tab === "history" && (
                  <motion.div key="history" {...crossfade}>
                    <JobHistory
                      onSelectJob={(jobId) => navigate({ tab: "studio", jobId })}
                      currentJobId={job?.job_id}
                      onStartNew={newVideo}
                    />
                  </motion.div>
                )}

                {route.tab === "library" && (
                  <motion.div key="library" {...crossfade}>
                    <LibraryPanel languages={targetLanguages} voices={voices} onVoicesChanged={loadVoices} onAccessChanged={loadVoices} />
                  </motion.div>
                )}

                {route.tab === "editor" && (
                  <motion.div key="editor" {...crossfade}>
                    <TranscriptTab {...shared} sourceLanguage={form.options.sourceLanguage} studioHref={hrefFor("studio")} />
                  </motion.div>
                )}

                {route.tab === "studio" && (
                  <motion.div key="studio" {...crossfade} className="relative">
                    {/* Stays mounted while the screen below changes, so its progress animates. */}
                    {studioScreen !== "upload" && (
                      <div className="mb-6">
                        <WorkflowStepper currentStep={stepper.current} steps={stepper.steps} />
                      </div>
                    )}
                    {/* popLayout (not wait): the old screen is lifted out while the new one
                        enters, so the shared video frame can glide from one to the other. */}
                    <AnimatePresence mode="popLayout" initial={false}>
                      {studioScreen === "upload" && (
                        <UploadScreen
                          key="upload"
                          form={form}
                          onStart={startDubbing}
                          targetLanguages={targetLanguages}
                          errorBanner={errorBanner}
                          apiOffline={apiHealth === "error"}
                          maxUploadBytes={maxUploadBytes}
                        />
                      )}
                      {studioScreen === "review" && <ReviewScreen key={`review-${job.job_id}`} {...shared} />}
                      {studioScreen === "progress" && (
                        <ProgressScreen
                          key="progress"
                          {...shared}
                          error={error}
                          videoName={form.video?.name}
                          onRetry={form.video ? () => startDubbing() : null}
                          onCancel={actions.cancel}
                          cancelling={cancelling}
                          onReset={newVideo}
                          notify={notify}
                        />
                      )}
                      {studioScreen === "result" && (
                        <ResultScreen
                          key="result"
                          {...shared}
                          outputUrl={outputUrl}
                          sourceLanguage={form.options.sourceLanguage}
                          onNewDub={newVideo}
                          onSaveVoice={saveVoice}
                        />
                      )}
                    </AnimatePresence>
                  </motion.div>
                )}
              </AnimatePresence>
            </Suspense>
          </main>
        </div>

        <SettingsModal isOpen={isAboutOpen} onClose={() => setIsAboutOpen(false)} apiHealth={apiHealth} apiUrl={API} />

        <footer className="mt-10 border-t border-line text-xs text-ink-muted">
          <div className="mx-auto max-w-6xl px-4 pt-8 sm:px-6">
            <ScriptRibbon names={NATIVE_NAMES} active={language} className="text-lg sm:text-xl" />
          </div>
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-5 sm:px-6">
            <span className="inline-flex items-center gap-2">
              <span lang="te" className="flex h-5 w-5 items-center justify-center rounded bg-pasupu pt-px text-[11px] font-bold text-on-pasupu">
                తె
              </span>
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
