import { useCallback, useEffect, useState } from "react";
import { uploadWithProgress } from "../lib/api";
import { formatBytes } from "../lib/pipeline";
import { readStored, writeStored } from "../lib/storage";

const REVIEW_KEY = "pasupu_review_first";
const ENGINE_KEY = "pasupu_voice_engine";
const ALLOWED = [".mp4", ".mov", ".mkv", ".webm"];

/**
 * The upload form: the chosen file (with a local preview), dubbing options and
 * upload progress. `submit` resolves to the created job, or null on failure.
 */
export default function useUploadForm({ maxUploadBytes, onError }) {
  const [video, setVideo] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [uploadProgress, setUploadProgress] = useState(null);
  const [options, setOptions] = useState(() => ({
    sourceLanguage: "auto",
    targetLanguage: "Telugu",
    backgroundLevel: 0.15,
    enableVisualLipsync: false,
    reviewFirst: readStored(REVIEW_KEY, "off") === "on",
    voiceEngine: readStored(ENGINE_KEY, "native") === "indicf5" ? "indicf5" : "native",
  }));

  // Revoke the local preview when it is replaced or the app unmounts.
  useEffect(() => () => previewUrl && URL.revokeObjectURL(previewUrl), [previewUrl]);

  const setOption = useCallback((key, value) => {
    setOptions((current) => ({ ...current, [key]: value }));
    if (key === "reviewFirst") writeStored(REVIEW_KEY, value ? "on" : "off");
    if (key === "voiceEngine") writeStored(ENGINE_KEY, value);
  }, []);

  const selectFile = useCallback(
    (file) => {
      if (!file) return;
      if (!ALLOWED.some((ext) => file.name.toLowerCase().endsWith(ext))) {
        onError("Please select a valid MP4, MOV, MKV, or WebM video file.");
        return;
      }
      // Reject before uploading rather than after hundreds of megabytes.
      if (maxUploadBytes && file.size > maxUploadBytes) {
        onError(`That video is ${formatBytes(file.size)}; the limit is ${formatBytes(maxUploadBytes)}. Trim or compress it first.`);
        return;
      }
      onError("");
      setVideo(file);
      setPreviewUrl(URL.createObjectURL(file));
    },
    [maxUploadBytes, onError],
  );

  const clear = useCallback(() => {
    setVideo(null);
    setPreviewUrl(null);
  }, []);

  const submit = useCallback(
    async (event) => {
      event?.preventDefault?.();
      onError("");
      if (!video) {
        onError("Please select a video file before starting the dubbing process.");
        return null;
      }
      const form = new FormData();
      form.append("video", video);
      form.append("source_language", options.sourceLanguage);
      form.append("target_language", options.targetLanguage);
      form.append("original_audio_level", String(options.backgroundLevel));
      form.append("enable_visual_lipsync", String(options.enableVisualLipsync));
      form.append("review_before_voicing", String(options.reviewFirst));
      form.append("voice_engine", options.voiceEngine);
      setUploadProgress(0);
      try {
        return await uploadWithProgress("/api/dubbing/jobs", form, setUploadProgress);
      } catch (err) {
        onError(err.message);
        return null;
      } finally {
        setUploadProgress(null);
      }
    },
    [video, options, onError],
  );

  return { video, previewUrl, uploadProgress, options, setOption, selectFile, clear, submit };
}
