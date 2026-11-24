from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .config import Settings
from .demucs_service import DemucsError, separate_audio
from .indicf5_service import MAX_SPEED, IndicF5Error, IndicF5TTSService
from .native_voice import (
    BASE_VOICES,
    NATIVE_PRESHORTEN_SPEEDUP,
    engine_for,
    estimated_native_seconds,
    native_voices,
)
from .library_service import GlossaryStore, VoiceLibrary
from .lipsync_service import VisualLipSyncService
from .llm_service import LLMIntegrationError, LLMTranslationService, needs_script_fix
from .media_service import (
    MediaProcessingError,
    extract_audio,
    extract_mono_16k,
    fit_audio_to_window,
    mix_tracks,
    probe_duration,
    render_dubbed_video,
)
from .speaker_service import AutomaticReferenceSelector, SpeakerReferenceError
from .sync_service import (
    calculate_sync_plan,
    clamp_to_boundary_pcm,
    compute_effective_slot,
    compute_speech_budget,
    get_timing_guidance,
    gated_vocals,
    trim_silence_wav,
)
from .take_check import TakeChecker
from .transcription_service import WhisperTranscriptionService

logger = logging.getLogger(__name__)

# Post-synthesis headroom: atempo can speed a clip up by this much.
ATEMPO_MAX_SPEED = 1.25
# IndicF5 output is ~12% shorter than F5's size estimate after silence trimming.
F5_TRIM_FACTOR = 0.88
# Shorten a translation before synthesis when the speed it would need exceeds
# what IndicF5 + atempo can deliver. Calibrated against past job timing reports.
PRESHORTEN_SPEED_THRESHOLD = MAX_SPEED * ATEMPO_MAX_SPEED / F5_TRIM_FACTOR * 0.95  # ~4.05

# Languages IndicF5 can speak (its 11 training languages).
SUPPORTED_TARGET_LANGUAGES = (
    "Telugu", "Hindi", "Tamil", "Kannada", "Malayalam", "Marathi",
    "Bengali", "Gujarati", "Odia", "Punjabi", "Assamese",
)

ACTIVE_STATUSES = {"queued", "running"}
EDITABLE_STATUSES = {"awaiting_review", "completed"}
MAX_SEGMENT_TEXT = 2000

_PERSISTED_FIELDS = (
    "job_id",
    "status",
    "stage",
    "progress",
    "error",
    "source_language",
    "target_language",
    "segments",
    "warnings",
    "diarization_used",
    "speaker_registry",
    "metrics",
    "enable_visual_lipsync",
    "created_at",
    "updated_at",
    "video_name",
    "original_audio_level",
    "require_review",
    "context",
    "voice_overrides",
    "glossary",
    "version",
)

# Files kept after a job finishes when intermediates are cleaned up. Per-line
# audio and the background stem stay so single lines can be regenerated later.
_KEEP_FILES = {"job.json", "transcript.json", "timing_report.json", "references.json", "background.wav"}
_KEEP_DIRS = {"references"}


class JobCancelled(Exception):
    pass


class JobStateError(Exception):
    """A request that does not fit the job's current state (or names unknown items)."""

    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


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
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    video_name: str | None = None
    original_audio_level: float = 0.15
    require_review: bool = False
    # Pipeline state that later phases (approve, regenerate) need after the
    # analysing phase has finished: file names, references, timings.
    context: dict[str, Any] = field(default_factory=dict)
    # speaker_id -> saved voice_id chosen during review.
    voice_overrides: dict[str, str] = field(default_factory=dict)
    # Name spellings the reviewer settled on, reused when lines are shortened later.
    glossary: list[dict[str, Any]] = field(default_factory=list)
    # Bumped on every change so event streams know when to push.
    version: int = 0


class DubbingJobService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.transcription_service = WhisperTranscriptionService(settings)
        self.tts_service = IndicF5TTSService(settings)
        self.take_checker = TakeChecker(self.transcription_service)
        self.lipsync_service = VisualLipSyncService(settings)
        self.reference_selector = AutomaticReferenceSelector(settings)
        self.voice_library = VoiceLibrary(settings)
        self.glossary_store = GlossaryStore(settings)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dubbing-job")
        self.jobs: dict[str, DubbingJob] = {}
        self.lock = threading.Lock()
        self._cancel_events: dict[str, threading.Event] = {}
        self._started_at: dict[str, float] = {}
        self._load_existing_jobs()

    # ------------------------------------------------------------ lifecycle

    def create_job(
        self,
        video_path: Path,
        original_audio_level: float,
        source_language: str | None,
        enable_visual_lipsync: bool = False,
        target_language: str = "Telugu",
        require_review: bool | None = None,
        video_name: str | None = None,
        voice_engine: str | None = None,
    ) -> DubbingJob:
        job_id = uuid.uuid4().hex
        directory = self.settings.job_output_dir / job_id
        directory.mkdir(parents=True, exist_ok=False)
        target = directory / f"source{video_path.suffix.lower()}"
        shutil.move(str(video_path), target)
        job = DubbingJob(
            job_id=job_id,
            directory=directory,
            enable_visual_lipsync=enable_visual_lipsync,
            target_language=target_language,
            video_name=(video_name or "")[:200] or None,
            original_audio_level=original_audio_level,
            require_review=self.settings.job_review_default if require_review is None else bool(require_review),
            context={
                "video_file": target.name,
                "requested_source_language": source_language,
                "voice_engine": engine_for(voice_engine or self.settings.tts_engine, target_language),
            },
        )
        with self.lock:
            self.jobs[job_id] = job
            self._persist(job)
        self._submit(job, self._phase_analyse)
        return job

    def get(self, job_id: str) -> DubbingJob | None:
        with self.lock:
            return self.jobs.get(job_id)

    def list_jobs(self, limit: int = 50) -> list[DubbingJob]:
        with self.lock:
            jobs = list(self.jobs.values())
        jobs.sort(key=lambda job: job.created_at or 0, reverse=True)
        return jobs[: max(1, limit)]

    def queue_position(self, job: DubbingJob) -> int:
        """1-based position among queued jobs, 0 when not queued."""
        if job.status != "queued":
            return 0
        with self.lock:
            queued = sorted(
                (j for j in self.jobs.values() if j.status == "queued"),
                key=lambda j: j.updated_at or 0,
            )
        return next((i for i, j in enumerate(queued, start=1) if j.job_id == job.job_id), 0)

    def cancel(self, job_id: str) -> DubbingJob:
        job = self._require(job_id)
        if job.status == "queued" and job.output_path is not None and job.output_path.is_file():
            # A queued regeneration: drop it and keep the finished video.
            self._warn(job, "Regeneration was cancelled. The previous video is still available.")
            self._update(job, status="completed", stage="Completed", progress=100)
        elif job.status in {"queued", "awaiting_review"}:
            # A queued job is skipped when the executor reaches it.
            self._update(job, status="cancelled", stage="Cancelled", error=None)
        elif job.status == "running":
            self._cancel_event(job).set()
            self._update(job, stage=f"Cancelling: {job.stage}")
        else:
            raise JobStateError(f"A {job.status} job cannot be cancelled.")
        return job

    def delete(self, job_id: str) -> None:
        job = self._require(job_id)
        if job.status in ACTIVE_STATUSES:
            raise JobStateError("Cancel the job before deleting it.")
        with self.lock:
            self.jobs.pop(job_id, None)
        shutil.rmtree(job.directory, ignore_errors=True)

    def update_segments(self, job_id: str, edits: list[dict[str, Any]]) -> DubbingJob:
        """Edit translated text and/or speaker of lines during review or after completion."""
        job = self._require(job_id)
        if job.status not in EDITABLE_STATUSES:
            raise JobStateError("Lines can be edited while the script is waiting for review or after the job completes.")
        by_id = {int(segment["id"]): segment for segment in job.segments}
        speakers = set(self._reference_specs(job)) | set(job.voice_overrides)
        speakers |= {entry["speaker_id"] for entry in job.speaker_registry}
        changes: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for edit in edits:
            try:
                segment = by_id[int(edit["id"])]
            except (KeyError, TypeError, ValueError):
                raise JobStateError(f"Line {edit.get('id')!r} does not exist in this job.", 404) from None
            update: dict[str, Any] = {}
            if "translated_text" in edit and edit["translated_text"] is not None:
                text = " ".join(str(edit["translated_text"]).split())
                if not text:
                    raise JobStateError(f"Line {segment['id']} cannot be empty.", 422)
                if len(text) > MAX_SEGMENT_TEXT:
                    raise JobStateError(f"Line {segment['id']} is longer than {MAX_SEGMENT_TEXT} characters.", 422)
                if text != segment["translated_text"]:
                    update["translated_text"] = text
            if edit.get("speaker_id") is not None:
                speaker = str(edit["speaker_id"])
                if speaker not in speakers:
                    raise JobStateError(f"Speaker {speaker!r} does not exist in this job.", 422)
                if speaker != segment.get("speaker_id"):
                    update["speaker_id"] = speaker
            if update:
                changes.append((segment, update))
        if not changes:
            return job
        with self.lock:
            for segment, update in changes:
                if "translated_text" in update:
                    segment.setdefault("machine_translated_text", segment["translated_text"])
                    segment["edited"] = True
                segment.update(update)
                if job.status == "completed":
                    segment["needs_regeneration"] = True
            job.segments = list(job.segments)
            self._touch(job)
            self._persist(job)
        self._write_transcript(job, job.source_language, job.segments)
        return job

    def set_voice_overrides(self, job_id: str, overrides: dict[str, str | None]) -> DubbingJob:
        """Use a saved voice for a detected speaker (None restores the voice from the video)."""
        job = self._require(job_id)
        if job.status not in EDITABLE_STATUSES:
            raise JobStateError("Voices can be changed while the script is waiting for review or after the job completes.")
        speakers = {entry["speaker_id"] for entry in job.speaker_registry}
        updated = dict(job.voice_overrides)
        for speaker, voice_id in overrides.items():
            if speaker not in speakers:
                raise JobStateError(f"Speaker {speaker!r} does not exist in this job.", 422)
            if voice_id:
                if self.voice_library.get(voice_id) is None:
                    raise JobStateError(f"Saved voice {voice_id!r} was not found.", 404)
                updated[speaker] = voice_id
            else:
                updated.pop(speaker, None)
        with self.lock:
            changed = {s for s in set(updated) | set(job.voice_overrides) if updated.get(s) != job.voice_overrides.get(s)}
            job.voice_overrides = updated
            for entry in job.speaker_registry:
                entry["voice_id"] = updated.get(entry["speaker_id"])
            if job.status == "completed":
                for segment in job.segments:
                    if segment.get("speaker_id") in changed:
                        segment["needs_regeneration"] = True
            self._touch(job)
            self._persist(job)
        return job

    def set_base_voices(self, job_id: str, choices: dict[str, str]) -> DubbingJob:
        """Pick the native voice ("auto", "male", "female") a speaker's lines start from."""
        job = self._require(job_id)
        if job.status not in EDITABLE_STATUSES:
            raise JobStateError("Voices can be changed while the script is waiting for review or after the job completes.")
        entries = {entry["speaker_id"]: entry for entry in job.speaker_registry}
        for speaker, choice in choices.items():
            if speaker not in entries:
                raise JobStateError(f"Speaker {speaker!r} does not exist in this job.", 422)
            if choice not in BASE_VOICES:
                raise JobStateError(f"Voice must be one of {', '.join(BASE_VOICES)}.", 422)
        with self.lock:
            for speaker, choice in choices.items():
                if (entries[speaker].get("base_voice") or "auto") == choice:
                    continue
                entries[speaker]["base_voice"] = choice
                if job.status == "completed":
                    for segment in job.segments:
                        if segment.get("speaker_id") == speaker:
                            segment["needs_regeneration"] = True
            job.segments = list(job.segments)
            self._touch(job)
            self._persist(job)
        return job

    def approve(self, job_id: str) -> DubbingJob:
        """Continue a job that paused for script review."""
        job = self._require(job_id)
        if job.status != "awaiting_review":
            raise JobStateError("Only a job waiting for review can be approved.")
        missing = self._missing_speakers(job)
        if missing:
            raise JobStateError(
                "Choose a saved voice for " + ", ".join(missing) + " first: no clean reference was found in the video.",
                422,
            )
        self._update(job, status="queued", stage="Queued for voice generation")
        self._submit(job, self._phase_produce)
        return job

    def regenerate(self, job_id: str, segment_ids: list[int] | None = None) -> DubbingJob:
        """Re-synthesize some lines of a completed job and render the video again."""
        job = self._require(job_id)
        if job.status != "completed":
            raise JobStateError("Lines can be regenerated once the job has completed.")
        known = {int(segment["id"]) for segment in job.segments}
        if segment_ids is None:
            targets = sorted(int(s["id"]) for s in job.segments if s.get("needs_regeneration"))
        else:
            targets = sorted({int(i) for i in segment_ids})
        unknown = [i for i in targets if i not in known]
        if unknown:
            raise JobStateError(f"Line(s) {unknown} do not exist in this job.", 404)
        if not targets:
            raise JobStateError("No lines were selected for regeneration.", 422)
        if not job.context.get("references") or not job.context.get("video_file"):
            raise JobStateError(
                "This job was made by an older version of the studio and cannot regenerate single lines. "
                "Dub the video again to edit it.",
                409,
            )
        missing = self._missing_speakers(job)
        if missing:
            raise JobStateError("No voice is available for " + ", ".join(missing) + ".", 422)
        self._update(job, status="queued", stage=f"Queued to regenerate {len(targets)} line(s)", progress=0)
        self._submit(job, lambda j: self._phase_regenerate(j, targets), restore_targets=targets)
        return job

    def warm_up(self) -> None:
        """Load every GPU model ahead of the first job. Failures are logged, not raised."""
        from .demucs_service import get_worker

        steps = [
            ("IndicF5", self.tts_service.warm_up),
            ("Whisper", self.transcription_service.warm_up),
            ("Diarization", self.reference_selector.diarization.warm_up),
        ]
        if self.settings.demucs_python_executable.is_file():
            steps.append(("Demucs", get_worker(self.settings).warm_up))
        for name, step in steps:
            started = time.perf_counter()
            try:
                step()
                logger.info("%s preloaded in %.1fs.", name, time.perf_counter() - started)
            except Exception as exc:
                logger.warning("%s preload failed; it will load on first use: %s", name, exc)

    def cleanup_old_jobs(self) -> int:
        days = self.settings.job_retention_days
        root = self.settings.job_output_dir
        if not root.is_dir():
            return 0
        # Uploads orphaned by a crash mid-request never become jobs.
        incoming = root / "incoming"
        if incoming.is_dir():
            for leftover in incoming.iterdir():
                try:
                    if leftover.stat().st_mtime < time.time() - 86_400:
                        leftover.unlink()
                except OSError:
                    pass
        if days <= 0:
            return 0
        cutoff = time.time() - days * 86_400
        removed = 0
        for directory in root.iterdir():
            if not directory.is_dir() or directory.name == "incoming":
                continue
            marker = directory / "job.json"
            reference = marker if marker.is_file() else directory
            if reference.stat().st_mtime >= cutoff:
                continue
            with self.lock:
                job = self.jobs.get(directory.name)
                if job is not None and job.status in ACTIVE_STATUSES:
                    continue
                self.jobs.pop(directory.name, None)
            shutil.rmtree(directory, ignore_errors=True)
            removed += 1
        if removed:
            logger.info("Removed %d job folders older than %d days.", removed, days)
        return removed

    # ---------------------------------------------------------- persistence

    def _require(self, job_id: str) -> DubbingJob:
        job = self.get(job_id)
        if job is None:
            raise JobStateError("Dubbing job was not found.", 404)
        return job

    @staticmethod
    def _touch(job: DubbingJob) -> None:
        job.version += 1
        job.updated_at = time.time()

    def _update(self, job: DubbingJob, **values: Any) -> None:
        with self.lock:
            for key, value in values.items():
                setattr(job, key, value)
            self._touch(job)
            self._persist(job)

    def _warn(self, job: DubbingJob, message: str) -> None:
        with self.lock:
            job.warnings = [*job.warnings, message]
            self._touch(job)
            self._persist(job)

    def _persist(self, job: DubbingJob) -> None:
        """Write job state to disk (caller holds self.lock) so restarts keep history."""
        data = {name: getattr(job, name) for name in _PERSISTED_FIELDS}
        data["output_file"] = job.output_path.name if job.output_path else None
        target = job.directory / "job.json"
        temporary = job.directory / "job.json.tmp"
        text = json.dumps(data, ensure_ascii=False, default=str)
        try:
            temporary.write_text(text, encoding="utf-8")
        except OSError as exc:
            logger.warning("Could not persist job %s: %s", job.job_id, exc)
            return
        # On Windows, antivirus/indexers briefly lock freshly written files, which
        # makes the atomic rename fail with "Access is denied"; retry, then fall back.
        for delay in (0.0, 0.05, 0.2):
            if delay:
                time.sleep(delay)
            try:
                os.replace(temporary, target)
                return
            except PermissionError:
                continue
            except OSError as exc:
                logger.warning("Could not persist job %s: %s", job.job_id, exc)
                return
        try:
            target.write_text(text, encoding="utf-8")
            temporary.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Could not persist job %s: %s", job.job_id, exc)

    def _load_existing_jobs(self) -> None:
        root = self.settings.job_output_dir
        if not root.is_dir():
            return
        for marker in root.glob("*/job.json"):
            try:
                data = json.loads(marker.read_text(encoding="utf-8"))
                job = DubbingJob(job_id=data["job_id"], directory=marker.parent)
                for name in _PERSISTED_FIELDS:
                    if name in data and data[name] is not None:
                        setattr(job, name, data[name])
                if "created_at" not in data:
                    job.created_at = job.updated_at = marker.stat().st_mtime
                if data.get("output_file"):
                    output = marker.parent / data["output_file"]
                    job.output_path = output if output.is_file() else None
                if job.status in ACTIVE_STATUSES:
                    job.status = "failed"
                    job.stage = "Failed"
                    job.error = "The server restarted while this job was running. Please submit it again."
                    self._persist(job)
                self.jobs[job.job_id] = job
            except (OSError, ValueError, KeyError, TypeError) as exc:
                logger.warning("Skipping unreadable job record %s: %s", marker, exc)

    def _cleanup_intermediates(self, job: DubbingJob, keep: set[Path]) -> None:
        if self.settings.job_keep_intermediates:
            return
        keep_names = _KEEP_FILES | {path.name for path in keep}
        for entry in job.directory.iterdir():
            try:
                if entry.is_dir():
                    if entry.name not in _KEEP_DIRS:
                        shutil.rmtree(entry, ignore_errors=True)
                elif entry.name not in keep_names:
                    entry.unlink()
            except OSError as exc:
                logger.debug("Could not remove %s: %s", entry, exc)

    # ------------------------------------------------------------ execution

    def _cancel_event(self, job: DubbingJob) -> threading.Event:
        with self.lock:
            return self._cancel_events.setdefault(job.job_id, threading.Event())

    def _submit(
        self,
        job: DubbingJob,
        phase: Callable[[DubbingJob], None],
        restore_targets: list[int] | None = None,
    ) -> None:
        self._cancel_event(job).clear()
        self.executor.submit(self._execute, job, phase, restore_targets)

    def _execute(
        self,
        job: DubbingJob,
        phase: Callable[[DubbingJob], None],
        restore_targets: list[int] | None = None,
    ) -> None:
        """Run one phase. With restore_targets (a regeneration), failure keeps the
        previous finished video instead of failing the whole job."""
        if job.status != "queued":  # cancelled while it waited
            if restore_targets is not None and job.status == "cancelled":
                self._restore_completed(job, restore_targets, "Regeneration was cancelled.")
            return
        self._started_at[job.job_id] = time.monotonic()
        self._update(job, status="running", error=None)
        try:
            phase(job)
        except JobCancelled:
            logger.info("Job %s was cancelled.", job.job_id)
            if restore_targets is not None:
                self._restore_completed(job, restore_targets, "Regeneration was cancelled.")
            else:
                self._update(job, status="cancelled", stage="Cancelled", error=None)
        except Exception as exc:
            logger.exception("Job %s failed with unhandled exception: %s", job.job_id, exc)
            if restore_targets is not None:
                self._restore_completed(job, restore_targets, f"Regeneration failed: {str(exc)[:300]}")
            else:
                # Keep the stage that failed so the UI can say where it stopped.
                stage = job.stage.removeprefix("Cancelling: ")
                self._update(job, status="failed", stage=f"Failed: {stage}", error=str(exc)[:500])
        finally:
            self._started_at.pop(job.job_id, None)
            if not self.settings.indicf5_keep_worker_warm:
                self.tts_service.release_worker()

    def _restore_completed(self, job: DubbingJob, targets: list[int], message: str) -> None:
        wanted = set(targets)
        with self.lock:
            for segment in job.segments:
                if int(segment["id"]) in wanted:
                    segment["needs_regeneration"] = True
        self._warn(job, message + " The previous video is still available.")
        self._update(job, status="completed", stage="Completed", progress=100, segments=list(job.segments))

    def _checkpoint(self, job: DubbingJob) -> None:
        """Stop between steps when the job was cancelled or ran past its time limit."""
        if self._cancel_event(job).is_set():
            raise JobCancelled()
        limit = self.settings.job_max_runtime_seconds
        started = self._started_at.get(job.job_id)
        if limit > 0 and started is not None and time.monotonic() - started > limit:
            raise TimeoutError(f"The job exceeded its {limit // 60}-minute time limit and was stopped.")

    def _stage(self, job: DubbingJob, stage: str, progress: int | None = None) -> None:
        self._checkpoint(job)
        values: dict[str, Any] = {"stage": stage}
        if progress is not None:
            values["progress"] = progress
        self._update(job, **values)

    # -------------------------------------------------------------- phases

    def _phase_analyse(self, job: DubbingJob) -> None:
        started = time.perf_counter()
        transcription, selection = self._analyse(job)
        self._release_analysis_models()
        self._translate(job, transcription, selection)
        self._add_elapsed(job, time.perf_counter() - started)
        if job.require_review:
            missing = self._missing_speakers(job)
            if missing:
                self._warn(
                    job,
                    "No clean voice reference was found for " + ", ".join(missing)
                    + ". Choose a saved voice for them before approving.",
                )
            self._update(job, status="awaiting_review", stage="Waiting for script review", progress=50)
            return
        self._phase_produce(job)

    def _phase_produce(self, job: DubbingJob) -> None:
        started = time.perf_counter()
        reports = self._synthesize_all(job)
        self._render_and_finish(job, reports, started)

    def _phase_regenerate(self, job: DubbingJob, segment_ids: list[int]) -> None:
        started = time.perf_counter()
        job.context.pop("native_unavailable", None)  # retry the native voice each run
        references = self._references(job)
        translator = self._translator(job)
        ordered = sorted(job.segments, key=lambda s: float(s["start"]))
        position = {int(s["id"]): index for index, s in enumerate(ordered)}
        reports = {int(r["segment_id"]): r for r in job.metrics.get("segment_timing_report", [])}
        for count, segment_id in enumerate(segment_ids, start=1):
            self._stage(
                job,
                f"Regenerating speech ({count}/{len(segment_ids)})",
                round((count - 1) / len(segment_ids) * 80),
            )
            segment = ordered[position[segment_id]]
            report, _ = self._synthesize_segment(job, translator, segment, ordered, references)
            reports[segment_id] = report
            segment.pop("needs_regeneration", None)
        self._update(job, segments=list(job.segments))
        ordered_reports = [reports[int(s["id"])] for s in job.segments if int(s["id"]) in reports]
        self._render_and_finish(job, ordered_reports, started, regenerated=len(segment_ids))

    # -------------------------------------------------------------- stages

    def _analyse(self, job: DubbingJob) -> tuple[Any, Any]:
        """Extract audio, separate stems, transcribe + diarize, pick voice references."""
        timings: dict[str, Any] = {}
        video_path = job.directory / job.context["video_file"]
        original_audio_level = float(job.original_audio_level)

        # Stage 1: Video and audio extraction
        self._stage(job, "Extracting audio", 10)
        t0 = time.perf_counter()
        audio_path = job.directory / "source.wav"
        extract_audio(video_path, audio_path)
        total_duration_s = probe_duration(audio_path)
        analysis_audio = audio_path
        timings["video_audio_extraction_seconds"] = round(time.perf_counter() - t0, 3)

        accompaniment_path: Path | None = None
        vocals_path: Path | None = None

        # Stage 2: Demucs separation is unnecessary when the user mutes the source mix.
        if original_audio_level > 0:
            self._stage(job, "Separating vocals and accompaniment", 15)
            t0 = time.perf_counter()
            try:
                vocals_path, accompaniment_path = separate_audio(audio_path, job.directory / "stems", self.settings)
                analysis_audio = vocals_path
            except DemucsError as exc:
                self._warn(
                    job,
                    f"Demucs source separation failed or unavailable ({exc}). "
                    "Original audio was muted rather than leaking original dialogue.",
                )
            timings["demucs_separation_seconds"] = round(time.perf_counter() - t0, 3)
        else:
            self._stage(job, "Skipping accompaniment separation", 15)
            timings["demucs_separation_seconds"] = 0.0
            self._warn(
                job,
                "Accompaniment separation was skipped because its output level is zero; "
                "transcription and voice-reference selection use the full source mix.",
            )

        # Stage 3 + 4: Transcription and diarization only need the audio, so run them together.
        self._stage(job, "Transcribing and detecting speakers", 20)
        t0 = time.perf_counter()
        diarization_timing: dict[str, float] = {}

        def timed_diarize() -> list:
            started = time.perf_counter()
            try:
                return self.reference_selector.diarization.diarize(analysis_audio)
            finally:
                diarization_timing["seconds"] = round(time.perf_counter() - started, 3)

        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="diarization") as pool:
            diarization_future = pool.submit(timed_diarize)
            t_tr = time.perf_counter()
            transcription = self.transcription_service.transcribe(analysis_audio)
            timings["transcription_seconds"] = round(time.perf_counter() - t_tr, 3)
            turns = diarization_future.result()
        timings["diarization_seconds"] = diarization_timing.get("seconds", 0.0)
        timings["transcription_and_diarization_wall_seconds"] = round(time.perf_counter() - t0, 3)

        if not transcription.segments:
            raise MediaProcessingError("No dialogue was detected in the uploaded video.")
        requested = job.context.get("requested_source_language")
        detected_language = requested if requested and requested.lower() != "auto" else transcription.language
        self._update(job, source_language=detected_language)

        # Stage 5: Reference audio extraction
        self._stage(job, "Selecting speaker voice references", 28)
        t0 = time.perf_counter()
        selection = self.reference_selector.select(
            analysis_audio,
            transcription.segments,
            job.directory,
            turns=turns,
        )
        timings["reference_extraction_seconds"] = round(time.perf_counter() - t0, 3)

        self._update(
            job,
            warnings=list(job.warnings) + selection.warnings,
            diarization_used=selection.diarization_used,
            speaker_registry=[
                {
                    "speaker_id": entry.speaker_id,
                    "turn_count": len(entry.turns),
                    "segment_count": len(entry.segment_indexes),
                    "reference_audio_path": str(entry.reference.audio_path) if entry.reference else None,
                    "reference_transcript": entry.reference.transcript if entry.reference else None,
                    "reference_quality": entry.quality_status,
                    "speech_generation_status": "pending",
                    "timing_warnings": [],
                    "voice_id": None,
                    "base_voice": "auto",
                }
                for entry in selection.registry
            ],
        )

        missing_speakers = sorted(
            {
                assignment.speaker_id
                for assignment in selection.assignments
                if assignment.speaker_id and assignment.speaker_id not in selection.references
            }
        )
        if missing_speakers and not job.require_review:
            raise SpeakerReferenceError(
                "No clean source-video reference audio was found for "
                + ", ".join(missing_speakers)
                + ". The job was stopped rather than assigning another speaker's voice."
            )

        # Gated vocals accompaniment mixing
        t0 = time.perf_counter()
        background: Path | None = None
        if accompaniment_path is not None and vocals_path is not None and vocals_path.is_file():
            background = job.directory / "background.wav"
            try:
                gated_vocal_path = job.directory / "gated_vocals.wav"
                raw_segments = [{"start": s.start, "end": s.end} for s in transcription.segments]
                gated_vocals(vocals_path, raw_segments, gated_vocal_path)
                mix_tracks(accompaniment_path, gated_vocal_path, background)
            except Exception as exc:
                logger.warning("Gated vocals merge failed: %s; using accompaniment directly", exc)
                shutil.copyfile(accompaniment_path, background)
        elif accompaniment_path is None and original_audio_level > 0:
            self._warn(
                job,
                "Original audio was muted because source dialogue/background separation "
                "is unavailable; the background-audio level setting was not applied.",
            )
        timings["accompaniment_mix_seconds"] = round(time.perf_counter() - t0, 3)

        context = {
            **job.context,
            "total_duration_s": total_duration_s,
            "background_file": background.name if background else None,
            "references": {
                speaker: {
                    "audio_file": os.path.relpath(reference.audio_path, job.directory),
                    "transcript": reference.transcript,
                }
                for speaker, reference in selection.references.items()
            },
            "stage_timings": timings,
            "devices": {
                "whisper": self.transcription_service.device,
                "diarization": self.reference_selector.diarization.device,
            },
        }
        self._update(job, context=context)
        return transcription, selection

    def _translate(self, job: DubbingJob, transcription: Any, selection: Any) -> None:
        """Stage 6: translate the whole script, tighten long lines, fix the script."""
        language = job.target_language
        timings = job.context["stage_timings"]
        self._stage(job, f"Translating dialogue into {language}", 35)
        t0 = time.perf_counter()
        translator = self._translator(job)
        total_duration_s = float(job.context["total_duration_s"])

        segment_slot_info = [
            {"start": s.start, "end": s.end, "speaker_id": selection.assignments[i].speaker_id}
            for i, s in enumerate(transcription.segments)
        ]
        translation_inputs: list[dict[str, Any]] = []
        for index, segment in enumerate(transcription.segments):
            slot = compute_effective_slot(segment_slot_info, index, total_duration_s=total_duration_s)
            budget = compute_speech_budget(slot)
            translation_inputs.append({
                "id": index,
                "speaker_id": selection.assignments[index].speaker_id,
                "slot_duration": slot,
                "target_words": budget["target_words"],
                "max_words": budget["max_words"],
                "guidance": get_timing_guidance(slot),
                "text": segment.text,
            })

        # Translate, then proofread (consistent name spellings, no spelling slips).
        batch_translations = asyncio.run(translator.translate_dialogue(translation_inputs, language))
        translation_by_id = {int(item["id"]): item["translated_text"] for item in batch_translations}

        translated: list[dict[str, Any]] = []
        for index, segment in enumerate(transcription.segments):
            translated.append({
                "id": index,
                "start": segment.start,
                "end": segment.end,
                "slot_duration": translation_inputs[index]["slot_duration"],
                "original_text": segment.text,
                "translated_text": translation_by_id[index],
                "speaker_id": selection.assignments[index].speaker_id,
                "overlapping_speakers": selection.assignments[index].overlapping_speakers,
                "translation_retries": 0,
                "timing_attempts": [],
            })
        timings["translation_seconds"] = round(time.perf_counter() - t0, 3)

        # Stage 6b: Shorten lines that IndicF5 + atempo provably cannot fit, before
        # spending a TTS pass on them.
        self._checkpoint(job)
        t0 = time.perf_counter()
        pre_shortened = self._preshorten(job, translator, translated, selection.references)
        timings["preshorten_seconds"] = round(time.perf_counter() - t0, 3)
        timings["preshortened_segments"] = pre_shortened
        # The voice can only read its own script: transliterate leftovers.
        timings["script_fixed_segments"] = self._ensure_native_script(job, translator, translated)

        self._update(
            job,
            segments=translated,
            progress=50,
            glossary=translator.glossary,
            context={**job.context, "stage_timings": timings},
        )
        self._write_transcript(job, job.source_language, translated)

    def _synthesize_all(self, job: DubbingJob) -> list[dict[str, Any]]:
        """Stage 7 & 8: speech synthesis and duration calibration for every line."""
        language = job.target_language
        missing = self._missing_speakers(job)
        if missing:
            raise SpeakerReferenceError("No voice reference is available for " + ", ".join(missing) + ".")
        job.context.pop("native_unavailable", None)  # retry the native voice each run
        references = self._references(job)
        translator = self._translator(job)
        ordered = sorted(job.segments, key=lambda s: float(s["start"]))
        t_total = time.perf_counter()
        inits: list[float] = []
        infers: list[float] = []
        reports: list[dict[str, Any]] = []
        for index, segment in enumerate(ordered):
            self._stage(
                job,
                f"Generating {language} speech ({index + 1}/{len(ordered)})",
                50 + round((index / len(ordered)) * 30),
            )
            report, metrics = self._synthesize_segment(job, translator, segment, ordered, references)
            inits.extend(metrics["inits"])
            infers.extend(metrics["infers"])
            reports.append(report)
            segment.pop("needs_regeneration", None)

        timings = job.context.get("stage_timings", {})
        timings["tts_synthesis_seconds_total"] = round(time.perf_counter() - t_total, 3)
        timings["indicf5_initialization_seconds"] = round(sum(inits), 3)
        timings["indicf5_inference_seconds_total"] = round(sum(infers), 3)
        timings["indicf5_average_inference_seconds_per_segment"] = round(sum(infers) / max(1, len(infers)), 3)
        self._update(job, segments=list(job.segments), context={**job.context, "stage_timings": timings})
        self._write_transcript(job, job.source_language, job.segments)
        return reports

    def _synthesize_segment(
        self,
        job: DubbingJob,
        translator: LLMTranslationService,
        segment: dict[str, Any],
        ordered: list[dict[str, Any]],
        references: dict[str, tuple[Path, str]],
    ) -> tuple[dict[str, Any], dict[str, list[float]]]:
        """Synthesize one line (retrying once with shorter text) into segment-XXXX.wav."""
        reference_audio, reference_transcript = references[segment["speaker_id"]]
        slot = float(segment["slot_duration"])
        steps = self.tts_service.steps_for_slot(slot)
        # A line the user wrote by hand is spoken as written, never rewritten by the LLM.
        max_translation_retries = 0 if segment.get("edited") else 1
        # (path, fitted duration, time-stretched, text that produced it)
        best: tuple[Path, float, bool, str] | None = None
        chosen: dict[str, Any] | None = None  # attempt record behind `best`
        attempts: list[dict[str, Any]] = []
        inits: list[float] = []
        infers: list[float] = []
        sid = int(segment["id"])

        for attempt in range(max_translation_retries + 1):
            trimmed_output = job.directory / f"segment-{sid:04d}-attempt-{attempt}.wav"
            take = self._best_take(job, segment, attempt, reference_audio, reference_transcript, slot, steps)
            inits.extend(take["inits"])
            infers.extend(take["infers"])
            last_meta = take["meta"]
            init_s = sum(take["inits"])
            infer_s = sum(take["infers"])
            shutil.copyfile(take["path"], trimmed_output)
            trimmed_dur = probe_duration(trimmed_output)

            timed_output = job.directory / f"timed-segment-{sid:04d}-attempt-{attempt}.wav"
            plan = calculate_sync_plan(trimmed_dur, slot, max_speedup=ATEMPO_MAX_SPEED)
            if plan["atempo"] > 1.0:
                fit_audio_to_window(trimmed_output, timed_output, slot, max_speed=ATEMPO_MAX_SPEED)
                fitted_dur = probe_duration(timed_output)
                stretched = True
            else:
                shutil.copyfile(trimmed_output, timed_output)
                fitted_dur = trimmed_dur
                stretched = False

            attempt_record: dict[str, Any] = {
                "attempt": attempt,
                "translated_text": segment["translated_text"],
                "raw_duration": round(trimmed_dur, 3),
                "output_duration": round(fitted_dur, 3),
                "time_stretched": stretched,
                "indicf5_init_seconds": init_s,
                "indicf5_infer_seconds": infer_s,
                "speed_applied": float(last_meta.get("speed_applied", 1.0)),
                "nfe_step": steps,
                "engine": last_meta.get("engine", "indicf5"),
                "native_voice": last_meta.get("voice"),
                "native_rate_percent": last_meta.get("rate_percent"),
                "takes": take["takes"],
                "speech_check_score": take["score"],
            }
            if fitted_dur >= 0.2:
                attempts.append(attempt_record)
                if best is None or fitted_dur < best[1]:
                    best = (timed_output, fitted_dur, stretched, segment["translated_text"])
                    chosen = attempt_record
                if fitted_dur <= slot * 1.02:
                    break
            else:
                logger.warning(
                    "Segment %s attempt %s audio too short or empty (%.3fs); retaining prior candidate",
                    sid, attempt, fitted_dur,
                )
                attempt_record["error"] = "Audio generated was below minimum threshold"
                attempts.append(attempt_record)

            if attempt == max_translation_retries:
                break

            self._checkpoint(job)
            budget = compute_speech_budget(slot)
            try:
                shortened = asyncio.run(
                    translator.shorten_batch(
                        [{
                            "id": sid,
                            "original_text": segment["original_text"],
                            "translated_text": segment["translated_text"],
                            "slot_seconds": slot,
                            "max_words": budget["target_words"],
                        }],
                        job.target_language,
                    )
                )
            except LLMIntegrationError as exc:
                attempts[-1]["retry_error"] = str(exc)
                self._warn(job, f"Segment {sid} shortening request failed; best completed translation retained.")
                break
            new_text = shortened.get(sid)
            if not new_text or new_text == segment["translated_text"]:
                break
            segment["translated_text"] = new_text
            self._ensure_native_script(job, translator, [segment])

        chosen_score = chosen.get("speech_check_score") if chosen else None
        if chosen_score is not None and chosen_score < self.settings.tts_take_pass_score:
            self._warn(
                job,
                f"Line {sid + 1} may sound unclear: none of {len(chosen['takes'])} voice takes "
                f"passed the speech check (best {chosen_score:.2f}). Try editing or regenerating it.",
            )

        if best is None:
            fallback_wav = job.directory / f"segment-{sid:04d}-attempt-0.wav"
            fallback_dur = probe_duration(fallback_wav)
            best = (fallback_wav, fallback_dur, False, attempts[0]["translated_text"] if attempts else segment["translated_text"])
        # The transcript must show the words that were actually spoken.
        segment["translated_text"] = best[3]
        canonical_output = job.directory / f"segment-{sid:04d}.wav"

        position = next(i for i, s in enumerate(ordered) if s is segment)
        if position + 1 < len(ordered):
            allowed_end = float(ordered[position + 1]["start"])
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
        if best[1] > slot * 1.02:
            self._warn(
                job,
                f"Segment {sid} required {best[1]:.1f}s in a {slot:.1f}s slot; "
                f"boundary clamp safely aligned the speech.",
            )
        report = {
            "segment_id": sid,
            "speaker_id": segment["speaker_id"],
            "original_speech_start": float(segment["start"]),
            "original_speech_end": float(segment["end"]),
            "original_duration_seconds": orig_dur,
            "slot_duration_seconds": slot,
            "final_output_duration_seconds": round(final_dur, 3),
            "timing_error_seconds": round(abs(final_dur - orig_dur), 3),
            "retries": len(attempts) - 1,
            "pre_shortened": bool(segment.get("pre_shortened")),
            "time_stretched": best[2],
            "boundary_clamped": clamped,
            "translated_text": segment["translated_text"],
        }
        return report, {"inits": inits, "infers": infers}

    def _best_take(
        self,
        job: DubbingJob,
        segment: dict[str, Any],
        attempt: int,
        reference_audio: Path,
        reference_transcript: str,
        slot: float,
        steps: int,
    ) -> dict[str, Any]:
        """Generate up to `tts_takes_per_line` takes of the line and keep the clearest.

        Each silence-trimmed take is transcribed back and scored against the text;
        generation stops at the first take that passes. With one take (or when the
        check cannot run) the first usable take is kept, as before.
        """
        sid = int(segment["id"])
        text = segment["translated_text"]
        max_takes = max(1, int(self.settings.tts_takes_per_line))
        takes: list[dict[str, Any]] = []
        best: dict[str, Any] | None = None
        inits: list[float] = []
        infers: list[float] = []
        meta: dict[str, Any] = {}

        for index in range(max_takes):
            if index:
                self._checkpoint(job)
            raw = job.directory / f"segment-{sid:04d}-attempt-{attempt}-take-{index}-raw.wav"
            trimmed = job.directory / f"segment-{sid:04d}-attempt-{attempt}-take-{index}.wav"
            self._voice_line(job, segment, text, reference_audio, reference_transcript, raw, slot, steps)
            meta = dict(getattr(self.tts_service, "last_metrics", {}) or {})
            init_s = float(meta.get("init_time_s", 0.0))
            if init_s > 0:
                inits.append(init_s)
            infers.append(float(meta.get("infer_time_s", 0.0)))
            trim_silence_wav(raw, trimmed, thresh_db=-40.0)

            score: float | None = None
            heard = ""
            if max_takes > 1:
                score, heard = self.take_checker.score(trimmed, text, job.target_language)
            record = {"take": index, "score": score, "heard": heard[:200]}
            takes.append(record)
            ranked = -1.0 if score is None else score
            if best is None or ranked > best["ranked"]:
                best = {"path": trimmed, "ranked": ranked, "score": score, "meta": meta}
            if score is None or score >= self.settings.tts_take_pass_score:
                break

        assert best is not None
        if len(takes) > 1:
            logger.info(
                "Segment %s: %d takes, scores %s, kept %s",
                sid, len(takes), [t["score"] for t in takes], best["path"].name,
            )
        return {
            "path": best["path"],
            "score": best["score"],
            "meta": best["meta"],
            "takes": takes,
            "inits": inits,
            "infers": infers,
        }

    def _voice_engine(self, job: DubbingJob) -> str:
        # Jobs made before engines existed keep the IndicF5 voice they were dubbed with.
        return engine_for(job.context.get("voice_engine", "indicf5"), job.target_language)

    def _voice_line(
        self,
        job: DubbingJob,
        segment: dict[str, Any],
        text: str,
        reference_audio: Path,
        reference_transcript: str,
        output: Path,
        slot: float,
        steps: int,
    ) -> None:
        """Generate one take with the job's voice engine (IndicF5 when native fails)."""
        if self._voice_engine(job) == "native" and not job.context.get("native_unavailable"):
            try:
                self.tts_service.synthesize_native(
                    text,
                    reference_audio,
                    output,
                    native_voices(job.target_language) or {},
                    gender=self._base_voice(job, segment.get("speaker_id")),
                    target_duration=slot,
                )
                # Shown next to "auto" so the reviewer sees which voice pitch picked.
                used = (getattr(self.tts_service, "last_metrics", {}) or {}).get("gender")
                for entry in job.speaker_registry:
                    if entry.get("speaker_id") == segment.get("speaker_id") and used:
                        entry["base_voice_used"] = used
                return
            except IndicF5Error as exc:
                # Usually no internet: edge-tts is a cloud voice. Finish the run with IndicF5.
                job.context["native_unavailable"] = True
                logger.warning("Native voice failed for line %s: %s", segment.get("id"), exc)
                self._warn(
                    job,
                    f"The native {job.target_language} voice was unavailable ({exc}); "
                    "the remaining lines use the cloned IndicF5 voice.",
                )
        self.tts_service.synthesize(
            text, reference_audio, reference_transcript, output, target_duration=slot, nfe_step=steps,
        )

    @staticmethod
    def _base_voice(job: DubbingJob, speaker_id: str | None) -> str:
        entry = next((e for e in job.speaker_registry if e.get("speaker_id") == speaker_id), None)
        choice = (entry or {}).get("base_voice") or "auto"
        return choice if choice in BASE_VOICES else "auto"

    def _render_and_finish(
        self,
        job: DubbingJob,
        reports: list[dict[str, Any]],
        phase_started: float,
        regenerated: int = 0,
    ) -> None:
        """Stage 9 + 10: mix the final video, optionally lip-sync it, then finish."""
        timings = dict(job.context.get("stage_timings", {}))
        video_path = job.directory / job.context["video_file"]
        background_file = job.context.get("background_file")
        background = job.directory / background_file if background_file else None
        if background is not None and not background.is_file():
            background = None

        self._stage(job, "Rendering video", 90)
        t0 = time.perf_counter()
        output_path = job.directory / "dubbed.mp4"
        generated = [
            (job.directory / f"segment-{int(s['id']):04d}.wav", float(s["start"]))
            for s in sorted(job.segments, key=lambda s: float(s["start"]))
        ]
        render_dubbed_video(video_path, generated, output_path, float(job.original_audio_level), background)
        timings["final_video_rendering_seconds"] = round(time.perf_counter() - t0, 3)
        keep_outputs = {video_path, output_path, *(path for path, _ in generated)}

        if job.enable_visual_lipsync:
            self._stage(job, "Applying visual lip synchronization", 93)
            if self.settings.gpu_release_idle_models:
                # Wav2Lip and face restoration need the VRAM IndicF5 is holding.
                self.tts_service.release_worker()
            t0_lip = time.perf_counter()
            lipsync_output_path = job.directory / "dubbed-lipsync.mp4"
            lipsync_audio_wav = job.directory / "lipsync_audio_16k.wav"
            try:
                extract_mono_16k(output_path, lipsync_audio_wav)
                lipsync_metrics = self.lipsync_service.apply_lipsync(
                    video_path,
                    lipsync_audio_wav,
                    lipsync_output_path,
                    reports,
                    full_audio_path=output_path,
                )
                timings["visual_lipsync"] = lipsync_metrics
                timings["visual_lipsync_total_seconds"] = round(time.perf_counter() - t0_lip, 3)
                skipped_frames = int(lipsync_metrics.get("ambiguous_multi_face_frames_skipped", 0))
                if skipped_frames:
                    self._warn(
                        job,
                        f"Lip sync was skipped on {skipped_frames} sampled frames where multiple faces "
                        "were visible and no speaker-to-face match was established.",
                    )
                output_path = lipsync_output_path
                keep_outputs.add(lipsync_output_path)
            except Exception as exc:
                logger.exception("Visual lip-sync failed: %s; falling back to standard video", exc)
                self._warn(job, f"Visual lip-sync failed ({exc}); retaining standard dubbed video.")

        elapsed = self._add_elapsed(job, time.perf_counter() - phase_started)
        timings["total_pipeline_seconds"] = elapsed
        if regenerated:
            timings["last_regeneration"] = {
                "lines": regenerated,
                "seconds": round(time.perf_counter() - phase_started, 3),
            }
        last_meta = getattr(self.tts_service, "last_metrics", {})
        final_metrics = {
            "total_processing_time_seconds": elapsed,
            "stages": timings,
            "devices": {**job.context.get("devices", {}), "indicf5": last_meta.get("device")},
            "indicf5_precision": last_meta.get("precision", self.settings.indicf5_precision),
            "detected_speakers_count": len(job.speaker_registry),
            "dialogue_segments_count": len(job.segments),
            "indicf5_model_init_seconds": timings.get("indicf5_initialization_seconds", 0.0),
            "indicf5_total_inference_seconds": timings.get("indicf5_inference_seconds_total", 0.0),
            "indicf5_average_inference_per_segment": timings.get("indicf5_average_inference_seconds_per_segment", 0.0),
            "segment_timing_report": reports,
        }
        (job.directory / "timing_report.json").write_text(
            json.dumps(final_metrics, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        # Clean up before flipping the status so a "completed" job is already tidy.
        self._cleanup_intermediates(job, keep_outputs)
        self._update(
            job,
            status="completed",
            stage="Completed",
            progress=100,
            output_path=output_path,
            metrics=final_metrics,
            context={**job.context, "stage_timings": timings},
            speaker_registry=[{**entry, "speech_generation_status": "completed"} for entry in job.speaker_registry],
        )

    # ---------------------------------------------------------------- helpers

    def _release_analysis_models(self) -> None:
        if not self.settings.gpu_release_idle_models:
            return
        from .demucs_service import get_worker

        for name, release in (
            ("Demucs", get_worker(self.settings).release),
            ("Diarization", self.reference_selector.diarization.release),
            ("Whisper", self.transcription_service.release),
        ):
            try:
                release()
            except Exception as exc:  # freeing memory must never fail a job
                logger.warning("Could not release %s: %s", name, exc)

    def _add_elapsed(self, job: DubbingJob, seconds: float) -> float:
        """Processing time across phases, excluding time spent waiting for review."""
        total = round(float(job.context.get("elapsed_seconds", 0.0)) + seconds, 3)
        job.context["elapsed_seconds"] = total
        return total

    def _translator(self, job: DubbingJob) -> LLMTranslationService:
        translator = LLMTranslationService(
            self.settings,
            user_glossary=self.glossary_store.for_language(job.target_language),
        )
        translator.glossary = list(job.glossary or [])
        return translator

    def _reference_specs(self, job: DubbingJob) -> dict[str, dict[str, str]]:
        return dict(job.context.get("references") or {})

    def _references(self, job: DubbingJob) -> dict[str, tuple[Path, str]]:
        """speaker_id -> (reference audio, transcript), with saved-voice overrides applied."""
        references = {
            speaker: (job.directory / spec["audio_file"], spec["transcript"])
            for speaker, spec in self._reference_specs(job).items()
        }
        for speaker, voice_id in job.voice_overrides.items():
            voice = self.voice_library.get(voice_id)
            if voice is not None:
                references[speaker] = (voice["audio_path"], voice["transcript"])
        return references

    def _missing_speakers(self, job: DubbingJob) -> list[str]:
        available = self._references(job)
        return sorted({
            s["speaker_id"] for s in job.segments if s.get("speaker_id") and s["speaker_id"] not in available
        })

    def _preshorten(
        self,
        job: DubbingJob,
        translator: LLMTranslationService,
        translated: list[dict[str, Any]],
        references: dict[str, Any],
    ) -> int:
        candidates: list[dict[str, Any]] = []
        native = self._voice_engine(job) == "native"
        for segment in translated:
            reference = references.get(segment["speaker_id"])
            if reference is None:
                continue
            if native:
                needed = estimated_native_seconds(segment["translated_text"]) / max(0.05, segment["slot_duration"])
                threshold = NATIVE_PRESHORTEN_SPEEDUP
            else:
                needed = self.tts_service.required_speed(
                    segment["translated_text"],
                    reference.audio_path,
                    reference.transcript,
                    segment["slot_duration"],
                )
                threshold = PRESHORTEN_SPEED_THRESHOLD
            if needed > threshold:
                budget = compute_speech_budget(segment["slot_duration"])
                candidates.append({
                    "id": segment["id"],
                    "original_text": segment["original_text"],
                    "translated_text": segment["translated_text"],
                    "slot_seconds": segment["slot_duration"],
                    "max_words": budget["target_words"],
                })
        if not candidates:
            return 0
        self._update(job, stage=f"Tightening {len(candidates)} long translation(s) to fit timing")
        try:
            shortened = asyncio.run(translator.shorten_batch(candidates, job.target_language))
        except LLMIntegrationError as exc:
            self._warn(job, f"Pre-synthesis shortening failed ({exc}); long lines will be retried after synthesis.")
            return 0
        count = 0
        by_id = {segment["id"]: segment for segment in translated}
        for seg_id, text in shortened.items():
            segment = by_id.get(seg_id)
            if segment is None or not text.strip() or text == segment["translated_text"]:
                continue
            segment["initial_translated_text"] = segment["translated_text"]
            segment["translated_text"] = text.strip()
            segment["pre_shortened"] = True
            count += 1
        return count

    def _ensure_native_script(
        self,
        job: DubbingJob,
        translator: LLMTranslationService,
        segments: list[dict[str, Any]],
    ) -> int:
        pending = {seg["id"]: seg["translated_text"] for seg in segments if needs_script_fix(seg["translated_text"])}
        if not pending:
            return 0
        try:
            fixed = asyncio.run(translator.fix_script_batch(pending, job.target_language))
        except LLMIntegrationError as exc:
            logger.warning("Script fix request failed: %s", exc)
            fixed = {}
        by_id = {seg["id"]: seg for seg in segments}
        count = 0
        for seg_id, text in fixed.items():
            if seg_id in by_id and not needs_script_fix(text):
                by_id[seg_id]["translated_text"] = translator.enforce_glossary(text.strip())
                count += 1
        for seg_id in pending:
            if needs_script_fix(by_id[seg_id]["translated_text"]):
                self._warn(
                    job,
                    f"Segment {seg_id} still contains English letters or digits; "
                    f"the {job.target_language} voice may mispronounce them.",
                )
        return count

    @staticmethod
    def _write_transcript(job: DubbingJob, language: str | None, segments: list[dict[str, Any]]) -> None:
        (job.directory / "transcript.json").write_text(
            json.dumps(
                {"source_language": language, "target_language": job.target_language, "segments": segments},
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )
