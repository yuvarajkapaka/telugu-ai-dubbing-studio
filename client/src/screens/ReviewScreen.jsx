import { motion } from "motion/react";
import ScriptReview from "../components/ScriptReview";
import { Notes } from "../components/PipelineTracker";
import { FRAME_GLIDE, crossfade } from "../pasupu/motion";

export default function ReviewScreen({ ref, job, errorBanner, sourceUrl, voices, actions, busy, onSeek }) {
  return (
    <motion.div ref={ref} {...crossfade} className="space-y-6">
      {errorBanner}
      {sourceUrl && (
        <motion.div layoutId="source-frame" transition={FRAME_GLIDE} className="pp-frame mx-auto max-w-xl rounded-xl">
          <video src={sourceUrl} controls playsInline className="aspect-video max-h-72 w-full object-contain" />
        </motion.div>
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
