from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    app_name: str = "Telugu AI Dubbing Studio"
    groq_api_key: str | None = None
    gemini_api_key: str | None = None
    llm_provider: str = "groq"
    groq_model: str | None = None
    gemini_model: str | None = None
    llm_timeout_seconds: float = 30.0
    hf_token: str | None = None
    transcription_max_upload_bytes: int = 25 * 1024 * 1024
    transcription_model: str = "small"
    indicf5_model_id: str = "ai4bharat/IndicF5"
    indicf5_cache_dir: str | None = (
        r"C:\Users\yuvar\.cache\huggingface\hub"
    )
    indicf5_revision: str = "ba85abedf18dc479a447eaa0eccbd76ab78a47d5"
    indicf5_python_executable: Path = (
        Path(__file__).resolve().parents[1] / ".venv-indicf5" / "Scripts" / "python.exe"
    )
    indicf5_local_files_only: bool = True
    indicf5_worker_timeout_seconds: float = 900.0
    indicf5_keep_worker_warm: bool = True
    wav2lip_model_path: Path | None = None
    indicf5_max_upload_bytes: int = 25 * 1024 * 1024
    indicf5_output_dir: Path = Path(__file__).resolve().parents[1] / "generated_audio"
    job_output_dir: Path = Path(__file__).resolve().parents[1] / "jobs"
    video_max_upload_bytes: int = 500 * 1024 * 1024
    diarization_model_id: str = "pyannote/speaker-diarization-community-1"
    diarization_python_executable: Path = (
        Path(__file__).resolve().parents[1] / ".venv-diarization" / "Scripts" / "python.exe"
    )
    demucs_model: str = "htdemucs"
    demucs_cache_dir: str | None = r"C:\Users\yuvar\.cache\huggingface"
    demucs_python_executable: Path = (
        Path(__file__).resolve().parents[1] / ".venv-demucs" / "Scripts" / "python.exe"
    )

    model_config = SettingsConfigDict(
        env_file=SERVER_ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="",
        extra="ignore",
    )


settings = Settings()
