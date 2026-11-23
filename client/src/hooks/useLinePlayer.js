import { useCallback, useEffect, useRef, useState } from "react";
import { setVoiceLevel } from "../lib/voiceLevel";

/**
 * One shared audio element for line playback, so starting a line stops the
 * previous one. Modes:
 *   "dub"      the generated line
 *   "original" the source video's audio for that line's time range
 *   "compare"  the original, then the dub straight after
 * `playing` is `${mode}:${id}` while something plays, else null.
 *
 * While audio plays, its loudness is published through lib/voiceLevel so the
 * playing button and the background waves can move with the real voice.
 * Metering needs CORS on the API; if a cross-origin load fails with it on, the
 * player falls back to a plain, unmetered element so playback never breaks.
 */
export default function useLinePlayer() {
  const audioRef = useRef(null);
  const stopAtRef = useRef(null);
  const nextRef = useRef(null);
  const meterRef = useRef({ ctx: null, analyser: null, data: null, raf: 0, enabled: true });
  const [playing, setPlaying] = useState(null);

  const stopMeter = useCallback(() => {
    cancelAnimationFrame(meterRef.current.raf);
    setVoiceLevel(0);
  }, []);

  const runMeter = useCallback(() => {
    const meter = meterRef.current;
    if (!meter.analyser) return;
    const tick = () => {
      meter.analyser.getFloatTimeDomainData(meter.data);
      let sum = 0;
      for (let i = 0; i < meter.data.length; i += 1) sum += meter.data[i] * meter.data[i];
      // Speech RMS sits around 0.05-0.25; map that onto 0-1.
      setVoiceLevel(Math.min(1, Math.sqrt(sum / meter.data.length) * 4.5));
      meter.raf = requestAnimationFrame(tick);
    };
    cancelAnimationFrame(meter.raf);
    meter.raf = requestAnimationFrame(tick);
  }, []);

  const getAudio = useCallback(() => {
    if (!audioRef.current && typeof Audio !== "undefined") {
      const audio = new Audio();
      if (meterRef.current.enabled) audio.crossOrigin = "anonymous";
      audio.addEventListener("timeupdate", () => {
        if (stopAtRef.current != null && audio.currentTime >= stopAtRef.current) {
          audio.pause();
          audio.dispatchEvent(new Event("ended"));
        }
      });
      audio.addEventListener("ended", () => {
        const next = nextRef.current;
        nextRef.current = null;
        stopAtRef.current = null;
        if (next) next();
        else {
          stopMeter();
          setPlaying(null);
        }
      });
      audio.addEventListener("play", runMeter);
      audio.addEventListener("pause", stopMeter);
      audioRef.current = audio;
    }
    return audioRef.current;
  }, [runMeter, stopMeter]);

  /** Route the element through an analyser once, inside the click that started playback. */
  const ensureMeter = useCallback((audio) => {
    const meter = meterRef.current;
    if (!meter.enabled || meter.analyser || typeof window.AudioContext === "undefined") return;
    try {
      meter.ctx = new window.AudioContext();
      const source = meter.ctx.createMediaElementSource(audio);
      meter.analyser = meter.ctx.createAnalyser();
      meter.analyser.fftSize = 1024;
      meter.data = new Float32Array(meter.analyser.fftSize);
      source.connect(meter.analyser);
      meter.analyser.connect(meter.ctx.destination);
    } catch {
      meter.enabled = false; // metering is a nicety; plain playback still works
    }
  }, []);

  const stop = useCallback(() => {
    nextRef.current = null;
    stopAtRef.current = null;
    audioRef.current?.pause();
    stopMeter();
    setPlaying(null);
  }, [stopMeter]);

  useEffect(
    () => () => {
      audioRef.current?.pause();
      stopMeter();
      meterRef.current.ctx?.close?.();
    },
    [stopMeter],
  );

  const start = useCallback(
    (key, src, from = 0, to = null) => {
      let audio = getAudio();
      if (!audio) return;
      ensureMeter(audio);
      meterRef.current.ctx?.resume?.();
      stopAtRef.current = to;
      const begin = () => {
        audio.currentTime = from;
        audio.play().then(() => setPlaying(key)).catch(() => setPlaying(null));
      };
      const onError = () => {
        // Cross-origin load refused (no CORS): retry once with a plain element.
        if (!meterRef.current.enabled || !audio.crossOrigin) return setPlaying(null);
        meterRef.current.enabled = false;
        audioRef.current = null;
        audio = getAudio();
        audio.src = src;
        audio.addEventListener("loadedmetadata", begin, { once: true });
        audio.load();
      };
      if (audio.src !== src) {
        audio.src = src;
        audio.addEventListener("loadedmetadata", begin, { once: true });
        audio.addEventListener("error", onError, { once: true });
        audio.load();
      } else {
        begin();
      }
    },
    [getAudio, ensureMeter],
  );

  /** Toggle playback of one line. `sources` = { dub, original } URLs; segment has start/end. */
  const toggle = useCallback(
    (mode, segment, sources) => {
      const key = `${mode}:${segment.id}`;
      if (playing === key) {
        stop();
        return;
      }
      nextRef.current = null;
      if (mode === "dub") start(key, sources.dub);
      else if (mode === "original") start(key, sources.original, segment.start, segment.end);
      else {
        // Compare: the original range, then the dub.
        start(key, sources.original, segment.start, segment.end);
        nextRef.current = () => start(key, sources.dub);
      }
    },
    [playing, start, stop],
  );

  return { playing, toggle, stop };
}
