/**
 * Pasupu — graphic building blocks (see graphics.css for the motifs).
 * Static illustrations in SVG + CSS: no images to load, themed by tokens.
 */

/** Four corner ticks around the parent (which must be `relative`). */
export function CropMarks({ gap, size, className = "" }) {
  const style = {};
  if (gap != null) style["--pp-crop-gap"] = `${gap}px`;
  if (size != null) style["--pp-crop-size"] = `${size}px`;
  return <span className={`pp-cropmarks ${className}`} style={style} aria-hidden="true" />;
}

/** "01 ── Title" section numeral. */
export function StepTitle({ n, children, as: Tag = "h2" }) {
  return (
    <Tag className="pp-step">
      <span className="pp-step-num">{String(n).padStart(2, "0")}</span>
      <span className="pp-step-title">{children}</span>
    </Tag>
  );
}

// Deterministic pseudo-random bar heights, so the waveform looks like speech
// (phrases with gaps) but never changes between renders.
function speechBars(count, seed) {
  let x = seed * 9301 + 49297;
  const rand = () => {
    x = (x * 9301 + 49297) % 233280;
    return x / 233280;
  };
  return Array.from({ length: count }, (_, i) => {
    const phrase = Math.sin((i / count) * Math.PI * 3.2 + seed) * 0.5 + 0.5;
    const gap = i % 13 === 12 || i % 29 === 28;
    return gap ? 0.08 : Math.max(0.12, Math.min(1, 0.2 + phrase * 0.55 + rand() * 0.35));
  });
}

/** A static speech waveform. `active` is the [from, to) fraction drawn in turmeric. */
export function Waveform({ bars = 64, seed = 3, active = [0, 0], height = 36, className = "", style }) {
  const heights = speechBars(bars, seed);
  return (
    <div className={`pp-wave ${className}`} style={{ height, ...style }} aria-hidden="true">
      {heights.map((h, i) => {
        const t = i / bars;
        return <i key={i} data-on={t >= active[0] && t < active[1]} style={{ height: `${Math.round(h * 100)}%` }} />;
      })}
    </div>
  );
}

/** Languages written in their own scripts ({English name: native name}); `active` is highlighted. */
export function ScriptRibbon({ names, active, className = "" }) {
  return (
    <div className={`pp-script-ribbon ${className}`} aria-label="Supported languages">
      {Object.entries(names).map(([language, name]) => (
        <span key={language} className="pp-script-word" title={language} data-active={language === active}>
          {name}
        </span>
      ))}
    </div>
  );
}

/** Page title with an eyebrow and a large outlined script letter behind it. */
export function PageHeader({ eyebrow, title, description, glyph = "తె", action }) {
  return (
    <div className="relative flex items-end justify-between gap-4 pt-2">
      <span lang="te" className="pp-watermark -top-6 right-24 hidden text-[9rem] sm:block" aria-hidden="true">
        {glyph}
      </span>
      <div className="relative">
        {eyebrow && <p className="pp-eyebrow mb-1.5">{eyebrow}</p>}
        <h1 className="font-display text-3xl font-extrabold tracking-tight sm:text-4xl">{title}</h1>
        {description && <p className="mt-1.5 max-w-xl text-sm text-ink-muted sm:text-[15px]">{description}</p>}
      </div>
      {action && <div className="relative shrink-0">{action}</div>}
    </div>
  );
}

/* ---------------- Empty-state illustrations ----------------
 * Line drawings in ink with one turmeric accent; 160x112 viewBox. */

const stroke = { fill: "none", stroke: "currentColor", strokeWidth: 1.5, strokeLinecap: "round", strokeLinejoin: "round" };

/** A film strip with three frames, the middle one "playing". */
export function ArtFilm() {
  return (
    <svg viewBox="0 0 160 112" className="h-28 w-40 text-ink-muted" aria-hidden="true">
      <g transform="rotate(-6 80 56)">
        <rect x="14" y="26" width="132" height="60" rx="6" {...stroke} />
        {Array.from({ length: 11 }, (_, i) => (
          <g key={i}>
            <rect x={20 + i * 11.5} y="30" width="6" height="4" rx="1" fill="currentColor" opacity="0.5" />
            <rect x={20 + i * 11.5} y="78" width="6" height="4" rx="1" fill="currentColor" opacity="0.5" />
          </g>
        ))}
        <rect x="22" y="40" width="34" height="32" rx="3" {...stroke} opacity="0.5" />
        <rect x="63" y="40" width="34" height="32" rx="3" fill="var(--pp-pasupu)" />
        <path d="M76 49 L86 56 L76 63 Z" fill="var(--pp-on-pasupu)" />
        <rect x="104" y="40" width="34" height="32" rx="3" {...stroke} opacity="0.5" />
      </g>
    </svg>
  );
}

/** A script page: English lines above, Telugu lines below with a turmeric marker. */
export function ArtScript() {
  return (
    <svg viewBox="0 0 160 112" className="h-28 w-40 text-ink-muted" aria-hidden="true">
      <rect x="40" y="8" width="80" height="96" rx="6" {...stroke} />
      <path d="M52 24 H96 M52 32 H104 M52 40 H84" {...stroke} opacity="0.45" />
      <rect x="49" y="52" width="58" height="12" rx="3" fill="var(--pp-pasupu)" />
      <text x="53" y="62" fontFamily="var(--pp-font-telugu)" fontSize="11" fontWeight="700" fill="var(--pp-on-pasupu)" lang="te">
        తెలుగు
      </text>
      <path d="M52 74 H100 M52 82 H90 M52 90 H96" {...stroke} opacity="0.45" />
      <path d="M118 70 l14 -14 l6 6 l-14 14 l-8 2 z" {...stroke} />
    </svg>
  );
}

/** Two speakers with voice arcs, one in turmeric. */
export function ArtVoices() {
  return (
    <svg viewBox="0 0 160 112" className="h-28 w-40 text-ink-muted" aria-hidden="true">
      <circle cx="52" cy="46" r="12" {...stroke} />
      <path d="M30 88 c0 -14 10 -24 22 -24 s22 10 22 24" {...stroke} />
      <circle cx="108" cy="46" r="12" fill="var(--pp-pasupu)" />
      <path d="M86 88 c0 -14 10 -24 22 -24 s22 10 22 24" fill="var(--pp-pasupu)" />
      <path d="M128 34 a16 16 0 0 1 0 24 M134 28 a24 24 0 0 1 0 36" {...stroke} />
    </svg>
  );
}

/** A glossary card: "A" and "అ" joined by an arrow. */
export function ArtGlossary() {
  return (
    <svg viewBox="0 0 160 112" className="h-28 w-40 text-ink-muted" aria-hidden="true">
      <rect x="18" y="30" width="48" height="52" rx="8" {...stroke} />
      <text x="42" y="66" textAnchor="middle" fontFamily="var(--pp-font-sans)" fontSize="26" fontWeight="800" fill="currentColor">
        A
      </text>
      <path d="M74 56 H88 M83 51 l5 5 l-5 5" {...stroke} />
      <rect x="94" y="30" width="48" height="52" rx="8" fill="var(--pp-pasupu)" />
      <text x="118" y="67" textAnchor="middle" fontFamily="var(--pp-font-telugu)" fontSize="28" fontWeight="800" fill="var(--pp-on-pasupu)" lang="te">
        అ
      </text>
    </svg>
  );
}

/** Illustrated empty state: art, title, one line of help and an optional action. */
export function EmptyState({ art, title, body, action, className = "" }) {
  return (
    <div className={`relative flex flex-col items-center gap-3 px-6 py-12 text-center ${className}`}>
      <div className="relative mb-1">{art}</div>
      <div className="space-y-1">
        <p className="font-display text-lg font-bold">{title}</p>
        <p className="mx-auto max-w-sm text-sm text-ink-muted">{body}</p>
      </div>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
