# Pasupu

Turmeric yellow on kohl black: the shared theme for every app in this family.
Copy this whole folder into a project to use it. The browsable reference (tokens, components with live previews, cover) is the Pasupu design system artifact: https://claude.ai/artifact/4S8nAyVBQpAN3si9ydX9wg

| File | What it is |
|---|---|
| `tokens.css` | Every colour, shadow, space, radius, font and motion value as `--pp-*` custom properties, light and dark. The single source of truth. |
| `tailwind.css` | Tailwind v4 bridge: `bg-pasupu`, `text-ink-muted`, `bg-night`, `shadow-card`, `font-telugu`… that follow the theme automatically. |
| `components.css` | Base styles and the `pp-` component classes (buttons, fields, segmented control, switch, status pill, progress, callouts, chips, timecodes, cards, marker). |
| `motion.css` | Keyframes and utilities for CSS-only apps (`pp-enter`, `pp-stagger`), plus the reduced-motion rule. |
| `motion.js` | Presets for `motion/react`: `materialize`, `crossfade`, `iconSwap`, `dialog`, `overlay`, `list`, `listItem`, `spring`, `slide`. |
| `pasupu.css` | One import for Tailwind v4 apps (puts components in the `components` layer so utilities can override them). |

## Install

**Tailwind v4 (Vite, Next…)**

```css
/* src/index.css */
@import "tailwindcss";
@import "./pasupu/pasupu.css";
```

**Plain CSS / any framework**: link `tokens.css`, `components.css` and `motion.css`, in that order.

**Fonts** (in `<head>`):

```html
<link href="https://fonts.googleapis.com/css2?family=Anek+Latin:wdth,wght@75..125,100..800&family=Anek+Telugu:wdth,wght@75..125,100..800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet" />
<meta name="color-scheme" content="light dark" />
```

**React motion**: `npm install motion`, wrap the app in `<MotionConfig reducedMotion="user">`, then e.g. `<motion.div {...materialize}>` or a sliding pill `<motion.span layoutId="tabs" transition={slide} className="pp-segmented-pill" />`.

**Dark mode** follows the OS. To force one: `document.documentElement.dataset.theme = "dark"` (or `"light"`).

---

Pasupu (పసుపు, turmeric) is a black-and-yellow theme built for apps that speak Telugu as well as English: turmeric yellow on kohl black, with kumkum red for danger. పసుపు-కుంకుమ is a pairing every Telugu household knows, which is why the danger colour is red and not orange. Use it as the default look for every app, product or prototype in this family.

## Content fundamentals

- Write the way a helpful person talks: short sentences, active voice, second person ("Drop your video here", "Your Telugu video is ready").
- Name things by what people recognise, never by the model or system behind them: "Separating voices from music", not "Demucs stem separation". Put technical names in an About or How-it-works view.
- Buttons say exactly what happens: "Dub into Telugu", "Download MP4", "Try again". No "Submit", no "OK".
- Sentence case everywhere. Uppercase only for `eyebrow` labels.
- Errors say what went wrong and what to do: "The dubbing server is offline. Start the backend to continue."
- Telugu text stays Telugu: write Telugu words in Telugu script, set `lang="te"` on them, and never transliterate them into Latin letters in UI copy.
- No emoji in UI. No exclamation marks except inside quoted content.

## Colour

- `pp-pasupu` is a fill, never text on a light ground. Put `pp-on-pasupu` text and icons on it in every theme.
- One `pp-pasupu` fill per view does the shouting: the primary button. Active indicators, the progress fill and the marker may also use it, but never two competing yellow buttons.
- Body text is `pp-ink` on `pp-paper`, `pp-surface` or `pp-sunken`; secondary text is `pp-ink-muted` on the same grounds. Both pass 4.5:1 in light and dark.
- `pp-night` is for chrome that stays dark in both themes (nav bar, video frames, done badges) with `pp-on-night` / `pp-on-night-muted` text. Don't use `pp-ink` as a background: it turns light in dark mode.
- Danger is `pp-kumkum` on `pp-kumkum-soft`; success is `pp-leaf` on `pp-leaf-soft`. Always pair a status colour with a word or icon, never colour alone.
- Speakers and data series use `pp-series-1` to `pp-series-6` as fills with `pp-on-pasupu` text, in that order.
- Themes: light is the default; dark follows the OS, or set `data-theme="dark"` / `data-theme="light"` on `<html>`. Never hard-code a hex value in a component: every colour comes from a token.

## Type

- One family in two scripts: Anek Latin (`sans`) and Anek Telugu (`telugu`) share proportions, so mixed English and Telugu lines sit together. JetBrains Mono (`mono`) is only for numbers.
- Headings (`display`, `title`, `heading`, `subheading`) use Anek at 112% width (`font-stretch`), weight 700 to 800, with slight negative tracking. Body text stays at 100% width.
- Running text is `body`; field labels `label`; help text `hint` in `pp-ink-muted`; section kickers `eyebrow`.
- Telugu dialogue is `telugu-line`, a size larger than the English beside it, because Telugu glyphs read smaller at the same size.
- Timecodes, durations, counts and file sizes use `timecode` (`pp-num`), with tabular figures so columns line up.
- Load from Google Fonts: `Anek Latin` and `Anek Telugu` (wdth 75..125, wght 100..800) and `JetBrains Mono` 400 and 500.

## The marker

The signature is a subtitle-style yellow block behind one or two words (`pp-marker`): "Any video, now in తెలుగు". Use it once per page, on the word that carries the point, usually the Telugu one. Don't use it on whole sentences, on buttons, or as a highlight for search results.

## Space, radius and depth

- Space comes from the 4px steps `pp-space-1` (4) to `pp-space-7` (48). Card padding is `pp-space-4` on phones and `pp-space-5` on desktop; gaps between cards are `pp-space-6`.
- Radii: `pp-radius-sm` (6) for chips and inner pills, `pp-radius-md` (10) for buttons, fields and tracks, `pp-radius-lg` (16) for cards, dialogs and video frames, `pp-radius-full` for pills, switches and avatars.
- Cards lift with `pp-shadow-card` (a 1px ring plus soft depth), not a hard border; interactive cards move to `pp-shadow-card-hover`. Dialogs and menus use `pp-shadow-pop`.
- Don't put cards inside cards. Inside a card, group with `pp-sunken` wells or hairlines in `pp-line`.

## Motion

Pasupu motion is subtle production polish: you should feel it, not notice it.

- Easing: `--pp-ease-out` cubic-bezier(0.22, 1, 0.36, 1) for things arriving; `--pp-ease-in-out` (0.65, 0, 0.35, 1) for things changing in place; `--pp-ease-exit` (0.4, 0, 1, 1) for things leaving. Never plain `ease` or `linear` for UI.
- Durations: press 100ms, hover and colour 160ms, toggles, pills and progress 240ms, panels and screens 420ms. Smaller things move faster.
- Enter = materialize: opacity 0 to 1, rise 8px, blur 4px to 0. Exits are smaller and quicker (fade, 4px, 160ms).
- Selection indicators slide: one pill moves between segmented options or nav items instead of each option fading its own background.
- Icon swaps (copy to check, spinner to tick) cross-fade with scale 0.8 to 1 and a 4px blur.
- Buttons scale to 0.97 while pressed.
- Animate only `transform`, `opacity` and `filter`. Progress bars fill with `scaleX`, never `width`.
- Nothing loops to get attention: no pulsing dots, glowing rings or breathing buttons. A spinner is allowed only while work is actually running.
- Keyboard actions and high-frequency controls (typing, filtering) don't animate.
- Everything respects `prefers-reduced-motion`: CSS collapses durations; React apps wrap the tree in `<MotionConfig reducedMotion="user">`. Presets for `motion/react` are `materialize`, `crossfade`, `iconSwap`, `dialog`, `overlay`, `list` / `listItem`, `spring` and `slide`.

## States and focus

- Hover changes colour or shadow over 160ms; it never moves layout.
- Focus is a solid 2px `pp-focus` ring with a 2px offset (ink in light, pasupu in dark), at least 3:1 on every surface.
- Disabled primary buttons drop to `pp-sunken` with `pp-ink-muted` text and say why nearby ("Add a video to get started.").
- Unselected controls (a switch that's off) use `pp-control`, which holds 3:1 against `pp-surface` and `pp-sunken`.

## Iconography

- Lucide icons (lucide-react), 16px in controls and 18px in toolbars, at the default 2px stroke; 2.5 to 3 stroke only for small ticks.
- Icons inherit `currentColor`. A status icon takes its status colour (`pp-leaf`, `pp-kumkum`).
- There is no drawn logo: the mark is the Telugu letter తె set in Anek Telugu bold, `pp-on-pasupu` on a `pp-pasupu` rounded square (`pp-radius-md`), followed by the product name in Anek at 112% width.

## Using Pasupu in an app

- Tailwind v4: copy the `pasupu/` folder, then `@import "tailwindcss"; @import "./pasupu/pasupu.css";`. Utilities follow the token names (`bg-pasupu`, `text-ink-muted`, `bg-night`, `shadow-card`, `font-telugu`) and switch with the theme automatically.
- Any other stack: link `tokens.css`, `components.css` and `motion.css`, and use the `pp-` classes.
- React motion: `import { materialize, slide } from "./pasupu/motion"` with `motion/react`.
