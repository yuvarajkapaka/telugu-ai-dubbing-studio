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

    # --- Hugging Face / CORS --------------------------------------------
    hf_token: str | None = None
    # Comma-separated list of browser origins allowed to call the API.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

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
    indicf5_max_upload_bytes: int = 25 * 1024 * 1024
    indicf5_output_dir: Path = SERVER_DIR / "generated_audio"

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
    # Delete job folders older than this many days at startup (0 disables).
    job_retention_days: int = 0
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
    demucs_python_executable: Path = _venv_python(".venv-demucs")

    model_config = SettingsConfigDict(
        env_file=SERVER_ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="",
        extra="ignore",
    )

    @field_validator("groq_reasoning_effort", "transcription_compute_type", "indicf5_cache_dir", "demucs_cache_dir", mode="before")
    @classmethod
    def _blank_is_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
