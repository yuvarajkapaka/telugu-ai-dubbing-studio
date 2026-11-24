import { motion } from "motion/react";
import ResultsPlayer from "../components/ResultsPlayer";
import DialogueViewer from "../components/DialogueViewer";
import SpeakerRegistry from "../components/SpeakerRegistry";
import { Notes } from "../components/PipelineTracker";
import { crossfade, materializeAfter } from "../pasupu/motion";

export default function ResultScreen({ ref, job, errorBanner, outputUrl, sourceUrl, sourceLanguage, language, voices, actions, busy, onSeek, onNewDub, onSaveVoice }) {
  return (
    <motion.div ref={ref} {...crossfade} className="space-y-6">
      {errorBanner}
      {outputUrl && <ResultsPlayer job={job} outputUrl={outputUrl} sourceUrl={sourceUrl} onNewDub={onNewDub} onSeek={onSeek} />}
      <motion.div {...materializeAfter(0.08)} className="grid items-start gap-6 lg:grid-cols-12">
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
          <SpeakerRegistry
            job={job}
            speakerRegistry={job.speaker_registry}
            voices={voices}
            onSaveVoice={onSaveVoice}
            onSetBaseVoice={busy ? null : (speakerId, choice) => actions.setBaseVoices({ [speakerId]: choice })}
          />
          <Notes warnings={job.warnings} />
        </div>
      </motion.div>
    </motion.div>
  );
}
