import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { ease } from "../pasupu/motion";
import { GraphemeMorph } from "../pasupu/interactive";
import { nativeName } from "../lib/languages";
import { languageCode } from "../lib/pipeline";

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
    <motion.section
      className="relative space-y-3"
      variants={container}
      initial={first ? "initial" : { opacity: 0 }}
      animate={first ? "animate" : { opacity: 1, transition: { duration: 0.18, ease: ease.out } }}
    >
      <motion.p variants={rise} className="pp-eyebrow">
        AI video dubbing
      </motion.p>
      <h1 className="text-3xl font-extrabold sm:text-[2.75rem]">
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
      <motion.p variants={rise} className="max-w-2xl text-base leading-relaxed text-ink-muted">
        Upload a clip and every speaker is re-voiced in natural {language}, in their own voice, with the background
        music kept.
      </motion.p>
    </motion.section>
  );
}
