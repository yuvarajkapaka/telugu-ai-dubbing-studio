import { motion } from "motion/react";
import WorkflowStepper from "../components/WorkflowStepper";
import ResultsPlayer from "../components/ResultsPlayer";
import DialogueViewer from "../components/DialogueViewer";
import SpeakerRegistry from "../components/SpeakerRegistry";
import { Notes } from "../components/PipelineTracker";
import { materialize } from "../pasupu/motion";

export default function ResultScreen({ job, stepper, errorBanner, outputUrl, sourceUrl, sourceLanguage, language, voices, actions, busy, onSeek, onNewDub, onSaveVoice }) {
  return (
    <motion.div {...materialize} className="space-y-6">
      <WorkflowStepper currentStep={stepper.current} steps={stepper.steps} />
      {errorBanner}
      {outputUrl && <ResultsPlayer job={job} outputUrl={outputUrl} sourceUrl={sourceUrl} onNewDub={onNewDub} onSeek={onSeek} />}
      <div className="grid items-start gap-6 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-8">
          <DialogueViewer
            segments={job.segments}
            sourceLanguage={job.source_language || sourceLanguage}
            targetLanguage={language}
            onSeekSegment={onSeek}
            editable
            jobId={job.job_id}
            version={job.version}
            sourceUrl={sourceUrl}
            onSaveLine={(id, text) => actions.saveLines([{ id, translated_text: text }])}
            onRegenerate={actions.regenerate}
            busy={busy}
          />
        </div>
        <div className="min-w-0 space-y-6 lg:col-span-4">
          <SpeakerRegistry job={job} speakerRegistry={job.speaker_registry} voices={voices} onSaveVoice={onSaveVoice} />
          <Notes warnings={job.warnings} />
        </div>
      </div>
    </motion.div>
  );
}
