import { motion } from "motion/react";
import { AudioLines, Music2 } from "lucide-react";
import { ease } from "../pasupu/motion";
import { CropMarks, Waveform } from "../pasupu/graphics";
import { nativeName } from "../lib/languages";
import { languageCode } from "../lib/pipeline";

/**
 * The hero illustration: one frame of a dubbed interview.
 *
 * - The scene is a flat-vector portrait in a room lit by a window, with a
 *   turmeric key light from the right.
 * - The English subtitle is struck through; the line in the chosen language
 *   wipes onto a turmeric marker.
 * - The track card shows the product in one glance: the original voice (grey)
 *   over the new voice (turmeric), which lights up behind a playhead.
 *
 * The playhead sweep and marker wipe play once on the first visit; nothing
 * loops. Purely decorative (aria-hidden): the copy beside it says the same.
 */

// "Your story, in every language." Languages without a line show their name.
const SAMPLE_LINES = {
  Telugu: "మీ కథ, ప్రతి భాషలో.",
  Hindi: "आपकी कहानी, हर भाषा में।",
  Tamil: "உங்கள் கதை, ஒவ்வொரு மொழியிலும்.",
  Kannada: "ನಿಮ್ಮ ಕಥೆ, ಪ್ರತಿ ಭಾಷೆಯಲ್ಲಿ.",
  Malayalam: "നിങ്ങളുടെ കഥ, എല്ലാ ഭാഷയിലും.",
  Marathi: "तुमची कथा, प्रत्येक भाषेत.",
  Bengali: "আপনার গল্প, প্রতিটি ভাষায়।",
  Gujarati: "તમારી વાર્તા, દરેક ભાષામાં.",
  Punjabi: "ਤੁਹਾਡੀ ਕਹਾਣੀ, ਹਰ ਭਾਸ਼ਾ ਵਿੱਚ।",
};

// Where the playhead rests: the dubbed phrase so far.
const PLAYHEAD = 0.62;
const SWEEP = { duration: 2.2, delay: 0.7, ease: ease.inOut };

const appear = (delay) => ({
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.6, delay, ease: ease.out } },
});

const SKIN = "#b47b51";
const SKIN_SHADE = "#8d5c3b";
const HAIR = "#1a1510";

function Scene() {
  return (
    <svg viewBox="0 0 320 200" className="absolute inset-0 h-full w-full" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <defs>
        <linearGradient id="hv-wall" x1="1" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2b2923" />
          <stop offset="1" stopColor="#100f0d" />
        </linearGradient>
        <linearGradient id="hv-window" x1="0" y1="0" x2="0.4" y2="1">
          <stop offset="0" stopColor="#ffd600" stopOpacity="0.26" />
          <stop offset="1" stopColor="#ffd600" stopOpacity="0.05" />
        </linearGradient>
        <linearGradient id="hv-jacket" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3a3932" />
          <stop offset="1" stopColor="#1b1a16" />
        </linearGradient>
        {/* Key light from the right: a turmeric edge on everything it touches. */}
        <linearGradient id="hv-key" x1="0" x2="1">
          <stop offset="0.55" stopColor="#ffd600" stopOpacity="0" />
          <stop offset="1" stopColor="#ffd600" stopOpacity="0.5" />
        </linearGradient>
        {/* Fill side falls off into shadow. */}
        <linearGradient id="hv-shade" x1="0" x2="1">
          <stop offset="0" stopColor="#000" stopOpacity="0.45" />
          <stop offset="0.5" stopColor="#000" stopOpacity="0" />
        </linearGradient>
        <filter id="hv-soft" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="2.2" />
        </filter>
        <filter id="hv-bokeh" x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="4" />
        </filter>
      </defs>

      {/* Room: wall, a window of warm light, its beam, a plant, bokeh. */}
      <rect width="320" height="200" fill="url(#hv-wall)" />
      <g filter="url(#hv-soft)">
        <rect x="22" y="20" width="94" height="124" rx="3" fill="url(#hv-window)" />
        <path d="M69 20 V144 M22 80 H116" stroke="#100f0d" strokeWidth="4" opacity="0.7" />
      </g>
      <path d="M22 144 L116 144 L176 200 L0 200 Z" fill="#ffd600" opacity="0.04" />
      <g filter="url(#hv-bokeh)">
        <circle cx="268" cy="36" r="9" fill="#ffd600" opacity="0.28" />
        <circle cx="296" cy="62" r="6" fill="#ffffff" opacity="0.14" />
        <circle cx="246" cy="22" r="5" fill="#ffffff" opacity="0.12" />
        <circle cx="300" cy="24" r="11" fill="#ffd600" opacity="0.12" />
      </g>
      <g opacity="0.95">
        <path d="M38 168 h28 l-4 30 h-20 z" fill="#24231e" />
        <ellipse cx="44" cy="148" rx="7" ry="18" transform="rotate(-24 44 148)" fill="#232a1f" />
        <ellipse cx="60" cy="146" rx="6" ry="17" transform="rotate(20 60 146)" fill="#1f261c" />
        <ellipse cx="52" cy="140" rx="5" ry="20" fill="#28301f" />
        <ellipse cx="66" cy="160" rx="5" ry="12" transform="rotate(48 66 160)" fill="#232a1f" />
      </g>

      {/* Speaker, on the right third. */}
      <g transform="translate(206 0)">
        {/* Jacket and shoulders */}
        <path d="M-90 200 C-88 162 -62 144 -24 138 L24 138 C62 144 88 162 90 200 Z" fill="url(#hv-jacket)" />
        {/* Tee inside the open jacket */}
        <path d="M-21 139 Q0 152 21 139 L15 200 L-15 200 Z" fill="#cfc7b1" />
        {/* Lapels */}
        <path d="M-24 138 L-8 200 L-30 200 L-40 158 Z" fill="#2f2e28" />
        <path d="M24 138 L8 200 L30 200 L40 158 Z" fill="#45433b" />
        {/* Neck */}
        <path d="M-13 110 V140 Q0 150 13 140 V110 Z" fill={SKIN_SHADE} />
        {/* Ear, head, stubble */}
        <ellipse cx="-25" cy="90" rx="5" ry="8" fill={SKIN_SHADE} />
        <ellipse cx="0" cy="86" rx="26" ry="31" fill={SKIN} />
        <path d="M-23 94 C-21 112 -9 119 0 119 C9 119 21 112 23 94 C17 105 9 109 0 109 C-9 109 -17 105 -23 94 Z" fill="#3a2a1e" opacity="0.5" />
        {/* Hair */}
        <path d="M-27 86 C-31 58 -14 46 3 47 C22 48 32 60 28 84 C25 72 15 64 3 63 C-9 63 -20 70 -24 88 Z" fill={HAIR} />
        <path d="M-6 50 C4 44 20 48 24 58 C16 54 6 54 -2 58 Z" fill="#2a2219" />
        {/* Face: brows, eyes, nose, mouth mid-word */}
        <path d="M-15 79.5 q6 -1.8 11 -0.2 M4 79.3 q6 -1.6 11 0.4" stroke={HAIR} strokeWidth="2.6" strokeLinecap="round" fill="none" />
        <ellipse cx="-9" cy="86.5" rx="1.7" ry="2" fill={HAIR} />
        <ellipse cx="9" cy="86.5" rx="1.7" ry="2" fill={HAIR} />
        <path d="M1.5 88 q3.5 7 -1.5 10" stroke={SKIN_SHADE} strokeWidth="1.6" strokeLinecap="round" fill="none" />
        <ellipse cx="0" cy="104" rx="5.5" ry="2.8" fill="#3b1f17" />
        <ellipse cx="0" cy="103" rx="3.5" ry="0.9" fill="#e9e2d0" opacity="0.8" />
        {/* Clip-on mic */}
        <rect x="-17" y="150" width="5" height="7" rx="1.5" fill="#0d0d0b" />
        <path d="M-14.5 157 C-16 172 -12 186 -16 200" stroke="#0d0d0b" strokeWidth="1" fill="none" />
        {/* Light: key edge from the right, shadow on the left. */}
        <g style={{ mixBlendMode: "screen" }}>
          <ellipse cx="0" cy="86" rx="26" ry="31" fill="url(#hv-key)" />
          <path d="M-13 110 V140 Q0 150 13 140 V110 Z" fill="url(#hv-key)" />
          <path d="M-90 200 C-88 162 -62 144 -24 138 L24 138 C62 144 88 162 90 200 Z" fill="url(#hv-key)" />
        </g>
        <ellipse cx="0" cy="86" rx="26" ry="31" fill="url(#hv-shade)" />
        <path d="M-90 200 C-88 162 -62 144 -24 138 L24 138 C62 144 88 162 90 200 Z" fill="url(#hv-shade)" />
      </g>
    </svg>
  );
}

/** One lane of the track card: a label, then the waveform. */
function Lane({ label, lang, children }) {
  return (
    <div className="flex items-center gap-3">
      <span lang={lang} className={`w-14 shrink-0 text-[10px] font-semibold ${lang ? "pp-script-word text-[11px] font-extrabold" : "uppercase tracking-wider text-ink-muted"}`}>
        {label}
      </span>
      <div className="relative min-w-0 flex-1">{children}</div>
    </div>
  );
}

export default function HeroVisual({ language = "Telugu", animate = true }) {
  const line = SAMPLE_LINES[language] || nativeName(language);
  const lang = languageCode(language) || "te";
  const enter = (delay) => (animate ? appear(delay) : {});
  const rest = `${PLAYHEAD * 100}%`;
  const clipped = `inset(0 ${100 - PLAYHEAD * 100}% 0 0)`;

  return (
    <div className="relative mx-auto w-full max-w-[540px] select-none pb-24" aria-hidden="true">
      <motion.div {...enter(0.15)} className="relative">
        <CropMarks gap={12} size={16} />
        <div className="pp-screen aspect-[16/10]">
          <Scene />
          <div className="pp-perfs absolute inset-x-0 top-1.5" />
          <div className="pp-perfs absolute inset-x-0 bottom-1.5" />
          {/* Darken the bottom so the subtitles read over the speaker. */}
          <div className="absolute inset-x-0 bottom-0 h-1/2 bg-gradient-to-t from-black/75 to-transparent" />

          {/* Monitor overlay: language pair and timecode. */}
          <div className="absolute inset-x-5 top-6 flex items-center justify-between text-[11px]">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-black/50 px-2.5 py-1 font-medium text-on-night ring-1 ring-white/10 backdrop-blur-sm">
              EN
              <span className="text-on-night-muted">→</span>
              <span lang={lang} className="pp-script-word font-extrabold text-pasupu">
                {nativeName(language)}
              </span>
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-black/50 px-2.5 py-1 font-mono text-on-night-muted ring-1 ring-white/10">
              <span className="h-1.5 w-1.5 rounded-full bg-pasupu" />
              00:00:07:12
            </span>
          </div>

          {/* Subtitles: source struck through, the dubbed line wipes onto its marker. */}
          <div className="absolute inset-x-6 bottom-8 space-y-1.5 text-center">
            <p className="pp-subtitle-source text-[12px] sm:text-[13px]">Your story, in every language.</p>
            <p lang={lang} className="text-[15px] leading-snug sm:text-[18px]">
              <motion.span
                className="pp-subtitle inline-block"
                style={{ fontFamily: lang === "te" ? "var(--pp-font-telugu)" : undefined }}
                initial={animate ? { clipPath: "inset(0 100% 0 0 round 6px)" } : false}
                animate={{ clipPath: "inset(0 0% 0 0 round 6px)" }}
                transition={{ duration: 0.7, delay: 1.1, ease: ease.out }}
              >
                {line}
              </motion.span>
            </p>
          </div>
        </div>
      </motion.div>

      {/* Track card: original voice over the new one, a playhead across both. */}
      <motion.div
        {...enter(0.35)}
        className="absolute bottom-0 left-3 right-6 rounded-2xl bg-surface p-3.5 shadow-pop sm:left-6 sm:right-12"
      >
        <div className="mb-3 flex items-center gap-2 text-xs">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-pasupu text-on-pasupu">
            <AudioLines size={13} strokeWidth={2.5} />
          </span>
          <span className="font-semibold">Speaker 1</span>
          <span className="text-ink-muted">· own voice</span>
          <span className="ml-auto font-mono text-[11px] text-ink-muted">0:07 – 0:12</span>
        </div>
        <div className="relative space-y-2">
          <Lane label="Original">
            <Waveform bars={52} seed={5} height={16} style={{ "--pp-wave-color": "color-mix(in oklch, var(--pp-ink) 28%, transparent)" }} />
          </Lane>
          <Lane label={nativeName(language)} lang={lang}>
            <Waveform bars={52} seed={9} height={22} />
            {/* The dubbed voice, revealed up to the playhead. */}
            <motion.div
              className="absolute inset-0"
              initial={animate ? { clipPath: "inset(0 100% 0 0)" } : false}
              animate={{ clipPath: clipped }}
              transition={SWEEP}
            >
              <Waveform bars={52} seed={9} height={22} active={[0, 1]} />
            </motion.div>
            {/* Playhead: spans both lanes (positioned from this lane up). */}
            <motion.span
              className="absolute -top-[30px] bottom-0 w-px bg-ink"
              initial={animate ? { left: "0%" } : false}
              animate={{ left: rest }}
              transition={SWEEP}
            >
              <span className="absolute -left-[4px] -top-1 h-2 w-[9px] rounded-sm bg-ink" />
            </motion.span>
          </Lane>
        </div>
      </motion.div>

      {/* Quieter chip: the soundtrack is kept. */}
      <motion.div
        {...enter(0.5)}
        className="absolute -left-3 top-[30%] hidden items-center gap-2 rounded-full bg-surface py-1.5 pl-1.5 pr-3 text-xs font-medium shadow-pop sm:flex"
      >
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-night text-pasupu">
          <Music2 size={12} />
        </span>
        Music kept
      </motion.div>
    </div>
  );
}
