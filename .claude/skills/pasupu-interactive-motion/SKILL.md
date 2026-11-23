---
name: pasupu-interactive-motion
description: Interactive, high-polish motion recipes for Pasupu-themed React apps (motion/react + Tailwind v4) - pointer spotlights, magnetic CTAs, grapheme-aware text morphs (Telugu/Indic safe), spring counters, clip-path reveals, scroll reveals, subtle 3D tilt. Use when adding or reviewing interactive animation in client/src, or when asked to make the UI feel more alive, premium, or interactive while staying classy. Builds on the design-motion-principles skill.
---

# Pasupu interactive motion

Recipes for motion that **responds to the person** (pointer, choices, progress)
rather than motion that plays at them. The bar: it should feel expensive and
calm. If someone says "cool animation" every time, it's too loud.

Read `design-motion-principles` first for the general rules (frequency gate,
easing, reduced motion). This skill adds interactive recipes and project
conventions. Code lives in `client/src/pasupu/interactive.js(x)`; reuse it.

## Decide before building

1. **Frequency gate.** Rare moments (a finished video, first visit) may be
   expressive. Things touched many times a session (buttons, list rows, tabs)
   get at most a 150 ms colour/shadow change. Keyboard actions never animate.
2. **Responds, not performs.** Prefer motion driven by input (pointer,
   selection, real progress) over timers. No loops to grab attention.
3. **One hero per screen.** At most one expressive effect visible at a time.
4. **Pointer effects need a real pointer.** Gate on
   `(hover: hover) and (pointer: fine)`; touch gets the static design.
5. **Reduced motion.** Every recipe has a reduced path. Inside
   `<MotionConfig reducedMotion="user">` transform animations are skipped
   automatically; pointer-tracking code must also check `useReducedMotion()`.
6. **Budget.** Animate only transform, opacity, filter, clip-path. At most
   ~3 continuously tracked elements on screen. Write pointer positions to
   motion values or `element.style`, never React state.

## Recipes (see references/recipes.md for code)

| Recipe | Use for | Limits |
|---|---|---|
| Pointer spotlight | Cards and panels the person works in | Glow ≤ 12% opacity, 360px radius, fine pointers only |
| Magnetic CTA | The single primary action of a screen | ≤ 6 px pull, spring back on leave, never on secondary buttons |
| Grapheme morph | Text that changes because of a choice (target language word) | Split with `Intl.Segmenter`, never by code unit (breaks Telugu) |
| Spring counter | Numbers that update (progress %) | Tabular numerals; round in a transform, not in state |
| Clip-path reveal | One rare arrival (finished video) | Once per job, ≤ 700 ms, from a meaningful origin |
| Scroll reveal | Below-the-fold sections | `once: true`, 8 px rise; never re-hide on scroll up |
| Tilt | Large media frames on hover | ≤ 3°, perspective 1200px, spring; fine pointers only |

## Project conventions

- Easing and durations come from `pasupu/motion.js` (`ease.out`, `spring`, `materialize`).
- Exits are smaller and quicker than enters.
- Telugu and other Indic text: animate whole grapheme clusters only, keep
  `lang` on the container, never letter-space Indic scripts.
- Verify with Playwright screenshots (light + dark) and with
  `page.emulateMedia({ reducedMotion: "reduce" })`.
