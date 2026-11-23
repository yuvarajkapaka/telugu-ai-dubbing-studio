/**
 * Pasupu — interactive motion building blocks (see .claude/skills/pasupu-interactive-motion).
 *
 * Everything here responds to the person (pointer, choices, progress) and
 * degrades to the static design on touch screens and under reduced motion.
 */
import { useEffect, useMemo, useRef } from "react";
import { AnimatePresence, motion, useSpring, useTransform } from "motion/react";
import { ease } from "./motion";
import { graphemes, useFinePointer } from "./interactive-utils";

/**
 * A soft turmeric glow that follows the pointer inside a surface.
 * Positions go straight to CSS variables, so moving never re-renders React.
 */
export function Spotlight({ as: Tag = "div", className = "", children, ...rest }) {
  const enabled = useFinePointer();
  const handlers = enabled
    ? {
        onPointerMove: (event) => {
          const el = event.currentTarget;
          const rect = el.getBoundingClientRect();
          el.style.setProperty("--mx", `${event.clientX - rect.left}px`);
          el.style.setProperty("--my", `${event.clientY - rect.top}px`);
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
 * pointer and springs back on leave. Inline-block so it hugs its child.
 */
export function Magnetic({ children, strength = 6, className = "", disabled = false }) {
  const enabled = useFinePointer() && !disabled;
  const x = useSpring(0, MAGNET);
  const y = useSpring(0, MAGNET);
  if (!enabled) {
    x.jump(0);
    y.jump(0);
    return <span className={`inline-flex ${className}`}>{children}</span>;
  }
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

const clusterIn = {
  initial: { opacity: 0, y: "0.35em", filter: "blur(6px)" },
  animate: (i) => ({ opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: 0.42, ease: ease.out, delay: i * 0.03 } }),
  exit: { opacity: 0, y: "-0.2em", filter: "blur(4px)", transition: { duration: 0.16, ease: ease.exit } },
};

/**
 * A word that re-forms cluster by cluster when it changes (e.g. the target
 * language's own name). Screen readers get the whole word once.
 */
export function GraphemeMorph({ text, lang, className = "" }) {
  const parts = useMemo(() => graphemes(text, lang), [text, lang]);
  return (
    <motion.span layout transition={{ layout: { type: "spring", duration: 0.45, bounce: 0 } }} className={`inline-flex ${className}`} lang={lang}>
      <span className="sr-only">{text}</span>
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span key={text} className="inline-flex" aria-hidden="true">
          {parts.map((part, i) => (
            <motion.span key={`${text}-${i}`} custom={i} variants={clusterIn} initial="initial" animate="animate" exit="exit" className="inline-block whitespace-pre">
              {part}
            </motion.span>
          ))}
        </motion.span>
      </AnimatePresence>
    </motion.span>
  );
}

/** A number that glides to new values instead of jumping (tabular figures). */
export function SpringNumber({ value, format = (v) => `${Math.round(v)}`, className = "" }) {
  const spring = useSpring(value, { stiffness: 90, damping: 20 });
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      spring.jump(value);
    } else {
      spring.set(value);
    }
  }, [value, spring]);
  const text = useTransform(spring, format);
  return <motion.span className={`pp-num ${className}`}>{text}</motion.span>;
}

/** Content below the fold rises in once when it scrolls into view. */
export function ScrollReveal({ children, className = "", delay = 0, as = "div" }) {
  const Tag = motion[as];
  return (
    <Tag
      className={className}
      initial={{ opacity: 0, y: 8, filter: "blur(4px)" }}
      whileInView={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      viewport={{ once: true, margin: "0px 0px -10% 0px" }}
      transition={{ duration: 0.42, ease: ease.out, delay }}
    >
      {children}
    </Tag>
  );
}

/**
 * Reveals its content through a circle growing from `origin` (CSS position,
 * e.g. "28px 28px"). For one rare arrival per page, such as a finished video.
 */
export function CircleReveal({ children, origin = "0% 0%", className = "" }) {
  return (
    <motion.div
      className={className}
      initial={{ clipPath: `circle(0% at ${origin})` }}
      animate={{ clipPath: `circle(150% at ${origin})` }}
      transition={{ duration: 0.7, ease: ease.out, delay: 0.15 }}
    >
      {children}
    </motion.div>
  );
}
