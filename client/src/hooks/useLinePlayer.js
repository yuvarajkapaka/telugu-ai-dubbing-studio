import { useCallback, useEffect, useRef, useState } from "react";

/**
 * One shared audio element for line playback, so starting a line stops the
 * previous one. Modes:
 *   "dub"      the generated line
 *   "original" the source video's audio for that line's time range
 *   "compare"  the original, then the dub straight after
 * `playing` is `${mode}:${id}` while something plays, else null.
 */
export default function useLinePlayer() {
  const audioRef = useRef(null);
  const stopAtRef = useRef(null);
  const nextRef = useRef(null);
  const [playing, setPlaying] = useState(null);

  const getAudio = useCallback(() => {
    if (!audioRef.current && typeof Audio !== "undefined") {
      const audio = new Audio();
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
        else setPlaying(null);
      });
      audioRef.current = audio;
    }
    return audioRef.current;
  }, []);

  const stop = useCallback(() => {
    nextRef.current = null;
    stopAtRef.current = null;
    audioRef.current?.pause();
    setPlaying(null);
  }, []);

  useEffect(() => () => audioRef.current?.pause(), []);

  const start = useCallback(
    (key, src, from = 0, to = null) => {
      const audio = getAudio();
      if (!audio) return;
      stopAtRef.current = to;
      const begin = () => {
        audio.currentTime = from;
        audio.play().then(() => setPlaying(key)).catch(() => setPlaying(null));
      };
      if (audio.src !== src) {
        audio.src = src;
        audio.addEventListener("loadedmetadata", begin, { once: true });
        audio.load();
      } else {
        begin();
      }
    },
    [getAudio],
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
