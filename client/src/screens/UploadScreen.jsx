import { motion } from "motion/react";
import { AudioLines, Languages, Mic, Music, PenLine, Users } from "lucide-react";
import { StepTitle, Waveform } from "../pasupu/graphics";
import Hero from "../components/Hero";
import UploadZone from "../components/UploadZone";
import ConfigPanel from "../components/ConfigPanel";
import { crossfade } from "../pasupu/motion";
import { ScrollReveal, Spotlight } from "../pasupu/interactive";

// Small static graphics under each step, drawn with the shared motifs.
const SplitArt = () => (
  <div className="space-y-1">
    <Waveform bars={34} seed={2} active={[0, 1]} height={12} />
    <Waveform bars={34} seed={7} height={12} />
  </div>
);
const ScriptArt = () => (
  <div className="flex items-center gap-2 text-sm font-bold">
    <span className="rounded-md bg-sunken px-2 py-1">EN</span>
    <span className="h-px flex-1 bg-gradient-to-r from-line to-pasupu" />
    <span lang="te" className="rounded-md bg-pasupu px-2 py-0.5 font-telugu text-on-pasupu">
      తె
    </span>
  </div>
);
const VoicesArt = () => (
  <div className="flex items-center gap-1.5">
    {["--pp-series-1", "--pp-series-2", "--pp-series-3"].map((color, i) => (
      <span key={color} className="flex items-center gap-1.5">
        <span className="h-6 w-6 rounded-full ring-2 ring-surface" style={{ background: `var(${color})` }} />
        {i < 2 && <span className="h-px w-3 bg-line" />}
      </span>
    ))}
  </div>
);
const MixArt = () => <Waveform bars={40} seed={11} active={[0.15, 0.85]} height={28} />;

const TIPS = [
  { icon: Mic, text: "Clear dialogue works best. Music and background sound are separated for you." },
  { icon: Users, text: "A few seconds of clean speech per speaker is enough to shape their voice." },
  { icon: PenLine, text: "Turn on script review to check every line before anything is voiced." },
];

const FEATURES = [
  { icon: AudioLines, title: "Separates the voices", body: "Dialogue is lifted off the soundtrack, speaker by speaker.", art: <SplitArt /> },
  { icon: Languages, title: "Writes the script", body: "Each line is translated to fit the speaker's own pauses.", art: <ScriptArt /> },
  { icon: Users, title: "Re-voices everyone", body: "Every speaker gets a voice shaped to sound like them.", art: <VoicesArt /> },
  { icon: Music, title: "Mixes it back", body: "The new dialogue sits on the original music and sound.", art: <MixArt /> },
];

export default function UploadScreen({ ref, form, onStart, targetLanguages, errorBanner, apiOffline, maxUploadBytes }) {
  const busy = form.uploadProgress != null;
  return (
    <motion.div ref={ref} {...crossfade} className="space-y-6">
      <Hero language={form.options.targetLanguage} />
      {errorBanner}
      <Spotlight as="section" className="pp-card grid gap-6 p-5 sm:p-6 lg:grid-cols-2 lg:gap-8">
        <div className="flex min-w-0 flex-col gap-4">
          <StepTitle n={1}>Your video</StepTitle>
          <UploadZone
            video={form.video}
            onFileSelect={form.selectFile}
            onClear={form.clear}
            disabled={busy}
            sourcePreviewUrl={form.previewUrl}
            maxUploadBytes={maxUploadBytes}
            lipsync={form.options.enableVisualLipsync}
          />
          <ul className="hidden space-y-3 rounded-xl bg-sunken/60 p-4 lg:block" aria-label="Tips for a good dub">
            {TIPS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex gap-3 text-sm text-ink-muted">
                <Icon size={16} className="mt-0.5 shrink-0 text-ink" />
                {text}
              </li>
            ))}
          </ul>
        </div>
        <div className="min-w-0 space-y-4">
          <StepTitle n={2}>Options</StepTitle>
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

      <section className="space-y-5 pt-6" aria-labelledby="how-it-works">
        <div className="flex items-end justify-between gap-4">
          <div>
            <p className="pp-eyebrow mb-1.5">How it works</p>
            <h2 id="how-it-works" className="font-display text-2xl font-extrabold tracking-tight">
              From upload to {form.options.targetLanguage}, in four takes
            </h2>
          </div>
        </div>
        <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ icon: Icon, title, body, art }, index) => (
            <ScrollReveal as="li" key={title} delay={index * 0.06} className="pp-card group relative overflow-hidden p-5">
              <div className="mb-4 flex items-center justify-between">
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-night text-pasupu">
                  <Icon size={18} />
                </span>
                <span className="font-mono text-xs text-ink-muted">{String(index + 1).padStart(2, "0")}</span>
              </div>
              <p className="font-display text-base font-bold">{title}</p>
              <p className="mt-1 text-sm text-ink-muted">{body}</p>
              <div className="mt-5 h-8">{art}</div>
            </ScrollReveal>
          ))}
        </ol>
      </section>
    </motion.div>
  );
}
