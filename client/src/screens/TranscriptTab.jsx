import { ScrollText } from "lucide-react";
import DialogueViewer from "../components/DialogueViewer";

export default function TranscriptTab({ job, errorBanner, sourceUrl, sourceLanguage, language, actions, busy, onSeek, studioHref }) {
  if (!job?.segments?.length) {
    return (
      <div className="pp-card mx-auto flex max-w-3xl flex-col items-center gap-3 px-6 py-14 text-center">
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-sunken text-ink-muted">
          <ScrollText size={22} />
        </span>
        <div>
          <p className="font-semibold">No transcript yet</p>
          <p className="text-sm text-ink-muted">Dub a video, or open one from History, to read and edit its transcript here.</p>
        </div>
        <a href={studioHref} className="pp-btn pp-btn-primary mt-1">
          Go to Studio
        </a>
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
