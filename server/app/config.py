import sys
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parents[1]
SERVER_ENV_FILE = SERVER_DIR / ".env"


def _venv_python(name: str) -> Path:
    """Path to the interpreter of an isolated venv under server/, on Windows or Linux."""
    if sys.platform == "win32":
        return SERVER_DIR / name / "Scripts" / "python.exe"
    return SERVER_DIR / name / "bin" / "python"


class Settings(BaseSettings):
    app_name: str = "Telugu AI Dubbing Studio"

    # --- Translation LLM -------------------------------------------------
    groq_api_key: str | None = None
    gemini_api_key: str | None = None
    llm_provider: str = "groq"
    groq_model: str | None = None
    # Sent as `reasoning_effort` to Groq when set. Use "none" for qwen models
    # and "low" for openai/gpt-oss models; leave unset for models without it.
    groq_reasoning_effort: str | None = None
    gemini_model: str | None = None
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 3
    llm_temperature: float = 0.3

    # Upper bound on dialogue lines sent to the LLM in one request; longer videos are
    # translated in chunks that carry a few neighbouring lines as read-only context.
    llm_chunk_size: int = 40
    llm_chunk_context_lines: int = 3

    # --- Hugging Face / CORS --------------------------------------------
    hf_token: str | None = None
    # Comma-separated list of browser origins allowed to call the API.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Access control ------------------------------------------------
    # Comma-separated API keys. Empty disables auth (local development only).
    # Clients send `X-API-Key: <key>`; media links and event streams may use `?api_key=`.
    api_keys: str = ""
    # Requests per minute per client across the API, and new jobs per hour per client.
    rate_limit_per_minute: int = 240
    rate_limit_jobs_per_hour: int = 30

    # --- Transcription -------------------------------------------------
    transcription_max_upload_bytes: int = 25 * 1024 * 1024
    # "medium" is ~same speed as "small" on GPU and mishears fewer words (~1 GB more VRAM).
    transcription_model: str = "medium"
    # "auto" uses CUDA when CTranslate2 can see a GPU, otherwise CPU.
    transcription_device: str = "auto"
    # Leave unset to pick float16 on CUDA and int8 on CPU.
    transcription_compute_type: str | None = None
    # Off by default: on real clips VAD chunking made Whisper repeat a line and drop the next one.
    transcription_vad_filter: bool = False

    # --- IndicF5 TTS ---------------------------------------------------
    indicf5_model_id: str = "ai4bharat/IndicF5"
    # None uses the standard Hugging Face cache (~/.cache/huggingface/hub or $HF_HOME).
    indicf5_cache_dir: str | None = None
    indicf5_revision: str = "ba85abedf18dc479a447eaa0eccbd76ab78a47d5"
    indicf5_python_executable: Path = _venv_python(".venv-indicf5")
    indicf5_local_files_only: bool = True
    indicf5_worker_timeout_seconds: float = 900.0
    indicf5_keep_worker_warm: bool = True
    # Flow-matching steps. 32 is IndicF5's default; 16 roughly halves inference
    # time with a small quality cost.
    indicf5_nfe_step: int = 16
    # Optional fewer steps for short lines (seconds of slot <= indicf5_short_line_seconds).
    # Unset keeps every line at indicf5_nfe_step.
    indicf5_nfe_step_short: int | None = None
    indicf5_short_line_seconds: float = 2.5
    # "bf16" runs the DiT on tensor cores (~2.4x faster on an RTX 4050, durations and
    # loudness match fp32); "fp32" is the reference. "fp16" produces noise: not offered.
    indicf5_precision: str = "bf16"
    # IndicF5 takes of one line vary from clear to babble. Up to this many takes are
    # generated; each is transcribed back with Whisper and the clearest one is kept.
    # 1 (default) turns the check off. Off because Whisper medium could not tell clear
    # Telugu takes from babble on a real clip (all scored 0-0.46) while the check took
    # ~13 s per take on a 6 GB GPU; worth enabling with a stronger Telugu recogniser.
    tts_takes_per_line: int = 1
    # Stop generating takes once one scores this well (0..1 match with the intended
    # text). Whisper misspells Indian languages, so a clear take rarely scores 1.0.
    tts_take_pass_score: float = 0.6
    # Voice engine for new jobs (the upload form can override it per job):
    # "native"  - a native neural voice (Microsoft edge-tts, needs internet) speaks the
    #             line and OpenVoice V2 converts it to the speaker's timbre. Clear words
    #             on long lines; a looser match to the speaker than a direct clone.
    # "indicf5" - IndicF5 clones the speaker directly. Closest voice when it works, but
    #             with a foreign-language reference long lines can babble or drift.
    # Languages without a native voice (Odia, Punjabi, Assamese) always use IndicF5.
    tts_engine: str = "native"
    # Convert native-voice lines to the speaker's timbre; off leaves the stock voice.
    native_voice_conversion: bool = True
    # OpenVoice conversion strength knob (its default 0.3).
    native_voice_tau: float = 0.3
    indicf5_max_upload_bytes: int = 25 * 1024 * 1024
    indicf5_output_dir: Path = SERVER_DIR / "generated_audio"

    # Optional for small GPUs: with every model resident at once VRAM can fill up and
    # Windows spills into shared memory. When on,
    # Demucs, diarization and Whisper are unloaded after analysis, and IndicF5 before
    # lip-sync, at the cost of reloading them (~20 s) on the next job. Not yet benchmarked.
    gpu_release_idle_models: bool = False

    # --- Voice references ----------------------------------------------
    reference_min_seconds: float = 0.8
    # Longer references slow every IndicF5 call; long candidates are trimmed
    # at a word boundary to fit this.
    reference_max_seconds: float = 6.0

    # --- Jobs ----------------------------------------------------------
    job_output_dir: Path = SERVER_DIR / "jobs"
    video_max_upload_bytes: int = 500 * 1024 * 1024
    # Keep per-attempt WAVs, Demucs stems and other intermediates after a job.
    job_keep_intermediates: bool = False
    # Delete job folders older than this many days (checked at startup and every
    # few hours). 0 keeps everything forever.
    job_retention_days: int = 14
    # A job that runs longer than this is stopped at its next checkpoint (0 disables).
    job_max_runtime_seconds: int = 3 * 3600
    # Pause after translation so the script can be reviewed and edited before voices
    # are generated. The upload form can override this per job.
    job_review_default: bool = False
    # Saved voices reusable across jobs, and the user glossary of name spellings.
    voice_library_dir: Path = SERVER_DIR / "voices"
    glossary_path: Path = SERVER_DIR / "glossary.json"
    # Load the GPU models in the background when the server starts.
    preload_models_on_startup: bool = True

    # --- Lip sync ------------------------------------------------------
    wav2lip_model_path: Path | None = None
    # Sharpen Wav2Lip mouths with a face-restoration model from server/models/wav2lip/.
    lipsync_face_restore: bool = True
    # "gpen_bfr_256": ~15 ms/frame, academic/non-commercial licence (default, college use).
    # "gfpgan_1.4":   ~77 ms/frame, Apache-2.0 (use this for anything commercial).
    lipsync_restore_model: str = "gpen_bfr_256"
    # How much of the restored mouth to blend in (0-1); lower = closer to raw Wav2Lip.
    lipsync_restore_strength: float = 0.6

    # --- Diarization -----------------------------------------------------
    diarization_model_id: str = "pyannote/speaker-diarization-community-1"
    diarization_python_executable: Path = _venv_python(".venv-diarization")

    # --- Demucs --------------------------------------------------------
    demucs_model: str = "htdemucs"
    demucs_cache_dir: str | None = None
    # Demucs shares the diarization environment (same torch build).
    demucs_python_executable: Path = _venv_python(".venv-diarization")

    model_config = SettingsConfigDict(
        env_file=SERVER_ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="",
        extra="ignore",
    )

    @field_validator(
        "groq_reasoning_effort",
        "transcription_compute_type",
        "indicf5_cache_dir",
        "demucs_cache_dir",
        "indicf5_nfe_step_short",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("indicf5_precision")
    @classmethod
    def _known_precision(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"fp32", "bf16"}:
            raise ValueError("indicf5_precision must be 'fp32' or 'bf16'")
        return value

    @field_validator("tts_engine")
    @classmethod
    def _known_engine(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"native", "indicf5"}:
            raise ValueError("tts_engine must be 'native' or 'indicf5'")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def api_key_set(self) -> frozenset[str]:
        return frozenset(key.strip() for key in self.api_keys.split(",") if key.strip())


settings = Settings()
