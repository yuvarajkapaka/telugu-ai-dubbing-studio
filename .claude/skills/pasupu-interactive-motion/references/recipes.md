# Recipes

All examples assume `motion/react` and the Pasupu presets in `client/src/pasupu/motion.js`.
The shared implementations live in `client/src/pasupu/interactive.jsx`.

## Fine-pointer + reduced-motion gate

```js
export function useFinePointer() {
  const reduce = useReducedMotion();
  const [fine, setFine] = useState(() => matchMedia("(hover: hover) and (pointer: fine)").matches);
  useEffect(() => {
    const mq = matchMedia("(hover: hover) and (pointer: fine)");
    const on = () => setFine(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return fine && !reduce;
}
```

## Pointer spotlight

A soft turmeric glow follows the pointer inside a card. Position goes straight
to CSS variables on the element (no React re-render); the glow fades in on
enter and out on leave via a CSS opacity transition.

```css
.pp-spotlight { position: relative; isolation: isolate; }
.pp-spotlight::before {
  content: ""; position: absolute; inset: 0; border-radius: inherit; z-index: -1;
  pointer-events: none; opacity: 0; transition: opacity 300ms var(--pp-ease-out);
  background: radial-gradient(360px circle at var(--mx, 50%) var(--my, 50%),
    color-mix(in oklch, var(--pp-pasupu) 12%, transparent), transparent 70%);
}
.pp-spotlight[data-lit="true"]::before { opacity: 1; }
```

```js
function onPointerMove(e) {
  const r = e.currentTarget.getBoundingClientRect();
  e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
  e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
}
```

## Magnetic CTA

```js
const x = useSpring(0, { stiffness: 260, damping: 22, mass: 0.6 });
const y = useSpring(0, { stiffness: 260, damping: 22, mass: 0.6 });
function move(e) {
  const r = e.currentTarget.getBoundingClientRect();
  const dx = (e.clientX - (r.left + r.width / 2)) / (r.width / 2);
  const dy = (e.clientY - (r.top + r.height / 2)) / (r.height / 2);
  x.set(dx * 6); y.set(dy * 4);       // ≤ 6 px
}
const leave = () => { x.set(0); y.set(0); };
<motion.div style={{ x, y }} onPointerMove={move} onPointerLeave={leave}>…</motion.div>
```

## Grapheme morph (Indic-safe)

`"తెలుగు".split("")` breaks vowel signs off their consonants. Use grapheme clusters:

```js
const seg = new Intl.Segmenter(lang, { granularity: "grapheme" });
const parts = [...seg.segment(text)].map((s) => s.segment);
```

Animate per cluster: enter `{opacity:0, y:"0.35em", filter:"blur(6px)"}` →
rest, 30 ms stagger; exit `{opacity:0, y:"-0.2em", filter:"blur(4px)"}`, no
stagger. Wrap in `AnimatePresence mode="popLayout"` keyed by the word, and
animate the container width with `layout` so the highlight resizes smoothly.
Give the container an `aria-label` with the whole word and hide the pieces
from assistive tech.

## Spring counter

```js
const value = useSpring(progress, { stiffness: 90, damping: 20 });
useEffect(() => value.set(progress), [progress]);
const text = useTransform(value, (v) => `${Math.round(v)}%`);
<motion.span className="pp-num">{text}</motion.span>
```

## Clip-path reveal

```js
initial={{ clipPath: "circle(0% at 32px 32px)" }}
animate={{ clipPath: "circle(150% at 32px 32px)" }}
transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
```

Origin = the element that caused it (the success check). Play once per job
(key by job id); reduced motion shows it immediately.

## Scroll reveal

```jsx
<motion.div initial={{ opacity: 0, y: 8, filter: "blur(4px)" }}
  whileInView={{ opacity: 1, y: 0, filter: "blur(0px)" }}
  viewport={{ once: true, margin: "0px 0px -10% 0px" }}
  transition={{ duration: 0.42, ease: ease.out }} />
```

## Tilt

```js
const rx = useSpring(0, { stiffness: 200, damping: 20 });
const ry = useSpring(0, { stiffness: 200, damping: 20 });
// on move: ry.set(dx * 3); rx.set(-dy * 3)   (≤ 3°)
<motion.div style={{ rotateX: rx, rotateY: ry, transformPerspective: 1200 }} />
```

Never tilt while the media is playing or being scrubbed.
