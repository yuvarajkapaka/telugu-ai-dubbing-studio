import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { ease } from "../pasupu/motion";
import { GraphemeMorph } from "../pasupu/interactive";
import { nativeName } from "../lib/languages";
import { languageCode } from "../lib/pipeline";
import HeroVisual from "./HeroVisual";

/**
 * The page-load moment: eyebrow, headline words and copy rise in on a 60ms stagger,
 * then the marker wipes across "తెలుగు" like a subtitle appearing. Plays once per visit.
 *
 * The marked word is the chosen target language in its own script: picking
 * Hindi re-forms it into "हिन्दी" cluster by cluster, and the marker resizes.
 *
 * The full entrance plays once per page visit; coming back to the upload
 * screen (New video, Back) gets a 180 ms fade so the page is readable at once.
 */
let entrancePlayed = false;
const container = { animate: { transition: { staggerChildren: 0.06, delayChildren: 0.05 } } };
const rise = {
  initial: { opacity: 0, y: 14, filter: "blur(6px)" },
  animate: { opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: 0.6, ease: ease.out } },
};

function MarkerReveal({ language, wipe }) {
  const lang = languageCode(language) || "te";
  // A light pass sweeps the marker each time the language changes (not on load:
  // the wipe covers that). Keyed by language so each change restarts it.
  const [initialLanguage] = useState(language);
  return (
    <motion.span variants={rise} lang={lang} className={`pp-marker pp-script-word ${wipe ? "pp-marker-reveal" : ""}`}>
      {language !== initialLanguage && <span key={language} className="pp-ink-sweep" aria-hidden="true" />}
      <GraphemeMorph text={nativeName(language)} lang={lang} />
    </motion.span>
  );
}

export default function Hero({ language = "Telugu" }) {
  const [first] = useState(() => !entrancePlayed);
  useEffect(() => {
    entrancePlayed = true;
  }, []);
  const words = ["Any", "video,", "now", "in"];
  return (
    <section className="relative grid items-center gap-10 lg:grid-cols-[1.05fr_0.95fr] lg:gap-12">
    <motion.div
      className="relative space-y-4"
      variants={container}
      initial={first ? "initial" : { opacity: 0 }}
      animate={first ? "animate" : { opacity: 1, transition: { duration: 0.18, ease: ease.out } }}
    >
      <motion.p variants={rise} className="pp-eyebrow inline-flex items-center gap-2">
        <span className="h-px w-6 bg-pasupu" aria-hidden="true" />
        AI video dubbing studio
      </motion.p>
      <h1 className="text-4xl font-extrabold leading-[1.05] tracking-tight sm:text-5xl lg:text-[3.5rem]">
        {/* Real spaces between the animated words, so screen readers and copy-paste
            get "Any video, now in" rather than "Anyvideo,nowin". */}
        {words.map((word) => (
          <span key={word}>
            <motion.span variants={rise} className="inline-block">
              {word}
            </motion.span>{" "}
          </span>
        ))}
        <MarkerReveal language={language} wipe={first} />
      </h1>
      <motion.p variants={rise} className="max-w-xl text-base leading-relaxed text-ink-muted sm:text-lg">
        Upload a clip and every speaker is re-voiced in natural {language}, in their own voice, with the background
        music kept.
      </motion.p>
      <motion.dl variants={rise} className="flex flex-wrap gap-x-8 gap-y-3 pt-2">
        {FACTS.map(([value, label]) => (
          <div key={label} className="border-l-2 border-pasupu pl-3">
            <dt className="sr-only">{label}</dt>
            <dd className="font-display text-xl font-extrabold leading-none">{value}</dd>
            <dd className="mt-1 text-xs text-ink-muted" aria-hidden="true">{label}</dd>
          </div>
        ))}
      </motion.dl>
    </motion.div>
    <HeroVisual language={language} animate={first} />
    </section>
  );
}

const FACTS = [
  ["11", "Indian languages"],
  ["Every", "speaker re-voiced"],
  ["Music", "kept underneath"],
];
