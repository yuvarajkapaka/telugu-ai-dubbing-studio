import { useEffect, useRef } from "react";
import { getVoiceLevel } from "../lib/voiceLevel";

/**
 * Ambient background: a band of voice waves behind the page header.
 *
 * `energy` (0-1) sets how lively the speech is: calm while idle, busy while
 * Telugu speech is being generated, settled when done. Changes ease in over
 * ~1s so state switches never jump. `accent` turns the lead wave yellow.
 *
 * While a line is playing (lib/voiceLevel), the waves swell with the actual
 * voice and warm toward turmeric: the backdrop listens with you.
 *
 * Accessibility and cost: draws one still frame (no loop) when `paused`,
 * under prefers-reduced-motion, while the tab is hidden, or while the band
 * is scrolled out of view. Colours come from Pasupu tokens and follow the theme.
 */
const LINES = 5;
const STEP = 6; // px between sample points

function readColors() {
  const css = getComputedStyle(document.documentElement);
  return {
    ink: css.getPropertyValue("--pp-ink").trim() || "#111111",
    pasupu: css.getPropertyValue("--pp-pasupu").trim() || "#ffd600",
  };
}

function hexToRgb(hex) {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export default function VoiceField({ energy = 0.35, accent = false, paused = false }) {
  const canvasRef = useRef(null);
  const target = useRef({ energy, accent: accent ? 1 : 0 });
  target.current = { energy, accent: accent ? 1 : 0 };
  // While paused, the still frame should still reflect the current stage;
  // while running, the loop reads `target` so it must not restart on changes.
  const stillEnergy = paused ? energy : 0;
  const stillAccent = paused ? accent : false;

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
    const dark = window.matchMedia("(prefers-color-scheme: dark)");
    let colors = readColors();
    let raf = 0;
    let visible = true;
    let width = 0;
    let height = 0;
    let t = 0;
    let last = performance.now();
    const live = { energy: target.current.energy, accent: target.current.accent, voice: 0 };

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function draw() {
      ctx.clearRect(0, 0, width, height);
      const [ir, ig, ib] = hexToRgb(colors.ink);
      const [pr, pg, pb] = hexToRgb(colors.pasupu);
      // Wide screens: waves fill the open space right of the headline and fade out
      // to the left so they never run behind text. Phones: a quieter band below it.
      const wide = width >= 900;
      const mid = height * (wide ? 0.36 : 0.86);
      const amp = height * (wide ? 0.08 + 0.22 * live.energy : 0.03 + 0.06 * live.energy) * (1 + 1.4 * live.voice);
      const fade = (r, g, b, a) => {
        if (!wide) return `rgba(${r}, ${g}, ${b}, ${a * 0.7})`;
        const grad = ctx.createLinearGradient(0, 0, width, 0);
        grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0)`);
        grad.addColorStop(0.32, `rgba(${r}, ${g}, ${b}, 0)`);
        grad.addColorStop(0.58, `rgba(${r}, ${g}, ${b}, ${a})`);
        grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, ${a})`);
        return grad;
      };
      const busy = 0.6 + live.energy * 1.4;

      for (let line = 0; line < LINES; line += 1) {
        const lead = line === 0;
        const offset = line * 0.9;
        ctx.beginPath();
        for (let x = 0; x <= width + STEP; x += STEP) {
          const u = x / Math.max(1, width);
          // Taper to zero at both edges so the band never ends abruptly.
          const taper = Math.sin(Math.PI * Math.min(1, Math.max(0, u)));
          // Syllable-like envelope that travels across the band.
          const syllables = 0.5 + 0.5 * Math.sin(x * 0.006 - t * 0.8 * busy + offset) * Math.sin(x * 0.0023 + t * 0.35 + offset * 0.5);
          const carrier =
            Math.sin(x * 0.018 + t * 1.6 * busy + offset * 1.7) * 0.6 +
            Math.sin(x * 0.041 - t * 2.3 * busy + offset) * 0.25 * live.energy;
          const y = mid + carrier * amp * syllables * taper * (1 - line * 0.12);
          if (x === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        if (lead) {
          const warm = Math.min(1, live.accent + live.voice);
          const a = 0.18 + 0.5 * warm;
          // Blend ink -> pasupu as the accent (or a playing voice) grows.
          const r = Math.round(ir + (pr - ir) * warm);
          const g = Math.round(ig + (pg - ig) * warm);
          const b = Math.round(ib + (pb - ib) * warm);
          ctx.strokeStyle = fade(r, g, b, a);
          ctx.lineWidth = 2;
        } else {
          ctx.strokeStyle = fade(ir, ig, ib, 0.11 - line * 0.014);
          ctx.lineWidth = 1.25;
        }
        ctx.stroke();
      }
    }

    function frame(now) {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      // Ease toward the target so stage changes glide (~1s time constant).
      const k = 1 - Math.exp(-dt * 2.5);
      live.energy += (target.current.energy - live.energy) * k;
      live.accent += (target.current.accent - live.accent) * k;
      // The voice reacts fast going up and settles slower, like a VU meter.
      const voice = getVoiceLevel();
      live.voice += (voice - live.voice) * (1 - Math.exp(-dt * (voice > live.voice ? 22 : 6)));
      t += dt;
      draw();
      raf = requestAnimationFrame(frame);
    }

    function sync() {
      cancelAnimationFrame(raf);
      const still = paused || reduce.matches || document.hidden || !visible;
      if (still) {
        live.energy = target.current.energy;
        live.accent = target.current.accent;
        draw();
      } else {
        last = performance.now();
        raf = requestAnimationFrame(frame);
      }
    }

    function onTheme() {
      colors = readColors();
      draw();
    }

    resize();
    const observer = new ResizeObserver(() => {
      resize();
      draw();
    });
    observer.observe(canvas);
    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    io.observe(canvas);
    const themeObserver = new MutationObserver(onTheme);
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    dark.addEventListener("change", onTheme);
    reduce.addEventListener("change", sync);
    document.addEventListener("visibilitychange", sync);
    sync();

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
      io.disconnect();
      themeObserver.disconnect();
      dark.removeEventListener("change", onTheme);
      reduce.removeEventListener("change", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [paused, stillEnergy, stillAccent]);

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 top-0 -z-0 h-[340px] overflow-hidden sm:h-[380px]"
      style={{
        maskImage: "linear-gradient(to bottom, black 55%, transparent)",
        WebkitMaskImage: "linear-gradient(to bottom, black 55%, transparent)",
      }}
    >
      <div
        className="absolute inset-0"
        style={{ background: "radial-gradient(60% 70% at 70% 30%, var(--pp-pasupu-soft), transparent 70%)", opacity: 0.55 }}
      />
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />
    </div>
  );
}
