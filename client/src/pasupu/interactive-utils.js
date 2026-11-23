/** Non-component helpers for pasupu/interactive.jsx (kept apart for fast refresh). */
import { useEffect, useState } from "react";
import { useReducedMotion } from "motion/react";

const FINE_POINTER = "(hover: hover) and (pointer: fine)";

/** True when pointer effects should run: a mouse/trackpad and motion allowed. */
export function useFinePointer() {
  const reduce = useReducedMotion();
  const [fine, setFine] = useState(() => typeof window !== "undefined" && window.matchMedia(FINE_POINTER).matches);
  useEffect(() => {
    const query = window.matchMedia(FINE_POINTER);
    const update = () => setFine(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return fine && !reduce;
}

/** Split text into grapheme clusters, so Indic vowel signs stay on their consonant. */
// Viramas of the Indic scripts, plus ZWJ/ZWNJ: a cluster ending in one of these
// joins the next consonant into a conjunct (ನ್ + ನ = ನ್ನ).
const JOINERS = /[्্੍્୍்్್്‌‍]$/;

export function graphemes(text, lang) {
  const parts =
    typeof Intl !== "undefined" && Intl.Segmenter
      ? [...new Intl.Segmenter(lang, { granularity: "grapheme" }).segment(text)].map((part) => part.segment)
      : Array.from(text);
  // Older segmenters split conjuncts; separate spans would then break shaping,
  // so glue any piece that ends in a virama/joiner onto the next one.
  const merged = [];
  for (const part of parts) {
    if (merged.length && JOINERS.test(merged[merged.length - 1])) merged[merged.length - 1] += part;
    else merged.push(part);
  }
  return merged;
}

