import { motion } from "motion/react";
import { Music, ScrollText, Users } from "lucide-react";
import Hero from "../components/Hero";
import UploadZone from "../components/UploadZone";
import ConfigPanel from "../components/ConfigPanel";
import { crossfade } from "../pasupu/motion";
import { ScrollReveal, Spotlight } from "../pasupu/interactive";

const FEATURES = [
  { icon: Users, title: "Keeps each voice", body: "Every speaker sounds like themselves, in the new language." },
  { icon: Music, title: "Keeps the music", body: "Only the dialogue is replaced; the soundtrack stays." },
  { icon: ScrollText, title: "Fits the timing", body: "Lines are written to match each speaker's pauses." },
];

export default function UploadScreen({ ref, form, onStart, targetLanguages, errorBanner, apiOffline, maxUploadBytes }) {
  const busy = form.uploadProgress != null;
  return (
    <motion.div ref={ref} {...crossfade} className="space-y-6">
      <Hero language={form.options.targetLanguage} />
      {errorBanner}
      <Spotlight as="section" className="pp-card grid gap-6 p-5 sm:p-6 lg:grid-cols-2 lg:gap-8">
        <div className="min-w-0 space-y-3">
          <h2 className="text-base font-bold">1. Your video</h2>
          <UploadZone
            video={form.video}
            onFileSelect={form.selectFile}
            onClear={form.clear}
            disabled={busy}
            sourcePreviewUrl={form.previewUrl}
            maxUploadBytes={maxUploadBytes}
            lipsync={form.options.enableVisualLipsync}
          />
        </div>
        <div className="min-w-0 space-y-3">
          <h2 className="text-base font-bold">2. Options</h2>
          <ConfigPanel
            sourceLanguage={form.options.sourceLanguage}
            setSourceLanguage={(v) => form.setOption("sourceLanguage", v)}
            targetLanguage={form.options.targetLanguage}
            setTargetLanguage={(v) => form.setOption("targetLanguage", v)}
            targetLanguages={targetLanguages}
            voiceEngine={form.options.voiceEngine}
            setVoiceEngine={(v) => form.setOption("voiceEngine", v)}
            reviewFirst={form.options.reviewFirst}
            setReviewFirst={(v) => form.setOption("reviewFirst", v)}
            uploadProgress={form.uploadProgress}
            backgroundLevel={form.options.backgroundLevel}
            setBackgroundLevel={(v) => form.setOption("backgroundLevel", v)}
            enableVisualLipsync={form.options.enableVisualLipsync}
            setEnableVisualLipsync={(v) => form.setOption("enableVisualLipsync", v)}
            onSubmit={onStart}
            disabled={busy}
            isRunning={false}
            hasVideo={!!form.video}
            apiOffline={apiOffline}
          />
        </div>
      </Spotlight>

      <section className="grid gap-3 sm:grid-cols-3">
        {FEATURES.map(({ icon: Icon, title, body }, index) => (
          <ScrollReveal key={title} delay={index * 0.06} className="flex gap-3 px-1 py-2">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-surface shadow-card">
              <Icon size={17} />
            </span>
            <div>
              <p className="text-sm font-semibold">{title}</p>
              <p className="text-sm text-ink-muted">{body}</p>
            </div>
          </ScrollReveal>
        ))}
      </section>
    </motion.div>
  );
}
