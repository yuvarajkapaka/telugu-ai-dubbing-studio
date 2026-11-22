import { motion } from "motion/react";
import WorkflowStepper from "../components/WorkflowStepper";
import ScriptReview from "../components/ScriptReview";
import { Notes } from "../components/PipelineTracker";
import { materialize } from "../pasupu/motion";

export default function ReviewScreen({ job, stepper, errorBanner, sourceUrl, voices, actions, busy, onSeek }) {
  return (
    <motion.div {...materialize} className="space-y-6">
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
        sourceUrl={sourceUrl}
        onSaveLines={actions.saveLines}
        onSetVoices={actions.setVoices}
        onApprove={actions.approve}
        onCancel={actions.cancel}
        onSeek={onSeek}
        busy={busy}
      />
      <Notes warnings={job.warnings} />
    </motion.div>
  );
}
