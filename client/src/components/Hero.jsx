import { motion } from "motion/react";
import { ease } from "../pasupu/motion";

/**
 * The page-load moment: eyebrow, headline words and copy rise in on a 60ms stagger,
 * then the marker wipes across "తెలుగు" like a subtitle appearing. Plays once per visit.
 */
const container = { animate: { transition: { staggerChildren: 0.06, delayChildren: 0.05 } } };
const rise = {
  initial: { opacity: 0, y: 14, filter: "blur(6px)" },
  animate: { opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: 0.6, ease: ease.out } },
};

function MarkerReveal({ children }) {
  return (
    <motion.span variants={rise} lang="te" className="pp-marker pp-marker-reveal">
      {children}
    </motion.span>
  );
}

export default function Hero({ animate = true }) {
  const words = ["Any", "video,", "now", "in"];
  return (
    <motion.section
      className="relative space-y-3"
      variants={container}
      initial={animate ? "initial" : false}
      animate="animate"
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
        <MarkerReveal>తెలుగు</MarkerReveal>
      </h1>
      <motion.p variants={rise} className="max-w-2xl text-base leading-relaxed text-ink-muted">
        Upload a clip and every speaker is re-voiced in natural Telugu, in their own voice, with the background music
        kept.
      </motion.p>
    </motion.section>
  );
}
