from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .config import Settings


class DemucsError(Exception):
    """A safe, user-facing source-separation failure."""


def separate_audio(
    audio_path: Path,
    output_directory: Path,
    settings: Settings,
) -> tuple[Path, Path]:
    executable = settings.demucs_python_executable
    if not executable.is_file():
        raise DemucsError(
            "Demucs is unavailable. Install the isolated Demucs environment to preserve "
            "background audio; the original track was muted."
        )

    audio_path = Path(audio_path).resolve()
    output_directory = Path(output_directory).resolve()
    output_directory.mkdir(parents=True, exist_ok=True)

    stem_directory = output_directory / settings.demucs_model / audio_path.stem
    vocals = stem_directory / "vocals.wav"
    accompaniment = stem_directory / "no_vocals.wav"

    # Reuse cached stems if already computed
    if vocals.is_file() and accompaniment.is_file() and vocals.stat().st_size > 0 and accompaniment.stat().st_size > 0:
        return vocals, accompaniment

    command = [
        str(executable),
        "-m",
        "demucs.separate",
        "--two-stems=vocals",
        "-n",
        settings.demucs_model,
        "--out",
        str(output_directory),
        str(audio_path),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            cwd=str(output_directory),
            env={**os.environ, "HF_HOME": settings.demucs_cache_dir or os.environ.get("HF_HOME", "")},
        )
    except OSError as exc:
        raise DemucsError("The isolated Demucs environment could not be started.") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout)[-500:].strip()
        raise DemucsError(
            "Demucs could not separate the source audio."
            + (f" Details: {detail}" if detail else "")
        )

    if not vocals.is_file() or not accompaniment.is_file():
        raise DemucsError("Demucs completed without producing both required audio stems.")
    return vocals, accompaniment
