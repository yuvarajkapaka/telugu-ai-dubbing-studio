/**
 * Pasupu — motion presets for `motion/react` (Framer Motion).
 *
 * Wrap the app once in <MotionConfig reducedMotion="user"> so every preset
 * respects prefers-reduced-motion.
 */

export const ease = {
  out: [0.22, 1, 0.36, 1],
  inOut: [0.65, 0, 0.35, 1],
  exit: [0.4, 0, 1, 1],
};

export const duration = {
  press: 0.1,
  fast: 0.16,
  base: 0.24,
  enter: 0.42,
};

/** Smooth deceleration, no overshoot: the production default. */
export const spring = { type: "spring", duration: 0.45, bounce: 0 };

/** Sliding indicators (segmented pills, nav highlights) moved with layoutId. */
export const slide = { type: "spring", duration: 0.35, bounce: 0 };

/** Panels, cards and screens coming into view; exits are smaller and quicker. */
export const materialize = {
  initial: { opacity: 0, y: 8, filter: "blur(4px)" },
  animate: { opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: duration.enter, ease: ease.out } },
  exit: { opacity: 0, y: -4, filter: "blur(2px)", transition: { duration: duration.fast, ease: ease.exit } },
};

/**
 * `materialize`, arriving `delay` seconds later: for the secondary sections of
 * a screen, so the eye lands on the headline first. Keep delays under ~0.15 s.
 */
export function materializeAfter(delay) {
  return {
    ...materialize,
    animate: { ...materialize.animate, transition: { ...materialize.animate.transition, delay } },
  };
}

/** Switching between views of the same page (tabs): opacity only, fast. */
export const crossfade = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: { duration: duration.base, ease: ease.out } },
  exit: { opacity: 0, transition: { duration: duration.fast, ease: ease.exit } },
};

/** Icon swaps (copy -> check, spinner -> done). */
export const iconSwap = {
  initial: { opacity: 0, scale: 0.8, filter: "blur(4px)" },
  animate: { opacity: 1, scale: 1, filter: "blur(0px)", transition: { duration: duration.fast, ease: ease.out } },
  exit: { opacity: 0, scale: 0.8, filter: "blur(4px)", transition: { duration: 0.12, ease: ease.exit } },
};

/** Dialogs: scale from 0.97, never from 0. */
export const dialog = {
  initial: { opacity: 0, scale: 0.97, y: 8 },
  animate: { opacity: 1, scale: 1, y: 0, transition: { duration: duration.base, ease: ease.out } },
  exit: { opacity: 0, scale: 0.98, transition: { duration: duration.fast, ease: ease.exit } },
};

export const overlay = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: { duration: duration.base, ease: ease.out } },
  exit: { opacity: 0, transition: { duration: duration.fast, ease: ease.exit } },
};

/** Staggered lists: parent gets `list`, children get `listItem`. */
export const list = {
  initial: {},
  animate: { transition: { staggerChildren: 0.04 } },
};

export const listItem = {
  initial: { opacity: 0, y: 6, filter: "blur(3px)" },
  animate: { opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: duration.enter, ease: ease.out } },
};
