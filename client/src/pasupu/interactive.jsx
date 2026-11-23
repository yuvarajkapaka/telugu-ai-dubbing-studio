/**
 * Pasupu — interactive motion building blocks (see .claude/skills/pasupu-interactive-motion).
 *
 * Everything here responds to the person (pointer, choices, progress) and
 * degrades to the static design on touch screens and under reduced motion.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion, useSpring, useTransform } from "motion/react";
import { ease } from "./motion";
import { graphemes, useFinePointer } from "./interactive-utils";

/**
 * A soft turmeric glow that follows the pointer inside a surface.
 * Writes are batched to one per frame, and --mx/--my are registered with
 * `inherits: false` (ambient.css), so a move restyles only the glow, not the
 * card's whole subtree of fields and videos.
 */
export function Spotlight({ as: Tag = "div", className = "", children, ...rest }) {
  const enabled = useFinePointer();
  const frame = useRef(0);
  useEffect(() => () => cancelAnimationFrame(frame.current), []);
  const handlers = enabled
    ? {
        onPointerMove: (event) => {
          const el = event.currentTarget;
          const { clientX, clientY } = event;
          cancelAnimationFrame(frame.current);
          frame.current = requestAnimationFrame(() => {
            const rect = el.getBoundingClientRect();
            el.style.setProperty("--mx", `${clientX - rect.left}px`);
            el.style.setProperty("--my", `${clientY - rect.top}px`);
          });
        },
        onPointerEnter: (event) => event.currentTarget.setAttribute("data-lit", "true"),
        onPointerLeave: (event) => event.currentTarget.removeAttribute("data-lit"),
      }
    : {};
  return (
    <Tag className={`pp-spotlight ${className}`} {...handlers} {...rest}>
      {children}
    </Tag>
  );
}

const MAGNET = { stiffness: 260, damping: 22, mass: 0.6 };

/**
 * Wrap the one primary action of a screen: it leans up to 6 px toward the
 * pointer and springs back on leave. Inline-flex so it hugs its child.
 */
export function Magnetic({ children, strength = 6, className = "", disabled = false }) {
  const enabled = useFinePointer() && !disabled;
  const x = useSpring(0, MAGNET);
  const y = useSpring(0, MAGNET);
  // Snap home when the effect switches off (button disabled mid-hover).
  useEffect(() => {
    if (!enabled) {
      x.jump(0);
      y.jump(0);
    }
  }, [enabled, x, y]);
  if (!enabled) return <span className={`inline-flex ${className}`}>{children}</span>;
  return (
    <motion.span
      className={`inline-flex ${className}`}
      style={{ x, y }}
      onPointerMove={(event) => {
        const rect = event.currentTarget.getBoundingClientRect();
        x.set(((event.clientX - rect.left) / rect.width - 0.5) * 2 * strength);
        y.set(((event.clientY - rect.top) / rect.height - 0.5) * 2 * (strength * 0.66));
      }}
      onPointerLeave={() => {
        x.set(0);
        y.set(0);
      }}
    >
      {children}
    </motion.span>
  );
}

const RAPID_MS = 300;
const clusterIn = {
  initial: { opacity: 0, y: "0.35em", filter: "blur(6px)" },
  // custom = { i, rapid }: when changes come faster than RAPID_MS (arrow keys on
  // the select), skip the stagger and shorten, so it never replays per keypress.
  animate: ({ i, rapid }) => ({
    opacity: 1,
    y: 0,
    filter: "blur(0px)",
    transition: rapid ? { duration: 0.12, ease: ease.out } : { duration: 0.42, ease: ease.out, delay: i * 0.03 },
  }),
  exit: { opacity: 0, y: "-0.2em", filter: "blur(4px)", transition: { duration: 0.12, ease: ease.exit } },
};

/**
 * A word that re-forms cluster by cluster when it changes (e.g. the target
 * language's own name). Screen readers get the whole word once.
 */
export function GraphemeMorph({ text, lang, className = "" }) {
  const parts = useMemo(() => graphemes(text, lang), [text, lang]);
  // Adjust-state-during-render pattern: remember when the word last changed.
  const [change, setChange] = useState({ text, at: 0, rapid: false });
  if (change.text !== text) {
    const at = Date.now();
    setChange({ text, at, rapid: at - change.at < RAPID_MS });
  }
  return (
    <motion.span layout transition={{ layout: { type: "spring", duration: 0.45, bounce: 0 } }} className={`inline-flex ${className}`} lang={lang}>
      <span className="sr-only">{text}</span>
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span key={text} className="inline-flex" aria-hidden="true">
          {parts.map((part, i) => (
            <motion.span
              key={`${text}-${i}`}
              custom={{ i, rapid: change.rapid }}
              variants={clusterIn}
              initial="initial"
              animate="animate"
              exit="exit"
              className="inline-block whitespace-pre"
            >
              {part}
            </motion.span>
          ))}
        </motion.span>
      </AnimatePresence>
    </motion.span>
  );
}

/**
 * A number that glides up to new values instead of jumping (tabular figures).
 * Decreases (a regeneration restarting) jump: rolling backwards reads as a bug.
 */
export function SpringNumber({ value, format = (v) => `${Math.round(v)}`, className = "" }) {
  const spring = useSpring(value, { stiffness: 90, damping: 20 });
  const previous = useRef(null);
  useEffect(() => {
    if (previous.current == null || value < previous.current) spring.jump(value);
    else spring.set(value);
    previous.current = value;
  }, [value, spring]);
  const text = useTransform(spring, format);
  return <motion.span className={`pp-num ${className}`}>{text}</motion.span>;
}

/** Content below the fold rises in once when it scrolls into view (no blur: one blur per moment). */
export function ScrollReveal({ children, className = "", delay = 0, as = "div" }) {
  const Tag = motion[as];
  return (
    <Tag
      className={className}
      initial={{ opacity: 0, y: 6 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "0px 0px -10% 0px" }}
      transition={{ duration: 0.36, ease: ease.out, delay }}
    >
      {children}
    </Tag>
  );
}

/**
 * Reveals its content through a circle growing from `origin` (CSS position,
 * e.g. "28px 28px"). For one rare arrival per page, such as a finished video.
 * clip-path isn't a transform, so MotionConfig's reduced-motion switch would
 * not stop it: under reduced motion the content is simply shown.
 */
export function CircleReveal({ children, origin = "0% 0%", className = "" }) {
  const reduce = useReducedMotion();
  const [done, setDone] = useState(false);
  if (reduce || done) return <div className={className}>{children}</div>;
  return (
    <motion.div
      className={className}
      initial={{ clipPath: `circle(0% at ${origin})` }}
      animate={{ clipPath: `circle(150% at ${origin})` }}
      transition={{ duration: 0.7, ease: ease.out, delay: 0.15 }}
      // Drop the clip afterwards so shadows and focus rings are never cut off.
      onAnimationComplete={() => setDone(true)}
    >
      {children}
    </motion.div>
  );
}
