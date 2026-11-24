import asyncio
import logging
import shutil
import tempfile
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from starlette.background import BackgroundTask

from .config import settings
from .indicf5_service import INDICF5_SAMPLE_RATE, IndicF5Error
from .job_service import (
    ACTIVE_STATUSES,
    SUPPORTED_TARGET_LANGUAGES,
    DubbingJobService,
    JobStateError,
)
from .library_service import LibraryError
from .llm_service import LLMIntegrationError, LLMTranslationService
from .media_service import MediaProcessingError
from .schemas import (
    DubbingJobResponse,
    DubbingJobSummary,
    DubbingTranslationResponse,
    GlossaryRequest,
    RegenerateRequest,
    SaveVoiceRequest,
    SegmentEditRequest,
    TranscriptionResponse,
    TranslationRequest,
    TranslationResponse,
    VoiceOverrideRequest,
    BaseVoiceRequest,
)
from .subtitles import to_srt, to_vtt
from .transcription_service import TranscriptionError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

SUPPORTED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac"}
SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}
# Statuses after which a job's event stream closes (the client reopens it on approve/regenerate).
SETTLED_STATUSES = {"completed", "failed", "cancelled", "awaiting_review"}
MAINTENANCE_INTERVAL_SECONDS = 6 * 3600

# One instance of each model for the whole process: the standalone endpoints share
# the job pipeline's Whisper model and IndicF5 worker instead of loading duplicates.
dubbing_job_service = DubbingJobService(settings)
transcription_service = dubbing_job_service.transcription_service
indicf5_service = dubbing_job_service.tts_service


def _startup_maintenance(stop: threading.Event) -> None:
    if settings.preload_models_on_startup:
        dubbing_job_service.warm_up()
    while True:
        try:
            dubbing_job_service.cleanup_old_jobs()
        except Exception as exc:
            logger.warning("Job retention cleanup failed: %s", exc)
        if stop.wait(MAINTENANCE_INTERVAL_SECONDS):
            return


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = threading.Event()
    threading.Thread(target=_startup_maintenance, args=(stop,), name="maintenance", daemon=True).start()
    yield
    stop.set()


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="Backend for Telugu AI Dubbing Studio.",
    lifespan=lifespan,
)


# ------------------------------------------------------------- access control

class _RateLimiter:
    """Sliding-window counters per client, in memory (one API process)."""

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, bucket: str, client: str, limit: int, window_seconds: float) -> float | None:
        """None when allowed, otherwise seconds until the next slot frees up."""
        if limit <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            hits = self._hits[(bucket, client)]
            while hits and now - hits[0] >= window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return max(1.0, window_seconds - (now - hits[0]))
            hits.append(now)
            return None


rate_limiter = _RateLimiter()
PUBLIC_PATHS = {"/", "/api/health", "/docs", "/openapi.json", "/redoc"}


def _request_api_key(request: Request) -> str | None:
    key = request.headers.get("x-api-key")
    if not key:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            key = auth[7:].strip()
    # <video src>, download links and EventSource cannot send headers.
    return key or request.query_params.get("api_key")


@app.middleware("http")
async def access_control(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or path in PUBLIC_PATHS or not path.startswith("/api/"):
        return await call_next(request)
    keys = settings.api_key_set
    key = _request_api_key(request)
    if keys and key not in keys:
        return JSONResponse({"detail": "A valid API key is required."}, status_code=401)
    client = key if keys else (request.client.host if request.client else "unknown")
    # Event streams are long-lived and polled by the browser; they don't count.
    if not path.endswith("/events"):
        retry = rate_limiter.allow("requests", client, settings.rate_limit_per_minute, 60)
        if retry is None and request.method == "POST" and path == "/api/dubbing/jobs":
            retry = rate_limiter.allow("jobs", client, settings.rate_limit_jobs_per_hour, 3600)
        if retry is not None:
            return JSONResponse(
                {"detail": "Too many requests. Please wait and try again."},
                status_code=429,
                headers={"Retry-After": str(int(retry))},
            )
    return await call_next(request)


# Added last so it wraps everything, including 401/429 responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ helpers

async def _save_upload(upload: UploadFile, destination: Path, max_bytes: int, label: str) -> None:
    """Stream an upload to disk, enforcing the size limit and rejecting empty files."""
    total_bytes = 0
    try:
        with destination.open("wb") as handle:
            while chunk := await upload.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(status_code=413, detail=f"{label} exceeds the configured upload size limit.")
                handle.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail=f"The uploaded {label.lower()} is empty.")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def _require_extension(upload: UploadFile, allowed: set[str], detail: str) -> str:
    extension = Path(upload.filename or "").suffix.lower()
    if extension not in allowed:
        raise HTTPException(status_code=415, detail=detail)
    return extension


def _temporary_path(extension: str, prefix: str) -> Path:
    with tempfile.NamedTemporaryFile(suffix=extension, prefix=prefix, delete=False) as handle:
        return Path(handle.name)


def _job_or_404(job_id: str):
    job = dubbing_job_service.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Dubbing job was not found.")
    return job


def _state_error(exc: JobStateError | LibraryError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


def _job_response(job) -> DubbingJobResponse:
    version = getattr(job, "version", 0)
    completed = job.status == "completed"
    return DubbingJobResponse(
        job_id=job.job_id,
        status=job.status,
        stage=job.stage,
        progress=job.progress,
        source_language=job.source_language,
        target_language=job.target_language,
        segments=job.segments,
        error=job.error,
        warnings=job.warnings,
        diarization_used=getattr(job, "diarization_used", False),
        speaker_registry=[
            {k: v for k, v in entry.items() if k != "reference_audio_path"}
            for entry in getattr(job, "speaker_registry", [])
        ],
        # The version busts browser caches after a line is regenerated.
        download_url=f"/api/dubbing/jobs/{job.job_id}/download?v={version}" if completed else None,
        metrics=getattr(job, "metrics", {}),
        enable_visual_lipsync=getattr(job, "enable_visual_lipsync", False),
        created_at=getattr(job, "created_at", None),
        updated_at=getattr(job, "updated_at", None),
        video_name=getattr(job, "video_name", None),
        require_review=getattr(job, "require_review", False),
        voice_overrides=getattr(job, "voice_overrides", {}),
        voice_engine=(getattr(job, "context", None) or {}).get("voice_engine", "indicf5"),
        queue_position=dubbing_job_service.queue_position(job) if hasattr(job, "directory") else 0,
        version=version,
        subtitles_url=f"/api/dubbing/jobs/{job.job_id}/subtitles" if job.segments else None,
    )


def _job_summary(job) -> DubbingJobSummary:
    return DubbingJobSummary(
        job_id=job.job_id,
        status=job.status,
        stage=job.stage,
        progress=job.progress,
        video_name=job.video_name,
        source_language=job.source_language,
        target_language=job.target_language,
        created_at=job.created_at,
        updated_at=job.updated_at,
        segments_count=len(job.segments),
        speakers_count=len(job.speaker_registry),
        enable_visual_lipsync=job.enable_visual_lipsync,
    )


# ------------------------------------------------------------------- health

@app.get("/")
async def get_application_info() -> dict[str, str]:
    return {"name": settings.app_name, "status": "running", "version": app.version}


def _health_checks() -> dict[str, object]:
    def gpu_count() -> int:
        try:
            import ctranslate2

            return int(ctranslate2.get_cuda_device_count())
        except Exception:
            return 0

    provider = settings.llm_provider.strip().lower()
    llm_ready = bool(
        (settings.groq_api_key and settings.groq_model)
        if provider == "groq"
        else (settings.gemini_api_key and settings.gemini_model)
    )
    try:
        free_gb = round(shutil.disk_usage(settings.job_output_dir if settings.job_output_dir.exists() else Path.cwd()).free / 1e9, 1)
    except OSError:
        free_gb = None
    jobs = dubbing_job_service.list_jobs(limit=10_000)
    return {
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "llm_configured": llm_ready,
        "llm_provider": provider,
        "cuda_devices": gpu_count(),
        "whisper_loaded": getattr(transcription_service, "_model", None) is not None,
        "whisper_device": getattr(transcription_service, "device", None),
        "indicf5_ready": indicf5_service.worker_alive,
        "indicf5_environment": settings.indicf5_python_executable.is_file(),
        "indicf5_precision": settings.indicf5_precision,
        "disk_free_gb": free_gb,
        "jobs_running": sum(1 for job in jobs if job.status == "running"),
        "jobs_queued": sum(1 for job in jobs if job.status == "queued"),
        "auth_enabled": bool(settings.api_key_set),
    }


@app.get("/api/health")
async def get_health_status() -> dict[str, object]:
    """Liveness plus a summary of dependencies; always 200 while the process is up."""
    checks = await asyncio.to_thread(_health_checks)
    healthy = checks["ffmpeg"] and checks["llm_configured"] and checks["indicf5_environment"]
    return {"status": "healthy" if healthy else "degraded", "checks": checks}


@app.get("/api/health/ready")
async def get_readiness():
    """503 until the server can actually take a job (for load balancers)."""
    checks = await asyncio.to_thread(_health_checks)
    problems = [
        name
        for name, ok in (
            ("ffmpeg", checks["ffmpeg"]),
            ("llm_configured", checks["llm_configured"]),
            ("indicf5_environment", checks["indicf5_environment"]),
            ("models_loaded", not settings.preload_models_on_startup or (checks["whisper_loaded"] and checks["indicf5_ready"])),
        )
        if not ok
    ]
    body = {"ready": not problems, "problems": problems, "checks": checks}
    return JSONResponse(body, status_code=200 if not problems else 503)


@app.get("/api/languages")
async def get_languages() -> dict[str, object]:
    return {
        "target_languages": list(SUPPORTED_TARGET_LANGUAGES),
        "default_target_language": "Telugu",
        # Lets the UI reject an oversized video before uploading it.
        "max_upload_bytes": settings.video_max_upload_bytes,
    }


# -------------------------------------------------------------- standalone

@app.post("/api/translation/translate", response_model=TranslationResponse)
async def translate_dialogue(request: TranslationRequest) -> TranslationResponse:
    try:
        translated_dialogue = await LLMTranslationService(settings).translate(request.dialogue)
    except LLMIntegrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return TranslationResponse(translated_dialogue=translated_dialogue)


@app.post("/api/transcription/transcribe", response_model=TranscriptionResponse)
async def transcribe_audio(file: UploadFile) -> TranscriptionResponse:
    extension = _require_extension(file, SUPPORTED_AUDIO_EXTENSIONS, "Unsupported audio format. Use WAV, MP3, M4A, or FLAC.")
    temporary_path = _temporary_path(extension, "telugu-dubbing-")
    try:
        await _save_upload(file, temporary_path, settings.transcription_max_upload_bytes, "Audio file")
        result = await asyncio.to_thread(transcription_service.transcribe, temporary_path)
        return TranscriptionResponse(
            language=result.language,
            language_probability=result.language_probability,
            segments=[{"start": s.start, "end": s.end, "text": s.text} for s in result.segments],
        )
    except TranscriptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        await file.close()
        temporary_path.unlink(missing_ok=True)


@app.post("/api/dubbing/translate-transcript", response_model=DubbingTranslationResponse)
async def translate_transcript(
    file: UploadFile,
    target_language: str = Form("Telugu"),
) -> DubbingTranslationResponse:
    target_language = target_language.strip()
    if not target_language or len(target_language) > 100:
        raise HTTPException(status_code=422, detail="Target language must contain between 1 and 100 characters.")
    extension = _require_extension(file, SUPPORTED_AUDIO_EXTENSIONS, "Unsupported audio format. Use WAV, MP3, M4A, or FLAC.")
    temporary_path = _temporary_path(extension, "telugu-dubbing-")
    try:
        await _save_upload(file, temporary_path, settings.transcription_max_upload_bytes, "Audio file")
        transcription = await asyncio.to_thread(transcription_service.transcribe, temporary_path)
        if not transcription.segments:
            raise HTTPException(status_code=422, detail="No dialogue was detected in the audio file.")

        translator = LLMTranslationService(settings)
        inputs = [
            {"id": index, "text": segment.text, "slot_duration": max(0.5, segment.end - segment.start)}
            for index, segment in enumerate(transcription.segments)
        ]
        try:
            # One context-aware request (chunked for long audio) instead of one per line.
            translated = await translator.translate_batch(inputs, target_language)
        except LLMIntegrationError as exc:
            raise HTTPException(status_code=exc.status_code, detail="Translation of the transcript failed.") from exc
        by_id = {int(item["id"]): item["translated_text"] for item in translated}
        return DubbingTranslationResponse(
            source_language=transcription.language,
            target_language=target_language,
            segments=[
                {
                    "start": segment.start,
                    "end": segment.end,
                    "original_text": segment.text,
                    "translated_text": by_id[index],
                }
                for index, segment in enumerate(transcription.segments)
            ],
        )
    except TranscriptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        await file.close()
        temporary_path.unlink(missing_ok=True)


@app.post("/api/speech/synthesize")
async def synthesize_speech(
    text: str = Form(...),
    reference_transcript: str = Form(...),
    reference_audio: UploadFile = File(...),
) -> FileResponse:
    extension = _require_extension(
        reference_audio, SUPPORTED_AUDIO_EXTENSIONS, "Unsupported reference audio format. Use WAV, MP3, M4A, or FLAC."
    )
    reference_path = _temporary_path(extension, "indicf5-reference-")
    output_path = settings.indicf5_output_dir / f"{uuid4().hex}.wav"
    try:
        await _save_upload(reference_audio, reference_path, settings.indicf5_max_upload_bytes, "Reference audio")
        settings.indicf5_output_dir.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(indicf5_service.synthesize, text, reference_path, reference_transcript, output_path)
        return FileResponse(
            output_path,
            media_type="audio/wav",
            filename="indicf5-telugu.wav",
            background=BackgroundTask(output_path.unlink, missing_ok=True),
            headers={"X-Audio-Sample-Rate": str(INDICF5_SAMPLE_RATE)},
        )
    except IndicF5Error as exc:
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    finally:
        await reference_audio.close()
        reference_path.unlink(missing_ok=True)


# --------------------------------------------------------------- dubbing jobs

@app.post("/api/dubbing/jobs", response_model=DubbingJobResponse, status_code=202)
async def create_dubbing_job(
    video: UploadFile = File(...),
    source_language: str = Form("auto"),
    target_language: str = Form("Telugu"),
    original_audio_level: float = Form(0.15),
    enable_visual_lipsync: bool = Form(False),
    review_before_voicing: bool | None = Form(None),
    voice_engine: str | None = Form(None),
) -> DubbingJobResponse:
    if voice_engine is not None and voice_engine.strip().lower() not in {"native", "indicf5", ""}:
        raise HTTPException(status_code=422, detail="Voice engine must be 'native' or 'indicf5'.")
    video_extension = _require_extension(video, SUPPORTED_VIDEO_EXTENSIONS, "Unsupported video format. Use MP4, MOV, MKV, or WebM.")
    if not 0 <= original_audio_level <= 1:
        raise HTTPException(status_code=422, detail="Background audio level must be between 0 and 1.")
    if source_language.strip().lower() != "auto" and len(source_language.strip()) > 20:
        raise HTTPException(status_code=422, detail="Source language is invalid.")
    target = next((lang for lang in SUPPORTED_TARGET_LANGUAGES if lang.lower() == target_language.strip().lower()), None)
    if target is None:
        raise HTTPException(
            status_code=422,
            detail="Unsupported target language. Choose one of: " + ", ".join(SUPPORTED_TARGET_LANGUAGES) + ".",
        )

    incoming_dir = settings.job_output_dir / "incoming"
    incoming_dir.mkdir(parents=True, exist_ok=True)
    video_path = incoming_dir / f"{uuid4().hex}{video_extension}"
    try:
        await _save_upload(video, video_path, settings.video_max_upload_bytes, "Video")
        job = dubbing_job_service.create_job(
            video_path,
            original_audio_level,
            source_language.strip(),
            enable_visual_lipsync=enable_visual_lipsync,
            target_language=target,
            require_review=review_before_voicing,
            video_name=Path(video.filename or "").name or None,
            voice_engine=(voice_engine or "").strip().lower() or None,
        )
        return _job_response(job)
    except OSError as exc:
        video_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="The uploaded video could not be stored.") from exc
    finally:
        await video.close()


@app.get("/api/dubbing/jobs", response_model=list[DubbingJobSummary])
async def list_dubbing_jobs(limit: int = 50) -> list[DubbingJobSummary]:
    return [_job_summary(job) for job in dubbing_job_service.list_jobs(limit=min(max(1, limit), 200))]


@app.get("/api/dubbing/jobs/{job_id}", response_model=DubbingJobResponse)
async def get_dubbing_job(job_id: str) -> DubbingJobResponse:
    return _job_response(_job_or_404(job_id))


@app.delete("/api/dubbing/jobs/{job_id}", status_code=204)
async def delete_dubbing_job(job_id: str) -> None:
    try:
        await asyncio.to_thread(dubbing_job_service.delete, job_id)
    except JobStateError as exc:
        raise _state_error(exc) from exc


@app.post("/api/dubbing/jobs/{job_id}/cancel", response_model=DubbingJobResponse)
async def cancel_dubbing_job(job_id: str) -> DubbingJobResponse:
    try:
        return _job_response(dubbing_job_service.cancel(job_id))
    except JobStateError as exc:
        raise _state_error(exc) from exc


@app.patch("/api/dubbing/jobs/{job_id}/segments", response_model=DubbingJobResponse)
async def edit_dubbing_segments(job_id: str, request: SegmentEditRequest) -> DubbingJobResponse:
    try:
        job = dubbing_job_service.update_segments(job_id, [edit.model_dump(exclude_none=True) for edit in request.segments])
    except JobStateError as exc:
        raise _state_error(exc) from exc
    return _job_response(job)


@app.put("/api/dubbing/jobs/{job_id}/voices", response_model=DubbingJobResponse)
async def set_dubbing_voices(job_id: str, request: VoiceOverrideRequest) -> DubbingJobResponse:
    try:
        job = dubbing_job_service.set_voice_overrides(job_id, request.voices)
    except JobStateError as exc:
        raise _state_error(exc) from exc
    return _job_response(job)


@app.put("/api/dubbing/jobs/{job_id}/base-voices", response_model=DubbingJobResponse)
async def set_dubbing_base_voices(job_id: str, request: BaseVoiceRequest) -> DubbingJobResponse:
    try:
        job = dubbing_job_service.set_base_voices(job_id, request.voices)
    except JobStateError as exc:
        raise _state_error(exc) from exc
    return _job_response(job)


@app.post("/api/dubbing/jobs/{job_id}/approve", response_model=DubbingJobResponse, status_code=202)
async def approve_dubbing_job(job_id: str) -> DubbingJobResponse:
    try:
        return _job_response(dubbing_job_service.approve(job_id))
    except JobStateError as exc:
        raise _state_error(exc) from exc


@app.post("/api/dubbing/jobs/{job_id}/regenerate", response_model=DubbingJobResponse, status_code=202)
async def regenerate_dubbing_lines(job_id: str, request: RegenerateRequest | None = None) -> DubbingJobResponse:
    try:
        job = dubbing_job_service.regenerate(job_id, request.segment_ids if request else None)
    except JobStateError as exc:
        raise _state_error(exc) from exc
    return _job_response(job)


@app.get("/api/dubbing/jobs/{job_id}/events")
async def stream_dubbing_job(job_id: str, request: Request) -> StreamingResponse:
    """Server-sent events: the full job JSON whenever it changes."""
    _job_or_404(job_id)

    async def events():
        last_version = None
        last_sent = time.monotonic()
        while not await request.is_disconnected():
            job = dubbing_job_service.get(job_id)
            if job is None:
                yield "event: gone\ndata: {}\n\n"
                return
            if job.version != last_version:
                last_version = job.version
                last_sent = time.monotonic()
                yield f"data: {_job_response(job).model_dump_json()}\n\n"
                if job.status in SETTLED_STATUSES:
                    return
            elif time.monotonic() - last_sent > 15:
                last_sent = time.monotonic()
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/dubbing/jobs/{job_id}/download")
async def download_dubbing_job(job_id: str) -> FileResponse:
    job = _job_or_404(job_id)
    if job.status != "completed" or job.output_path is None or not job.output_path.is_file():
        raise HTTPException(status_code=409, detail="The dubbed video is not ready.")
    language = (job.target_language or "telugu").lower()
    return FileResponse(job.output_path, media_type="video/mp4", filename=f"{language}-dubbed.mp4")


@app.get("/api/dubbing/jobs/{job_id}/subtitles")
async def download_subtitles(job_id: str, format: str = "srt", track: str = "dubbed") -> PlainTextResponse:
    job = _job_or_404(job_id)
    if format not in {"srt", "vtt"}:
        raise HTTPException(status_code=422, detail="Subtitle format must be 'srt' or 'vtt'.")
    if track not in {"dubbed", "source"}:
        raise HTTPException(status_code=422, detail="Subtitle track must be 'dubbed' or 'source'.")
    if not job.segments:
        raise HTTPException(status_code=409, detail="This job has no transcript yet.")
    body = to_srt(job.segments, track) if format == "srt" else to_vtt(job.segments, track)
    language = (job.target_language if track == "dubbed" else (job.source_language or "source")).lower()
    return PlainTextResponse(
        body,
        media_type="application/x-subrip; charset=utf-8" if format == "srt" else "text/vtt; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{language}-subtitles.{format}"'},
    )


@app.get("/api/dubbing/jobs/{job_id}/source")
async def get_source_video(job_id: str) -> FileResponse:
    """The uploaded video, for side-by-side playback of jobs opened from history."""
    job = _job_or_404(job_id)
    name = job.context.get("video_file") if isinstance(job.context, dict) else None
    candidates = [job.directory / name] if name else sorted(job.directory.glob("source.*"))
    path = next((p for p in candidates if p.is_file() and p.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS), None)
    if path is None:
        raise HTTPException(status_code=404, detail="The original video is no longer stored.")
    media = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska"}
    return FileResponse(path, media_type=media[path.suffix.lower()])


@app.get("/api/dubbing/jobs/{job_id}/speakers/{speaker_id}/reference")
async def get_speaker_reference(job_id: str, speaker_id: str) -> FileResponse:
    """The clip the voice clone was made from, so the review screen can play it."""
    job = _job_or_404(job_id)
    spec = (job.context.get("references") or {}).get(speaker_id)
    if spec is None:
        raise HTTPException(status_code=404, detail="This speaker has no reference audio.")
    path = (job.directory / spec["audio_file"]).resolve()
    if job.directory.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="This speaker has no reference audio.")
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/dubbing/jobs/{job_id}/segments/{segment_id}/audio")
async def get_segment_audio(job_id: str, segment_id: int) -> FileResponse:
    job = _job_or_404(job_id)
    path = job.directory / f"segment-{segment_id:04d}.wav"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="This line has no generated audio yet.")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "no-cache"})


# ------------------------------------------------------------- saved voices

@app.get("/api/voices")
async def list_voices() -> list[dict[str, object]]:
    return dubbing_job_service.voice_library.list()


@app.post("/api/voices", status_code=201)
async def save_voice(request: SaveVoiceRequest) -> dict[str, object]:
    job = _job_or_404(request.job_id)
    spec = (job.context.get("references") or {}).get(request.speaker_id)
    if spec is None:
        raise HTTPException(status_code=404, detail="This speaker has no reference audio to save.")
    try:
        return dubbing_job_service.voice_library.save(
            request.name,
            job.directory / spec["audio_file"],
            spec["transcript"],
            {"job_id": job.job_id, "speaker_id": request.speaker_id, "video_name": job.video_name},
        )
    except LibraryError as exc:
        raise _state_error(exc) from exc


@app.get("/api/voices/{voice_id}/audio")
async def get_voice_audio(voice_id: str) -> FileResponse:
    voice = dubbing_job_service.voice_library.get(voice_id)
    if voice is None:
        raise HTTPException(status_code=404, detail="Saved voice was not found.")
    return FileResponse(voice["audio_path"], media_type="audio/wav")


@app.delete("/api/voices/{voice_id}", status_code=204)
async def delete_voice(voice_id: str) -> None:
    in_use = [
        job.job_id
        for job in dubbing_job_service.list_jobs(limit=10_000)
        if voice_id in job.voice_overrides.values() and (job.status in ACTIVE_STATUSES or job.status == "awaiting_review")
    ]
    if in_use:
        raise HTTPException(status_code=409, detail="This voice is assigned to a job that has not finished yet.")
    if not dubbing_job_service.voice_library.delete(voice_id):
        raise HTTPException(status_code=404, detail="Saved voice was not found.")


# ---------------------------------------------------------------- glossary

@app.get("/api/glossary")
async def get_glossary() -> dict[str, object]:
    return {"entries": dubbing_job_service.glossary_store.load()}


@app.put("/api/glossary")
async def put_glossary(request: GlossaryRequest) -> dict[str, object]:
    try:
        entries = dubbing_job_service.glossary_store.save([entry.model_dump() for entry in request.entries])
    except LibraryError as exc:
        raise _state_error(exc) from exc
    return {"entries": entries}

