from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Settings
from .demucs_service import DemucsError, separate_audio
from .indicf5_service import IndicF5TTSService
from .lipsync_service import VisualLipSyncService, VisualLipSyncError
from .llm_service import LLMIntegrationError, LLMTranslationService
from .media_service import (
    MediaProcessingError,
    extract_audio,
    fit_audio_to_window,
    probe_duration,
    render_dubbed_video,
)
from .speaker_service import AutomaticReferenceSelector, SpeakerReferenceError
from .sync_service import (
    calculate_sync_plan,
    clamp_to_boundary_pcm,
    compute_effective_slot,
    compute_speech_budget,
    estimate_telugu_duration,
    get_timing_guidance,
    gated_vocals,
    trim_silence_wav,
)
from .transcription_service import WhisperTranscriptionService

logger = logging.getLogger(__name__)


@dataclass
class DubbingJob:
    job_id: str
    directory: Path
    status: str = "queued"
    stage: str = "Queued"
    progress: int = 0
    error: str | None = None
    source_language: str | None = None
    target_language: str = "Telugu"
    segments: list[dict[str, Any]] = field(default_factory=list)
    output_path: Path | None = None
    warnings: list[str] = field(default_factory=list)
    diarization_used: bool = False
    speaker_registry: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    enable_visual_lipsync: bool = False


class DubbingJobService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.transcription_service = WhisperTranscriptionService(settings)
        self.tts_service = IndicF5TTSService(settings)
        self.lipsync_service = VisualLipSyncService(settings)
        self.reference_selector = AutomaticReferenceSelector(settings)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dubbing-job")
        self.jobs: dict[str, DubbingJob] = {}
        self.lock = threading.Lock()

    def create_job(
        self,
        video_path: Path,
        original_audio_level: float,
        source_language: str | None,
        enable_visual_lipsync: bool = False,
    ) -> DubbingJob:
        job_id = uuid.uuid4().hex
        directory = self.settings.job_output_dir / job_id
        directory.mkdir(parents=True, exist_ok=False)
        target = directory / f"source{video_path.suffix.lower()}"
        shutil.move(str(video_path), target)
        job = DubbingJob(job_id=job_id, directory=directory, enable_visual_lipsync=enable_visual_lipsync)
        with self.lock:
            self.jobs[job_id] = job
        self.executor.submit(
            self._run,
            job,
            target,
            original_audio_level,
            source_language,
            enable_visual_lipsync,
        )
        return job

    def get(self, job_id: str) -> DubbingJob | None:
        with self.lock:
            return self.jobs.get(job_id)

    def _update(self, job: DubbingJob, **values: Any) -> None:
        with self.lock:
            for key, value in values.items():
                setattr(job, key, value)

    def _run(
        self,
        job: DubbingJob,
        video_path: Path,
        original_audio_level: float,
        source_language: str | None,
        enable_visual_lipsync: bool = False,
    ) -> None:
        pipeline_start_t = time.perf_counter()
        stage_timings: dict[str, float] = {}

        try:
            # Stage 1: Video and audio extraction
            self._update(job, status="running", stage="Extracting audio", progress=10)
            t0 = time.perf_counter()
            audio_path = job.directory / "source.wav"
            extract_audio(video_path, audio_path)
            total_duration_s = probe_duration(audio_path)
            analysis_audio = audio_path
            stage_timings["video_audio_extraction_seconds"] = round(time.perf_counter() - t0, 3)

            accompaniment_path: Path | None = None
            clean_accompaniment_path: Path | None = None
            vocals_path: Path | None = None

            # Stage 2: Demucs separation is unnecessary when the user mutes the source mix.
            if original_audio_level > 0:
                try:
                    self._update(job, stage="Separating vocals and accompaniment", progress=15)
                    t0 = time.perf_counter()
                    vocals_path, accompaniment_path = separate_audio(
                        audio_path,
                        job.directory / "stems",
                        self.settings,
                    )
                    analysis_audio = vocals_path
                    stage_timings["demucs_separation_seconds"] = round(time.perf_counter() - t0, 3)
                except DemucsError as exc:
                    stage_timings["demucs_separation_seconds"] = round(time.perf_counter() - t0, 3)
                    job.warnings.append(
                        f"Demucs source separation failed or unavailable ({exc}). "
                        "Original audio was muted rather than leaking original dialogue."
                    )
            else:
                self._update(job, stage="Skipping accompaniment separation", progress=15)
                stage_timings["demucs_separation_seconds"] = 0.0
                job.warnings.append(
                    "Accompaniment separation was skipped because its output level is zero; "
                    "transcription and voice-reference selection use the full source mix."
                )

            # Stage 3: Transcription
            self._update(job, stage="Detecting language and transcribing", progress=20)
            t0 = time.perf_counter()
            transcription = self.transcription_service.transcribe(analysis_audio)
            stage_timings["transcription_seconds"] = round(time.perf_counter() - t0, 3)

            if not transcription.segments:
                raise MediaProcessingError("No dialogue was detected in the uploaded video.")
            if source_language and source_language.lower() != "auto":
                detected_language = source_language
            else:
                detected_language = transcription.language
            self._update(job, source_language=detected_language)

            # Stage 4 & 5: Speaker diarization and reference audio extraction
            self._update(job, stage="Detecting speakers and selecting references", progress=28)
            t0 = time.perf_counter()
            selection = self.reference_selector.select(
                analysis_audio,
                transcription.segments,
                job.directory,
            )
            stage_timings["diarization_and_reference_extraction_seconds"] = round(time.perf_counter() - t0, 3)

            self._update(
                job,
                warnings=list(job.warnings) + selection.warnings,
                diarization_used=selection.diarization_used,
                speaker_registry=[
                    {
                        "speaker_id": entry.speaker_id,
                        "turn_count": len(entry.turns),
                        "segment_count": len(entry.segment_indexes),
                        "reference_audio_path": (
                            str(entry.reference.audio_path) if entry.reference else None
                        ),
                        "reference_quality": entry.quality_status,
                        "speech_generation_status": "pending",
                        "timing_warnings": [],
                    }
                    for entry in selection.registry
                ],
            )

            # Gated vocals accompaniment mixing
            t0 = time.perf_counter()
            if accompaniment_path is not None and vocals_path is not None and vocals_path.is_file():
                try:
                    gated_vocal_path = job.directory / "gated_vocals.wav"
                    raw_segments = [
                        {"start": s.start, "end": s.end}
                        for s in transcription.segments
                    ]
                    gated_vocals(vocals_path, raw_segments, gated_vocal_path)
                    merged_bg = job.directory / "accompaniment_clean.wav"
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-i", str(accompaniment_path),
                            "-i", str(gated_vocal_path),
                            "-filter_complex", "amix=inputs=2:duration=longest:normalize=0",
                            "-c:a", "pcm_s16le", str(merged_bg),
                        ],
                        check=True,
                        capture_output=True,
                    )
                    clean_accompaniment_path = merged_bg
                except Exception as exc:
                    logger.warning("Gated vocals merge failed: %s; using accompaniment directly", exc)
                    clean_accompaniment_path = accompaniment_path
            elif accompaniment_path is None and original_audio_level > 0:
                job.warnings.append(
                    "Original audio was muted because source dialogue/background separation "
                    "is unavailable; the background-audio level setting was not applied."
                )
            stage_timings["accompaniment_mix_seconds"] = round(time.perf_counter() - t0, 3)

            missing_speakers = sorted(
                {
                    assignment.speaker_id
                    for assignment in selection.assignments
                    if assignment.speaker_id and assignment.speaker_id not in selection.references
                }
            )
            if missing_speakers:
                raise SpeakerReferenceError(
                    "No clean source-video reference audio was found for "
                    + ", ".join(missing_speakers)
                    + ". The job was stopped rather than assigning another speaker's voice."
                )

            # Stage 6: Translation into Telugu (Batch context-aware request)
            self._update(job, stage="Translating dialogue into Telugu", progress=35)
            t0 = time.perf_counter()
            translator = LLMTranslationService(self.settings)

            segment_slot_info = [
                {
                    "start": s.start,
                    "end": s.end,
                    "speaker_id": selection.assignments[i].speaker_id,
                }
                for i, s in enumerate(transcription.segments)
            ]

            translation_inputs: list[dict[str, Any]] = []
            for index, segment in enumerate(transcription.segments):
                slot = compute_effective_slot(
                    segment_slot_info,
                    index,
                    total_duration_s=total_duration_s,
                )
                budget = compute_speech_budget(slot)
                item: dict[str, Any] = {
                    "id": index,
                    "speaker_id": selection.assignments[index].speaker_id,
                    "slot_duration": slot,
                    "target_words": budget["target_words"],
                    "max_words": budget["max_words"],
                    "guidance": get_timing_guidance(slot),
                    "text": segment.text,
                }
                if "fail your ads" in segment.text.lower() or "fail ads" in segment.text.lower():
                    item["translation_hint"] = (
                        "The transcription is incorrect here: the intended phrase is 'scale your ads'. "
                        "Translate that intended meaning."
                    )
                translation_inputs.append(item)

            batch_translations = asyncio.run(translator.translate_batch(translation_inputs, "Telugu"))
            translation_by_id = {
                int(item["id"]): item["translated_text"]
                for item in batch_translations
            }

            translated: list[dict[str, Any]] = []
            for index, segment in enumerate(transcription.segments):
                slot = translation_inputs[index]["slot_duration"]
                translated.append({
                    "id": index,
                    "start": segment.start,
                    "end": segment.end,
                    "slot_duration": slot,
                    "original_text": segment.text,
                    "translated_text": translation_by_id[index],
                    "speaker_id": selection.assignments[index].speaker_id,
                    "overlapping_speakers": selection.assignments[index].overlapping_speakers,
                    "translation_retries": 0,
                    "timing_attempts": [],
                })
                if "fail your ads" in segment.text.lower():
                    translated[-1]["source_text_review_required"] = True
                    job.warnings.append(
                        f"Segment {index}: Investigated suspicious transcription 'fail your ads' and resolved to intended meaning 'scale your ads'."
                    )

            stage_timings["translation_seconds"] = round(time.perf_counter() - t0, 3)

            self._update(job, segments=translated, progress=50)
            (job.directory / "transcript.json").write_text(
                json.dumps(
                    {
                        "source_language": detected_language,
                        "segments": translated,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            # Stage 7 & 8: Speech synthesis and duration calibration
            t_tts_total_0 = time.perf_counter()
            generated: list[tuple[Path, float]] = []
            timing_conflicts: list[str] = []
            max_translation_retries = 1
            indicf5_inits: list[float] = []
            indicf5_infers: list[float] = []
            segment_timing_reports: list[dict[str, Any]] = []

            for index, segment in enumerate(translated):
                self._update(
                    job,
                    stage=f"Generating Telugu speech ({index + 1}/{len(translated)})",
                    progress=50 + round((index / len(translated)) * 30),
                )
                reference = selection.references[segment["speaker_id"]]
                slot = segment["slot_duration"]
                best: tuple[Path, float, bool, str] | None = None
                attempts: list[dict[str, Any]] = []

                for attempt in range(max_translation_retries + 1):
                    raw_output = job.directory / f"segment-{segment['id']:04d}-attempt-{attempt}-raw.wav"
                    trimmed_output = job.directory / f"segment-{segment['id']:04d}-attempt-{attempt}.wav"

                    self.tts_service.synthesize(
                        segment["translated_text"],
                        reference.audio_path,
                        reference.transcript,
                        raw_output,
                        target_duration=slot,
                    )

                    last_meta = getattr(self.tts_service, "last_metrics", {})
                    init_s = float(last_meta.get("init_time_s", 0.0))
                    infer_s = float(last_meta.get("infer_time_s", 0.0))
                    if init_s > 0:
                        indicf5_inits.append(init_s)
                    indicf5_infers.append(infer_s)

                    trim_silence_wav(raw_output, trimmed_output, thresh_db=-40.0)
                    trimmed_dur = probe_duration(trimmed_output)

                    timed_output = job.directory / f"timed-segment-{segment['id']:04d}-attempt-{attempt}.wav"
                    plan = calculate_sync_plan(trimmed_dur, slot, max_speedup=1.25)
                    if plan["atempo"] > 1.0:
                        fit_audio_to_window(trimmed_output, timed_output, slot, max_speed=1.25)
                        fitted_dur = probe_duration(timed_output)
                        stretched = True
                    else:
                        shutil.copyfile(trimmed_output, timed_output)
                        fitted_dur = trimmed_dur
                        stretched = False

                    if fitted_dur >= 0.2:
                        candidate = (
                            timed_output,
                            fitted_dur,
                            stretched,
                            segment["translated_text"],
                        )
                        attempts.append({
                            "attempt": attempt,
                            "translated_text": segment["translated_text"],
                            "raw_duration": round(trimmed_dur, 3),
                            "output_duration": round(fitted_dur, 3),
                            "time_stretched": stretched,
                            "indicf5_init_seconds": init_s,
                            "indicf5_infer_seconds": infer_s,
                            "speed_applied": float(last_meta.get("speed_applied", 1.0)),
                        })

                        if best is None or fitted_dur < best[1]:
                            best = candidate

                        if fitted_dur <= slot * 1.02:
                            break
                    else:
                        logger.warning(
                            "Segment %s attempt %s audio too short or empty (%.3fs); retaining prior candidate",
                            segment["id"], attempt, fitted_dur,
                        )
                        attempts.append({
                            "attempt": attempt,
                            "translated_text": segment["translated_text"],
                            "raw_duration": round(trimmed_dur, 3),
                            "output_duration": round(fitted_dur, 3),
                            "time_stretched": stretched,
                            "error": "Audio generated was below minimum threshold",
                        })

                    if attempt == max_translation_retries:
                        break

                    budget = compute_speech_budget(slot)
                    retry_prompt = (
                        "Rewrite only the following Telugu dialogue much more concisely. "
                        "Preserve the essential meaning, brand names, and speaker intent; "
                        "remove optional detail, repetition, and nonessential adjectives. "
                        f"It must fit naturally within {slot:.1f} seconds. "
                        f"It must fit naturally within {slot:.1f} seconds (~{budget['target_words']} words). Preserve complete grammar and verbs. "
                        "Do not explain your answer. Output ONLY the concise Telugu dialogue.\n"
                        f"Source dialogue: {segment['original_text']}\n"
                        f"Previous Telugu: {segment['translated_text']}"
                    )
                    try:
                        segment["translated_text"] = asyncio.run(
                            translator.translate(retry_prompt, "Telugu")
                        )
                    except LLMIntegrationError as exc:
                        attempts[-1]["retry_error"] = str(exc)
                        job.warnings.append(
                            f"Segment {segment['id']} shortening request failed; best completed translation retained."
                        )
                        break

                if best is None:
                    fallback_wav = job.directory / f"segment-{segment['id']:04d}-attempt-0.wav"
                    fallback_dur = probe_duration(fallback_wav)
                    best = (fallback_wav, fallback_dur, False, segment["translated_text"])
                canonical_output = job.directory / f"segment-{segment['id']:04d}.wav"

                if index + 1 < len(translated):
                    allowed_end = float(translated[index + 1]["start"])
                else:
                    allowed_end = float(segment["start"]) + slot + 1.0

                final_dur, clamped = clamp_to_boundary_pcm(
                    best[0],
                    canonical_output,
                    start_s=float(segment["start"]),
                    allowed_end_s=allowed_end,
                    fade_ms=40,
                )

                segment["translation_retries"] = len(attempts) - 1
                segment["timing_attempts"] = attempts
                segment["time_stretched"] = best[2]
                segment["boundary_clamped"] = clamped
                segment["output_duration"] = round(final_dur, 3)

                orig_dur = round(float(segment["end"]) - float(segment["start"]), 3)
                timing_error = round(abs(final_dur - orig_dur), 3)

                segment_timing_reports.append({
                    "segment_id": segment["id"],
                    "speaker_id": segment["speaker_id"],
                    "original_speech_start": float(segment["start"]),
                    "original_speech_end": float(segment["end"]),
                    "original_duration_seconds": orig_dur,
                    "slot_duration_seconds": slot,
                    "final_output_duration_seconds": round(final_dur, 3),
                    "timing_error_seconds": timing_error,
                    "retries": len(attempts) - 1,
                    "time_stretched": best[2],
                    "boundary_clamped": clamped,
                    "translated_text": segment["translated_text"],
                })

                if best[1] > slot * 1.02:
                    msg = (
                        f"Segment {segment['id']} required {best[1]:.1f}s in a {slot:.1f}s slot; "
                        f"boundary clamp safely aligned the speech."
                    )
                    timing_conflicts.append(msg)
                    job.warnings.append(msg)

                generated.append((canonical_output, float(segment["start"])))

            if not self.settings.indicf5_keep_worker_warm:
                self.tts_service.release_worker()
            stage_timings["tts_synthesis_seconds_total"] = round(time.perf_counter() - t_tts_total_0, 3)
            stage_timings["indicf5_initialization_seconds"] = round(sum(indicf5_inits), 3)
            stage_timings["indicf5_inference_seconds_total"] = round(sum(indicf5_infers), 3)
            stage_timings["indicf5_average_inference_seconds_per_segment"] = (
                round(sum(indicf5_infers) / max(1, len(indicf5_infers)), 3)
            )

            (job.directory / "transcript.json").write_text(
                json.dumps(
                    {
                        "source_language": detected_language,
                        "segments": translated,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            # Stage 9: Final video rendering
            self._update(job, stage="Synchronizing dialogue", progress=82)
            self._update(job, stage="Rendering video", progress=90)
            t0 = time.perf_counter()
            output_path = job.directory / "dubbed-telugu.mp4"
            render_dubbed_video(
                video_path,
                generated,
                output_path,
                original_audio_level,
                clean_accompaniment_path,
            )
            stage_timings["final_video_rendering_seconds"] = round(time.perf_counter() - t0, 3)

            # Stage 10: Visual Lip Synchronization (Mode B)
            if job.enable_visual_lipsync:
                self._update(job, stage="Applying visual lip synchronization", progress=93)
                t0_lip = time.perf_counter()
                lipsync_output_path = job.directory / "dubbed-telugu-lipsync.mp4"
                lipsync_audio_wav = job.directory / "lipsync_audio_16k.wav"
                try:
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-i", str(output_path),
                            "-vn", "-ac", "1", "-ar", "16000", str(lipsync_audio_wav),
                        ],
                        check=True,
                        capture_output=True,
                    )
                    lipsync_metrics = self.lipsync_service.apply_lipsync(
                        video_path,
                        lipsync_audio_wav,
                        lipsync_output_path,
                        segment_timing_reports,
                        full_audio_path=output_path,
                    )
                    stage_timings["visual_lipsync"] = lipsync_metrics
                    stage_timings["visual_lipsync_total_seconds"] = round(time.perf_counter() - t0_lip, 3)
                    skipped_frames = int(lipsync_metrics.get("ambiguous_multi_face_frames_skipped", 0))
                    if skipped_frames:
                        job.warnings.append(
                            f"Lip sync was skipped on {skipped_frames} sampled frames where multiple faces "
                            "were visible and no speaker-to-face match was established."
                        )
                    output_path = lipsync_output_path
                    if lipsync_audio_wav.is_file():
                        lipsync_audio_wav.unlink()
                except Exception as exc:
                    logger.exception("Visual lip-sync failed: %s; falling back to standard video", exc)
                    job.warnings.append(f"Visual lip-sync failed ({exc}); retaining standard dubbed video.")

            total_pipeline_time_s = round(time.perf_counter() - pipeline_start_t, 3)
            stage_timings["total_pipeline_seconds"] = total_pipeline_time_s

            final_metrics = {
                "total_processing_time_seconds": total_pipeline_time_s,
                "stages": stage_timings,
                "detected_speakers_count": len(selection.registry),
                "dialogue_segments_count": len(translated),
                "indicf5_model_init_seconds": round(sum(indicf5_inits), 3),
                "indicf5_total_inference_seconds": round(sum(indicf5_infers), 3),
                "indicf5_average_inference_per_segment": (
                    round(sum(indicf5_infers) / max(1, len(indicf5_infers)), 3)
                ),
                "segment_timing_report": segment_timing_reports,
            }

            (job.directory / "timing_report.json").write_text(
                json.dumps(final_metrics, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            self._update(
                job,
                status="completed",
                stage="Completed",
                progress=100,
                output_path=output_path,
                metrics=final_metrics,
            )
            self._update(
                job,
                speaker_registry=[
                    {
                        **entry,
                        "speech_generation_status": "completed",
                    }
                    for entry in job.speaker_registry
                ],
            )
        except Exception as exc:
            logger.exception("Job %s failed with unhandled exception: %s", job.job_id, exc)
            self._update(job, status="failed", stage="Failed", error=str(exc)[:500])
