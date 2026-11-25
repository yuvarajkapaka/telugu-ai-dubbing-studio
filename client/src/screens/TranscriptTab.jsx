import DialogueViewer from "../components/DialogueViewer";
import { ArtScript, EmptyState, PageHeader } from "../pasupu/graphics";

export default function TranscriptTab({ job, errorBanner, sourceUrl, sourceLanguage, language, actions, busy, onSeek, studioHref }) {
  if (!job?.segments?.length) {
    return (
      <div className="mx-auto max-w-4xl space-y-6">
        <PageHeader
          eyebrow="Script"
          title="Transcript"
          description="Read the original and dubbed lines side by side, fix any line and re-voice just that one."
          glyph="వ"
        />
        <EmptyState
          className="pp-card"
          art={<ArtScript />}
          title="No transcript yet"
          body="Dub a video, or open one from History, to read and edit its transcript here."
          action={
            <a href={studioHref} className="pp-btn pp-btn-primary">
              Go to Studio
            </a>
          }
        />
      </div>
    );
  }
  const finished = job.status === "completed";
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {errorBanner}
      <DialogueViewer
        segments={job.segments}
        sourceLanguage={job.source_language || sourceLanguage}
        targetLanguage={language}
        onSeekSegment={onSeek}
        maxHeight="max-h-none"
        editable={finished}
        jobId={job.job_id}
        version={job.version}
        sourceUrl={sourceUrl}
        onSaveLine={(id, text) => actions.saveLines([{ id, translated_text: text }])}
        onRegenerate={(ids) => actions.regenerate(ids).then((ok) => ok && window.location.assign(studioHref))}
        busy={busy}
      />
    </div>
  );
}
