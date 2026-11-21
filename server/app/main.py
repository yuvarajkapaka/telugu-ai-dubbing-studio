import asyncio
import logging
import tempfile
import threading
from contextlib import asynccontextmanager
from uuid import uuid4
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from starlette.background import BackgroundTask
from fastapi.responses import FileResponse

from .config import settings
from .llm_service import LLMIntegrationError, LLMTranslationService
from .indicf5_service import (
    INDICF5_SAMPLE_RATE,
    IndicF5Error,
)
from .job_service import DubbingJobService
from .media_service import MediaProcessingError
from .schemas import (
    TranscriptionResponse,
    DubbingTranslationResponse,
    TranslationRequest,
    TranslationResponse,
    DubbingJobResponse,
)
from .transcription_service import TranscriptionError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

SUPPORTED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac"}
SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}

# One instance of each model for the whole process: the standalone endpoints share
# the job pipeline's Whisper model and IndicF5 worker instead of loading duplicates.
dubbing_job_service = DubbingJobService(settings)
transcription_service = dubbing_job_service.transcription_service
indicf5_service = dubbing_job_service.tts_service


def _startup_maintenance() -> None:
    try:
        dubbing_job_service.cleanup_old_jobs()
    except Exception as exc:
        logger.warning("Job retention cleanup failed: %s", exc)
    if settings.preload_models_on_startup:
        dubbing_job_service.warm_up()


@asynccontextmanager
async def lifespan(_: FastAPI):
    threading.Thread(target=_startup_maintenance, name="model-preload", daemon=True).start()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Backend foundation for Telugu AI Dubbing Studio.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def get_application_info() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "status": "running",
        "version": "0.1.0",
    }


@app.get("/api/health")
async def get_health_status() -> dict[str, str]:
    return {"status": "healthy"}


@app.post("/api/translation/translate", response_model=TranslationResponse)
async def translate_dialogue(request: TranslationRequest) -> TranslationResponse:
    try:
        translated_dialogue = await LLMTranslationService(settings).translate(request.dialogue)
    except LLMIntegrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return TranslationResponse(translated_dialogue=translated_dialogue)


@app.post("/api/transcription/transcribe", response_model=TranscriptionResponse)
async def transcribe_audio(file: UploadFile) -> TranscriptionResponse:
    extension = Path(file.filename or "").suffix.lower()
    if extension not in SUPPORTED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Unsupported audio format. Use WAV, MP3, M4A, or FLAC.",
        )

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=extension,
            prefix="telugu-dubbing-",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            total_bytes = 0
            while chunk := await file.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > settings.transcription_max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="Audio file exceeds the configured upload size limit.",
                    )
                temporary_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="The uploaded audio file is empty.")

        result = await asyncio.to_thread(transcription_service.transcribe, temporary_path)
        return TranscriptionResponse(
            language=result.language,
            language_probability=result.language_probability,
            segments=[
                {
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text,
                }
                for segment in result.segments
            ],
        )
    except TranscriptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        await file.close()
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


@app.post("/api/dubbing/jobs", response_model=DubbingJobResponse, status_code=202)
async def create_dubbing_job(
    video: UploadFile = File(...),
    source_language: str = Form("auto"),
    original_audio_level: float = Form(0.15),
    enable_visual_lipsync: bool = Form(False),
) -> DubbingJobResponse:
    video_extension = Path(video.filename or "").suffix.lower()
    if video_extension not in SUPPORTED_VIDEO_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported video format. Use MP4, MOV, MKV, or WebM.")
    if not 0 <= original_audio_level <= 1:
        raise HTTPException(status_code=422, detail="Background audio level must be between 0 and 1.")
    if source_language.strip().lower() != "auto" and len(source_language.strip()) > 20:
        raise HTTPException(status_code=422, detail="Source language is invalid.")


    settings.job_output_dir.mkdir(parents=True, exist_ok=True)
    incoming_dir = settings.job_output_dir / "incoming"
    incoming_dir.mkdir(parents=True, exist_ok=True)
    video_path = incoming_dir / f"{uuid4().hex}{video_extension}"
    try:
        with video_path.open("wb") as destination:
            total_bytes = 0
            while chunk := await video.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > settings.video_max_upload_bytes:
                    raise HTTPException(status_code=413, detail="Video exceeds the configured upload size limit.")
                destination.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="The uploaded video is empty.")
        job = dubbing_job_service.create_job(
            video_path,
            original_audio_level,
            source_language.strip(),
            enable_visual_lipsync=enable_visual_lipsync,
        )
        return _job_response(job)
    except OSError as exc:
        video_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="The uploaded video could not be stored.") from exc
    finally:
        await video.close()


@app.get("/api/dubbing/jobs/{job_id}", response_model=DubbingJobResponse)
async def get_dubbing_job(job_id: str) -> DubbingJobResponse:
    job = dubbing_job_service.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Dubbing job was not found.")
    return _job_response(job)


@app.get("/api/dubbing/jobs/{job_id}/download")
async def download_dubbing_job(job_id: str) -> FileResponse:
    job = dubbing_job_service.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Dubbing job was not found.")
    if job.status != "completed" or job.output_path is None or not job.output_path.is_file():
        raise HTTPException(status_code=409, detail="The dubbed video is not ready.")
    return FileResponse(job.output_path, media_type="video/mp4", filename="telugu-dubbed.mp4")


def _job_response(job) -> DubbingJobResponse:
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
        speaker_registry=getattr(job, "speaker_registry", []),
        download_url=(
            f"/api/dubbing/jobs/{job.job_id}/download"
            if job.status == "completed"
            else None
        ),
        metrics=getattr(job, "metrics", {}),
        enable_visual_lipsync=getattr(job, "enable_visual_lipsync", False),
    )


@app.post(
    "/api/dubbing/translate-transcript",
    response_model=DubbingTranslationResponse,
)
async def translate_transcript(
    file: UploadFile,
    target_language: str = Form("Telugu"),
) -> DubbingTranslationResponse:
    target_language = target_language.strip()
    if not target_language or len(target_language) > 100:
        raise HTTPException(
            status_code=422,
            detail="Target language must contain between 1 and 100 characters.",
        )

    extension = Path(file.filename or "").suffix.lower()
    if extension not in SUPPORTED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Unsupported audio format. Use WAV, MP3, M4A, or FLAC.",
        )

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=extension,
            prefix="telugu-dubbing-",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            total_bytes = 0
            while chunk := await file.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > settings.transcription_max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="Audio file exceeds the configured upload size limit.",
                    )
                temporary_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="The uploaded audio file is empty.")

        transcription = await asyncio.to_thread(
            transcription_service.transcribe,
            temporary_path,
        )
        if not transcription.segments:
            raise HTTPException(
                status_code=422,
                detail="No dialogue was detected in the audio file.",
            )

        translator = LLMTranslationService(settings)
        translated_segments = []
        for segment in transcription.segments:
            try:
                translated_text = await translator.translate(
                    segment.text,
                    target_language,
                )
            except LLMIntegrationError as exc:
                raise HTTPException(
                    status_code=exc.status_code,
                    detail="Translation of the transcript failed.",
                ) from exc
            translated_segments.append(
                {
                    "start": segment.start,
                    "end": segment.end,
                    "original_text": segment.text,
                    "translated_text": translated_text,
                }
            )

        return DubbingTranslationResponse(
            source_language=transcription.language,
            target_language=target_language,
            segments=translated_segments,
        )
    except TranscriptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        await file.close()
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


@app.post("/api/speech/synthesize")
async def synthesize_speech(
    text: str = Form(...),
    reference_transcript: str = Form(...),
    reference_audio: UploadFile = File(...),
) -> FileResponse:
    extension = Path(reference_audio.filename or "").suffix.lower()
    if extension not in SUPPORTED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Unsupported reference audio format. Use WAV, MP3, M4A, or FLAC.",
        )

    reference_path: Path | None = None
    output_path = settings.indicf5_output_dir / f"{uuid4().hex}.wav"
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=extension,
            prefix="indicf5-reference-",
            delete=False,
        ) as temporary_file:
            reference_path = Path(temporary_file.name)
            total_bytes = 0
            while chunk := await reference_audio.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > settings.indicf5_max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="Reference audio exceeds the configured upload size limit.",
                    )
                temporary_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="The reference audio file is empty.")

        settings.indicf5_output_dir.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(
            indicf5_service.synthesize,
            text,
            reference_path,
            reference_transcript,
            output_path,
        )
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
        if reference_path is not None:
            reference_path.unlink(missing_ok=True)
